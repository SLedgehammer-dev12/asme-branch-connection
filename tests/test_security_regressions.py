"""
Döngü 1 QA — üretim düzeltmeleri için odaklı regresyon testleri.

Kapsanan düzeltmeler:
1) engine_contracts.PipeSpecification.to_dict() round-trip + uppercase anahtarlar.
2) InputValidator.validate() NaN/inf/sayısal olmayan girdileri reddeder.
3) ui.ui_analysis `length_mm_to_in` importu (import hatası çökmesini engeller).
4) ui.ui_analysis._safe_filename path-traversal temizliği + reporting.html escaping.
"""

import math
import re
from types import SimpleNamespace

import pytest

from engine import InputValidator
from engine_contracts import PipeSpecification, pipe_spec_from_dict
from reporting.html import build_html_report
from ui.ui_analysis import _safe_filename


# ---------------------------------------------------------------------------
# 1) Contract round-trip
# ---------------------------------------------------------------------------
class TestPipeSpecContractRoundTrip:
    def test_to_dict_round_trip_reproduces_spec(self):
        spec = PipeSpecification(
            nps="24", od_mm=609.6, wt_mm=14.3, smys_mpa=360.0,
            standard="API 5L", grade="X52", seam_type="Seamless",
        )
        d = spec.to_dict()

        # Geriye uyumlu lowercase anahtarlar korunur (mevcut test_contracts varsayımı).
        assert d["nps"] == "24"
        assert d["od_mm"] == 609.6
        assert d["wt_mm"] == 14.3
        assert d["smys_mpa"] == 360.0
        assert d["standard"] == "API 5L"
        assert d["grade"] == "X52"
        assert d["seam_type"] == "Seamless"

        # Engine/fitting_database'in okuduğu uppercase anahtarlar eklenir.
        for key in ("NPS", "OD_mm", "WT_mm", "SMYS_MPa", "Standard", "Grade", "Seam_Type"):
            assert key in d, f"{key} uppercase anahtarı to_dict() içinde yok"

        # Round-trip: from_dict(to_dict(x)) == x (her alan).
        rt = pipe_spec_from_dict(d)
        assert rt.nps == spec.nps
        assert rt.od_mm == spec.od_mm
        assert rt.wt_mm == spec.wt_mm
        assert rt.smys_mpa == spec.smys_mpa
        assert rt.standard == spec.standard
        assert rt.grade == spec.grade
        assert rt.seam_type == spec.seam_type

    def test_to_dict_uppercase_engine_keys_match_lowercase(self):
        spec = PipeSpecification(
            nps="10", od_mm=273.0, wt_mm=9.3, smys_mpa=245.0,
            standard="ASTM A106", grade="Grade B", seam_type="ERW",
        )
        d = spec.to_dict()
        assert d["NPS"] == d["nps"] == "10"
        assert d["OD_mm"] == d["od_mm"] == 273.0
        assert d["WT_mm"] == d["wt_mm"] == 9.3
        assert d["SMYS_MPa"] == d["smys_mpa"] == 245.0
        assert d["Standard"] == d["standard"] == "ASTM A106"
        assert d["Grade"] == d["grade"] == "Grade B"
        assert d["Seam_Type"] == d["seam_type"] == "ERW"


# ---------------------------------------------------------------------------
# 2) Non-finite validation
# ---------------------------------------------------------------------------
def _valid_run():
    return {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "B"}


def _valid_branch():
    return {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "B"}


def _validate(**overrides):
    params = dict(
        P_val=2.0, P_unit="MPa", F=0.72, E=0.85, T=1.0, CA_mm=1.5,
        run_data=_valid_run(), branch_data=_valid_branch(),
    )
    params.update(overrides)
    return InputValidator.validate(**params)


class TestInputValidatorNonFinite:
    def test_valid_input_returns_no_errors(self):
        errors, _warnings = _validate()
        assert errors == []

    @pytest.mark.parametrize("bad", [float("nan"), float("inf")])
    def test_nan_and_inf_pressure_rejected(self, bad):
        errors, _ = _validate(P_val=bad)
        assert errors
        assert any("Basınç" in e for e in errors)

    def test_inf_run_od_rejected(self):
        run = {"OD_mm": float("inf"), "WT_mm": 9.5, "SMYS_MPa": 241.0}
        errors, _ = _validate(run_data=run)
        assert errors
        assert any("Ana hat dış çapı" in e or "OD" in e for e in errors)

    @pytest.mark.parametrize("bad", [float("nan"), float("inf")])
    def test_non_finite_smys_rejected(self, bad):
        run = {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": bad}
        errors, _ = _validate(run_data=run)
        assert errors
        assert any("SMYS" in e for e in errors)

    def test_non_numeric_pressure_rejected(self):
        errors, _ = _validate(P_val="abc")
        assert errors
        assert any("Basınç" in e for e in errors)


# ---------------------------------------------------------------------------
# 3) UI import (length_mm_to_in) — Streamlit render çalıştırılmaz
# ---------------------------------------------------------------------------
class TestUiAnalysisImport:
    def test_length_mm_to_in_imported_and_usable(self):
        import ui.ui_analysis as ui_ana
        assert hasattr(ui_ana, "length_mm_to_in")
        assert ui_ana.length_mm_to_in(25.4) == pytest.approx(1.0)
        assert ui_ana.length_mm_to_in(0.0) == 0.0


# ---------------------------------------------------------------------------
# 4) Security: _safe_filename + build_html_report escaping
# ---------------------------------------------------------------------------
class TestSafeFilename:
    def test_strips_path_traversal_separators(self):
        out = _safe_filename("../../evil /x")
        assert "/" not in out
        assert "\\" not in out
        # Yalnızca güvenli karakterler kalır (nokta, çizgi, alt çizgi, alfanumerik).
        assert re.fullmatch(r"[A-Za-z0-9._-]*", out) is not None

    def test_normal_names_pass_through(self):
        assert _safe_filename("CALC-B31.8-001") == "CALC-B31.8-001"
        assert _safe_filename("my_report.v2_x") == "my_report.v2_x"

    def test_empty_input_falls_back_to_report(self):
        assert _safe_filename("") == "report"
        assert _safe_filename(None) == "report"


def _make_ctx():
    return SimpleNamespace(
        P_MPa=7.0, F=0.72, E=1.0, T=1.0, CA_mm=1.5,
        op_type="New Construction", design_temp=20.0,
    )


def _make_run_branch():
    run = {"NPS": "24", "OD_mm": 609.6, "WT_mm": 14.3,
           "Standard": "API 5L", "Grade": "X52", "SMYS_MPa": 360.0}
    branch = {"NPS": "10", "OD_mm": 273.0, "WT_mm": 9.3,
              "Standard": "API 5L", "Grade": "X52", "SMYS_MPa": 360.0}
    return run, branch


class TestBuildHtmlReportEscaping:
    def test_project_name_is_html_escaped(self):
        run, branch = _make_run_branch()
        res = {"Need_Reinf": False, "is_exempt": False, "Pressure_Adequate": True}
        html = build_html_report(
            _make_ctx(), run, branch, res,
            project_name='<script>alert(1)</script>',
        )
        assert "<script>alert(1)" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    def test_plain_project_name_still_rendered(self):
        run, branch = _make_run_branch()
        res = {"Need_Reinf": False}
        html = build_html_report(
            _make_ctx(), run, branch, res,
            project_name="Yağmur Toplama Hattı",
        )
        assert "Yağmur Toplama Hattı" in html

    def test_nps_is_html_escaped(self):
        run, branch = _make_run_branch()
        run = dict(run, NPS="<script>alert('nps')</script>")
        res = {"Need_Reinf": False, "Pressure_Adequate": True}
        html = build_html_report(_make_ctx(), run, branch, res)
        assert "<script>alert('nps')" not in html
        assert "&lt;script&gt;alert(&#x27;nps&#x27;)&lt;/script&gt;" in html

    def test_seam_type_h_is_html_escaped(self):
        run, branch = _make_run_branch()
        res = {
            "Need_Reinf": False,
            "Pressure_Adequate": True,
            "seam_type_h": "<script>alert('seam')</script>",
        }
        html = build_html_report(_make_ctx(), run, branch, res)
        assert "<script>alert('seam')" not in html
        assert "&lt;script&gt;alert(&#x27;seam&#x27;)&lt;/script&gt;" in html

    def test_thickness_basis_is_html_escaped(self):
        run, branch = _make_run_branch()
        res = {
            "Need_Reinf": False,
            "Pressure_Adequate": True,
            "thickness_basis": "<script>alert('tb')</script>",
        }
        html = build_html_report(_make_ctx(), run, branch, res)
        assert "<script>alert('tb')" not in html
        assert "&lt;script&gt;alert(&#x27;tb&#x27;)&lt;/script&gt;" in html


class TestReportExecutiveSummary:
    def test_summary_present_with_positive_margin(self):
        run, branch = _make_run_branch()
        res = {
            "Need_Reinf": False,
            "is_exempt": False,
            "Pressure_Adequate": True,
            "A_req": 1000.0,
            "A_avail": 1200.0,
            "Missing": 0.0,
        }
        html = build_html_report(_make_ctx(), run, branch, res)
        assert "Yönetici Özeti" in html
        assert "Marj" in html
        assert "+20.0%" in html
        assert "Uygun" in html

    def test_summary_shows_reinforcement_action(self):
        run, branch = _make_run_branch()
        res = {
            "Need_Reinf": True,
            "is_exempt": False,
            "Pressure_Adequate": True,
            "A_req": 1000.0,
            "A_avail": 800.0,
            "Missing": 200.0,
        }
        html = build_html_report(_make_ctx(), run, branch, res)
        assert "Takviye gerekli" in html
        assert "-20.0%" in html
