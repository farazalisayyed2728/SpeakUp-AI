from datetime import timedelta

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession

pytestmark = pytest.mark.django_db


def _insert_completed_sessions(*, user, mode, prompt, count):
    now = timezone.now()
    PracticeSession.objects.bulk_create(
        [
            PracticeSession(
                user=user,
                mode=mode,
                prompt=prompt,
                mode_name=mode.name,
                mode_slug=mode.slug,
                prompt_text=prompt.text,
                difficulty=prompt.difficulty,
                style=PracticeSession.Style.TYPED,
                duration_minutes=2,
                status=PracticeSession.Status.COMPLETED,
                closed_at=now - timedelta(minutes=index),
                last_activity_at=now,
                active_seconds=50,
                created_at=now - timedelta(minutes=index),
            )
            for index in range(count)
        ]
    )


def test_history_query_count_stays_constant_and_uses_user_created_index(make_user):
    user = make_user()
    mode = PracticeMode.objects.get(slug="job-interview")
    prompt = PracticePrompt.objects.filter(mode=mode, is_active=True).first()
    client = Client()
    client.force_login(user)
    url = reverse("practice:history")

    _insert_completed_sessions(user=user, mode=mode, prompt=prompt, count=1)
    with CaptureQueriesContext(connection) as small_history_queries:
        small_page = client.get(url)

    _insert_completed_sessions(user=user, mode=mode, prompt=prompt, count=25)
    with CaptureQueriesContext(connection) as large_history_queries:
        large_page = client.get(url)

    assert small_page.status_code == large_page.status_code == 200
    assert len(small_history_queries) == len(large_history_queries)
    assert b"Page 1 of 2" in large_page.content

    queryset = PracticeSession.objects.filter(user=user).order_by("-created_at", "-pk")
    plan = queryset.explain().lower()
    assert "practice_sess_user_created" in plan
