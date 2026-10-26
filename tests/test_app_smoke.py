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


def test_step2_calculation_renders_results_without_exception():
    at = _run_app()
    for button in at.button:
        if "Adım 1" in (button.label or "") or "STEP 1" in (button.label or ""):
            button.click().run()
            break
    assert not at.exception
    target = None
    for button in at.button:
        if "Adım 2" in (button.label or "") or "STEP 2" in (button.label or ""):
            target = button
            break
    assert target is not None
    target.click().run()
    assert not at.exception
    subheaders = [s.value or "" for s in at.subheader]
    assert any("Alan Telafisi" in s or "Area Replacement" in s for s in subheaders)
