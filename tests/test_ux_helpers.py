"""Regression tests for UX clarity helpers (decision matrix + trace notes)."""

from ui.ui_decision_matrix import _match_rule, create_fitting_comparison_table, get_clause_note


def test_match_rule_high_stress_large_branch_has_expected_clauses():
    rule = _match_rule(0.6, 0.6, "New Construction")
    assert rule is not None
    trace = " ".join(rule["ClauseTrace"])
    for ref in ("831.4.2(a)", "831.4.2(f)", "831.4.2(j)", "831.4.2(k)"):
        assert ref in trace


def test_match_rule_d_ratio_exactly_half_stays_in_mid_cell():
    rule = _match_rule(0.6, 0.50, "New Construction")
    assert rule is not None
    trace = " ".join(rule["ClauseTrace"])
    assert "831.4.2(b)" in trace
    assert "831.4.2(a)" not in trace


def test_get_clause_note_matches_cleaned_clause_id():
    trace = [{"type": "clause", "ref": "Para 831.4.2(h)", "note": "Full encirclement required"}]
    assert get_clause_note(trace, "831.4.2(h)") == "Full encirclement required"


def test_get_clause_note_returns_falsy_when_missing():
    assert not get_clause_note([], "831.4.2(a)")
    assert not get_clause_note([{"type": "clause", "ref": "831.4.2(b)", "note": ""}], "831.4.2(a)")


def test_comparison_table_includes_priority_column():
    recs = [
        {"Type": "FACTORY WELDING TEE (B16.9)", "Priority": "Primary"},
        {"Type": "FULL ENCIRCLEMENT SLEEVE/TEE", "Priority": "Alternative"},
    ]
    table = create_fitting_comparison_table(recs)
    assert table
    row = table[0]
    assert "Öncelik" in row
    assert row["Öncelik"] == "Birincil"


def test_comparison_table_covers_all_engine_types_and_fallback():
    all_types = [
        "WELDOLET / PAD / SADDLE",
        "WELDING TEE / PAD / SADDLE / WELDOLET",
        "FULL ENCIRCLEMENT SPLIT TEE",
        "FACTORY WELDING TEE (B16.9)",
        "FULL ENCIRCLEMENT SLEEVE/TEE",
        "WELDOLET / PAD / FABRICATED BRANCH",
        "WELDING TEE / PAD / WELDOLET",
        "FABRICATED BRANCH / OLET / TEE",
        "SOCKOLET (MSS SP-97, ≤ NPS 2)",
        "UNKNOWN CUSTOM FITTING TYPE",
    ]
    recs = [{"Type": t_name, "Priority": "Recommended"} for t_name in all_types]
    table = create_fitting_comparison_table(recs)
    returned_types = {row["Fitting Tipi"] for row in table}
    assert returned_types == set(all_types)
