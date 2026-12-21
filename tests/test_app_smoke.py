"""Headless smoke tests for the Streamlit app (no browser required)."""

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _run_app():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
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


def test_english_mode_switches_without_exception():
    at = _run_app()
    language = None
    for selectbox in at.selectbox:
        if "Dil" in (selectbox.label or "") or "Language" in (selectbox.label or ""):
            language = selectbox
            break
    assert language is not None
    language.select("English").run()
    assert not at.exception
    labels = [b.label or "" for b in at.button]
    assert any("STEP 1" in label for label in labels)


def test_saved_inputs_restore_technical_values_and_pipe_selectboxes():
    """Saved-input pre-apply seeds technical widgets + pipe selectboxes before render."""
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["saved_inputs"] = {
        "P_val": 90.0,
        "P_unit": "Barg",
        "F": 0.6,
        "run_data": {
            "OD_mm": 609.6,
            "WT_mm": 12.7,
            "SMYS_MPa": 359.0,
            "Standard": "API 5L PSL 2",
            "Grade": "X52",
            "NPS": "24",
            "seam_type": "Seamless (Dikişsiz)",
        },
        "branch_data": {
            "OD_mm": 219.1,
            "WT_mm": 8.18,
            "SMYS_MPa": 289.0,
            "Standard": "API 5L PSL 2",
            "Grade": "X42",
            "NPS": "8",
            "seam_type": "Seamless (Dikişsiz)",
        },
    }
    at.run()
    assert not at.exception

    p_val_widget = None
    for ni in at.number_input:
        if ni.key == "tech_p_val":
            p_val_widget = ni
            break
    assert p_val_widget is not None, "tech_p_val number_input bulunamadı"
    assert p_val_widget.value == 90.0

    rn = None
    for sb in at.selectbox:
        if sb.key == "rn":
            rn = sb
            break
    assert rn is not None, "run NPS selectbox (key='rn') bulunamadı"
    assert rn.value == "24"

    # Bildirim tek seferlik olmalı: ikinci rerun'da 'loaded' bilgisi tekrar göstermemeli
    at.run()
    assert not at.exception
    notices = [info.value for info in at.info if "Yüklenen girdiler uygulandı" in (info.value or "")]
    assert notices == []
