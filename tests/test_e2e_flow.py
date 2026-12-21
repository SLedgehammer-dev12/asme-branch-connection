"""End-to-end UI flow tests using Streamlit AppTest (no browser)."""

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _run():
    return AppTest.from_file(APP_PATH, default_timeout=120).run()


def _click_label(at, fragments):
    for button in at.button:
        label = button.label or ""
        if any(fragment in label for fragment in fragments):
            button.click().run()
            return True
    return False


def _advance_to_results(at):
    assert _click_label(at, ("Adım 1", "STEP 1")), "Step-1 button not found"
    fitting = next(
        (s for s in at.selectbox if "bağlantı tipini" in (s.label or "") or "connection type" in (s.label or "")),
        None,
    )
    assert fitting is not None, "Fitting selector not found"
    fitting.select("WELDING TEE (Factory)").run()
    assert _click_label(at, ("Adım 2", "STEP 2")), "Step-2 button not found"


def test_full_flow_renders_results_executive_summary():
    at = _run()
    assert not at.exception
    _advance_to_results(at)
    assert not at.exception
    subheaders = [s.value or "" for s in at.subheader]
    assert any("Alan Telafisi" in s for s in subheaders), subheaders
    markdown = [m.value or "" for m in at.markdown]
    assert any("Yönetici Özeti" in m for m in markdown), "Executive summary missing"


def test_english_full_flow_renders_results():
    at = AppTest.from_file(APP_PATH, default_timeout=120)
    at.session_state["lang"] = "en"
    at.run()
    assert not at.exception
    _advance_to_results(at)
    assert not at.exception
    subheaders = [s.value or "" for s in at.subheader]
    assert any("Area Replacement" in s for s in subheaders), subheaders


def test_single_page_renders_all_three_sections():
    """Single-page layout: all three section headers render immediately (no step gating)."""
    at = _run()
    assert not at.exception
    headers = [h.value or "" for h in at.header]
    assert any("Adım 1" in h for h in headers), headers
    assert any("Adım 2" in h for h in headers), headers
    assert any("Adım 3" in h for h in headers), headers


def test_bottom_bar_contains_anchor_links_and_reset():
    """The fixed bottom bar exposes three same-page anchors plus a reset link."""
    at = _run()
    assert not at.exception
    markdown = [m.value or "" for m in at.markdown]
    html = "\n".join(markdown)
    assert 'href="#step-1"' in html, "step-1 anchor missing"
    assert 'href="#step-2"' in html, "step-2 anchor missing"
    assert 'href="#step-3"' in html, "step-3 anchor missing"
    assert "?reset=1" in html, "reset link missing"


def test_reset_query_param_clears_results():
    """?reset=1 clears calculation state and does not raise."""
    at = AppTest.from_file(APP_PATH, default_timeout=120)
    at.session_state["dm_results"] = {"status": "OK", "Recommendations": []}
    at.session_state["analysis_results"] = {"status": "OK"}
    at.session_state["run_data"] = {
        "NPS": "24", "OD_mm": 609.6, "WT_mm": 14.3,
        "Standard": "API 5L", "Grade": "X52", "SMYS_MPa": 360.0,
        "seam_type": "Seamless (Dikişsiz / API 5L SMLS)",
    }
    at.session_state["branch_data"] = {
        "NPS": "8", "OD_mm": 219.1, "WT_mm": 8.2,
        "Standard": "ASTM A106", "Grade": "Grade B", "SMYS_MPa": 245.0,
        "seam_type": "Seamless (Dikişsiz / API 5L SMLS)",
    }
    at.query_params["reset"] = "1"
    at.run()
    assert not at.exception
    assert at.session_state["dm_results"] is None
    assert at.session_state["analysis_results"] is None
    assert at.session_state["run_data"] is None
    assert at.session_state["branch_data"] is None


def test_saved_inputs_restore_then_full_flow():
    at = _run()
    at.session_state["saved_inputs"] = {
        "P_val": 90.0,
        "P_unit": "Barg",
        "F": 0.6,
        "design_temp": 20.0,
        "CA_mm": 1.5,
        "run_data": {
            "NPS": "24", "OD_mm": 609.6, "WT_mm": 14.3,
            "Standard": "API 5L", "Grade": "X52", "SMYS_MPa": 360.0,
            "seam_type": "Seamless (Dikişsiz / API 5L SMLS)",
        },
        "branch_data": {
            "NPS": "8", "OD_mm": 219.1, "WT_mm": 8.2,
            "Standard": "ASTM A106", "Grade": "Grade B", "SMYS_MPa": 245.0,
            "seam_type": "Seamless (Dikişsiz / API 5L SMLS)",
        },
    }
    at.run()
    assert not at.exception
    assert at.number_input(key="tech_p_val").value == 90.0
    assert at.selectbox(key="rn").value == "24"
    _advance_to_results(at)
    assert not at.exception
    subheaders = [s.value or "" for s in at.subheader]
    assert any("Alan Telafisi" in s for s in subheaders), subheaders


def test_e2e_step2_pad_inputs_propagate_to_step3():
    """Step 2 pad/weld/SMYS inputs must flow into Step 3 analysis_eng_kwargs."""
    at = _run()
    assert _click_label(at, ("Adım 1", "STEP 1"))
    fitting = next(
        s for s in at.selectbox
        if "bağlantı tipini" in (s.label or "") or "connection type" in (s.label or "")
    )
    fitting.select("REINFORCING PAD").run()
    assert _click_label(at, ("Adım 2", "STEP 2"))
    assert not at.exception
    akw = at.session_state["analysis_eng_kwargs"]
    assert akw is not None
    assert akw["pad_props"]["has_pad"] is True
    assert akw["pad_props"]["T_pad"] > 0
    assert akw["weld_legs"]["inner"] > 0


def test_e2e_imperial_mode_preserves_pressure_and_converts_area():
    """Switching to Imperial uses unit-scoped pressure widget and converts area to in²."""
    at = _run()
    unit_radio = next(r for r in at.radio if r.key == "unit_system")
    unit_radio.set_value("imperial").run()
    assert not at.exception
    p_imp = at.number_input(key="tech_p_val_imperial")
    assert p_imp.value == 1015.0
    _advance_to_results(at)
    assert not at.exception
    all_md = "\n".join(m.value or "" for m in at.markdown)
    assert "in²" in all_md


def test_e2e_hot_tap_full_flow():
    """Full Hot Tap flow (Step 1 -> Step 2 SPLIT TEE -> Step 3 results)."""
    at = _run()
    op_radio = next(r for r in at.radio if r.key == "tech_op_type")
    op_radio.set_value("Hot Tap").run()
    assert _click_label(at, ("Adım 1", "STEP 1"))
    fitting = next(
        s for s in at.selectbox
        if "bağlantı tipini" in (s.label or "") or "connection type" in (s.label or "")
    )
    fitting.select("SPLIT TEE").run()
    assert _click_label(at, ("Adım 2", "STEP 2"))
    assert not at.exception
    ar = at.session_state["analysis_results"]
    assert ar is not None
    assert ar.get("hot_tap") is not None
    assert ar.get("split_tee") is not None


def test_e2e_step1_change_invalidates_stale_step3_results():
    """Changing Step 1 pressure after Step 3 clears stale analysis_results."""
    at = _run()
    _advance_to_results(at)
    assert at.session_state["analysis_results"] is not None
    at.number_input(key="tech_p_val").set_value(85.0).run()
    assert not at.exception
    assert at.session_state["analysis_results"] is None

