from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.analysis.services import analysis_configuration_error
from apps.core.ratelimit import check_all
from apps.practice.models import PracticeMode, PracticePrompt

from . import ratelimits
from .forms import (
    SessionActionForm,
    SessionFinishForm,
    SessionHistoryFilterForm,
    SessionSetupForm,
)
from .models import PracticeSession
from .services import (
    ACTIVE_STATUSES,
    autosave_answer,
    create_session,
    delete_session,
    transition_session,
)


@login_required
@never_cache
@require_GET
def mode_list(request):
    modes = PracticeMode.objects.filter(is_active=True).annotate(
        active_prompt_count=Count("prompts", filter=Q(prompts__is_active=True))
    )
    active_session = (
        PracticeSession.objects.filter(user=request.user, status__in=ACTIVE_STATUSES)
        .order_by("-created_at", "-pk")
        .first()
    )
    return render(
        request,
        "practice/modes.html",
        {"modes": modes, "active_session": active_session},
    )


@login_required
@never_cache
def setup(request, mode_slug):
    mode = get_object_or_404(PracticeMode, slug=mode_slug, is_active=True)
    form = SessionSetupForm(
        request.POST or None,
        mode=mode,
    )
    status_code = 200
    if request.method == "POST" and form.is_valid():
        wait = check_all([(ratelimits.START_SESSION_USER, str(request.user.pk))])
        if wait:
            form.add_error(
                None,
                (
                    "Too many practice sessions were started recently. "
                    f"Try again in about {wait} seconds."
                ),
            )
            status_code = 429
        else:
            difficulty = form.cleaned_data["difficulty"]
            prompt = form.cleaned_data["prompt"]
            if prompt is None:
                prompt = (
                    PracticePrompt.objects.filter(mode=mode, difficulty=difficulty, is_active=True)
                    .order_by("?")
                    .first()
                )
            if prompt is None:
                form.add_error(None, "There are no active prompts for that difficulty yet.")
            else:
                try:
                    session, created = create_session(
                        user=request.user,
                        mode=mode,
                        prompt=prompt,
                        style=form.cleaned_data["style"],
                        duration_minutes=form.cleaned_data["duration_minutes"],
                    )
                except ValidationError as error:
                    form.add_error(None, error)
                else:
                    if not created:
                        messages.info(
                            request,
                            "You already have an active session. Continue it here.",
                        )
                    return redirect("practice:room", session_id=session.pk)
    return render(
        request,
        "practice/setup.html",
        {"mode": mode, "form": form},
        status=status_code,
    )


def _owned_visible_session(request, session_id):
    return get_object_or_404(
        PracticeSession.objects.filter(user=request.user).exclude(
            status=PracticeSession.Status.DELETED
        ),
        pk=session_id,
    )


def _word_count(text):
    return len(text.split())


def _room_context(session, finish_form=None):
    if finish_form is None:
        finish_form = SessionFinishForm(style=session.style)
    recording = session.recordings.filter(status="stored").order_by("-created_at", "-pk").first()
    analysis_job = session.analysis_jobs.order_by("-created_at", "-pk").first()
    return {
        "session": session,
        "finish_form": finish_form,
        "word_count": _word_count(session.answer_text),
        "recording": recording,
        "analysis_job": analysis_job,
    }


@login_required
@never_cache
@require_GET
def room(request, session_id):
    session = _owned_visible_session(request, session_id)
    if session.status in {PracticeSession.Status.COMPLETED, PracticeSession.Status.ABANDONED}:
        return redirect("practice:detail", session_id=session.pk)
    return render(request, "practice/room.html", _room_context(session))


@login_required
@never_cache
@require_POST
def session_action(request, session_id):
    session = _owned_visible_session(request, session_id)
    action = request.POST.get("action")
    if action == "finish":
        form = SessionFinishForm(request.POST, style=session.style)
    else:
        form = SessionActionForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            "; ".join(form.errors.get("__all__", [])) or "Check the session action.",
        )
        return redirect("practice:room", session_id=session.pk)
    try:
        if action == "finish":
            data = form.cleaned_data
            session = transition_session(
                user=request.user,
                session_id=session.pk,
                action=action,
                rating=int(data["rating"]) if data.get("rating") else None,
                note=data.get("note", ""),
            )
        else:
            session = transition_session(
                user=request.user,
                session_id=session.pk,
                action=form.cleaned_data["action"],
            )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("practice:room", session_id=session.pk)
    if session.status == PracticeSession.Status.COMPLETED:
        return redirect("practice:detail", session_id=session.pk)
    messages.success(
        request,
        {
            "start": "Session started.",
            "pause": "Session paused.",
            "resume": "Session resumed.",
        }.get(action, "Session updated."),
    )
    return redirect("practice:room", session_id=session.pk)


@login_required
@never_cache
@require_POST
def answer_autosave(request, session_id):
    answer = request.POST.get("answer", "")
    try:
        session = autosave_answer(user=request.user, session_id=session_id, answer=answer)
    except PracticeSession.DoesNotExist:
        raise Http404 from None
    except ValidationError as error:
        return JsonResponse({"saved": False, "error": " ".join(error.messages)}, status=400)
    return JsonResponse({"saved": True, "word_count": _word_count(session.answer_text)})


@login_required
@never_cache
@require_GET
def history(request):
    queryset = PracticeSession.objects.filter(user=request.user).exclude(
        status=PracticeSession.Status.DELETED
    )
    mode_rows = queryset.values_list("mode_slug", "mode_name").distinct().order_by("mode_name")
    mode_choices = [(slug, name) for slug, name in mode_rows]
    form = SessionHistoryFilterForm(request.GET or None, mode_choices=mode_choices)
    if form.is_valid():
        if form.cleaned_data["mode"]:
            queryset = queryset.filter(mode_slug=form.cleaned_data["mode"])
        if form.cleaned_data["status"]:
            queryset = queryset.filter(status=form.cleaned_data["status"])
        if form.cleaned_data["start_date"]:
            queryset = queryset.filter(created_at__date__gte=form.cleaned_data["start_date"])
        if form.cleaned_data["end_date"]:
            queryset = queryset.filter(created_at__date__lte=form.cleaned_data["end_date"])
    paginator = Paginator(queryset.order_by("-created_at", "-pk"), 20)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "practice/history.html",
        {"form": form, "page_obj": page_obj},
    )


@login_required
@never_cache
@require_GET
def detail(request, session_id):
    session = _owned_visible_session(request, session_id)
    if session.status in ACTIVE_STATUSES:
        return redirect("practice:room", session_id=session.pk)
    return render(
        request,
        "practice/detail.html",
        {
            "session": session,
            "word_count": _word_count(session.answer_text),
            "recording": session.recordings.filter(status="stored")
            .order_by("-created_at", "-pk")
            .first(),
            "analysis_job": session.analysis_jobs.order_by("-created_at", "-pk").first(),
            "ai_enabled": not analysis_configuration_error(),
        },
    )


@login_required
@never_cache
@require_POST
def delete(request, session_id):
    try:
        delete_session(user=request.user, session_id=session_id)
    except PracticeSession.DoesNotExist:
        raise Http404 from None
    messages.success(request, "Session removed from your history.")
    return redirect("practice:history")
