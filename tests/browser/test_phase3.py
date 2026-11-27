from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client

pytestmark = pytest.mark.django_db(transaction=True)
pw = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def signed_in_page(live_server, make_user):
    user = make_user()
    client = Client()
    client.force_login(user)
    session_cookie = client.cookies[settings.SESSION_COOKIE_NAME]

    with pw.sync_playwright() as playwright:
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
        yield page
        browser.close()


@pytest.mark.parametrize("width", [320, 375, 768, 1024, 1440])
def test_app_pages_have_no_horizontal_overflow_at_supported_widths(
    signed_in_page, live_server, width
):
    page = signed_in_page
    page.set_viewport_size({"width": width, "height": 900})
    for path in ("/dashboard/", "/profile/", "/settings/"):
        page.goto(f"{live_server.url}{path}")
        if path == "/dashboard/":
            page.locator("#recent-sessions[aria-busy=false]").wait_for()
        dimensions = page.evaluate(
            "() => ({document: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})"
        )
        assert dimensions["document"] <= dimensions["viewport"], f"{path} overflows at {width}px"


def test_mobile_menu_closes_on_escape_and_returns_focus(signed_in_page, live_server):
    page = signed_in_page
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(f"{live_server.url}/dashboard/")
    opener = page.locator("#bottom-menu-open")

    opener.click()
    assert page.locator("#mobile-menu").evaluate("(dialog) => dialog.open")
    page.keyboard.press("Escape")

    assert not page.locator("#mobile-menu").evaluate("(dialog) => dialog.open")
    assert opener.evaluate("(element) => element === document.activeElement")


def test_recent_sessions_error_state_can_retry(signed_in_page, live_server):
    page = signed_in_page
    attempts = 0

    def respond(route):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            route.abort()
        else:
            route.fulfill(status=200, content_type="text/html", body="<p>Retry succeeded.</p>")

    page.route("**/dashboard/recent-sessions/", respond)
    page.goto(f"{live_server.url}/dashboard/")
    page.get_by_role("alert").get_by_text("We couldn’t load recent sessions.").wait_for()
    page.get_by_role("button", name="Try again").click()

    page.get_by_text("Retry succeeded.").wait_for()
    assert attempts == 2


def test_settings_reset_dialog_focuses_cancel_first(signed_in_page, live_server):
    page = signed_in_page
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{live_server.url}/settings/")
    page.get_by_role("button", name="Reset to defaults").click()

    assert page.locator("#settings-reset-cancel").evaluate(
        "(element) => element === document.activeElement"
    )
    page.keyboard.press("Escape")
    assert not page.locator("#settings-reset-dialog").evaluate("(dialog) => dialog.open")


def test_reduce_motion_preference_reduces_app_transitions(signed_in_page, live_server):
    page = signed_in_page
    page.goto(f"{live_server.url}/settings/")
    page.get_by_role("switch", name="Reduce motion").check()
    page.get_by_role("button", name="Save settings").click()
    page.wait_for_url("**/settings/")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{live_server.url}/dashboard/")

    transition_seconds = page.locator("#app-sidebar").evaluate(
        "element => Number.parseFloat(getComputedStyle(element).transitionDuration)"
    )
    assert transition_seconds < 0.001


def test_sidebar_collapse_persists_after_reload(signed_in_page, live_server):
    page = signed_in_page
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{live_server.url}/dashboard/")

    page.get_by_role("button", name="Collapse sidebar").click()
    assert page.locator("#app-layout").get_attribute("data-sidebar-collapsed") == "true"
    page.reload()

    assert page.locator("#app-layout").get_attribute("data-sidebar-collapsed") == "true"
    assert (
        page.get_by_role("button", name="Expand sidebar").get_attribute("aria-expanded") == "false"
    )


def test_profile_save_shows_dismissible_toast(signed_in_page, live_server):
    page = signed_in_page
    page.goto(f"{live_server.url}/profile/")
    page.get_by_label("Full name").fill("Ada Lovelace")
    page.get_by_role("button", name="Save profile").click()
    toast = page.get_by_role("status").filter(has_text="Profile saved.")
    toast.wait_for()
    toast.get_by_role("button", name="Dismiss notification").click()
    assert toast.count() == 0


def test_skip_link_is_first_keyboard_target_and_moves_to_main(signed_in_page, live_server):
    page = signed_in_page
    page.goto(f"{live_server.url}/dashboard/")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "#main"
    page.keyboard.press("Enter")

    assert page.evaluate("document.activeElement.id") == "main"


def test_dashboard_profile_and_settings_have_no_serious_axe_violations(signed_in_page, live_server):
    page = signed_in_page
    axe_script = Path(__file__).resolve().parents[2] / "node_modules" / "axe-core" / "axe.min.js"
    assert axe_script.exists(), "Install npm dependencies before browser accessibility tests."

    for path in ("/dashboard/", "/profile/", "/settings/"):
        page.goto(f"{live_server.url}{path}")
        page.add_script_tag(path=str(axe_script))
        result = page.evaluate(
            "async () => await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})"
        )
        serious = [
            {
                "id": violation["id"],
                "nodes": [
                    {
                        "target": node["target"],
                        "summary": node["failureSummary"],
                    }
                    for node in violation["nodes"]
                ],
            }
            for violation in result["violations"]
            if violation["impact"] in ("serious", "critical")
        ]
        assert not serious, f"{path} has serious axe violations: {serious}"
