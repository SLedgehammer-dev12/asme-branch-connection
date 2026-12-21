"""
Test Suite for ASME B31.8 Pipeline Designer - Phase 3: Metallurgy, 2D Diagram & Calculation Dossier
"""

import pytest
from engine import (
    calculate_carbon_equivalent,
    classify_sour_service,
    evaluate_sour_service_compliance,
    PipelineExpertEngine,
)


class TestMetallurgyAndSourService:
    """NACE MR0175 / ISO 15156 & Carbon Equivalent tests."""

    def test_carbon_equivalent_calculation(self):
        # C=0.12, Mn=1.20, Cr=0.10, Mo=0.05, V=0.02, Ni=0.15, Cu=0.15, Si=0.25
        chem = {
            "C": "0.12", "Mn": "1.20", "Cr": "0.10", "Mo": "0.05", "V": "0.02",
            "Ni": "0.15", "Cu": "0.15", "Si": "0.25", "S": "0.003", "P": "0.015"
        }
        res = calculate_carbon_equivalent(chem)
        # CE_IIW = 0.12 + 1.20/6 + 0.17/5 + 0.30/15 = 0.12 + 0.20 + 0.034 + 0.02 = 0.374
        assert pytest.approx(res["CE_IIW"], 0.01) == 0.374
        assert res["CE_IIW"] <= 0.43
        assert res["preheat_needed"] is False

    def test_sour_service_compliance_passed(self):
        chem = {"C": "0.10", "Mn": "1.10", "S": "0.002", "P": "0.010"}
        mech = {"Hardness": "197 HB max", "Yield": "360 MPa"}
        res = evaluate_sour_service_compliance(pipe_chem=chem, pipe_mech=mech, is_sour_service=True, wt_mm=14.3)
        assert res["is_sour_service"] is True
        assert res["compliant"] is True
        assert res["pwht_required"] is False

    def test_sour_service_fails_on_high_sulfur(self):
        # S = 0.020% exceeds 0.005% NACE limit for HIC
        chem = {"C": "0.18", "Mn": "1.30", "S": "0.020", "P": "0.020"}
        mech = {"Hardness": "197 HB max", "Yield": "245 MPa"}
        res = evaluate_sour_service_compliance(pipe_chem=chem, pipe_mech=mech, is_sour_service=True, wt_mm=12.0)
        assert res["compliant"] is False

    def test_pwht_required_for_heavy_wall(self):
        chem = {"C": "0.12", "Mn": "1.20", "S": "0.002"}
        mech = {"Hardness": "197 HB max"}
        # WT = 35 mm > 32 mm
        res = evaluate_sour_service_compliance(pipe_chem=chem, pipe_mech=mech, is_sour_service=False, wt_mm=35.0)
        assert res["pwht_required"] is True

    def test_p_h2s_classification_below_threshold_not_sour(self):
        # P = 7 MPa, H2S = 10 ppm -> p_H2S = 7 * 10 * 1e-3 = 0.07 kPa < 0.35
        res = classify_sour_service(h2s_ppm=10, pressure_mpa=7.0)
        assert res["p_h2s_kpa"] == pytest.approx(0.07, abs=1e-3)
        assert res["is_sour"] is False
        assert "Sour Değil" in res["region"]

    def test_p_h2s_classification_sour_region1(self):
        # P = 7 MPa, H2S = 100 ppm -> p_H2S = 0.7 kPa >= 0.35
        res = classify_sour_service(h2s_ppm=100, pressure_mpa=7.0)
        assert res["is_sour"] is True
        assert res["region"] == "Region 1"

    def test_p_h2s_classification_sour_region2(self):
        # P = 7 MPa, H2S = 1000 ppm -> p_H2S = 7.0 kPa (Region 2)
        res = classify_sour_service(h2s_ppm=1000, pressure_mpa=7.0)
        assert res["is_sour"] is True
        assert res["region"] == "Region 2"

    def test_p_h2s_classification_sour_region3(self):
        # P = 7 MPa, H2S = 20000 ppm -> p_H2S = 140 kPa (Region 3)
        res = classify_sour_service(h2s_ppm=20000, pressure_mpa=7.0)
        assert res["is_sour"] is True
        assert res["region"] == "Region 3"

    def test_auto_enable_sour_when_h2s_entered(self):
        chem = {"C": "0.10", "Mn": "1.10", "S": "0.002", "P": "0.010"}
        mech = {"Hardness": "197 HB max"}
        # Sour olarak algılanmasa bile is_sour_service=False ile çağrılır; h2s girilince otomatik aktif olur
        res = evaluate_sour_service_compliance(
            pipe_chem=chem, pipe_mech=mech, is_sour_service=False, wt_mm=14.3,
            h2s_ppm=100, pressure_mpa=7.0,
        )
        assert res["sour_class"] is not None
        assert res["sour_class"]["is_sour"] is True
        assert res["is_sour_service"] is True


class TestCalculationDossierReport:
    """Enhanced engineering calculation report dossier tests."""

    def test_html_report_contains_all_dossier_sections(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "ASTM A106", "Grade": "Grade B", "NPS": "10"}

        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 5.0, "outer": 5.0},
            pad_props={"has_pad": True, "T_pad": 10.0, "D_pad": 400.0},
            design_temp=20.0, fitting_smys=240.0
        )
        res = eng.analyze(run, branch)
        report = eng.generate_html_report(
            run=run, branch=branch, res=res,
            project_name="Test Gas Pipeline RMS",
            doc_no="CALC-B31.8-TEST-001"
        )
        assert "MÜHENDİSLİK HESAP RAPORU" in report
        assert "CALC-B31.8-TEST-001" in report
        assert "Tasarım Temeli ve Hat Parametreleri" in report
        assert "Barlow Basınç Et Kalınlığı Hesabı" in report
        assert "Alan Telafisi" in report
        assert "Hidrostatik Test Basıncı" in report
        assert "Hazırlayan" in report
        assert "Onaylayan" in report

    def test_html_report_contains_numeric_area_details(self):
        run = {"OD_mm": 609.6, "WT_mm": 20.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 12.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "10"}
        eng = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 10.0, "D_pad": 471.0},
            design_temp=20.0, fitting_smys=360.0,
        )
        res = eng.analyze(run, branch, selected_fitting_type="REINFORCING PAD")
        report = eng.generate_html_report(run, branch, res)
        assert "Hesap Detayı" in report
        assert "Takviye Bölge Limitleri" in report
        assert "L_eff = min(" in report
        assert "A2 = 2 ×" in report
        assert "A4 = 2 × W_p" in report
        # Teknik kesit şeması (SVG) rapora gömülü olmalı
        assert "<svg" in report
        assert "Teknik Kesit Şeması" in report

    def test_html_report_hot_tap_split_tee_exempt_and_hydro_fail(self):
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 273.0, "WT_mm": 9.3, "SMYS_MPa": 245.0, "Standard": "API 5L", "Grade": "Grade B", "NPS": "10"}
        eng_ht = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="Hot Tap", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 12.0, "D_pad": 450.0},
            design_temp=20.0, fitting_smys=360.0,
            hot_tap_flow_ms=5.0, hot_tap_fluid="gas", sleeve_pressure_containing=True,
        )
        res_ht = eng_ht.analyze(run, branch, selected_fitting_type="SPLIT TEE")
        res_ht["hydrotest"]["status"] = "DANGER / EXCEEDS SMYS"
        html_ht = eng_ht.generate_html_report(run, branch, res_ht)
        assert "3a. Hot Tap" in html_ht
        assert "3b. Split Tee" in html_ht
        assert '<span class="fail">DANGER / EXCEEDS SMYS</span>' in html_ht

        eng_ex = PipelineExpertEngine(
            P_val=70.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=360.0,
        )
        res_ex = eng_ex.analyze(run, branch, selected_fitting_type="WELDING TEE (Factory)")
        res_ex["Pressure_Adequate"] = False
        html_ex = eng_ex.generate_html_report(run, branch, res_ex)
        assert "-100.0%" not in html_ex
        assert "Standart ürün muafiyeti" in html_ex
        assert "YETERSİZ" in html_ex

