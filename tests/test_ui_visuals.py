"""
2D / 3D görselleştirme katmanı için birim testleri.

Kapsam:
  - ui.ui_2d_section.build_section_svg: bağımsız SVG üretimi (A1-A4 legend,
    ölçü etiketleri, pad'li/pad'siz, motor `ar` değerlerinin etiketlenmesi).
  - ui.ui_3d_viewer.build_geometry_payload: JSON-serileştirilebilir geometri
    payload'ı (run/branch geometrisi, branşman açısı, fitting tipi, A1-A4,
    compact bayrağı, pad/sleeve/tee/olet fitting adları).

Hesap bu modüllerde YAPILMAZ: yalnızca `ar` (analysis_results) içindeki hazır
değerler okunup etiketlenir/serileştirilir. Testler bu sınırı doğrular.
"""

import json

import pytest

from ui.ui_2d_section import build_section_svg
from ui.ui_3d_viewer import build_geometry_payload


# ---------------------------------------------------------------------------
# Ortak girişler (motor çıktısı sözleşmesiyle uyumlu)
# ---------------------------------------------------------------------------
_RUN = {
    "OD_mm": 609.6, "WT_mm": 14.3, "NPS": "24",
    "Standard": "API 5L", "Grade": "X52",
}
_BRANCH = {
    "OD_mm": 273.0, "WT_mm": 9.3, "NPS": "10",
}
_AR = {
    "wt_h_net": 12.0, "wt_b_net": 7.5,
    "t_h_mm": 6.0, "t_b_mm": 4.0,  # excess > 0 (A1/A2 şeritleri çizilir)
    "d_hole": 273.0, "d_hole_basis": "OD", "L_eff": 30.0,
    "A1": 100.0, "A2": 50.0, "A3": 20.0, "A4": 80.0,
    "A_req": 150.0, "A_avail": 250.0,
    "branch_angle_deg": 90.0,
    "is_exempt": False, "op_type": "New Construction",
    "split_tee": {},
}
_WELD = {"inner": 6.0, "outer": 6.0}
_PAD_NO = {"has_pad": False}
_PAD_YES = {"has_pad": True, "T_pad": 8.0, "D_pad": 350.0}


# ---------------------------------------------------------------------------
# ui_2d_section.build_section_svg
# ---------------------------------------------------------------------------
class TestBuildSectionSvg:
    def test_returns_svg_string_with_legend_labels(self):
        svg = build_section_svg(_RUN, _BRANCH, _AR, "WELDING TEE (Factory)",
                                _PAD_NO, _WELD, 90.0)
        assert isinstance(svg, str) and svg.startswith("<svg")
        # Legend her koşulda A1-A4 kodlarını taşır (değer sıfır olsa bile).
        for legend_label in ("A1 =", "A2 =", "A3 =", "A4 ="):
            assert legend_label in svg, f"legend label '{legend_label}' missing"

    def test_contains_dimension_labels(self):
        svg = build_section_svg(_RUN, _BRANCH, _AR, "WELDING TEE (Factory)",
                                _PAD_NO, _WELD, 90.0)
        for label in ("d_hole =", "L_eff =", "OD =", "WT_h", "WT_b"):
            assert label in svg, f"dimension label '{label}' missing"

    def test_works_with_and_without_pad(self):
        no_pad = build_section_svg(_RUN, _BRANCH, _AR, "REINFORCING PAD",
                                   _PAD_NO, _WELD, 90.0)
        with_pad = build_section_svg(_RUN, _BRANCH, _AR, "REINFORCING PAD",
                                     _PAD_YES, _WELD, 90.0)
        assert no_pad.startswith("<svg")
        assert with_pad.startswith("<svg")
        # Pad varken D_pad / T_p ölçü etiketleri çizilir.
        assert "D_pad =" in with_pad
        assert "T_p =" in with_pad

    def test_minimal_ar_dict_no_exception(self):
        # Boş/eksik ar + boş run/branch + None fitting/pad/weld -> istisna yok.
        svg = build_section_svg({}, {}, {}, None, None, None, 90.0)
        assert svg.startswith("<svg")
        # Düşük seviyeli girdiler varsayılan değerlere düşer (dimension still render).
        assert "d_hole =" in svg

    def test_uses_engine_ar_values_in_labels(self):
        ar = dict(_AR, A1=1111.0, A2=2222.0, A3=333.0, A4=4444.0)
        svg = build_section_svg(_RUN, _BRANCH, ar, "REINFORCING PAD",
                                _PAD_YES, _WELD, 90.0)
        assert "A1 = 1111 mm²" in svg
        assert "A2 = 2222 mm²" in svg
        assert "A3 = 333 mm²" in svg
        assert "A4 = 4444 mm²" in svg


# ---------------------------------------------------------------------------
# ui_3d_viewer.build_geometry_payload
# ---------------------------------------------------------------------------
class TestBuildGeometryPayload:
    def test_json_serializable(self):
        payload = build_geometry_payload(_RUN, _BRANCH, _AR, "WELDING TEE (Factory)",
                                         _PAD_NO, _WELD, 90.0, compact=True)
        encoded = json.dumps(payload)
        assert json.loads(encoded) == payload

    def test_contains_run_branch_angle_fitting_areas_compact(self):
        payload = build_geometry_payload(_RUN, _BRANCH, _AR, "WELDING TEE (Factory)",
                                         _PAD_NO, _WELD, 90.0, compact=True)
        # Run / branch geometrisi
        for pipe in ("run", "branch"):
            assert pipe in payload
            for key in ("OD", "WT", "R", "Ri"):
                assert key in payload[pipe], f"{pipe}.{key} missing"
        # Branşman açısı (payload anahtarı `angle_deg`)
        assert payload["angle_deg"] == 90.0
        assert payload["fitting_type"] == "WELDING TEE (Factory)"
        for area_key in ("A1", "A2", "A3", "A4"):
            assert area_key in payload["areas"]
        assert payload["compact"] is True

    def test_branch_angle_from_ar_used(self):
        ar = dict(_AR, branch_angle_deg=60.0)
        payload = build_geometry_payload(_RUN, _BRANCH, ar, "WELDING TEE (Factory)",
                                         _PAD_NO, _WELD, 60.0)
        assert payload["angle_deg"] == 60.0

    def test_compact_defaults_false(self):
        payload = build_geometry_payload(_RUN, _BRANCH, _AR, None,
                                         _PAD_NO, _WELD, 90.0)
        assert payload["compact"] is False
        assert payload["fitting_type"] == "FABRICATED BRANCH (Takviyesiz)"

    @pytest.mark.parametrize(
        "fitting",
        [
            "REINFORCING PAD",
            "FULL ENCIRCLEMENT SLEEVE",
            "WELDING TEE (Factory)",
            "WELDOLET",
            "SOCKOLET",
            "SPLIT TEE",
            "SADDLE",
            None,
        ],
    )
    def test_fitting_names_no_exception(self, fitting):
        payload = build_geometry_payload(_RUN, _BRANCH, _AR, fitting,
                                         _PAD_NO, _WELD, 90.0)
        json.dumps(payload)  # serileştirilebilir olmalı
        expected = fitting or "FABRICATED BRANCH (Takviyesiz)"
        assert payload["fitting_type"] == expected

    def test_sleeve_fitting_reads_split_tee_info(self):
        ar = dict(_AR, split_tee={
            "T_sleeve_mm": 12.5,
            "sleeve_length_mm": 400.0,
            "sleeve_pressure_containing": True,
        })
        payload = build_geometry_payload(_RUN, _BRANCH, ar, "FULL ENCIRCLEMENT SLEEVE",
                                         _PAD_NO, _WELD, 90.0)
        assert payload["fit"]["kind"] == "sleeve"
        assert payload["fit"]["t_sleeve"] == 12.5
        assert payload["fit"]["l_sleeve"] == 400.0
        assert payload["fit"]["pressure"] is True

    def test_pad_fitting_reads_pad_props(self):
        payload = build_geometry_payload(_RUN, _BRANCH, _AR, "REINFORCING PAD",
                                         _PAD_YES, _WELD, 90.0)
        assert payload["fit"]["kind"] == "pad"
        assert payload["fit"]["has_pad"] is True
        assert payload["fit"]["t_pad"] == 8.0
        assert payload["fit"]["r_pad"] == pytest.approx(175.0)
