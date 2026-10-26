"""
Döngü 4 test hardening — decision-matrix recommendation contract & boundaries.

Bu testler `engine.evaluate_decision_matrix` / `engine.select_smart_fitting`
çıktısının sözleşmesini (recommendation key seti ve öncelik sıralaması) ve
`_match_decision_matrix_rule` sınır davranışını (d/D = 0.50, stress = 0.20 /
0.50 / 1.00 / >1.0) garanti altına alır. Saf, deterministik; Streamlit / ağ
bağımlılığı yoktur.
"""

import pytest

from engine import (
    DECISION_MATRIX_RULES,
    FittingMaterials,
    PipelineExpertEngine,
    _match_decision_matrix_rule,
)

# Recommendation sözleşmesinin beklenen anahtar kümesi (engine.py select_smart_fitting).
_REQUIRED_REC_KEYS = [
    "Type",
    "Priority",
    "Desc",
    "Std",
    "Img",
    "Dims",
    "DetailedData",
    "ClauseTrace",
    "Assumptions",
]


def _run_24():
    return {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0,
            "Standard": "API 5L", "Grade": "X52", "NPS": "24"}


def _branch_16():
    return {"OD_mm": 406.4, "WT_mm": 12.7, "SMYS_MPa": 360.0,
            "Standard": "API 5L", "Grade": "X52", "NPS": "16"}


def _make_engine(**kwargs):
    defaults = dict(
        P_val=2.0, P_unit="MPa", F=0.72, E=1.0, T=1.0, CA_mm=0.0,
        op_type="New Construction", weld_legs={"inner": 5.0, "outer": 0.0},
        pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=360.0,
    )
    defaults.update(kwargs)
    return PipelineExpertEngine(**defaults)


def _mat_map():
    return FittingMaterials.get_compatible_material("API 5L", "X52", 20.0)


# Her decision-matrix hücresini temsil eden (stress, d_ratio, op_type) üçlüleri.
# 9 stress x d/D hücresi + >50% d/D hücresinin Hot Tap / New Construction ayrımı.
_REPRESENTATIVE_CELLS = [
    (0.60, 0.25, "New Construction"),
    (0.60, 0.50, "New Construction"),
    (0.60, 0.60, "Hot Tap"),
    (0.60, 0.60, "New Construction"),
    (0.30, 0.25, "New Construction"),
    (0.30, 0.50, "New Construction"),
    (0.30, 0.60, "Hot Tap"),
    (0.30, 0.60, "New Construction"),
    (0.10, 0.25, "New Construction"),
    (0.10, 0.50, "New Construction"),
    (0.10, 0.90, "New Construction"),
]


class TestRecommendationContract:
    """Her öneri eksiksiz, standart bir key setine sahip olmalıdır."""

    @pytest.mark.parametrize("stress,d_ratio,op_type", _REPRESENTATIVE_CELLS)
    def test_recommendation_contract_complete(self, stress, d_ratio, op_type):
        eng = _make_engine(op_type=op_type)
        recs = eng.select_smart_fitting(
            _run_24(), _branch_16(), d_ratio, op_type, _mat_map(), stress, 0
        )
        assert recs, f"no recommendations for stress={stress} d={d_ratio} {op_type}"
        for rec in recs:
            for key in _REQUIRED_REC_KEYS:
                assert key in rec, f"missing '{key}' in recommendation for {stress}/{d_ratio}/{op_type}"

    @pytest.mark.parametrize("stress,d_ratio,op_type", _REPRESENTATIVE_CELLS)
    def test_recommendation_non_empty_content(self, stress, d_ratio, op_type):
        eng = _make_engine(op_type=op_type)
        recs = eng.select_smart_fitting(
            _run_24(), _branch_16(), d_ratio, op_type, _mat_map(), stress, 0
        )
        for rec in recs:
            assert rec["Type"]
            assert rec["Priority"]
            assert rec["Desc"]
            assert isinstance(rec["ClauseTrace"], list) and rec["ClauseTrace"]
            assert isinstance(rec["Assumptions"], list) and rec["Assumptions"]
            assert isinstance(rec["DetailedData"], dict)

    def test_evaluate_decision_matrix_recommendations_satisfy_contract(self):
        # Aynı sözleşme evaluate_decision_matrix üzerinden de geçerli olmalı.
        eng = _make_engine()
        res = eng.evaluate_decision_matrix(_run_24(), _branch_16())
        assert res["Recommendations"]
        for rec in res["Recommendations"]:
            for key in _REQUIRED_REC_KEYS:
                assert key in rec, f"missing '{key}' in evaluate_decision_matrix recommendation"


class TestRecommendationPriority:
    """Temsili hücreler için kesin öncelik değerleri."""

    def test_high_stress_large_branch_hot_tap_is_mandatory(self):
        recs = _make_engine(op_type="Hot Tap").select_smart_fitting(
            _run_24(), _branch_16(), 0.60, "Hot Tap", _mat_map(), 0.60, 0
        )
        assert recs[0]["Priority"] == "Mandatory"
        assert recs[0]["Type"] == "FULL ENCIRCLEMENT SPLIT TEE"

    def test_moderate_stress_large_branch_hot_tap_is_recommended(self):
        recs = _make_engine(op_type="Hot Tap").select_smart_fitting(
            _run_24(), _branch_16(), 0.60, "Hot Tap", _mat_map(), 0.30, 0
        )
        assert recs[0]["Priority"] == "Recommended"
        assert recs[0]["Type"] == "FULL ENCIRCLEMENT SPLIT TEE"

    def test_high_stress_large_branch_new_construction_primary_then_alternative(self):
        recs = _make_engine().select_smart_fitting(
            _run_24(), _branch_16(), 0.60, "New Construction", _mat_map(), 0.60, 0
        )
        priorities = [r["Priority"] for r in recs]
        assert priorities == ["Primary", "Alternative"]
        assert recs[0]["Type"] == "FACTORY WELDING TEE (B16.9)"
        assert recs[1]["Type"] == "FULL ENCIRCLEMENT SLEEVE/TEE"


class TestDecisionMatrixBoundaries:
    """Sınır değerlerin hangi hücreye düştüğünü garanti eder (yarı-açık aralıklar)."""

    def test_d_ratio_exactly_0_50_high_stress_resolves_mid_cell(self):
        # d/D = 0.50 -> 25-50% hücresi (d_ratio_min exclusive, max inclusive); >50% hücresine DÜŞMEZ.
        rule = _match_decision_matrix_rule(0.60, 0.50, "New Construction")
        assert rule is not None
        assert rule["d_ratio_max"] == 0.50
        assert rule["recommendations"][0]["Type"] == "WELDING TEE / PAD / SADDLE / WELDOLET"

    def test_stress_exactly_0_50_resolves_mid_bucket(self):
        # stress = 0.50 -> 20-50% kovası (stress_min exclusive, max inclusive); >50% kovasına DÜŞMEZ.
        rule = _match_decision_matrix_rule(0.50, 0.30, "New Construction")
        assert rule is not None
        assert rule["stress_min"] == 0.20
        assert rule["stress_max"] == 0.50
        assert rule["recommendations"][0]["Type"] == "WELDING TEE / PAD / WELDOLET"

    def test_stress_exactly_0_20_resolves_low_bucket(self):
        # stress = 0.20 -> <=20% kovası (stress_max inclusive); 20-50% kovasına DÜŞMEZ.
        rule = _match_decision_matrix_rule(0.20, 0.30, "New Construction")
        assert rule is not None
        assert rule["stress_max"] == 0.20
        assert rule["recommendations"][0]["Type"] == "FABRICATED BRANCH / OLET / TEE"

    def test_stress_exactly_1_00_resolves_high_bucket(self):
        # stress = 1.00 -> >50% kovası (stress_min exclusive, max inclusive).
        rule = _match_decision_matrix_rule(1.00, 0.30, "New Construction")
        assert rule is not None
        assert rule["stress_min"] == 0.50
        assert rule["recommendations"][0]["Type"] == "WELDING TEE / PAD / SADDLE / WELDOLET"

    def test_stress_above_1_0_returns_none_from_raw_matcher(self):
        # >1.0 yalnızca evaluate_decision_matrix tarafından eşleştirme için 1.0'a klamp edilir.
        assert _match_decision_matrix_rule(1.2, 0.60, "New Construction") is None

    def test_stress_above_1_0_clamps_for_match_but_reports_real_ratio(self):
        # engine.py:1431 — eşleştirme için min(stress, 1.0); Stress_Ratio çıktısı gerçek kalır.
        eng = _make_engine(P_val=20.0)  # hoop stress > SMYS -> ratio > 1.0
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 360.0,
               "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
        branch = {"OD_mm": 406.4, "WT_mm": 12.7, "SMYS_MPa": 360.0,
                  "Standard": "API 5L", "Grade": "X52", "NPS": "16"}
        res = eng.evaluate_decision_matrix(run, branch)
        assert res["Stress_Ratio"] > 1.0
        # Öneri >50% kovasından gelir (yüksek stres + büyük branş, New Construction).
        assert res["Recommendations"][0]["Type"] == "FACTORY WELDING TEE (B16.9)"
        assert res["Recommendations"][1]["Type"] == "FULL ENCIRCLEMENT SLEEVE/TEE"
