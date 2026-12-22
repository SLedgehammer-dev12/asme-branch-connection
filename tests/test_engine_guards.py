"""
Döngü 3/4/5/6 QA — engine guard regresyonları.

Kapsanan düzeltmeler:
1) evaluate_design_factor custom-F limit uyarıları
   (Fabricated Assembly/Manifold ve Road/Rail/River Crossing için 0.60,
    Compressor/RMS/Station için 0.50).
2) Hot Tap cutter_max_od_mm == branşman iç çapı (ID)
   (kaldırılan check_hot_tap_cutter_clearance çağrısının yerine).
3) Non-finite/sıfır guard'ları:
   - calc_t_req NaN/sıfır SMYS/OD için 0.0 döner.
   - evaluate_decision_matrix / analyze, SMYS=0/NaN/Inf ve run/branch OD=0/NaN
     için status == "FAIL" döner (ZeroDivisionError/TypeError YOK), ve FAIL dict
     status/errors/messages/ClauseTrace/Assumptions anahtarlarını korur.
   - Normal girdi öncekiyle aynı status/metrikleri üretir.
"""

import pytest

from engine import (
    PipelineExpertEngine,
    PressureCalculator,
    evaluate_design_factor,
)


# ---------------------------------------------------------------------------
# 1) Custom-F limit uyarıları
# ---------------------------------------------------------------------------
class TestCustomDesignFactorLimits:
    def test_fabricated_assembly_custom_f_above_060_warns(self):
        F, warns = evaluate_design_factor(
            location_class_name="Class 1, Division 1",
            facility_type_name="Fabricated Assembly / Manifold",
            custom_F=0.75,
        )
        assert F == 0.75
        assert any("aşıyor" in w and "0.6" in w for w in warns)

    def test_crossing_custom_f_above_060_warns(self):
        F, warns = evaluate_design_factor(
            location_class_name="Class 1, Division 1",
            facility_type_name="Road / Rail / River Crossing",
            custom_F=0.75,
        )
        assert F == 0.75
        assert any("aşıyor" in w and "0.6" in w for w in warns)

    def test_compressor_custom_f_above_050_warns(self):
        F, warns = evaluate_design_factor(
            location_class_name="Class 1, Division 1",
            facility_type_name="Compressor / Metering Station (RMS)",
            custom_F=0.65,
        )
        assert F == 0.65
        assert any("aşıyor" in w and "0.5" in w for w in warns)

    def test_fabricated_assembly_valid_custom_f_no_exceeds_warning(self):
        F, warns = evaluate_design_factor(
            location_class_name="Class 2",
            facility_type_name="Fabricated Assembly / Manifold",
            custom_F=0.55,
        )
        assert F == 0.55
        assert not any("aşıyor" in w for w in warns)


# ---------------------------------------------------------------------------
# 2) Hot Tap cutter_max_od_mm == branch ID
# ---------------------------------------------------------------------------
class TestHotTapCutterGuidance:
    def _make_eng(self, **kw):
        params = dict(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 5.0, "outer": 5.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=260.0,
            hot_tap_flow_ms=8.0, hot_tap_fluid="gas", hot_tap_d_pen_mm=2.0,
        )
        params.update(kw)
        return PipelineExpertEngine(**params)

    def test_cutter_max_od_matches_branch_id(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0,
               "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0,
                  "Standard": "API 5L", "Grade": "Grade B", "NPS": "10"}
        res = self._make_eng().analyze(run, branch)

        ht = res["hot_tap"]
        assert ht is not None
        assert "cutter_max_od_mm" in ht
        branch_id = 273.0 - 2.0 * 9.3
        assert ht["cutter_max_od_mm"] == pytest.approx(branch_id)


# ---------------------------------------------------------------------------
# 3a) calc_t_req non-finite/sıfır guard'ları
# ---------------------------------------------------------------------------
class TestCalcTReqNonFiniteGuards:
    def _pc(self):
        return PressureCalculator(P_MPa=7.0, F=0.72, E=1.0, T=1.0)

    @pytest.mark.parametrize("smys", [0.0, float("nan"), float("inf")])
    def test_zero_or_non_finite_smys_returns_zero(self, smys):
        assert self._pc().calc_t_req(609.6, smys) == 0.0

    @pytest.mark.parametrize("od", [0.0, float("nan"), float("inf")])
    def test_zero_or_non_finite_od_returns_zero(self, od):
        assert self._pc().calc_t_req(od, 360.0) == 0.0


# ---------------------------------------------------------------------------
# 3b) evaluate_decision_matrix / analyze non-finite guard'ları
# ---------------------------------------------------------------------------
class TestEngineNonFiniteGuards:
    FAIL_KEYS = ("status", "errors", "messages", "ClauseTrace", "Assumptions")

    def _eng(self, **kw):
        params = dict(
            P_val=2.0, P_unit="MPa", F=0.72, E=0.85, T=1.0, CA_mm=3.0,
            op_type="New Construction", weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=241.0,
        )
        params.update(kw)
        return PipelineExpertEngine(**params)

    def _run(self):
        return {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0,
                "Standard": "API 5L", "Grade": "B", "NPS": "12"}

    def _branch(self):
        return {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0,
                "Standard": "API 5L", "Grade": "B", "NPS": "6"}

    def _assert_fail_dict(self, res):
        assert res["status"] == "FAIL"
        assert res["errors"], "FAIL sonucunda errors boş olmamalı"
        for key in self.FAIL_KEYS:
            assert key in res, f"FAIL dict içinde {key} eksik"
        assert isinstance(res["messages"], list)
        assert isinstance(res["ClauseTrace"], list)
        assert isinstance(res["Assumptions"], list)

    @pytest.mark.parametrize("smys", [0.0, float("nan"), float("inf")])
    def test_dm_run_smys_bad_returns_fail(self, smys):
        run = self._run(); run["SMYS_MPa"] = smys
        self._assert_fail_dict(self._eng().evaluate_decision_matrix(run, self._branch()))

    @pytest.mark.parametrize("od", [0.0, float("nan"), float("inf")])
    def test_dm_run_od_bad_returns_fail(self, od):
        run = self._run(); run["OD_mm"] = od
        self._assert_fail_dict(self._eng().evaluate_decision_matrix(run, self._branch()))

    @pytest.mark.parametrize("od", [0.0, float("nan"), float("inf")])
    def test_dm_branch_od_bad_returns_fail(self, od):
        branch = self._branch(); branch["OD_mm"] = od
        self._assert_fail_dict(self._eng().evaluate_decision_matrix(self._run(), branch))

    @pytest.mark.parametrize("smys", [0.0, float("nan"), float("inf")])
    def test_analyze_run_smys_bad_returns_fail(self, smys):
        run = self._run(); run["SMYS_MPa"] = smys
        self._assert_fail_dict(self._eng().analyze(run, self._branch()))

    @pytest.mark.parametrize("od", [0.0, float("nan"), float("inf")])
    def test_analyze_branch_od_bad_returns_fail(self, od):
        branch = self._branch(); branch["OD_mm"] = od
        self._assert_fail_dict(self._eng().analyze(self._run(), branch))


# ---------------------------------------------------------------------------
# 3c) Normal girdi öncekiyle aynı metrikleri üretir
# ---------------------------------------------------------------------------
class TestNormalInputUnchanged:
    def test_decision_matrix_normal_metrics(self):
        eng = PipelineExpertEngine(
            P_val=2.0, P_unit="MPa", F=0.72, E=0.85, T=1.0, CA_mm=3.0,
            op_type="New Construction", weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=241.0,
        )
        run = {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0,
               "Standard": "API 5L", "Grade": "B", "NPS": "12"}
        branch = {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0,
                  "Standard": "API 5L", "Grade": "B", "NPS": "6"}

        res = eng.evaluate_decision_matrix(run, branch)

        assert res["status"] == "OK"
        wt_net_h = 9.5 - 3.0
        expected_stress = (2.0 * 323.9) / (2.0 * wt_net_h) / 241.0
        assert res["Stress_Ratio"] == pytest.approx(expected_stress, rel=1e-9)
        assert res["d_ratio"] == pytest.approx(6.0 / 12.0, rel=1e-9)
        assert res["d_ratio_basis"] == "nominal_nps"
        assert res["Recommendations"]
        assert res["ClauseTrace"]
        assert res["Assumptions"]
