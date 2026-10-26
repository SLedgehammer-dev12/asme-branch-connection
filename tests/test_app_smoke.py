"""Headless smoke tests for the Streamlit app (no browser required)."""

from streamlit.testing.v1 import AppTest


def _run_app():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    return at


def test_app_starts_without_exception():
    at = _run_app()
    assert not at.exception
    assert len(at.button) >= 1


def test_step1_advances_without_exception():
    at = _run_app()
    assert not at.exception
    target = None
    for button in at.button:
        label = button.label or ""
        if "Adım 1" in label or "STEP 1" in label or "Tavsiyeleri" in label:
            target = button
            break
    assert target is not None, "Step-1 recommendation button not found"
    target.click().run()
    assert not at.exception
