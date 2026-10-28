"""
Test suite for Module 2: UI Ergonomics & State Machine.
Validates UnitSystem formatting, state machine separation, SMYS override mechanics, and i18n completeness.
"""

import ast
import inspect
import pytest
import re
from units import UnitSystem
from engine import PipelineExpertEngine
import i18n
from ui import ui_inputs


class TestUnitSystemFormatters:
    def test_metric_formatters(self):
        us = UnitSystem("metric")
        assert us.is_metric is True
        assert us.fmt_length(25.4) == "25.4 mm"
        assert us.fmt_length(25.4, digits=2) == "25.40 mm"
        assert us.fmt_area(1000.0) == "1000 mm²"
        assert us.fmt_pressure(5.0) == "5.00 MPa"
        assert us.fmt_stress(245.0) == "245.0 MPa"
        assert us.fmt_pressure_bar(70.0) == "70.0 bar"

    def test_imperial_formatters(self):
        us = UnitSystem("imperial")
        assert us.is_metric is False
        assert us.fmt_length(25.4) == "1.00 in"
        assert us.fmt_area(645.16) == "1.00 in²"
        assert "psi" in us.fmt_pressure(1.0)
        assert us.pressure(1.0) == pytest.approx(145.038, rel=1e-2)
        assert "psi" in us.fmt_pressure_bar(10.0)
        assert us.fmt_pressure_bar(10.0) == "145.0 psi"
        assert "psi" in us.fmt_stress(245.0)


class TestStateMachineSeparation:
    def test_app_py_section2_does_not_render_analysis_results(self):
        with open("app.py", "r", encoding="utf-8") as f:
            content = f.read()

        # Single-page layout: Section 2 (decision matrix + fitting) renders the
        # fitting form but never the final analysis results (those live in Section 3).
        section2_match = re.search(
            r"if st\.session_state\.dm_results is not None:(.*?)else:",
            content, re.DOTALL,
        )
        assert section2_match is not None, "Section 2 (dm_results) block not found in app.py"
        section2_code = section2_match.group(1)

        # Confirm render_analysis_results is NOT called inside section 2
        assert "render_analysis_results(" not in section2_code, "render_analysis_results should not be rendered inside Section 2"

        # Confirm render_fitting_analysis IS called inside section 2
        assert "render_fitting_analysis(" in section2_code, "render_fitting_analysis must be rendered inside Section 2"


class TestSmysOverrideEngineIntegration:
    def test_custom_smys_override_affects_required_thickness(self):
        eng = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.72, E=1.0, T=1.0,
            CA_mm=0.0, op_type="New Construction", weld_legs={}, pad_props={},
            design_temp=20.0, fitting_smys=360.0
        )

        # Standard X52 (SMYS = 360 MPa)
        run_std = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch_std = {"OD_mm": 219.1, "WT_mm": 8.2, "SMYS_MPa": 245.0, "Standard": "ASTM A106", "Grade": "Grade B", "NPS": "8"}
        res_std = eng.analyze(run_std, branch_std)

        # Derated pipe (custom override SMYS = 280 MPa)
        run_derated = dict(run_std)
        run_derated["SMYS_MPa"] = 280.0
        res_derated = eng.analyze(run_derated, branch_std)

        # Derated pipe requires higher wall thickness for same pressure
        assert res_derated["t_h_mm"] > res_std["t_h_mm"]
        assert res_derated["t_h_mm"] == pytest.approx(res_std["t_h_mm"] * (360.0 / 280.0), rel=1e-2)


class TestI18nAnalysisKeys:
    def test_required_analysis_keys_present_in_both_languages(self):
        i18n.clear_cache()
        tr = i18n._load("tr")
        en = i18n._load("en")

        required_keys = [
            "analysis.header",
            "analysis.tab_2d",
            "analysis.tab_3d",
            "analysis.tab_calc",
            "analysis.tab_safety",
            "analysis.tab_metal",
            "analysis.a_req",
            "analysis.a_avail",
            "analysis.d_hole",
            "analysis.l_eff",
            "analysis.area_components",
            "analysis.a1",
            "analysis.a2",
            "analysis.a3",
            "analysis.a4",
            "analysis.pass",
            "analysis.fail",
            "analysis.exempt",
            "analysis.dm_check",
        ]

        for k in required_keys:
            assert k in tr, f"Key {k} missing in tr.json"
            assert k in en, f"Key {k} missing in en.json"
            assert tr[k] != en[k], f"Key {k} should have different translations in tr and en"


class TestSmysOverrideUiWiring:
    """Verify SMYS number_input value flows into run_data/branch_data SMYS_MPa (AC-3 UI path)."""

    def _parse_render_pipe_inputs(self):
        source = inspect.getsource(ui_inputs.render_pipe_inputs)
        return ast.parse(source)

    @staticmethod
    def _label_mentions_smys(arg):
        """Resolve a number_input label arg and report whether it references SMYS.

        Accepts a plain string Constant or a t(key, default) call whose key
        (arg 0) or default (arg 1) mentions SMYS, case-insensitive.
        """
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return "smys" in arg.value.lower()
        if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == "t":
            for sub in arg.args[:2]:  # key, default
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    if "smys" in sub.value.lower():
                        return True
        return False

    def test_smys_number_input_feeds_run_data(self):
        tree = self._parse_render_pipe_inputs()

        # Find st.number_input calls whose label (positional arg 0) mentions SMYS
        smys_calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "number_input" and node.args:
                    if self._label_mentions_smys(node.args[0]):
                        smys_calls.append(node)
        assert len(smys_calls) >= 2, "Expected at least 2 SMYS number_input calls (run + branch)"

    def test_run_data_smys_maps_from_r_smys_variable(self):
        tree = self._parse_render_pipe_inputs()

        found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                for k_node, v_node in zip(node.value.keys, node.value.values):
                    if (
                        isinstance(k_node, ast.Constant)
                        and k_node.value == "SMYS_MPa"
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "run_data"
                        and isinstance(v_node, ast.Name)
                        and v_node.id == "r_smys"
                    ):
                        found = True
        assert found, "run_data dict should contain 'SMYS_MPa': r_smys"

    def test_branch_data_smys_maps_from_b_smys_variable(self):
        tree = self._parse_render_pipe_inputs()

        found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                for k_node, v_node in zip(node.value.keys, node.value.values):
                    if (
                        isinstance(k_node, ast.Constant)
                        and k_node.value == "SMYS_MPa"
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "branch_data"
                        and isinstance(v_node, ast.Name)
                        and v_node.id == "b_smys"
                    ):
                        found = True
        assert found, "branch_data dict should contain 'SMYS_MPa': b_smys"
