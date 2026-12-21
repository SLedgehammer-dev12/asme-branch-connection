"""
validate_saved_inputs — kayıtlı girdi doğrulama/sanitizasyon birim testleri.

Kayıtlı oturum dosyası (saved session) yüklenirken UI'a gelen verinin güvenli
olduğunu garanti eder: dict olmayan girdi, sonlu olmayan sayılar (NaN/inf),
geçersiz run_data/branch_data alt alanları ve geçersiz d_hole_type reddedilir;
geçerli girdi değiştirilmeden döner.
"""

import pytest

from ui.ui_utils import validate_saved_inputs


VALID = {
    "design_temp": 20.0,
    "P_val": 5.0,
    "F": 0.72,
    "E": 1.0,
    "T_factor": 1.0,
    "CA_mm": 3.0,
    "mill_tol_percent": 12.5,
    "branch_angle_deg": 90.0,
    "hot_tap_flow_ms": 1.5,
    "hot_tap_d_pen_mm": 2.0,
    "d_hole_type": "ID",
    "run_data": {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0},
    "branch_data": {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0},
}

_NUMERIC_FIELDS = [
    "design_temp", "P_val", "F", "E", "T_factor", "CA_mm",
    "mill_tol_percent", "branch_angle_deg", "hot_tap_flow_ms", "hot_tap_d_pen_mm",
]


class TestNonDictInput:
    def test_none_returns_empty_and_error(self):
        sanitized, errors = validate_saved_inputs(None)
        assert sanitized == {}
        assert errors == ["Geçersiz girdi dosyası."]

    @pytest.mark.parametrize("bad", ["string", 42, [1, 2], (1,), True])
    def test_non_dict_types_rejected(self, bad):
        sanitized, errors = validate_saved_inputs(bad)
        assert sanitized == {}
        assert len(errors) == 1


class TestScalarNumericFields:
    def test_valid_scalars_returned_unchanged(self):
        data = {"P_val": 5.0, "F": 0.72, "design_temp": 20.0, "CA_mm": 0.0}
        sanitized, errors = validate_saved_inputs(data)
        assert errors == []
        assert sanitized == data

    def test_nan_scalar_rejected_and_omitted(self):
        sanitized, errors = validate_saved_inputs({"P_val": float("nan"), "F": 0.72})
        assert "P_val" not in sanitized
        assert sanitized["F"] == 0.72
        assert any("P_val" in e for e in errors)

    @pytest.mark.parametrize("field", _NUMERIC_FIELDS)
    def test_nan_in_each_scalar_field_rejected(self, field):
        sanitized, errors = validate_saved_inputs({field: float("nan")})
        assert field not in sanitized
        assert len(errors) == 1

    @pytest.mark.parametrize("bad", [float("inf"), float("-inf")])
    def test_inf_scalar_rejected(self, bad):
        sanitized, errors = validate_saved_inputs({"P_val": bad})
        assert "P_val" not in sanitized
        assert len(errors) == 1

    def test_non_numeric_scalar_rejected(self):
        sanitized, errors = validate_saved_inputs({"P_val": "abc", "F": 0.72})
        assert "P_val" not in sanitized
        assert sanitized["F"] == 0.72
        assert any("P_val" in e for e in errors)

    def test_none_scalar_rejected(self):
        sanitized, errors = validate_saved_inputs({"design_temp": None})
        assert "design_temp" not in sanitized
        assert len(errors) == 1

    def test_only_invalid_fields_omitted_valid_kept(self):
        data = {
            "P_val": float("nan"),
            "F": 0.72,
            "hot_tap_flow_ms": "x",
            "branch_angle_deg": 90.0,
        }
        sanitized, errors = validate_saved_inputs(data)
        assert "P_val" not in sanitized
        assert "hot_tap_flow_ms" not in sanitized
        assert sanitized["F"] == 0.72
        assert sanitized["branch_angle_deg"] == 90.0
        assert len(errors) == 2


class TestRunBranchData:
    def test_valid_run_branch_returned_unchanged(self):
        data = {
            "run_data": {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0},
            "branch_data": {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0},
        }
        sanitized, errors = validate_saved_inputs(data)
        assert errors == []
        assert sanitized == data

    def test_run_data_not_dict_rejected(self):
        sanitized, errors = validate_saved_inputs({"run_data": "not-a-dict"})
        assert "run_data" not in sanitized
        assert any("run_data" in e for e in errors)

    def test_branch_data_not_dict_rejected(self):
        sanitized, errors = validate_saved_inputs({"branch_data": [1, 2, 3]})
        assert "branch_data" not in sanitized
        assert any("branch_data" in e for e in errors)

    def test_run_data_nan_od_rejected(self):
        run = {"OD_mm": float("nan"), "WT_mm": 9.5, "SMYS_MPa": 241.0}
        sanitized, errors = validate_saved_inputs({"run_data": run})
        assert "run_data" not in sanitized
        assert any("run_data" in e for e in errors)

    def test_run_data_zero_od_rejected(self):
        run = {"OD_mm": 0.0, "WT_mm": 9.5, "SMYS_MPa": 241.0}
        sanitized, errors = validate_saved_inputs({"run_data": run})
        assert "run_data" not in sanitized
        assert any("run_data" in e for e in errors)

    @pytest.mark.parametrize("sub", ["OD_mm", "WT_mm", "SMYS_MPa"])
    def test_run_data_zero_subfield_rejected(self, sub):
        run = {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0}
        run[sub] = 0.0
        sanitized, errors = validate_saved_inputs({"run_data": run})
        assert "run_data" not in sanitized

    @pytest.mark.parametrize("sub", ["OD_mm", "WT_mm", "SMYS_MPa"])
    def test_branch_data_negative_subfield_rejected(self, sub):
        branch = {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0}
        branch[sub] = -1.0
        sanitized, errors = validate_saved_inputs({"branch_data": branch})
        assert "branch_data" not in sanitized

    def test_run_data_missing_subfield_rejected(self):
        run = {"OD_mm": 323.9, "WT_mm": 9.5}  # SMYS_MPa eksik
        sanitized, errors = validate_saved_inputs({"run_data": run})
        assert "run_data" not in sanitized

    def test_run_data_non_numeric_subfield_rejected(self):
        run = {"OD_mm": "big", "WT_mm": 9.5, "SMYS_MPa": 241.0}
        sanitized, errors = validate_saved_inputs({"run_data": run})
        assert "run_data" not in sanitized

    def test_branch_data_inf_subfield_rejected(self):
        branch = {"OD_mm": float("inf"), "WT_mm": 7.1, "SMYS_MPa": 241.0}
        sanitized, errors = validate_saved_inputs({"branch_data": branch})
        assert "branch_data" not in sanitized

    def test_invalid_run_does_not_affect_valid_branch(self):
        data = {
            "run_data": {"OD_mm": 0.0, "WT_mm": 9.5, "SMYS_MPa": 241.0},
            "branch_data": {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0},
        }
        sanitized, errors = validate_saved_inputs(data)
        assert "run_data" not in sanitized
        assert "branch_data" in sanitized
        assert sanitized["branch_data"] == data["branch_data"]
        assert len(errors) == 1


class TestDHoleType:
    def test_valid_id_kept(self):
        sanitized, errors = validate_saved_inputs({"d_hole_type": "ID"})
        assert errors == []
        assert sanitized["d_hole_type"] == "ID"

    def test_valid_od_kept(self):
        sanitized, errors = validate_saved_inputs({"d_hole_type": "OD"})
        assert errors == []
        assert sanitized["d_hole_type"] == "OD"

    @pytest.mark.parametrize("bad", ["id", "od", "", "DIAMETER", 1, None])
    def test_invalid_d_hole_type_rejected(self, bad):
        sanitized, errors = validate_saved_inputs({"d_hole_type": bad})
        assert "d_hole_type" not in sanitized
        assert len(errors) == 1


class TestValidInputRoundTrip:
    def test_full_valid_fixture_unchanged(self):
        sanitized, errors = validate_saved_inputs(VALID)
        assert errors == []
        assert sanitized == VALID

    def test_empty_dict_returns_empty_no_errors(self):
        sanitized, errors = validate_saved_inputs({})
        assert sanitized == {}
        assert errors == []

    def test_unknown_keys_preserved(self):
        data = {"foo": "bar", "baz": 1, "P_val": 5.0}
        sanitized, errors = validate_saved_inputs(data)
        assert errors == []
        assert sanitized == data

    def test_out_of_range_and_invalid_enum_rejected(self):
        sanitized, errors = validate_saved_inputs({
            "branch_angle_deg": 5.0,
            "op_type": "InvalidOp",
            "T_factor": True,
        })
        assert "branch_angle_deg" not in sanitized
        assert "op_type" not in sanitized
        assert "T_factor" not in sanitized
        assert len(errors) == 3


class TestFittingAssets:
    def test_fitting_asset_map_and_dm_recommendations_resolve_to_existing_pngs(self):
        import os
        from ui.ui_utils import FITTING_ASSET_MAP, fitting_asset_path
        from engine import PipelineExpertEngine

        for name in FITTING_ASSET_MAP:
            path = fitting_asset_path(name)
            assert path and path.endswith(".png"), f"{name} -> {path}"
            assert os.path.exists(path) and os.path.getsize(path) > 1000

        eng = PipelineExpertEngine(
            P_val=60.0, P_unit="Barg", F=0.72, E=1.0, T=1.0, CA_mm=1.5,
            op_type="New Construction", weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": False}, design_temp=20.0, fitting_smys=413.7,
        )
        run = {"OD_mm": 609.6, "WT_mm": 14.3, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "24"}
        branch = {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 413.7, "Standard": "API 5L", "Grade": "X60", "NPS": "12"}
        dm = eng.evaluate_decision_matrix(run, branch)
        assert dm["Recommendations"]
        for rec in dm["Recommendations"]:
            img_path = rec.get("Img") or fitting_asset_path(rec.get("Type", ""))
            assert img_path and img_path.endswith(".png")
            assert os.path.exists(img_path) and os.path.getsize(img_path) > 1000

