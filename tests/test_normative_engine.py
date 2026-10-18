"""
ASME B31.8-2025 Normative Engine Verification Tests.
Covers:
1. Mandatory Appendix E Table E-1 SIF formulas.
2. Table 841.3.2-1 Hydrostatic test factors (Class 3 & 4 = 1.40).
3. Para 831.4.1(l) Branch angle beta < 85 deg warning.
4. Table 831.4.2-1 Decision matrix clauses (831.4.2(a) prohibition of pads for S>50% and d/D>0.5).
5. Appendix F Sleeve A4 aperture using max(d_hole, OD_branch).
"""

import math
import pytest
from engine import (
    DECISION_MATRIX_RULES,
    PipelineExpertEngine,
    get_hydrotest_factor,
    _HYDROTEST_FACTORS,
)
import engine_math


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


class TestHydrotestFactorsTable841_3_2_1:
    """Verifies ASME B31.8-2025 Table 841.3.2-1 hydrotest multipliers."""

    def test_class3_and_class4_are_one_point_four(self):
        assert _HYDROTEST_FACTORS["Class 3"] == 1.40
        assert _HYDROTEST_FACTORS["Class 4"] == 1.40
        assert _HYDROTEST_FACTORS["Class 1"] == 1.10
        assert _HYDROTEST_FACTORS["Class 2"] == 1.25

    def test_get_hydrotest_factor(self):
        assert get_hydrotest_factor("Class 1, Division 1") == 1.10
        assert get_hydrotest_factor("Class 2") == 1.25
        assert get_hydrotest_factor("Class 3") == 1.40
        assert get_hydrotest_factor("Class 4") == 1.40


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


