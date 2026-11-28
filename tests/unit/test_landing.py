import re

import pytest

pytestmark = pytest.mark.django_db


def test_landing_renders(client):
    r = client.get("/")
    html = r.content.decode()
    assert r.status_code == 200
    assert html.count("<h1") == 1
    assert "dist/app.js" in html and "dist/app.css" in html


def test_all_seven_modes_present(client):
    html = client.get("/").content.decode()
    assert len(re.findall(r"data-tilt", html)) == 7
    assert "Tell me about a project you are proud of." in html


def test_starter_catalog_has_six_prompts_per_mode(db):
    from apps.practice.models import PracticeMode, PracticePrompt

    assert PracticeMode.objects.filter(is_active=True).count() == 7
    assert PracticePrompt.objects.filter(is_active=True).count() == 42
    for mode in PracticeMode.objects.filter(is_active=True):
        assert mode.prompts.filter(is_active=True).count() == 6
        assert set(mode.prompts.values_list("difficulty", flat=True)) == {
            "easy",
            "medium",
            "hard",
        }


def test_landing_modes_come_from_active_database_content(client, db):
    from apps.practice.models import PracticeMode

    PracticeMode.objects.filter(slug="job-interview").update(is_active=False)

    html = client.get("/").content.decode()

    assert "Job interview" not in html
    assert len(re.findall(r"data-tilt", html)) == 6


def test_mic_not_requested_on_load(client):
    # Permission must only ever be requested from a click handler, never at page load.
    html = client.get("/").content.decode()
    assert "getUserMedia" not in html
    assert '@click="toggle()"' in html


def test_landing_describes_current_nonrecorded_practice(client):
    html = client.get("/").content.decode()

    assert re.search(r"Audio is never recorded or\s+uploaded\.", html)
    assert "Use the microphone" not in html
    assert "Your streak counts" not in html


def test_no_secrets_or_provider_keys_in_page(client):
    html = client.get("/").content.decode().lower()
    assert "api_key" not in html and "gemini" not in html
