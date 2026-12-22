"""Adım Adım arayüz modu: dört ekranlı akış, zorunlu alanlar, sonuç ve öneri."""

import ast
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import engine
from ui import ui_steps

ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(ROOT / "app.py")
CLASS_2 = next(k for k in engine.LOCATION_CLASSES if k.startswith("Class 2"))
LINE_PIPE = next(iter(engine.FACILITY_TYPES))
SEAMLESS = next(iter(engine.JOINT_FACTORS))
PAD = "REINFORCING PAD"


def _start(**state):
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.session_state["ui_layout_mode"] = "steps"
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def _next(at):
    at.button(key="steps_next").click().run()
    assert not at.exception
    return at


def _fill_conditions(at, hot_tap=False):
    if hot_tap:
        at.radio(key="sf_tech_op_type").set_value("Hot Tap")
    at.number_input(key="sf_tech_p_val").set_value(70.0)
    at.number_input(key="sf_tech_design_temp_metric").set_value(20.0)
    at.selectbox(key="sf_tech_location").set_value(CLASS_2)
    at.selectbox(key="sf_tech_facility").set_value(LINE_PIPE)
    at.radio(key="sf_tech_is_sour").set_value(False)
    return at.run()


def _fill_pipes(at, run_wt="12.70 mm (XS)"):
    for pfx, grade, nps, wt in (("r", "X60", "24", run_wt), ("b", "Grade B", "12", "9.53 mm (STD)")):
        at.selectbox(key=f"sf_{pfx}g").set_value(grade)
        at.selectbox(key=f"sf_{pfx}n").set_value(nps).run()
        at.selectbox(key=f"sf_{pfx}ws").set_value(wt)
        at.selectbox(key=f"sf_{pfx}_seam").set_value(SEAMLESS).run()
    return at


def _at_fitting(run_wt="12.70 mm (XS)"):
    at = _next(_fill_conditions(_start()))
    return _next(_fill_pipes(at, run_wt))


def _dim(at, name):
    return next(n for n in at.number_input if str(n.key).startswith(f"sf_dim_{name}_"))


def _at_result(pad_d=None, pad_t=None):
    at = _at_fitting()
    at.radio(key="sf_fitting").set_value(PAD).run()
    if pad_t is not None:
        _dim(at, "pad_t").set_value(pad_t).run()
    if pad_d is not None:
        _dim(at, "pad_d").set_value(pad_d).run()
    return _next(at)


def _text(at):
    parts = [e.value for kind in ("markdown", "caption", "error", "warning", "success", "info") for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def test_safety_inputs_start_empty_and_block_next():
    at = _start()
    assert not at.exception
    assert at.selectbox(key="sf_tech_location").value is None
    assert at.radio(key="sf_tech_is_sour").value is None
    _next(at)
    assert at.session_state["steps_page"] == 1
    assert "Konum sınıfı" in _text(at)


def test_classic_defaults_are_not_taken_as_user_choices():
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at.session_state["ui_layout_mode"] = "steps"
    at.run()
    assert not at.exception
    assert at.selectbox(key="sf_tech_location").value is None


def test_hot_tap_questions_only_when_selected():
    at = _start()
    assert not [n for n in at.number_input if n.key == "sf_tech_hot_flow"]
    _next(_fill_conditions(at, hot_tap=True))
    assert at.session_state["steps_page"] == 1
    assert at.number_input(key="sf_tech_hot_flow").value is None


def test_inputs_survive_going_back():
    at = _at_fitting()
    at.button(key="steps_back").click().run()
    assert at.selectbox(key="sf_rws").value == "12.70 mm (XS)"
    at.button(key="steps_back").click().run()
    assert at.number_input(key="sf_tech_p_val").value == 70.0


def test_changing_diameter_clears_impossible_wall_thickness():
    at = _next(_fill_conditions(_start()))
    _fill_pipes(at, "26.19 mm (Mill/Special)")
    at.selectbox(key="sf_rn").set_value("2").run()
    assert not at.exception
    assert at.selectbox(key="sf_rws").value is None


def test_thin_wall_is_flagged_beside_the_field():
    at = _next(_fill_conditions(_start()))
    _fill_pipes(at, "6.35 mm (10)")
    assert "yetersiz" in _text(at)


def test_passing_result_matches_engine():
    at = _at_result(pad_d=610.0, pad_t=12.0)
    ar = at.session_state["analysis_results"]
    assert ar["overall_pass"] is True
    assert ar["A_req"] == pytest.approx(2636.9, abs=0.5)
    assert "Tasarım uygun" in _text(at)


def test_failing_result_offers_fix_that_works():
    at = _at_result(pad_d=400.0, pad_t=6.0)
    assert at.session_state["analysis_results"]["overall_pass"] is False
    assert "Tasarım uygun değil" in _text(at)
    at.button(key="steps_apply_fix").click().run()
    assert not at.exception
    assert at.session_state["analysis_results"]["overall_pass"] is True


def test_editing_inputs_removes_old_result():
    at = _at_result(pad_d=610.0, pad_t=12.0)
    for _ in range(3):
        at.button(key="steps_back").click().run()
    at.number_input(key="sf_tech_p_val").set_value(None).run()
    assert at.session_state["analysis_results"] is None


def test_values_carry_over_when_switching_to_classic():
    at = _at_result(pad_d=610.0, pad_t=12.0)
    at.session_state["ui_layout_mode"] = "classic"
    at.run()
    assert not at.exception
    assert at.selectbox(key="tech_location").value == CLASS_2
    assert at.selectbox(key="rws").value == "12.70 mm (XS)"


def test_incomplete_values_do_not_break_other_modes():
    at = _start()
    for mode in ("classic", "workbench", "sheet", "guided"):
        at.session_state["ui_layout_mode"] = mode
        at.run()
        assert not at.exception, mode


def test_loaded_inputs_fill_the_form():
    at = _start(saved_inputs={
        "P_val": 55.0, "P_unit": "Barg", "design_temp": 40.0, "location_class": CLASS_2,
        "facility_type": LINE_PIPE, "is_sour_service": False,
    })
    assert not at.exception
    assert at.number_input(key="sf_tech_p_val").value == 55.0
    assert at.selectbox(key="sf_tech_location").value == CLASS_2


def test_unit_switch_converts_pressure():
    at = _fill_conditions(_start())
    at.radio(key="steps_pop_unit").set_value("imperial").run()
    assert not at.exception
    assert at.number_input(key="sf_tech_p_val_imperial").value == pytest.approx(1015.3, abs=1)


def test_english_mode_has_no_turkish_steps_text():
    at = _start(lang="en")
    assert "What conditions" in _text(at)


def test_h2s_noncompliance_is_not_hidden_behind_a_pass():
    res = ui_steps.verdict({"overall_pass": True, "status": "OK"}, sour_ok=False)
    assert res == "fail"
    assert ui_steps.verdict({"overall_pass": True, "status": "OK"}, sour_ok=True) == "pass"
    assert ui_steps.verdict({"overall_pass": False, "status": "OK"}, sour_ok=True) == "fail"


def test_steps_locale_keys_exist_in_both_languages():
    tree = ast.parse((ROOT / "ui" / "ui_steps.py").read_text(encoding="utf-8"))
    used = {
        n.args[0].value for n in ast.walk(tree)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_t" and isinstance(n.args[0], ast.Constant)
    }
    assert used
    for lang in ("tr", "en"):
        data = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        assert not {k for k in used if f"steps.{k}" not in data}, lang


def test_drawing_is_sent_through_an_element_that_keeps_svg():
    assert "<svg" in _text(_start())


def test_sockolet_is_offered_only_for_small_branches():
    at = _at_fitting()
    options = at.radio(key="sf_fitting").options
    assert not any("Sockolet" in o for o in options)
    at.checkbox(key="sf_all_types").check().run()
    assert not any("Sockolet" in o for o in at.radio(key="sf_fitting").options)
    assert any("Weldolet" in o for o in options)


def test_failed_sour_check_is_the_headline_and_says_why():
    at = _fill_conditions(_start())
    at.radio(key="sf_tech_is_sour").set_value(True).run()
    at.number_input(key="sf_h2s_ppm").set_value(100.0).run()
    at = _next(_fill_pipes(_next(at)))
    at.radio(key="sf_fitting").set_value("WELDING TEE (Factory)").run()
    text = _text(_next(at))
    assert "Tasarım uygun değil" in text
    assert "Geçmeyen kontrol: Ekşi servis (NACE MR0175)" in text
    assert "Kükürt" in text or "Karbon" in text or "Sertlik" in text
