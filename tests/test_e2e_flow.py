"""End-to-end UI flow tests using Streamlit AppTest (no browser)."""

from streamlit.testing.v1 import AppTest


def _run():
    return AppTest.from_file("app.py", default_timeout=120).run()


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
    at = AppTest.from_file("app.py", default_timeout=120)
    at.session_state["lang"] = "en"
    at.run()
    assert not at.exception
    _advance_to_results(at)
    assert not at.exception
    subheaders = [s.value or "" for s in at.subheader]
    assert any("Area Replacement" in s for s in subheaders), subheaders


def test_deep_link_step2_without_inputs_falls_back_to_step1():
    """?step=2 with no geometry must safely fall back to step 1."""
    at = AppTest.from_file("app.py", default_timeout=120)
    at.query_params["step"] = "2"
    at.run()
    assert not at.exception
    assert at.session_state["step"] == 1


def test_deep_link_step3_without_analysis_falls_back_to_step2():
    """?step=3 with geometry but no analysis must fall back to step 2, no exception."""
    at = AppTest.from_file("app.py", default_timeout=120)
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
    at.query_params["step"] = "3"
    at.run()
    assert not at.exception
    assert at.session_state["step"] == 2


def test_deep_link_step3_without_geometry_falls_back_to_step1():
    """?step=3 with no geometry and no analysis must fall back to step 1, no exception."""
    at = AppTest.from_file("app.py", default_timeout=120)
    at.query_params["step"] = "3"
    at.run()
    assert not at.exception
    assert at.session_state["step"] == 1


def test_deep_link_step2_with_geometry_renders_step2():
    """?step=2 with valid geometry navigates to step 2 and renders its header."""
    at = AppTest.from_file("app.py", default_timeout=120)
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
    at.query_params["step"] = "2"
    at.run()
    assert not at.exception
    assert at.session_state["step"] == 2
    headers = [h.value or "" for h in at.header]
    assert any("Adım 2" in h for h in headers), headers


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
