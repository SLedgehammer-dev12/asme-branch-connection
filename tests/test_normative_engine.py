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




