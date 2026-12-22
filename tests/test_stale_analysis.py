"""Hesaptan sonra girdi veya bağlantı tipi değişince eski sonuç gösterilmemeli."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from ui.ui_analysis import analysis_is_stale

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _button(at, text):
    return next(b for b in at.button if text in (b.label or ""))


def _analysed():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = "classic"
    at.run()
    at.selectbox(key="rws").set_value("12.70 mm (XS)")
    at.selectbox(key="bws").set_value("9.53 mm (STD)").run()
    _button(at, "Adım 1").click().run()
    _button(at, "Adım 2").click().run()
    assert at.session_state["analysis_results"] is not None
    return at


def test_analysis_is_stale_compares_only_given_keys():
    snapshot = {"P_val": 70.0, "selected_fitting": "SPLIT TEE"}
    assert not analysis_is_stale(snapshot, {"P_val": 70.0})
    assert analysis_is_stale(snapshot, {"P_val": 80.0})
    assert not analysis_is_stale(None, {"P_val": 80.0})


def test_changing_fitting_discards_old_result():
    at = _analysed()
    box = next(s for s in at.selectbox if any("REINFORCING PAD" in o for o in s.options))
    box.set_value("WELDING TEE (Factory)").run()
    assert not at.exception
    assert at.session_state["analysis_results"] is None


def test_changing_weld_size_discards_old_result():
    at = _analysed()
    weld = next(n for n in at.number_input if "İç kaynak" in n.label)
    weld.set_value(weld.value + 5).run()
    assert at.session_state["analysis_results"] is None


def test_untouched_result_survives_rerun():
    at = _analysed()
    at.run()
    assert at.session_state["analysis_results"] is not None


def _guided_result():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = "guided"
    at.run()
    at.selectbox(key="rws").set_value("12.70 mm (XS)")
    at.selectbox(key="bws").set_value("9.53 mm (STD)").run()
    at.button(key="gd_next_1").click().run()
    at.button(key="gd_next_2").click().run()
    assert at.session_state["analysis_results"] is not None
    return at


def test_guided_mode_recalculates_matrix_after_input_change():
    at = _guided_result()
    before = at.session_state["dm_results"]["Stress_Ratio"]
    at.button(key="gd_s1").click().run()
    at.selectbox(key="rws").set_value("19.05 mm (Mill/Special)").run()
    at.button(key="gd_next_1").click().run()
    assert not at.exception
    assert at.session_state["dm_results"]["Stress_Ratio"] != before


def test_guided_mode_never_shows_old_result_under_new_fitting():
    at = _guided_result()
    at.button(key="gd_s2").click().run()
    at.selectbox(key="gd_selected_fitting").set_value("WELDING TEE (Factory)").run()
    at.button(key="gd_s3").click().run()
    assert not at.exception
    ar = at.session_state["analysis_results"]
    assert ar is None or ar["selected_fitting_type"] == "WELDING TEE (Factory)"


def test_guided_mode_keeps_inputs_when_returning_to_first_stage():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = "guided"
    at.run()
    at.number_input(key="tech_p_val").set_value(55.0).run()
    at.button(key="gd_next_1").click().run()
    at.button(key="gd_s1").click().run()
    assert at.number_input(key="tech_p_val").value == 55.0
    assert not at.exception
