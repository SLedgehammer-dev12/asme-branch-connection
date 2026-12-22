"""Tests for settings-selectable UI architectures (CAD Workbench, Engineering Sheet, Guided Flow)."""

from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

from ui.ui_modes import _map_rec_to_fitting_option, compute_live_studio_preview

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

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
        fitting_smys=_RUN["SMYS_MPa"],
    )
    assert ar_olet is not None and ar_olet["is_exempt"] is True


def test_map_rec_to_fitting_option():
    assert _map_rec_to_fitting_option("FULL ENCIRCLEMENT SPLIT TEE") == "SPLIT TEE"
    assert _map_rec_to_fitting_option("SOCKOLET (MSS SP-97, ≤ NPS 2)") == "SOCKOLET (Socket-Weld, ≤ NPS 2)"
    assert _map_rec_to_fitting_option("FACTORY WELDING TEE (B16.9)") == "WELDING TEE (Factory)"
    assert _map_rec_to_fitting_option("WELDOLET / PAD / SADDLE") == "REINFORCING PAD"


@pytest.mark.parametrize("mode", ["classic", "workbench", "sheet", "guided"])
def test_ui_modes_render_without_exception(mode):
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = mode
    at.run()
    assert not at.exception, f"Exception in mode={mode}: {at.exception}"


def test_sheet_and_guided_stage_navigation():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = "sheet"
    at.run()
    assert not at.exception
    for btn_label in ("02 · Matris ve Fitting", "03 · Alan Telafisi & Kesit", "04 · Güvenlik & Rapor"):
        next(b for b in at.button if btn_label in (b.label or "")).click().run()
        assert not at.exception, f"Sheet failed on {btn_label}: {at.exception}"

    at2 = AppTest.from_file(APP_PATH, default_timeout=60)
    at2.session_state["ui_layout_mode"] = "guided"
    at2.run()
    assert not at2.exception
    for btn_label in ("Uygun Fittingleri Gör", "Analizi Doğrula", "Raporlamaya Geç"):
        next(b for b in at2.button if btn_label in (b.label or "")).click().run()
        assert not at2.exception, f"Guided failed on {btn_label}: {at2.exception}"


def test_ui_modes_dm_fail_does_not_crash():
    # P <= 0 ve T > 232 C durumlarında çökme yerine DM FAIL dönmeli
    ar_p, dm_p, _ = compute_live_studio_preview(
        P_val=0.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH, selected_fitting="REINFORCING PAD",
    )
    assert ar_p is None and dm_p is not None and dm_p["status"] == "FAIL"

    ar_t, dm_t, _ = compute_live_studio_preview(
        P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=260.0,
        run_data=_RUN, branch_data=_BRANCH, selected_fitting="REINFORCING PAD",
    )
    assert ar_t is None and dm_t is not None and dm_t["status"] == "FAIL"


def test_ui_modes_weak_olet_and_nonpressurized_sleeve():
    ar_weak, _, _ = compute_live_studio_preview(
        P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH,
        selected_fitting="WELDOLET / SOCKOLET / OLET",
        fitting_smys=240.0,
    )
    assert ar_weak is not None and ar_weak["is_exempt"] is False and ar_weak["olet_weak_material"] is True

    ar_slv, _, _ = compute_live_studio_preview(
        P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T_factor=1.0, CA_mm=0.0,
        op_type="New Construction", design_temp=20.0,
        run_data=_RUN, branch_data=_BRANCH,
        selected_fitting="FULL ENCIRCLEMENT SLEEVE",
        fitting_smys=_RUN["SMYS_MPa"],
        sleeve_pressure_containing=False,
    )
    assert ar_slv is not None and ar_slv["A1"] > 0.0
