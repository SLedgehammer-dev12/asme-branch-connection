"""
QA regresyonu — Step-2 karar matrisi önbelleği bayatlık tespiti.

`ui.ui_recommendations._dm_inputs_stale` saf (pure) bir yardımcıdır:
Streamlit runtime olmadan test edilebilir. Bu testler, teknik girdilerin veya
geometri snapshot'ının değişmesi durumunda Step-2'nin dm_results'ı YENİDEN
hesaplaması gerektiğini garanti eder.
"""

import pytest

from ui.ui_recommendations import _DM_TECH_KEYS, _dm_inputs_stale


def _tech_snapshot():
    """16 teknik anahtarı içeren geçerli bir Step-1 snapshot'ı."""
    return {
        "P_val": 7.0,
        "P_unit": "MPa",
        "F": 0.72,
        "E": 1.0,
        "T_factor": 1.0,
        "CA_mm": 1.5,
        "op_type": "New Construction",
        "design_temp": 20.0,
        "mill_tol_percent": 12.5,
        "thickness_basis": "nominal",
        "branch_angle_deg": 90.0,
        "location_class": "Class 3",
        "facility_type": "Compressor Station",
        "seam_type": "Seamless",
        "is_sour_service": False,
        "d_hole_type": "ID",
    }


def _run():
    return {
        "NPS": "24", "OD_mm": 609.6, "WT_mm": 14.3,
        "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52",
    }


def _branch():
    return {
        "NPS": "10", "OD_mm": 273.0, "WT_mm": 9.3,
        "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52",
    }


def _snapshot(**overrides):
    """eng_kwargs snapshot'ı: 16 teknik anahtar + run_data/branch_data geometri."""
    data = dict(_tech_snapshot())
    data["run_data"] = _run()
    data["branch_data"] = _branch()
    data.update(overrides)
    return data


def _current(**overrides):
    """Step-2 `current_inputs` sözlüğü: yalnızca 16 teknik anahtar."""
    data = dict(_tech_snapshot())
    data.update(overrides)
    return data


class TestTechKeyContract:
    def test_tech_keys_match_snapshot_exactly(self):
        """Snapshot ile üretimin izlediği anahtar kümesi senkron kalmalı."""
        assert set(_tech_snapshot()) == set(_DM_TECH_KEYS)

    def test_tech_keys_count_is_sixteen(self):
        assert len(_DM_TECH_KEYS) == 16


class TestStaleDecisionMatrix:
    def test_identical_inputs_not_stale(self):
        snap = _snapshot()
        assert _dm_inputs_stale(snap, snap["run_data"], snap["branch_data"], _current()) is False

    @pytest.mark.parametrize(
        "key,value",
        [
            ("P_val", 8.5),
            ("F", 0.6),
            ("T_factor", 0.9),
            ("d_hole_type", "OD"),
            ("location_class", "Class 1"),
            ("seam_type", "ERW"),
            ("is_sour_service", True),
        ],
    )
    def test_changed_technical_input_is_stale(self, key, value):
        snap = _snapshot()
        current = _current(**{key: value})
        assert _dm_inputs_stale(snap, snap["run_data"], snap["branch_data"], current) is True

    def test_changed_run_od_is_stale(self):
        snap = _snapshot()
        changed_run = dict(snap["run_data"], OD_mm=508.0)
        assert _dm_inputs_stale(snap, changed_run, snap["branch_data"], _current()) is True

    def test_changed_branch_nps_is_stale(self):
        snap = _snapshot()
        changed_branch = dict(snap["branch_data"], NPS="12")
        assert _dm_inputs_stale(snap, snap["run_data"], changed_branch, _current()) is True

    def test_missing_or_empty_eng_kwargs_is_stale(self):
        snap = _snapshot()
        current = _current()
        assert _dm_inputs_stale(None, snap["run_data"], snap["branch_data"], current) is True
        assert _dm_inputs_stale({}, snap["run_data"], snap["branch_data"], current) is True

    def test_unrelated_extra_key_in_current_ignored(self):
        snap = _snapshot()
        current = _current(unrelated_extra="ignored")
        assert _dm_inputs_stale(snap, snap["run_data"], snap["branch_data"], current) is False
