"""Tests for settings-selectable UI modes (Wizard, Live CAD Studio, Field / Tablet)."""

from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

from ui.ui_modes import build_field_safety_summary, compute_live_studio_preview

_RUN = {
    "OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 413.0,
    "Standard": "API 5L PSL 2", "Grade": "X60", "NPS": "24", "seam_type": "Seamless (Dikişsiz)",
}
_BRANCH = {
    "OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 241.0,
    "Standard": "API 5L PSL 2", "Grade": "Grade B", "NPS": "10", "seam_type": "Seamless (Dikişsiz)",
}


def test_compute_live_studio_preview_for_pad_and_olet():
    ar_pad, dm_pad, kw_pad = compute_live_studio_preview(
        P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH,
        selected_fitting="REINFORCING PAD",
    )
    assert dm_pad is not None and dm_pad["status"] in ("OK", "WARNING")
    assert ar_pad is not None and ar_pad["A_req"] > 0
    assert kw_pad["pad_props"]["has_pad"] is True

    ar_olet, _, _ = compute_live_studio_preview(
        P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH,
        selected_fitting="WELDOLET / SOCKOLET / OLET",
    )
    assert ar_olet is not None and ar_olet["is_exempt"] is True


def test_build_field_safety_summary_hot_tap_and_normal():
    ar_ht, dm_ht, _ = compute_live_studio_preview(
        P_val=150.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="Hot Tap", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH,
        selected_fitting="SPLIT TEE",
        hot_tap_flow_ms=5.0, hot_tap_fluid="gas", hot_tap_d_pen_mm=2.5,
    )
    gate = build_field_safety_summary(ar_ht, dm_ht, _RUN, 150.0, "Barg", "Hot Tap")
    assert gate["p_limit_label"] == "Hot Tap P_safe"
    assert gate["level"] in ("pass", "warn", "fail")

    gate_fail = build_field_safety_summary(
        {"wt_h_net": 4.2, "overall_pass": False, "hot_tap": {"P_safe_MPa": 3.0, "t_eff_mm": 2.2, "pass": False, "derating_pct": 40.0}},
        None, _RUN, 70.0, "Barg", "Hot Tap",
    )
    assert gate_fail["level"] == "fail"
    assert gate_fail["burn_through_risk"] is True


@pytest.mark.parametrize("mode", ["wizard", "studio", "field", "cockpit"])
def test_ui_modes_render_without_exception(mode):
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = mode
    at.run()
    assert not at.exception

    # Step 1 button should still work in every UI mode
    step1_btn = next(
        (b for b in at.button if "Adım 1" in (b.label or "") or "STEP 1" in (b.label or "")),
        None,
    )
    assert step1_btn is not None, f"Step 1 button missing in mode={mode}"
    step1_btn.click().run()
    assert not at.exception
