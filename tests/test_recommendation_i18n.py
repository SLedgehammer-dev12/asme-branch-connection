"""Coverage and quality checks for English recommendation translations."""

import engine
from ui.ui_utils import RECOMMENDATION_I18N, localize_recommendation

TURKISH_CHARS = "çğıöşüÇĞİÖŞÜ"


def _all_recommendations():
    for rule in engine.DECISION_MATRIX_RULES:
        for rec in rule.get("recommendations", []):
            yield rule, rec


def test_every_rule_desc_has_english_translation():
    descs = {rec.get("Desc", "") for _, rec in _all_recommendations()}
    missing = descs - set(RECOMMENDATION_I18N)
    assert not missing, f"Missing EN translation for: {missing}"


def test_translation_assumption_count_matches_rule():
    for rule, rec in _all_recommendations():
        entry = RECOMMENDATION_I18N[rec["Desc"]]
        assert len(entry["assumptions"]) == len(rule.get("Assumptions", []))


def test_english_text_has_no_turkish_specific_chars():
    for entry in RECOMMENDATION_I18N.values():
        assert not any(ch in entry["desc"] for ch in TURKISH_CHARS)
        for assumption in entry["assumptions"]:
            assert not any(ch in assumption for ch in TURKISH_CHARS)


def test_localize_is_a_noop_in_turkish_mode():
    desc = next(iter(RECOMMENDATION_I18N))
    rec = {"Desc": desc, "Assumptions": ["x"]}
    assert localize_recommendation(rec) is rec
