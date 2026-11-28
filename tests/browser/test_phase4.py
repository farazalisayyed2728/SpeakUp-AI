import tempfile
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client

from apps.practice.models import PracticeMode, PracticePrompt

pytestmark = pytest.mark.django_db(transaction=True)
playwright_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(autouse=True)
def ensure_practice_catalog(db):
    mode, _ = PracticeMode.objects.get_or_create(
        slug="job-interview",
        defaults={
            "name": "Job interview",
            "blurb": "Role-based questions with follow-ups.",
            "theme": PracticeMode.Theme.VIOLET,
            "sort_order": 0,
        },
    )
    PracticePrompt.objects.get_or_create(
        mode=mode,
        text="Tell me about a project you are proud of.",
        defaults={
            "difficulty": PracticePrompt.Difficulty.EASY,
            "sort_order": 0,
        },
    )


@pytest.fixture
def signed_in_page(live_server, make_user):
    user = make_user()
    client = Client()
    client.force_login(user)
    session_cookie = client.cookies[settings.SESSION_COOKIE_NAME]

    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        )
        context = browser.new_context(
            timezone_id="Asia/Kolkata",
            viewport={"width": 1280, "height": 900},
        )
        context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": session_cookie.value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        yield page, user
        browser.close()


def _tab_until_focused(page, locator):
    locator.wait_for(state="attached")
    for _ in range(80):
        if locator.evaluate("(element) => element === document.activeElement"):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Could not reach {locator} using the keyboard.")


def _axe_violations(page, axe_script):
    page.add_script_tag(path=str(axe_script))
    result = page.evaluate(
        "async () => await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})"
    )
    return [
        {"id": item["id"], "target": [node["target"] for node in item["nodes"]]}
        for item in result["violations"]
        if item["impact"] in ("serious", "critical")
    ]


def _screenshot(page, name):
    path = Path(tempfile.gettempdir()) / f"speakup-phase4-{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return path


def _create_practice_room(page, live_server):
    page.goto(f"{live_server.url}/practice/")
    page.get_by_role("heading", name="Choose a situation").wait_for()
    page.locator("a[href*='/practice/job-interview/setup/']").click()
    page.get_by_label("Difficulty").select_option("easy")
    page.get_by_label("Duration minutes").select_option("1")
    page.get_by_role("button", name="Continue to practice room").click()
    page.get_by_role("button", name="Start").click()
    return page.url


def _finish_typed_session(page):
    page.get_by_label("Type your answer").fill(
        "I planned the work, asked questions, and delivered it."
    )
    page.get_by_text("Saved.", exact=True).wait_for()
    page.get_by_label("Rating").select_option("4")
    page.get_by_label("Note").fill("A note for the next practice.")
    page.get_by_role("button", name="Finish session").click()
    page.get_by_role("heading", name="Practice review").wait_for()
    return page.url


def test_typed_practice_journey_completes_and_can_be_deleted(signed_in_page, live_server):
    page, _user = signed_in_page
    page.goto(f"{live_server.url}/practice/")
    _screenshot(page, "modes")
    page.locator("a[href*='/practice/job-interview/setup/']").click()
    _screenshot(page, "setup")
    page.get_by_label("Difficulty").select_option("easy")
    page.get_by_label("Duration minutes").select_option("1")
    page.get_by_role("button", name="Continue to practice room").click()
    page.get_by_role("button", name="Start").click()
    _screenshot(page, "room")

    page.get_by_label("Type your answer").fill(
        "I planned the work, asked questions, and delivered it."
    )
    page.get_by_text("Saved.", exact=True).wait_for()
    page.get_by_role("button", name="Pause").click()
    page.get_by_role("button", name="Resume").click()
    page.get_by_label("Rating").select_option("4")
    page.get_by_label("Note").fill("Use a shorter opening next time.")
    page.get_by_role("button", name="Finish session").click()

    page.get_by_role("heading", name="Practice review").wait_for()
    assert page.get_by_text("9 words").count() == 1
    assert page.get_by_text("Use a shorter opening next time.").count() == 1
    _screenshot(page, "review")

    page.get_by_role("link", name="Back to history").click()
    _screenshot(page, "history")
    assert page.get_by_role("link", name="Review").count() == 1
    page.get_by_role("link", name="Review").click()
    page.get_by_role("button", name="Delete session").click()
    dialog = page.get_by_role("dialog")
    assert dialog.get_by_role("button", name="Cancel").evaluate(
        "(element) => element === document.activeElement"
    )
    dialog.get_by_role("button", name="Delete session").click()
    page.get_by_role("heading", name="No matching sessions").wait_for()


def test_speak_aloud_practice_uses_timer_without_recording(signed_in_page, live_server):
    page, _user = signed_in_page
    page.goto(f"{live_server.url}/practice/")
    page.locator("a[href*='/practice/job-interview/setup/']").click()
    page.get_by_label("Difficulty").select_option("easy")
    page.get_by_label("Style").select_option("speak_aloud")
    page.get_by_role("button", name="Continue to practice room").click()
    page.get_by_role("button", name="Start").click()

    assert page.get_by_label("Type your answer").count() == 0
    assert page.get_by_text("no audio or transcript is recorded", exact=False).count() == 1
    page.get_by_label("Rating").select_option("5")
    page.get_by_label("Note").fill("I kept a clear structure.")
    page.get_by_role("button", name="Finish session").click()

    page.get_by_role("heading", name="Practice review").wait_for()
    assert page.get_by_text("No audio or transcript was recorded or uploaded.").count() == 1
    assert page.get_by_text("I kept a clear structure.").count() == 1


def test_practice_keyboard_only_journey(signed_in_page, live_server):
    page, _user = signed_in_page
    page.goto(f"{live_server.url}/practice/")
    page.get_by_role("heading", name="Choose a situation").wait_for()

    mode_link = page.locator("a[href*='/practice/job-interview/setup/']")
    _tab_until_focused(page, mode_link)
    page.keyboard.press("Enter")

    difficulty = page.get_by_label("Difficulty")
    _tab_until_focused(page, difficulty)
    page.keyboard.press("Home")
    submit = page.get_by_role("button", name="Continue to practice room")
    _tab_until_focused(page, submit)
    page.keyboard.press("Enter")

    start = page.get_by_role("button", name="Start")
    _tab_until_focused(page, start)
    page.keyboard.press("Enter")
    answer = page.get_by_label("Type your answer")
    _tab_until_focused(page, answer)
    page.keyboard.type("I listened, shared my plan, and completed the work.")
    page.get_by_text("Saved.", exact=True).wait_for()

    pause = page.get_by_role("button", name="Pause")
    _tab_until_focused(page, pause)
    page.keyboard.press("Enter")
    resume = page.get_by_role("button", name="Resume")
    _tab_until_focused(page, resume)
    page.keyboard.press("Enter")

    rating = page.get_by_label("Rating")
    _tab_until_focused(page, rating)
    for _ in range(4):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    note = page.get_by_label("Note")
    _tab_until_focused(page, note)
    page.keyboard.type("Pause less often.")
    finish = page.get_by_role("button", name="Finish session")
    _tab_until_focused(page, finish)
    page.keyboard.press("Enter")

    page.get_by_role("heading", name="Practice review").wait_for()
    history_link = page.get_by_role("link", name="Back to history")
    _tab_until_focused(page, history_link)
    assert history_link.evaluate("(element) => element === document.activeElement")
    page.keyboard.press("Enter")
    page.get_by_role("link", name="Review").wait_for()
    assert page.get_by_role("link", name="Review").count() == 1


def test_practice_pages_have_no_horizontal_overflow(signed_in_page, live_server):
    page, _user = signed_in_page
    room_url = _create_practice_room(page, live_server)
    detail_url = _finish_typed_session(page)
    second_room_url = _create_practice_room(page, live_server)
    urls = [
        "/practice/",
        "/practice/job-interview/setup/",
        room_url.replace(live_server.url, "", 1),
        second_room_url.replace(live_server.url, "", 1),
        "/practice/history/",
        detail_url.replace(live_server.url, "", 1),
    ]

    for width in [320, 375, 768, 1024, 1440]:
        page.set_viewport_size({"width": width, "height": 900})
        for path in urls:
            page.goto(f"{live_server.url}{path}")
            dimensions = page.evaluate(
                "() => ({document: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})"
            )
            assert dimensions["document"] <= dimensions["viewport"], (
                f"{path} overflows at {width}px"
            )


def test_practice_pages_have_no_serious_axe_violations(signed_in_page, live_server):
    page, _user = signed_in_page
    axe_script = Path(__file__).resolve().parents[2] / "node_modules" / "axe-core" / "axe.min.js"
    assert axe_script.exists(), "Install npm dependencies before browser accessibility tests."
    room_url = _create_practice_room(page, live_server)
    detail_url = _finish_typed_session(page)
    second_room_url = _create_practice_room(page, live_server)
    urls = [
        "/practice/",
        "/practice/job-interview/setup/",
        room_url.replace(live_server.url, "", 1),
        second_room_url.replace(live_server.url, "", 1),
        "/practice/history/",
        detail_url.replace(live_server.url, "", 1),
    ]

    for path in urls:
        page.goto(f"{live_server.url}{path}")
        serious = _axe_violations(page, axe_script)
        assert not serious, f"{path} has serious axe violations: {serious}"
