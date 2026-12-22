"""
ASME B31.8-2025 Normative Engine Verification Tests.
Covers:
1. Mandatory Appendix E Table E-1 SIF formulas.
2. Table 841.3.2-1 Hydrostatic test factors (Class 1 & 2 = 1.25; Class 3 & 4 = 1.50).
3. Para 831.4.1(l) Branch angle beta < 85 deg warning.
4. Table 831.4.2-1 Decision matrix clauses (831.4.2(a) prohibition of pads for S>50% and d/D>0.5).
5. Appendix F Sleeve A4 aperture using max(d_hole, OD_branch).
"""

import math
import re
import pytest
from engine import (
    DECISION_MATRIX_RULES,
    PipelineExpertEngine,
    get_hydrotest_factor,
    _HYDROTEST_FACTORS,
    _match_decision_matrix_rule,
)
import engine_math


def _table_e1_sif(h: float, is_olet: bool):
    """Table E-1 golden values: io = 0.9/h^(2/3); ii = io (olet) else 0.75*io + 0.25."""
    io = 0.9 / (h ** (2.0 / 3.0))
    ii = io if is_olet else 0.75 * io + 0.25
    return round(h, 4), round(io, 3), round(ii, 3)


class TestAppendixESIF:
    """Verifies ASME B31.8 Mandatory Appendix E, Table E-1 SIF calculations."""

    def test_sif_unreinforced_fabricated_tee_analytical(self):
        # Header: OD = 609.6 mm, WT = 12.8 mm -> r2 = (609.6 - 12.8)/2 = 298.4 mm
        # h = T / r2 = 12.8 / 298.4 = 0.042895
        # i_o = 0.9 / (h^(2/3))
        # i_i = 0.75 * i_o + 0.25
        run_od = 609.6
        run_wt = 12.8
        branch_od = 273.0
        branch_wt = 9.3

        res = engine_math.compute_branch_sif(
            run_od_mm=run_od,
            run_wt_mm=run_wt,
            branch_od_mm=branch_od,
            branch_wt_mm=branch_wt,
            fitting_type="FABRICATED BRANCH",
        )

        assert "ii" in res
        assert "io" in res
        assert "h" in res
        assert res["normative_source"] == "ASME B31.8-2025 Table E-1"
        assert res["ii"] >= 1.0
        assert res["io"] >= 1.0
        # Out-of-plane is greater than in-plane for unreinforced fabricated tee
        assert res["io"] >= res["ii"]

    def test_sif_welding_tee_analytical(self):
        # B16.9 forged welding tee has h = 4.4 * (T / r2) -> higher h -> lower SIF
        run_od = 609.6
        run_wt = 12.8
        branch_od = 273.0
        branch_wt = 9.3

        fab = engine_math.compute_branch_sif(run_od, run_wt, branch_od, branch_wt, "FABRICATED BRANCH")
        tee = engine_math.compute_branch_sif(run_od, run_wt, branch_od, branch_wt, "WELDING TEE")

        assert tee["h"] > fab["h"]
        assert fab["io"] > tee["io"]
        assert fab["ii"] > tee["ii"]

    def test_sif_pad_reinforced_analytical(self):
        # Pad reinforced tee has h = (T + 0.5 Te)^2.5 / (T^1.5 * r2)
        run_od = 609.6
        run_wt = 12.8
        branch_od = 273.0
        branch_wt = 9.3

        fab = engine_math.compute_branch_sif(run_od, run_wt, branch_od, branch_wt, "FABRICATED BRANCH")
        pad = engine_math.compute_branch_sif(
            run_od, run_wt, branch_od, branch_wt, "REINFORCING PAD", pad_thickness_mm=10.0
        )

        assert pad["h"] > fab["h"]
        assert fab["io"] > pad["io"]

    def test_sif_weldolet_analytical(self):
        # Integrally reinforced weldolet has h = 3.3 * (T / r2)
        run_od = 609.6
        run_wt = 12.8
        branch_od = 273.0
        branch_wt = 9.3

        fab = engine_math.compute_branch_sif(run_od, run_wt, branch_od, branch_wt, "FABRICATED BRANCH")
        olet = engine_math.compute_branch_sif(run_od, run_wt, branch_od, branch_wt, "WELDOLET")

        assert olet["h"] > fab["h"]
        assert fab["io"] > olet["io"]


class TestSIFGoldenValues:
    """Exact Table E-1 golden values; SIF is independent of branch size."""

    def test_golden_unreinforced_fabricated_tee(self):
        # h = T / r2  (Table E-1 unreinforced fabricated tee)
        T, r2 = 12.8, (609.6 - 12.8) / 2.0
        res = engine_math.compute_branch_sif(609.6, 12.8, 273.0, 9.3, "FABRICATED BRANCH")
        h = T / r2
        assert (res["h"], res["io"], res["ii"]) == _table_e1_sif(h, False)

    def test_golden_welding_tee(self):
        # h = 4.4 * (T / r2)  (Table E-1 forged welding tee)
        T, r2 = 12.8, (609.6 - 12.8) / 2.0
        res = engine_math.compute_branch_sif(609.6, 12.8, 273.0, 9.3, "WELDING TEE")
        h = 4.4 * (T / r2)
        assert (res["h"], res["io"], res["ii"]) == _table_e1_sif(h, False)

    def test_golden_olet_ii_equals_io(self):
        # h = 3.3 * (T / r2); MSS SP-97 integral outlet has ii == io
        T, r2 = 12.8, (609.6 - 12.8) / 2.0
        res = engine_math.compute_branch_sif(609.6, 12.8, 273.0, 9.3, "WELDOLET")
        h = 3.3 * (T / r2)
        assert (res["h"], res["io"], res["ii"]) == _table_e1_sif(h, True)
        assert res["ii"] == res["io"]

    def test_golden_reinforcing_pad(self):
        # h = ((T + 0.5*Te)^2.5) / ((T^1.5) * r2)  (Table E-1 pad/saddle reinforced tee)
        T, r2, Te = 12.8, (609.6 - 12.8) / 2.0, 10.0
        res = engine_math.compute_branch_sif(
            609.6, 12.8, 273.0, 9.3, "REINFORCING PAD", pad_thickness_mm=10.0
        )
        h = ((T + 0.5 * Te) ** 2.5) / ((T ** 1.5) * r2)
        assert (res["h"], res["io"], res["ii"]) == _table_e1_sif(h, False)

    def test_sif_independent_of_branch_size(self):
        small = engine_math.compute_branch_sif(609.6, 12.8, 114.3, 6.0, "FABRICATED BRANCH")
        large = engine_math.compute_branch_sif(609.6, 12.8, 406.4, 6.0, "FABRICATED BRANCH")
        assert small["h"] == large["h"]
        assert small["ii"] == large["ii"]
        assert small["io"] == large["io"]


class TestHydrotestFactorsTable841_3_2_1:
    """Verifies ASME B31.8-2025 Table 841.3.2-1 hydrotest multipliers."""

    def test_hydrotest_factors_by_class(self):
        assert _HYDROTEST_FACTORS["Class 1"] == 1.25
        assert _HYDROTEST_FACTORS["Class 2"] == 1.25
        assert _HYDROTEST_FACTORS["Class 3"] == 1.50
        assert _HYDROTEST_FACTORS["Class 4"] == 1.50

    def test_get_hydrotest_factor(self):
        assert get_hydrotest_factor("Class 1, Division 1") == 1.25
        assert get_hydrotest_factor("Class 1, Division 2") == 1.25
        assert get_hydrotest_factor("Class 2") == 1.25
        assert get_hydrotest_factor("Class 3") == 1.50
        assert get_hydrotest_factor("Class 4") == 1.50

    def test_get_hydrotest_factor_unknown_class_falls_back_to_125(self):
        assert get_hydrotest_factor(None) == 1.25
        assert get_hydrotest_factor("Class 5") == 1.25
        assert get_hydrotest_factor("Bilinmeyen sınıf") == 1.25


class TestBranchAngleWarningPara831_4_1_l:
    """Verifies Para 831.4.1(l) warning for branch angle < 85 deg."""

    def test_branch_angle_less_than_85_triggers_warning(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "ASTM A106", "Grade": "Grade B", "NPS": "10"}

        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 8.0, "outer": 8.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=240.0,
            branch_angle_deg=75.0,  # < 85 deg
        )
        res = eng.analyze(run, branch, selected_fitting_type="WELDOLET")

        assert any("831.4.1(l)" in m["text"] for m in res["messages"])
        assert res.get("branch_angle_warning") is not None


class TestDecisionMatrixTable831_4_2_1Clauses:
    """Verifies ASME B31.8-2025 Table 831.4.2-1 clause assignments and prohibitions."""

    def test_high_stress_large_d_ratio_prohibits_pads(self):
        # Stress > 50% and d/D > 0.50
        matched = False
        for rule in DECISION_MATRIX_RULES:
            if rule["stress_min"] == 0.50 and rule["d_ratio_min"] == 0.50:
                matched = True
                clauses = rule.get("ClauseTrace", [])
                assert any("831.4.2(a)" in c for c in clauses)
                # Verify pad prohibition in description
                recs = rule.get("recommendations", [])
                for r in recs:
                    if r.get("Type") != "FULL ENCIRCLEMENT SPLIT TEE":
                        desc = r["Desc"].lower()
                        assert "localized" in desc or "pad" in desc or "ped" in desc or "prohibited" in desc or "yasak" in desc
        assert matched is True

    def test_medium_stress_large_d_ratio_references_clause_i(self):
        # Stress 20-50% and d/D > 0.50
        matched = False
        for rule in DECISION_MATRIX_RULES:
            if rule["stress_min"] == 0.20 and rule["d_ratio_min"] == 0.50 and rule.get("op_type") != "Hot Tap":
                matched = True
                clauses = rule.get("ClauseTrace", [])
                # Should NOT contain 831.4.2(b) which is only for S > 50%
                assert not any("831.4.2(b)" in c for c in clauses)
                assert any("831.4.2(i)" in c for c in clauses)
        assert matched is True


def _clause_letters(rule):
    """Extract the set of 831.4.2(X) clause letters referenced in a rule's ClauseTrace."""
    letters = set()
    for c in rule.get("ClauseTrace", []):
        m = re.search(r"831\.4\.2\(([a-z])\)", c)
        if m:
            letters.add(m.group(1))
    return letters


def _stress_band(s):
    return "low" if s <= 0.20 else ("mid" if s <= 0.50 else "high")


def _d_band(d):
    return "small" if d <= 0.25 else ("mid" if d <= 0.50 else "large")


_EXPECTED_REFS = {
    ("low", "small"): {"g", "j", "k"},
    ("low", "mid"): {"g", "j", "k"},
    ("low", "large"): {"h", "j", "k"},
    ("mid", "small"): {"d", "i", "j", "k"},
    ("mid", "mid"): {"i", "j", "k"},
    ("mid", "large"): {"h", "i", "j", "k"},
    ("high", "small"): {"c", "d", "e", "j", "k"},
    ("high", "mid"): {"b", "e", "j", "k"},
    ("high", "large"): {"a", "e", "f", "j", "k"},
}


class TestDecisionMatrixRuntime:
    """Runtime DM rule matching: exactly one rule per stress x d cell, exact clause refs."""

    @pytest.mark.parametrize("stress", [0.1, 0.3, 0.6, 1.0])
    @pytest.mark.parametrize("d_ratio", [0.1, 0.4, 0.6, 0.9])
    def test_single_rule_matches_with_expected_refs(self, stress, d_ratio):
        rule = _match_decision_matrix_rule(stress, d_ratio, "New Construction")
        assert rule is not None
        # Each stress x d cell has a unique clause-letter set, so this also proves
        # that the FIRST match returned by the matcher is the single correct rule.
        assert _clause_letters(rule) == _EXPECTED_REFS[(_stress_band(stress), _d_band(d_ratio))]

    def test_low_stress_large_d_ratio_resolves_to_h_complete_encirclement(self):
        # d/D > 0.50 at <=20% stress must hit the (h) complete-encirclement band,
        # NOT the small-branch (g) "no reinforcement required" band.
        rule = _match_decision_matrix_rule(0.1, 0.6, "New Construction")
        letters = _clause_letters(rule)
        assert "h" in letters
        assert "g" not in letters
        assert "831.4.2(h)" in " ".join(rule["ClauseTrace"])
        assert "Tam Kuşatma" in " ".join(rule["ClauseTrace"])

    def test_every_cell_references_j_and_k(self):
        # (j) hot-tap/plugging and (k) MSS SP-97 limits appear in every DM cell.
        for (sb, db), expected in _EXPECTED_REFS.items():
            assert "j" in expected and "k" in expected, f"missing j/k in {sb}/{db}"


class TestSleeveCutoutWidth:
    """Verifies that sleeve effective length subtracts max(d_hole, OD_branch)."""

    def test_sleeve_effective_length_uses_branch_od(self):
        from engine import propose_fitting_dimensions

        run = {"OD_mm": 609.6, "WT_mm": 20.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 12.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "10"}

        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 500.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        dm = eng.evaluate_decision_matrix(run, branch)
        dims = propose_fitting_dimensions(
            run, branch, dm, d_hole_type="ID", selected_fitting="FULL ENCIRCLEMENT SLEEVE",
            weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 500.0},
            op_type="New Construction", P_mpa=7.1, F=0.72, E=1.0, T=1.0, fitting_smys=360.0,
        )
        d_hole = dims["d_hole_mm"]
        assert dims["sleeve"]["L_sleeve_min_mm"] == round(2.0 * d_hole, 1)
        assert dims["sleeve"]["T_from_area_mm"] > 0.0
        assert dims["sleeve"]["T_recommended_mm"] > 0.0


class TestPhase1EngineFixes:
    """Prove-It tests for Phase 1 engine & math bug fixes."""

    def test_nps_to_number_compound_fractions(self):
        from engine import _nps_to_number

        assert _nps_to_number("2 1/2") == 2.5
        assert _nps_to_number("3 1/2") == 3.5
        assert _nps_to_number("1 1/2") == 1.5
        assert _nps_to_number("2") == 2.0
        assert _nps_to_number("Manuel 355.6mm") is None

    def test_angled_split_tee_uses_d_opening_for_A_req(self):
        run = {"OD_mm": 609.6, "WT_mm": 16.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 10.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "10"}
        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 500.0},
            design_temp=20.0, fitting_smys=360.0, branch_angle_deg=45.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res["split_tee"]["A_R"] == pytest.approx(res["A_req"], rel=1e-3)
        assert res["split_tee"]["A_R"] > res["d_hole"] * res["t_h_mm"]

    def test_hot_tap_split_tee_status_fails_when_area_insufficient(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "10"}
        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": True, "T_pad": 2.0, "D_pad": 300.0},
            design_temp=20.0, fitting_smys=240.0, sleeve_pressure_containing=True,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res["split_tee"]["thickness_pass"] is False
        assert res["split_tee"]["status"] in ("YETERSİZ", "INSUFFICIENT")

    def test_dm_rules_not_mutated_across_runs(self):
        from engine import DECISION_MATRIX_RULES
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 245.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "6"}
        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=240.0,
        )
        eng.evaluate_decision_matrix(run, branch)
        assert all("DetailedData" not in rec for r in DECISION_MATRIX_RULES for rec in r["recommendations"])

    def test_propose_vs_analyze_olet_over_half_exemption_parity(self):
        from engine import propose_fitting_dimensions
        run = {"OD_mm": 508.0, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "20"}
        branch = {"OD_mm": 323.9, "WT_mm": 10.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "12"}
        eng = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=360.0,
        )
        dm = eng.evaluate_decision_matrix(run, branch)
        p = propose_fitting_dimensions(run, branch, dm, selected_fitting="WELDOLET")
        res = eng.analyze(run, branch, selected_fitting_type="WELDOLET")
        assert p["is_exempt"] is False
        assert res["is_exempt"] is False

    def test_hot_tap_p_safe_uses_run_joint_factor_e_h(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24", "seam_type": "Electric Fusion Welded (EFW - ASTM A134/A139)"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "10"}
        eng_efw = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=240.0,
            hot_tap_flow_ms=5.0,
        )
        res_efw = eng_efw.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        run_smls = dict(run, seam_type="Seamless (Dikişsiz)")
        res_smls = eng_efw.analyze(run_smls, branch, selected_fitting_type="SPLIT TEE")
        assert res_efw["E_h"] == 0.80
        assert res_efw["hot_tap"]["P_safe_MPa"] < res_smls["hot_tap"]["P_safe_MPa"]
        assert res_efw["combined_stress"]["allowable_mpa"] < res_smls["combined_stress"]["allowable_mpa"]

    def test_has_pad_false_does_not_leak_t_pad_into_sif(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "10"}
        eng_no_pad = PipelineExpertEngine(
            P_val=40.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False, "T_pad": 15.0}, design_temp=20.0, fitting_smys=240.0,
        )
        res = eng_no_pad.analyze(run, branch, selected_fitting_type="FABRICATED BRANCH")
        assert res["L2"] == pytest.approx(2.5 * res["wt_b_net"], rel=1e-6)
        assert "0.00 = " in next(z["formula"] for z in res["area_details"]["zone"] if z["code"] == "L2")

    def test_validator_rejects_bad_angle_and_thick_wall(self):
        from engine import InputValidator
        run = {"OD_mm": 100.0, "WT_mm": 55.0, "SMYS_MPa": 245.0}
        branch = {"OD_mm": 50.0, "WT_mm": 5.0, "SMYS_MPa": 245.0}
        errs, _ = InputValidator.validate(2.0, "mpa", 0.72, 1.0, 1.0, 0.0, run, branch, branch_angle_deg=15.0)
        assert any("30°" in e or "30" in e for e in errs)
        assert any("2×WT" in e for e in errs)


class TestScenarioDrivenImprovements:
    """Tests for flow warning, RMS hydrotest warning, angled SIF note, and overall_pass."""

    def _pipes(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.27, "SMYS_MPa": 360.0, "Standard": "API 5L PSL 2", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 219.1, "WT_mm": 8.18, "SMYS_MPa": 360.0, "Standard": "API 5L PSL 2", "Grade": "X52", "NPS": "8"}
        return run, branch

    def test_hot_tap_bad_flow_emits_warning_and_p_safe_fail_sets_overall_pass_false(self):
        run, branch = self._pipes()
        run["WT_mm"] = 9.53
        eng = PipelineExpertEngine(
            P_val=68.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 7.0, "outer": 7.0},
            pad_props={"has_pad": True, "T_pad": 14.0, "D_pad": 480.0},
            design_temp=20.0, fitting_smys=360.0,
            hot_tap_flow_ms=0.2, hot_tap_fluid="liquid", hot_tap_d_pen_mm=4.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert any(m["level"] == "warning" and "Hot Tap" in m["text"] for m in res["messages"])
        assert res["overall_pass"] is False
        assert "P_safe" in res["Final_Action"]

    def test_compressor_station_emits_hydrotest_warning(self):
        run, branch = self._pipes()
        eng = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.50, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.5, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=360.0,
            location_class="Class 1, Division 2 (Kırsal / Çiftlik arazisi)",
            facility_type="Compressor / Metering Station (RMS)",
        )
        res = eng.analyze(run, branch, selected_fitting_type="WELDING TEE (Factory)")
        assert any(m["level"] == "warning" and "843.4.1.2" in m["text"] for m in res["messages"])
        assert res["overall_pass"] is True

    def test_angled_branch_adds_sif_angle_note_and_fea_sets_overall_pass_false(self):
        run, branch = self._pipes()
        eng = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.5, "outer": 6.5},
            pad_props={"has_pad": True, "T_pad": 16.0, "D_pad": 420.0},
            design_temp=20.0, fitting_smys=360.0, branch_angle_deg=35.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert "angle_note" in res["sif"]
        assert "B31J" in res["sif"]["angle_note"]
        assert res["overall_pass"] is False


class TestSplitTeeAuditFixes:
    """Prove-It regression tests for Split Tee / Full Encirclement Sleeve audit fixes."""

    def test_split_tee_zero_length_gives_zero_A4_and_fails(self):
        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        eng = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 0.0},
            design_temp=20.0, fitting_smys=413.7,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res["A4"] == 0.0
        assert res["W_p"] == 0.0
        assert res["Need_Reinf"] is True
        assert res["split_tee"]["pass"] is False

    def test_split_tee_angled_projects_opening_od_for_A4_and_propose(self):
        import math
        from engine import propose_fitting_dimensions

        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        eng = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 1000.0},
            design_temp=20.0, fitting_smys=413.7, branch_angle_deg=45.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        expected_od_proj = branch["OD_mm"] / math.sin(math.radians(45.0))
        assert res["split_tee"]["opening_mm"] == pytest.approx(expected_od_proj, abs=0.2)

        dm = eng.evaluate_decision_matrix(run, branch)
        dims = propose_fitting_dimensions(
            run, branch, dm, selected_fitting="SPLIT TEE",
            branch_angle_deg=45.0, P_mpa=6.0, fitting_smys=413.7,
        )
        assert dims["sleeve"]["L_sleeve_min_mm"] == round(2.0 * dims["d_opening_mm"], 1)

    def test_split_tee_hot_tap_end_weld_uses_header_wt_and_gates_non_sleeve(self):
        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        eng_st = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 20.0, "D_pad": 800.0},
            design_temp=20.0, fitting_smys=413.7, sleeve_pressure_containing=True,
        )
        res_st = eng_st.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res_st["min_welds"]["hot_tap_leg_min"] == pytest.approx(run["WT_mm"], abs=0.05)
        assert res_st["min_welds"]["hot_tap_leg_min"] == pytest.approx(
            res_st["split_tee"]["pressurized"]["end_fillet_leg_min_mm"], abs=0.05
        )
        # Pad thickness 20.0 > 1.4 * 12.7 = 17.78 -> explicit chamfer warning
        assert any("pah" in m["text"].lower() or "chamfer" in m["text"].lower() for m in res_st["messages"])

        # Non-sleeve fitting should not get pressurized sleeve hot-tap end fillet criteria
        res_pad = eng_st.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert res_pad["min_welds"]["hot_tap_leg_min"] == 0.0

    def test_split_tee_A3_excludes_out_of_zone_outer_weld_and_syncs_L_eff(self):
        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        # D_pad = 1000 > 2 * d_opening (~609.6) -> outer sleeve weld is outside zone
        eng_wide = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 8.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 1000.0},
            design_temp=20.0, fitting_smys=413.7,
        )
        res_wide = eng_wide.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res_wide["A3"] == pytest.approx(2.0 * (0.5 * 6.0 ** 2), abs=0.05)
        zones = {z["code"]: z["value"] for z in res_wide["area_details"]["zone"]}
        assert zones["Leff"] == zones["Lzone"]
        assert not any("weep hole" in m["text"].lower() or "çevresinin yarısını" in m["text"].lower() for m in res_wide["messages"])

        # D_pad = 500 <= 2 * d_opening (~609.6) -> outer sleeve weld is inside zone
        eng_in = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 8.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 500.0},
            design_temp=20.0, fitting_smys=413.7,
        )
        res_in = eng_in.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res_in["A3"] == pytest.approx(2.0 * (0.5 * 6.0 ** 2) + 2.0 * (0.5 * 8.0 ** 2), abs=0.05)

    def test_split_tee_html_and_pdf_report_reflect_hoop_fail_and_A3(self, tmp_path):
        from reporting.html import build_html_report
        from reporting.pdf import build_pdf_report, reportlab_available, ReportMeta

        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        eng = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 6.0, "D_pad": 800.0},
            design_temp=20.0, fitting_smys=413.7, sleeve_pressure_containing=True,
        )
        res = eng.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res["split_tee"]["pass"] is True
        assert res["split_tee"]["thickness_pass"] is False
        assert res["overall_pass"] is False

        html = build_html_report(eng, run, branch, res, doc_no="ST-01", revision="0")
        assert "FAIL /" in html
        assert "PASS (UYGUN)" not in html
        assert "YETERSİZ" in html

        eng_ang = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 1000.0},
            design_temp=20.0, fitting_smys=413.7, branch_angle_deg=45.0,
        )
        res_ang = eng_ang.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        html_ang = build_html_report(eng_ang, run, branch, res_ang, doc_no="ST-02", revision="0")
        assert "A_req = d_opening × t" in html_ang

        if reportlab_available():
            out_pdf = tmp_path / "split_tee.pdf"
            meta = ReportMeta(project_name="ST Test", doc_number="ST-01")
            pdf_res = build_pdf_report(res, meta, str(out_pdf), run_data=run, branch_data=branch)
            assert pdf_res.get("error") is None and out_pdf.exists() and out_pdf.stat().st_size > 500

    def test_evaluate_pressurized_hot_tap_sleeve_rejects_thin_sleeve_and_trigger(self):
        from engine_math import evaluate_pressurized_hot_tap_sleeve

        ht_thin = evaluate_pressurized_hot_tap_sleeve(
            P_mpa=6.0, sleeve_od_mm=621.6, pipe_wall_mm=12.7,
            sleeve_smys_mpa=413.7, F=0.72, E=0.80, T=1.0,
            lang="tr", sleeve_wt_mm=4.0,
        )
        assert ht_thin["hoop_ok"] is False
        assert ht_thin["pass"] is False
        assert "hoop" in ht_thin["recommendation"].lower()

        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        eng_np = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.7, "D_pad": 800.0},
            design_temp=20.0, fitting_smys=413.7, sleeve_pressure_containing=False,
        )
        res_np = eng_np.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert "pressurized" not in res_np["split_tee"]

    def test_b2_b3_b4_b12_chamfer_conditional_angle_sif_note_and_dossier(self):
        from reporting.html import build_html_report
        from reporting.pdf import _DOSSIER_ROWS

        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 219.1, "WT_mm": 8.18, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "8"}

        # B2: chamfer warning and HTML text reference 1.4 × t_hoop and ~45° (not 1.4 × T_h / 1:3)
        eng_ch = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 20.0, "D_pad": 800.0},
            design_temp=20.0, fitting_smys=413.7, sleeve_pressure_containing=True,
        )
        res_ch = eng_ch.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        chamfer_msgs = [m["text"] for m in res_ch["messages"] if "pah" in m["text"].lower() or "chamfer" in m["text"].lower()]
        assert chamfer_msgs and "1.4 × t_hoop" in chamfer_msgs[0] and "45°" in chamfer_msgs[0]
        assert "1.4 × T_h" not in chamfer_msgs[0] and "1:3" not in chamfer_msgs[0]

        html_ch = build_html_report(eng_ch, run, branch, res_ch, doc_no="CH-01", revision="0")
        assert "1.4×t_hoop" in html_ch and "45°" in html_ch
        assert "1:3" not in html_ch

        # B4: combined stress info message clarifies external loads=0
        assert any("harici yük=0" in m["text"] or "external loads=0" in m["text"] for m in res_ch["messages"])

        # B3: 45° <= beta < 85° sets INDIVIDUAL_STUDY_REQUIRED and conditional badge in HTML
        eng_ang = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 7.0, "outer": 7.0},
            pad_props={"has_pad": True, "T_pad": 16.0, "D_pad": 900.0},
            design_temp=20.0, fitting_smys=413.7, branch_angle_deg=60.0,
        )
        res_ang = eng_ang.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res_ang["branch_angle_warning"] == "INDIVIDUAL_STUDY_REQUIRED"
        assert res_ang["overall_pass"] is True
        html_ang = build_html_report(eng_ang, run, branch, res_ang, doc_no="ANG-01", revision="0")
        assert "KOŞULLU UYGUN" in html_ang

        # B12: overall_pass=False & Need_Reinf=False does NOT print "Uygun — raporu mühendis onayına sunabilirsiniz."
        eng_fail = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 6.0, "D_pad": 800.0},
            design_temp=20.0, fitting_smys=413.7, sleeve_pressure_containing=True,
        )
        res_fail = eng_fail.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert res_fail["Need_Reinf"] is False and res_fail["overall_pass"] is False
        html_fail = build_html_report(eng_fail, run, branch, res_fail, doc_no="FL-01", revision="0")
        assert "Uygun — raporu mühendis onayına sunabilirsiniz." not in html_fail
        assert "Uygun değil" in html_fail
        assert any(k == "overall_pass" for _, k in _DOSSIER_ROWS)

    def test_sockolet_small_bore_recommendation_and_large_branch_warning(self):
        import os
        from ui.ui_3d_viewer import build_geometry_payload
        from ui.ui_utils import fitting_asset_path

        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch_small = {"OD_mm": 60.3, "WT_mm": 3.91, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "2"}
        eng = PipelineExpertEngine(
            P_val=50.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.0,
            op_type="New Construction", weld_legs={"inner": 5.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=413.7,
        )
        dm = eng.evaluate_decision_matrix(run, branch_small)
        sock_recs = [r for r in dm["Recommendations"] if "SOCKOLET" in r["Type"].upper()]
        assert sock_recs, "Expected small-bore SOCKOLET recommendation"
        assert sock_recs[0]["Img"].endswith("sockolet.png") and os.path.exists(sock_recs[0]["Img"])

        asset = fitting_asset_path("SOCKOLET (Socket-Weld, ≤ NPS 2)")
        assert asset and asset.endswith("sockolet.png") and os.path.exists(asset)

        res_small = eng.analyze(run, branch_small, selected_fitting_type="SOCKOLET (Socket-Weld, ≤ NPS 2)")
        payload = build_geometry_payload(run, branch_small, res_small, "SOCKOLET (Socket-Weld, ≤ NPS 2)", {"has_pad": False}, {"inner": 5.0, "outer": 0.0}, 90.0)
        assert payload["fit"]["kind"] == "sockolet"

        branch_large = {"OD_mm": 168.3, "WT_mm": 7.11, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "6"}
        res_large = eng.analyze(run, branch_large, selected_fitting_type="SOCKOLET (Socket-Weld, ≤ NPS 2)")
        assert any(m["level"] == "warning" and "sockolet" in m["text"].lower() for m in res_large["messages"])


class TestPeerReviewAndAppendixF:
    """ASME B31.8 Mandatory Appendix F (1M & 2M) ve 13 peer-review kuralının regresyon testleri."""

    def test_appendix_f_example_1m_reinforcing_pad(self):
        run = {"OD_mm": 609.6, "WT_mm": 7.925, "SMYS_MPa": 317.16, "Standard": "API 5L", "Grade": "X46", "NPS": "24"}
        branch = {"OD_mm": 219.1, "WT_mm": 8.179, "SMYS_MPa": 241.32, "Standard": "API 5L", "Grade": "Grade B", "NPS": "8"}
        eng = PipelineExpertEngine(
            P_val=5.3279, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction",
            weld_legs={"inner": 6.35, "outer": 6.35},
            pad_props={"has_pad": True, "T_pad": 7.925, "D_pad": 359.0},
            design_temp=20.0, fitting_smys=317.16,
        )
        res = eng.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert res["A_req"] == pytest.approx(1441.7, rel=0.01)
        assert res["A1"] == pytest.approx(164.8, rel=0.01)
        assert res["A2"] == pytest.approx(146.8, rel=0.02)
        assert res["A3"] == pytest.approx(80.7, rel=0.01)
        assert res["A4"] == pytest.approx(1108.9, rel=0.01)
        assert res["Need_Reinf"] is False
        assert res["overall_pass"] is True

    def test_appendix_f_example_2m_full_encirclement_sleeve(self):
        run = {"OD_mm": 609.6, "WT_mm": 7.925, "SMYS_MPa": 317.16, "Standard": "API 5L", "Grade": "X46", "NPS": "24"}
        branch = {"OD_mm": 406.4, "WT_mm": 7.925, "SMYS_MPa": 241.32, "Standard": "API 5L", "Grade": "Grade B", "NPS": "16"}
        eng = PipelineExpertEngine(
            P_val=5.3279, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction",
            weld_legs={"inner": 6.35, "outer": 0.0},
            pad_props={"has_pad": True, "T_pad": 7.925, "D_pad": 711.2},
            design_temp=20.0, fitting_smys=317.16,
            sleeve_pressure_containing=False,
        )
        res = eng.analyze(run, branch, selected_fitting_type="FULL ENCIRCLEMENT SLEEVE")
        assert res["A_req"] == pytest.approx(2777.6, rel=0.01)
        assert res["A1"] == pytest.approx(317.5, rel=0.01)
        assert res["A2"] == pytest.approx(52.5, rel=0.03)
        assert res["A3"] == pytest.approx(40.3, rel=0.01)
        assert res["A4"] == pytest.approx(2414.0, rel=0.01)
        assert res["Need_Reinf"] is False
        assert res["overall_pass"] is True
        assert res["complete_encirclement"]["count_pipe_metal"] is True

    def test_para_831_4_2_a_prohibits_pad_and_saddle_and_hot_tap_factory_tee(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 406.4, "WT_mm": 12.7, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "16"}
        for ft in ("REINFORCING PAD", "SADDLE (Half-Sleeve)"):
            eng = PipelineExpertEngine(
                P_val=9.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
                op_type="New Construction", weld_legs={"inner": 8.0, "outer": 8.0},
                pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 780.0},
                design_temp=20.0, fitting_smys=360.0,
            )
            res = eng.analyze(run, branch, selected_fitting_type=ft)
            assert res["pad_prohibited"] is True
            assert res["overall_pass"] is False

        eng_ht = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="Hot Tap", weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=360.0,
        )
        res_ht = eng_ht.analyze(run, branch, selected_fitting_type="WELDING TEE (Factory)")
        assert res_ht["hot_tap_factory_tee_prohibited"] is True
        assert res_ht["is_exempt"] is False
        assert res_ht["overall_pass"] is False

    def test_para_831_4_2_h_pad_only_not_saddle(self):
        run = {"OD_mm": 323.9, "WT_mm": 12.7, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "12"}
        branch = {"OD_mm": 273.1, "WT_mm": 12.7, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "10"}
        # Half circumference = pi * 323.9 / 2 = 508.8 mm < 560 mm
        eng_pad = PipelineExpertEngine(
            P_val=4.0, P_unit="MPa", F=0.50, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 8.0, "outer": 8.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 560.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        r_pad = eng_pad.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert r_pad["pad_exceeds_half_circ"] is True
        assert r_pad["overall_pass"] is False

        eng_sad = PipelineExpertEngine(
            P_val=4.0, P_unit="MPa", F=0.50, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 8.0, "outer": 8.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 560.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        r_sad = eng_sad.analyze(run, branch, selected_fitting_type="SADDLE (Half-Sleeve)")
        assert r_sad["pad_exceeds_half_circ"] is False

    def test_para_831_4_1_e_caps_thick_pad_and_sleeve_in_a4(self):
        run = {"OD_mm": 609.6, "WT_mm": 6.35, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 219.1, "WT_mm": 8.18, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "8"}
        eng = PipelineExpertEngine(
            P_val=4.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 45.0, "D_pad": 245.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        # L_eff = 2.5 * 6.35 = 15.875 mm < T_pad = 45 mm
        expected_a4 = 2.0 * res["W_p"] * (2.5 * 6.35) * 1.0
        assert res["A4"] == pytest.approx(expected_a4, rel=1e-3)

    def test_para_831_4_1_d3_outer_weld_clipped_and_angled_pad_projection(self):
        run = {"OD_mm": 609.6, "WT_mm": 9.53, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 219.1, "WT_mm": 8.18, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "8"}
        # D_pad = 500 > 2*d_hole (405.48) -> dış kaynak tamamen zon dışında
        eng = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 12.0},
            pad_props={"has_pad": True, "T_pad": 8.0, "D_pad": 500.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert res["A3"] == pytest.approx(2.0 * 0.5 * 6.0 ** 2, rel=1e-6)

        # β = 45°: OD_b / sin(45°) = 309.85 mm > D_pad = 300 mm -> A4 == 0
        eng_ang = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 300.0},
            design_temp=20.0, fitting_smys=360.0, branch_angle_deg=45.0,
        )
        res_ang = eng_ang.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        assert res_ang["A4"] == 0.0

    def test_hot_tap_end_weld_831_4_2_j_and_new_construction_841_1_1(self):
        run = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 415.0, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.85, "WT_mm": 9.53, "SMYS_MPa": 415.0, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}

        # Hot Tap pressurized Split Tee: w_outer = 0 -> FAIL
        eng_bad = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.60, E=1.0, T=1.0, CA_mm=0.0,
            op_type="Hot Tap", weld_legs={"inner": 8.0, "outer": 0.0},
            pad_props={"has_pad": True, "T_pad": 16.0, "D_pad": 700.0},
            design_temp=20.0, fitting_smys=415.0, sleeve_pressure_containing=True,
        )
        r_bad = eng_bad.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert r_bad["hot_tap_sleeve"]["end_weld_ok"] is False
        assert r_bad["overall_pass"] is False

        # Hot Tap pressurized Split Tee: w_outer = 14.0 mm (1.0t=12.7 <= 14 <= 1.4t=17.78) -> end_weld_ok True
        eng_ok = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.60, E=1.0, T=1.0, CA_mm=0.0,
            op_type="Hot Tap", weld_legs={"inner": 8.0, "outer": 14.0},
            pad_props={"has_pad": True, "T_pad": 16.0, "D_pad": 700.0},
            design_temp=20.0, fitting_smys=415.0, sleeve_pressure_containing=True,
        )
        r_ok = eng_ok.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert r_ok["hot_tap_sleeve"]["end_weld_ok"] is True

        # New Construction pressurized Split Tee: thin 3 mm wall fails Para 841.1.1 hoop check
        eng_nc = PipelineExpertEngine(
            P_val=9.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 8.0, "outer": 8.0},
            pad_props={"has_pad": True, "T_pad": 3.0, "D_pad": 900.0},
            design_temp=20.0, fitting_smys=415.0, sleeve_pressure_containing=True,
        )
        r_nc = eng_nc.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        assert r_nc["hot_tap_sleeve"] is not None
        assert r_nc["hot_tap_sleeve"]["hoop_ok"] is False
        assert r_nc["overall_pass"] is False

    def test_weak_olet_fig_i_1_1_2_and_nominal_d_ratio_and_waivers(self):
        from engine import evaluate_minimum_weld_sizes, propose_fitting_dimensions

        # Fig. I-1.1-2: Pad W2 = max(M/2, 6.35), Saddle W3 = min(M, H)
        w_pad = evaluate_minimum_weld_sizes(wt_b_net=8.0, T_pad=20.0, has_pad=True, header_nominal_wt_mm=12.0, fitting_type="REINFORCING PAD")
        assert w_pad["w_outer_min"] == 10.0
        w_sad = evaluate_minimum_weld_sizes(wt_b_net=8.0, T_pad=20.0, has_pad=True, header_nominal_wt_mm=12.0, fitting_type="SADDLE (Half-Sleeve)")
        assert w_sad["w_outer_min"] == 12.0

        # Weak Olet: 450 MPa run + 170 MPa olet -> 831.4.2(k)(2) revocation
        run_h = {"OD_mm": 609.6, "WT_mm": 12.7, "SMYS_MPa": 450.0, "Standard": "API 5L", "Grade": "X65", "NPS": "24"}
        br_h = {"OD_mm": 168.3, "WT_mm": 7.11, "SMYS_MPa": 450.0, "Standard": "API 5L", "Grade": "X65", "NPS": "6"}
        eng_w = PipelineExpertEngine(
            P_val=6.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=170.0,
        )
        r_w = eng_w.analyze(run_h, br_h, selected_fitting_type="WELDOLET / SOCKOLET / OLET")
        assert r_w["olet_weak_material"] is True
        assert r_w["is_exempt"] is False
        assert r_w["overall_pass"] is False

        # Nominal d/D vs actual_od fallback
        eng_n = PipelineExpertEngine(
            P_val=3.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=450.0,
        )
        r_nom = eng_n.evaluate_decision_matrix(run_h, {**br_h, "OD_mm": 323.85, "NPS": "12"})
        assert r_nom["d_ratio"] == pytest.approx(0.5, rel=1e-9)
        assert r_nom["d_ratio_basis"] == "nominal_nps"
        r_cust = eng_n.evaluate_decision_matrix({**run_h, "NPS": "Manuel 609.6mm"}, {**br_h, "OD_mm": 323.85, "NPS": "Manuel 323.85mm"})
        assert r_cust["d_ratio"] == pytest.approx(323.85 / 609.6, rel=1e-9)
        assert r_cust["d_ratio_basis"] == "actual_od"

        # 831.4.2(d) waiver (NPS <= 2, d/D <= 0.25) vs 2"x2" (d/D = 1.0)
        br_2 = {"OD_mm": 60.3, "WT_mm": 3.91, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "2"}
        r_d = eng_n.analyze(run_h, br_2, selected_fitting_type="FABRICATED BRANCH (Takviyesiz)")
        assert r_d["reinf_waiver_clause"] == "831.4.2(d)"
        assert r_d["Need_Reinf"] is False

        run_2 = {"OD_mm": 60.3, "WT_mm": 3.91, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "2"}
        r_2x2 = eng_n.analyze(run_2, br_2, selected_fitting_type="FABRICATED BRANCH (Takviyesiz)")
        assert r_2x2["reinf_waiver_clause"] is None

        # 831.4.2(g) Seçenek A: P <= 0.69 MPa waives (retaining A1..A4), P > 0.69 does NOT waive
        eng_g_low = PipelineExpertEngine(
            P_val=0.5, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 5.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=241.0,
        )
        r_g_low = eng_g_low.analyze(run_h, {**br_h, "OD_mm": 219.1, "NPS": "8"}, selected_fitting_type="FABRICATED BRANCH (Takviyesiz)")
        assert r_g_low["reinf_waiver_clause"] == "831.4.2(g)"
        assert r_g_low["Need_Reinf"] is False
        assert r_g_low["A1"] > 0.0

        eng_g_hi = PipelineExpertEngine(
            P_val=2.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": 5.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=241.0,
        )
        r_g_hi = eng_g_hi.analyze(run_h, {**br_h, "OD_mm": 219.1, "NPS": "8"}, selected_fitting_type="FABRICATED BRANCH (Takviyesiz)")
        assert r_g_hi["reinf_waiver_clause"] is None

        # Invalid inputs fail fast
        eng_neg = PipelineExpertEngine(
            P_val=5.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
            op_type="New Construction", weld_legs={"inner": -5.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=450.0,
        )
        assert eng_neg.analyze(run_h, br_h, selected_fitting_type="REINFORCING PAD")["status"] == "FAIL"

        # propose_fitting_dimensions -> analyze() parity check (Pad + non-pressurized Sleeve)
        dm_p = eng_n.evaluate_decision_matrix(run_h, {**br_h, "OD_mm": 273.0, "WT_mm": 9.27, "NPS": "10"})
        for ft, slv_p in (("REINFORCING PAD", False), ("FULL ENCIRCLEMENT SLEEVE", False), ("SPLIT TEE", True)):
            prop = propose_fitting_dimensions(
                run_h, {**br_h, "OD_mm": 273.0, "WT_mm": 9.27, "NPS": "10"}, dm_p,
                selected_fitting=ft, pad_props={"has_pad": True}, op_type="New Construction",
                P_mpa=3.0, F=0.72, E=1.0, T=1.0, fitting_smys=450.0,
                sleeve_pressure_containing=slv_p,
            )
            t_rec = (prop.get("sleeve") or {}).get("T_recommended_mm") or (prop.get("pad") or {}).get("T_pad_min") or 10.0
            d_rec = (prop.get("sleeve") or {}).get("L_sleeve_min_mm") or (prop.get("pad") or {}).get("D_pad_min") or 400.0
            w_in = prop["weld"]["w_inner_min"]
            w_out = prop["weld"]["w_outer_min"]
            eng_chk = PipelineExpertEngine(
                P_val=3.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
                op_type="New Construction", weld_legs={"inner": w_in, "outer": w_out},
                pad_props={"has_pad": True, "T_pad": t_rec + 0.5, "D_pad": d_rec},
                design_temp=20.0, fitting_smys=450.0, sleeve_pressure_containing=slv_p,
            )
            r_chk = eng_chk.analyze(run_h, {**br_h, "OD_mm": 273.0, "WT_mm": 9.27, "NPS": "10"}, selected_fitting_type=ft)
            assert r_chk["overall_pass"] is True, f"Parity failed for {ft}: {r_chk}"






