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
from ui.ui_3d_viewer import build_geometry_payload, _embed_payload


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

    def test_hud_shows_fitting_specific_calculations(self):
        pad_ar = dict(_AR, P_MPa=7.0, Stress_Ratio=0.45, d_ratio=0.448, W_p=42.5,
                      overall_pass=True, sif={"ii": 1.65, "io": 1.42},
                      min_welds={"w_inner_min": 6.35})
        svg_pad = build_section_svg(_RUN, _BRANCH, pad_ar, "REINFORCING PAD",
                                    _PAD_YES, _WELD, 90.0)
        assert "UYGUN / PASS" in svg_pad
        assert "A_req=150 mm²" in svg_pad
        assert "W_p=42.5 mm" in svg_pad
        assert "weep" in svg_pad

        exempt_ar = dict(_AR, is_exempt=True, overall_pass=True)
        svg_olet = build_section_svg(_RUN, _BRANCH, exempt_ar, "WELDOLET / SOCKOLET / OLET",
                                     _PAD_NO, _WELD, 90.0)
        assert "MUAF / STANDART ÜRÜN" in svg_olet
        assert "MSS SP-97" in svg_olet

        ht_ar = dict(pad_ar, op_type="Hot Tap", overall_pass=False,
                     hot_tap={"P_safe_MPa": 4.2, "t_eff_mm": 9.8, "d_pen_mm": 2.0, "pass": False, "derating_pct": 18.0})
        svg_ht = build_section_svg(_RUN, _BRANCH, ht_ar, "SPLIT TEE",
                                   _PAD_YES, _WELD, 90.0)
        assert "YETERSİZ / KONTROL" in svg_ht
        assert "Hot Tap [FAIL]" in svg_ht
        assert "P_safe=4.20 MPa" in svg_ht

    def test_tilted_branch_45_deg_renders_cleanly(self):
        svg = build_section_svg(_RUN, _BRANCH, dict(_AR, branch_angle_deg=45.0),
                                "REINFORCING PAD", _PAD_YES, _WELD, 45.0)
        assert svg.startswith("<svg")
        assert "β = 45°" in svg
        assert "<polyline " in svg

    @pytest.mark.parametrize(
        "run,branch,pad,label",
        [
            ({"OD_mm": 168.3, "WT_mm": 7.1, "NPS": "6"}, {"OD_mm": 60.3, "WT_mm": 3.9, "NPS": "2"},
             {"has_pad": True, "T_pad": 6.0, "D_pad": 120.0}, "6x2"),
            (_RUN, _BRANCH, _PAD_YES, "24x10"),
            ({"OD_mm": 1219.2, "WT_mm": 19.1, "NPS": "48"}, {"OD_mm": 609.6, "WT_mm": 14.3, "NPS": "24"},
             {"has_pad": True, "T_pad": 16.0, "D_pad": 900.0}, "48x24"),
        ],
    )
    def test_no_overlapping_callouts_dimensions_or_legend(self, run, branch, pad, label):
        import re

        ar = dict(
            _AR,
            wt_h_net=run["WT_mm"] * 0.9,
            wt_b_net=branch["WT_mm"] * 0.9,
            t_h_mm=run["WT_mm"] * 0.45,
            t_b_mm=branch["WT_mm"] * 0.45,
            d_hole=branch["OD_mm"],
            L_eff=max(20.0, run["WT_mm"] * 2.2),
        )
        svg = build_section_svg(run, branch, ar, "REINFORCING PAD", pad, _WELD, 90.0)
        texts = [
            (float(m.group(1)), float(m.group(2)), m.group(3))
            for m in re.finditer(r'<text[^>]*x="([0-9.-]+)"[^>]*y="([0-9.-]+)"[^>]*>([^<]+)</text>', svg)
        ]

        # Right-column A1-A4 + WT_b callouts must be separated vertically >= 14 px
        right_callouts = sorted(
            y for _, y, txt in texts
            if re.match(r"^(A[1-4]|WT_b) = [0-9]", txt)
        )
        assert len(right_callouts) == 5, f"{label}: missing right callouts: {right_callouts}"
        for y0, y1 in zip(right_callouts, right_callouts[1:]):
            assert (y1 - y0) >= 14.0, f"{label}: right callouts overlap ({y0:.1f} vs {y1:.1f})"

        # d_hole and D_pad must be separated vertically >= 18 px
        y_dh = next(y for _, y, txt in texts if txt.startswith("d_hole ="))
        y_dp = next(y for _, y, txt in texts if txt.startswith("D_pad ="))
        assert abs(y_dp - y_dh) >= 18.0, f"{label}: d_hole/D_pad overlap ({y_dh:.1f} vs {y_dp:.1f})"

        # Legend items on the same row must not overlap horizontally
        leg_items = [
            (x, y, txt) for x, y, txt in texts
            if re.match(r"^A[1-4] = [a-z]", txt)
        ]
        assert len(leg_items) == 4
        by_row = {}
        for x, y, txt in leg_items:
            by_row.setdefault(round(y), []).append((x, txt))
        for row_y, items in by_row.items():
            items.sort()
            for (x0, t0), (x1, _t1) in zip(items, items[1:]):
                est_end = x0 + len(t0) * 5.2
                assert x1 >= est_end, f"{label}: legend overlap at row y={row_y}: {t0!r} ends ~{est_end:.1f} > {x1:.1f}"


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

    def test_payload_includes_calc_hud_and_fixed_3d_geometry(self):
        ar = dict(_AR, P_MPa=6.8, Stress_Ratio=0.52, d_ratio=0.45, overall_pass=True,
                  sif={"ii": 1.8, "io": 1.5}, min_welds={"w_inner_min": 6.4, "w_outer_min": 6.4, "t_c_min": 4.5},
                  hot_tap={"P_safe_MPa": 7.5, "t_eff_mm": 10.0, "d_pen_mm": 2.0, "pass": True, "derating_pct": 12.0})
        payload = build_geometry_payload(_RUN, _BRANCH, ar, "SPLIT TEE", _PAD_YES, _WELD, 90.0)
        assert payload["calc"]["overall_pass"] is True
        assert payload["calc"]["stress_ratio"] == pytest.approx(0.52)
        assert payload["calc"]["sif"]["ii"] == pytest.approx(1.8)
        assert payload["calc"]["hot_tap"]["P_safe_MPa"] == pytest.approx(7.5)
        html = _embed_payload(payload)
        assert "calcHud" in html
        assert "ptOnBoss" in html
        assert "Math.PI/2 + a0" in html
        assert "shadeQuad" in html
        assert "addBranchFlange" in html
        assert "addWeldRings" in html
        assert "branchSBot" in html
        assert "sTopBranch" in html
        assert "overlaps(" in html
        assert "!isSleeveOrSaddle" in html
        assert "tSectionA4" in html

    def test_2d_and_3d_support_engine_hot_tap_keys_and_sleeve_labels(self):
        ar = dict(
            _AR,
            op_type="Hot Tap",
            hot_tap={
                "P_safe_MPa": 6.4,
                "t_effective_mm": 11.2,
                "d_penetration_mm": 3.1,
                "pass": True,
                "derating_ratio": 1.08,
            },
            split_tee={
                "T_sleeve_mm": 8.0,
                "sleeve_length_mm": 400.0,
                "sleeve_pressure_containing": True,
            },
        )
        payload = build_geometry_payload(_RUN, _BRANCH, ar, "SPLIT TEE", _PAD_YES, _WELD, 90.0)
        assert payload["calc"]["hot_tap"]["t_eff_mm"] == pytest.approx(11.2)
        assert payload["calc"]["hot_tap"]["d_pen_mm"] == pytest.approx(3.1)
        assert payload["calc"]["hot_tap"]["derating_pct"] == pytest.approx(108.0)

        svg = build_section_svg(
            _RUN, _BRANCH, ar, fitting_type="SPLIT TEE",
            pad_props=_PAD_YES, weld_legs=_WELD, branch_angle_deg=90.0,
        )
        assert "t_eff=11.20 mm" in svg
        assert "d_pen=3.1 mm" in svg
        assert "P_safe/P_op=%108.0" in svg
        assert "T_s = 8.0 mm" in svg
        assert "T_p =" not in svg

    def test_2d_and_3d_hot_tap_pass_none_renders_na_and_conditional_angle_badge(self):
        ar_na = dict(
            _AR,
            op_type="Hot Tap",
            branch_angle_warning="INDIVIDUAL_STUDY_REQUIRED",
            overall_pass=True,
            hot_tap={
                "P_safe_MPa": 6.4,
                "t_effective_mm": 11.2,
                "d_penetration_mm": 3.1,
                "pass": None,
                "derating_ratio": 1.08,
            },
        )
        svg = build_section_svg(
            _RUN, _BRANCH, ar_na, fitting_type="SPLIT TEE",
            pad_props=_PAD_YES, weld_legs=_WELD, branch_angle_deg=60.0,
        )
        assert "API RP 2201 Hot Tap [N/A]" in svg
        assert "API RP 2201 Hot Tap [PASS]" not in svg
        assert "KOŞULLU (β&lt;85°)" in svg

        payload = build_geometry_payload(_RUN, _BRANCH, ar_na, "SPLIT TEE", _PAD_YES, _WELD, 60.0)
        assert payload["calc"]["branch_angle_warning"] == "INDIVIDUAL_STUDY_REQUIRED"
        html = _embed_payload(payload)
        assert "C.hot_tap.pass === true ? 'PASS'" in html
        assert "KOŞULLU (β<85°)" in html
