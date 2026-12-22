"""
ASME B31.8 Pipeline Designer — Adım Adım arayüz modu (`steps`).

Dört ekran: Koşullar, Borular, Bağlantı, Sonuç. Her ekranda tek konu ve tek ana düğme vardır;
kesit çizimi sağda sabit kalır. Güvenliği etkileyen alanlar boş başlar, kullanıcı seçer.

Mühendislik hesabı burada YAPILMAZ: tüm değerler motordan okunur.
"""

import base64
import io
import math
from html import escape
from typing import Any, Callable, Dict, List, Optional, Tuple

import streamlit as st

import engine
import fitting_database as db
from engine import (
    FittingMaterials,
    InputValidator,
    _evaluate_selected_fitting_against_recommendations,
    compare_pipe_fitting_materials,
    convert_pressure_to_mpa,
)
from i18n import get_language, t
from ui.ui_2d_section import build_section_svg
from ui.ui_3d_viewer import render_branch_3d
from ui.ui_analysis import _cached_fitting_dimensions, get_fitting_form_spec
from ui.ui_decision_matrix import create_decision_matrix_figure
from ui.ui_modes import (
    _FITTING_OPTIONS,
    _SHARED_INPUT_KEYS,
    _render_detail_tabs,
    _render_report_panel,
    _render_top_popovers,
    _sync_state,
    compute_live_studio_preview,
    evaluate_sour_result,
)
from ui.ui_utils import fitting_asset_path, get_wt_options, parse_wt
from units import (
    UnitSystem,
    length_in_to_mm,
    length_mm_to_in,
    pressure_from_mpa,
    pressure_to_mpa,
    temp_c_to_f,
    temp_f_to_c,
)

_PFX = "sf_"  # form alanlarının session_state öneki
_MANUAL = "Manuel/Diğer"

# Klasik modun hazır değerleri kullanıcı seçimi sayılmaz: bu alanlar boş başlar.
_MUST_CHOOSE = {
    "tech_p_val", "tech_p_val_imperial", "tech_design_temp_metric", "tech_design_temp_imperial",
    "tech_location", "tech_facility", "tech_is_sour", "tech_hot_flow", "tech_hot_dpen",
    "rg", "rn", "rws", "r_seam", "bg", "bn", "bws", "b_seam",
}
_DEFAULTS = {
    "tech_op_type": "New Construction", "tech_p_unit": "Barg",
    "tech_ca_metric": 1.5, "tech_ca_imperial": 0.06,
    "tech_mill_tol": 12.5, "tech_thickness_basis": "nominal", "tech_branch_angle": 90.0,
    "tech_hot_fluid": "gas", "d_hole_type": "ID", "tech_custom_f": False, "tech_custom_t": False,
}
_FIT_TEXT = {
    "REINFORCING PAD": "fit_pad",
    "WELDOLET / SOCKOLET / OLET": "fit_olet",
    "SOCKOLET (Socket-Weld, ≤ NPS 2)": "fit_sockolet",
    "WELDING TEE (Factory)": "fit_tee",
    "SPLIT TEE": "fit_split",
    "FULL ENCIRCLEMENT SLEEVE": "fit_sleeve",
    "SADDLE (Half-Sleeve)": "fit_saddle",
    "FABRICATED BRANCH (Takviyesiz)": "fit_fabricated",
}


def _t(key: str, **fmt: Any) -> str:
    return t(f"steps.{key}", **fmt)


def _get(key: str, default: Any = None) -> Any:
    return st.session_state.get(_PFX + key, default)


def _put(key: str, value: Any) -> None:
    st.session_state[_PFX + key] = value


# ---------------------------------------------------------------------------
# Form durumu: ekranda olmayan alanları korur, diğer modlarla değer paylaşır
# ---------------------------------------------------------------------------
def _is_shared(key: str) -> bool:
    return key in _SHARED_INPUT_KEYS or key.startswith("tech_")


def _load_shared_inputs() -> None:
    """Diğer modlarda veya kayıtlı dosyada değişen değerleri forma alır."""
    ss = st.session_state
    written = {} if ss.get("_loaded_notice") else ss.get("_steps_written")
    first_visit = written is None
    written = written or {}
    untouched = first_visit and ss.get("analysis_results") is None and ss.get("dm_results") is None
    changed = False
    for key in [k for k in list(ss.keys()) if isinstance(k, str) and _is_shared(k)]:
        value = ss[key]
        if key in written and written[key] == value:
            continue
        if untouched and key in _MUST_CHOOSE:
            written[key] = value
            continue
        _put(key, value)
        written[key] = value
        changed = True
    if first_visit and not untouched and ss.get("selected_fitting") in _FITTING_OPTIONS:
        _put("fitting", ss.selected_fitting)
    ss["_steps_written"] = written
    if changed and not first_visit:
        ss.steps_page = 1
    for key, value in _DEFAULTS.items():
        ss.setdefault(_PFX + key, value)
    for key in list(ss.keys()):
        if isinstance(key, str) and key.startswith(_PFX):
            ss[key] = ss[key]


def _store_shared_inputs() -> None:
    """Dolu alanları diğer modların anahtarlarına yazar; boş alanları oradan kaldırır."""
    ss = st.session_state
    written = {}
    for key in list(ss.keys()):
        if not (isinstance(key, str) and key.startswith(_PFX) and _is_shared(key[len(_PFX):])):
            continue
        shared, value = key[len(_PFX):], ss[key]
        if value is None:
            if shared in ss:
                del ss[shared]
            continue
        ss[shared] = written[shared] = value
    ss["_steps_written"] = written


def _convert_units(us: UnitSystem) -> None:
    """Birim sistemi değişince girilmiş değerleri yeni birime çevirir."""
    to_metric = us.is_metric
    pairs = [
        ("tech_design_temp_metric", "tech_design_temp_imperial", temp_c_to_f, temp_f_to_c, 1),
        ("tech_ca_metric", "tech_ca_imperial", length_mm_to_in, length_in_to_mm, 3),
    ]
    if st.session_state.get("_steps_units", us.system) == us.system:
        st.session_state["_steps_units"] = us.system
        return
    st.session_state["_steps_units"] = us.system
    for metric, imperial, fwd, back, digits in pairs:
        src, dst, fn = (imperial, metric, back) if to_metric else (metric, imperial, fwd)
        if _get(src) is not None:
            _put(dst, round(fn(_get(src)), digits))
    if to_metric and _get("tech_p_val_imperial") is not None:
        _put("tech_p_val", round(pressure_to_mpa(_get("tech_p_val_imperial"), "PSI") * 10, 2))
        _put("tech_p_unit", "Barg")
    elif not to_metric and _get("tech_p_val") is not None:
        mpa = convert_pressure_to_mpa(_get("tech_p_val"), _get("tech_p_unit"))
        _put("tech_p_val_imperial", round(pressure_from_mpa(mpa, "PSI"), 1))
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith(_PFX + "dim_") and key.endswith("_mm" if not to_metric else "_in"):
            value = st.session_state[key]
            if value is not None:
                other = key[:-2] + ("mm" if to_metric else "in")
                st.session_state[other] = round(length_in_to_mm(value) if to_metric else length_mm_to_in(value), 3)


# ---------------------------------------------------------------------------
# Değerlerin okunması
# ---------------------------------------------------------------------------
def _pipe_data(pfx: str, us: UnitSystem) -> Optional[Dict[str, Any]]:
    """Boru tamamlanmışsa motorun beklediği sözlüğü, değilse None döndürür."""
    std, grade, seam = _get(f"{pfx}s"), _get(f"{pfx}g"), _get(f"{pfx}_seam")
    if not (std and grade and seam):
        return None
    if _get("manual"):
        od, wt = _get(f"dim_{pfx}od_{_unit(us)}"), _get(f"dim_{pfx}wt_{_unit(us)}")
        if not od or not wt:
            return None
        od, wt = _to_mm(od, us), _to_mm(wt, us)
        nps = f"Manuel {od:.1f}mm"
    else:
        nps, wt_text = _get(f"{pfx}n"), _get(f"{pfx}ws")
        if not nps or not wt_text:
            return None
        od, wt = db.NPS_OD_MM.get(nps, 0), parse_wt(wt_text)
    smys = _get(_smys_key(pfx, std, grade, us))
    return {
        "OD_mm": od, "WT_mm": wt,
        "SMYS_MPa": _from_stress(smys, us) if smys else float(db.PIPE_MATERIALS_BY_STANDARD[std][grade]),
        "Grade": grade, "Standard": std, "NPS": nps,
        "seam_type": seam, "E": engine.get_joint_factor(seam),
    }


def _unit(us: UnitSystem) -> str:
    return us.LENGTH_UNIT[us.system]


def _to_mm(value: float, us: UnitSystem) -> float:
    return value if us.is_metric else length_in_to_mm(value)


def _from_stress(value: float, us: UnitSystem) -> float:
    return value if us.is_metric else pressure_to_mpa(value, "PSI")


def _smys_key(pfx: str, std: str, grade: str, us: UnitSystem) -> str:
    return f"smys_{pfx}_{std}_{grade}_{us.system}"


def _tech_values(us: UnitSystem) -> Dict[str, Any]:
    temp = _get(f"tech_design_temp_{us.system}")
    ca = _get(f"tech_ca_{us.system}")
    if not us.is_metric:
        temp = None if temp is None else temp_f_to_c(temp)
        ca = None if ca is None else length_in_to_mm(ca)
    location, facility = _get("tech_location"), _get("tech_facility")
    F = _get("tech_f_value") if _get("tech_custom_f") else None
    if F is None and location and facility:
        F = engine.evaluate_design_factor(location, facility)[0]
    T_factor = _get("tech_t_value") if _get("tech_custom_t") else None
    if T_factor is None and temp is not None:
        T_factor = engine.get_temperature_derating_factor(temp)[0]
    hot = _get("tech_op_type") == "Hot Tap"
    return {
        "design_temp": temp, "op_type": _get("tech_op_type"),
        "P_val": _get("tech_p_val" if us.is_metric else "tech_p_val_imperial"),
        "P_unit": _get("tech_p_unit") if us.is_metric else "PSI",
        "F": F, "E": 1.0, "T_factor": T_factor, "CA_mm": ca,
        "mill_tol_percent": _get("tech_mill_tol"), "thickness_basis": _get("tech_thickness_basis"),
        "branch_angle_deg": _get("tech_branch_angle"), "is_sour_service": bool(_get("tech_is_sour")),
        "facility_type": facility, "seam_type": _get("r_seam") or "Seamless (SMLS)",
        "location_class": location,
        "hot_tap_flow_ms": _get("tech_hot_flow") if hot else None,
        "hot_tap_fluid": _get("tech_hot_fluid") if hot else "gas",
        "hot_tap_d_pen_mm": (_get("tech_hot_dpen") if hot else 2.0),
        "sleeve_pressure_containing": _get("sleeve") != "takviye",
    }


def _missing_conditions(us: UnitSystem) -> List[str]:
    """1. ekranda boş kalan zorunlu alanlar (form anahtarı listesi)."""
    keys = [
        "tech_p_val" if us.is_metric else "tech_p_val_imperial", f"tech_design_temp_{us.system}",
        "tech_location", "tech_facility", f"tech_ca_{us.system}", "tech_is_sour",
        "tech_branch_angle", "tech_mill_tol",
    ]
    if _get("tech_is_sour"):
        keys.append("h2s_ppm")
    if _get("tech_op_type") == "Hot Tap":
        keys += ["tech_hot_flow", "tech_hot_dpen"]
    return [k for k in keys if _get(k) is None or (k == "h2s_ppm" and not _get(k))]


def _missing_pipes(us: UnitSystem) -> List[str]:
    keys = []
    for pfx in ("r", "b"):
        size = [f"dim_{pfx}od_{_unit(us)}", f"dim_{pfx}wt_{_unit(us)}"] if _get("manual") else [f"{pfx}n", f"{pfx}ws"]
        keys += [f"{pfx}g", *size, f"{pfx}_seam"]
    return [k for k in keys if not _get(k)]


_LABELS = {
    "tech_p_val": "pressure", "tech_p_val_imperial": "pressure", "tech_design_temp_metric": "temp",
    "tech_design_temp_imperial": "temp", "tech_location": "location", "tech_facility": "facility",
    "tech_ca_metric": "ca", "tech_ca_imperial": "ca", "tech_is_sour": "sour", "h2s_ppm": "h2s",
    "tech_hot_flow": "flow", "tech_hot_dpen": "dpen", "tech_branch_angle": "angle", "tech_mill_tol": "mill_tol",
    "fitting": "fitting", "sleeve": "sleeve",
}


def _label(key: str) -> str:
    if key in _LABELS:
        return _t(_LABELS[key])
    if key.startswith("dim_"):
        key = key[len("dim_"):].rsplit("_", 1)[0]
    pipe, field = _t("run") if key[0] == "r" else _t("branch"), key[1:]
    names = {"g": "grade", "n": "size", "ws": "wall", "_seam": "seam", "od": "od", "wt": "wall"}
    return f"{pipe}: {_t(names[field])}"


def _required(key: str, missing: List[str]) -> None:
    """Kullanıcı ilerlemeyi denediyse boş alanın altında uyarır."""
    if key in missing and st.session_state.get("steps_errors"):
        st.markdown(f":red[**{_t('required')}**]")


# ---------------------------------------------------------------------------
# Kesit çizimi (şematik): tema rengini `currentColor` ile alır
# ---------------------------------------------------------------------------
def section_svg(run, branch, us: UnitSystem, pad=None, sleeve: bool = False, angle: float = 90.0) -> str:
    """Çaplar ölçekli, et kalınlıkları iki kat büyütülmüş basit boyuna kesit."""
    known = bool(run)
    od_r = float((run or {}).get("OD_mm") or 609.6)
    wt_r = float((run or {}).get("WT_mm") or 12.7)
    od_b = float((branch or {}).get("OD_mm") or od_r * 0.53)
    wt_b = float((branch or {}).get("WT_mm") or 9.5)
    pad_d, pad_t = (float(pad.get("D_pad") or 0), float(pad.get("T_pad") or 0)) if pad else (0.0, 0.0)
    s = min(250.0 / od_r, 360.0 / max(od_b, pad_d, 1.0))
    cx, top = 240.0, 170.0
    dia, wall = od_r * s, max(2 * wt_r * s, 3.0)
    half, wall_b = od_b * s / 2, max(2 * wt_b * s, 3.0)
    bottom = top + dia
    steel = 'fill="currentColor" fill-opacity="0.28" stroke="currentColor" stroke-opacity="0.75"'
    amber = 'fill="#E39A1D" stroke="#8A5A06"'
    skew = f'transform="translate({cx} {top}) skewX({angle - 90:.1f}) translate({-cx} {-top})"' if angle < 90 else ""

    def rect(x, y, w, h, style):
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" {style}/>'

    def text(x, y, value, anchor="middle"):
        return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="currentColor" font-size="15">{escape(value)}</text>'

    parts = [
        rect(6, top, cx - half + wall_b - 6, wall, steel),
        rect(cx + half - wall_b, top, 474 - cx - half + wall_b, wall, steel),
        rect(6, bottom - wall, 468, wall, steel),
        f"<g {skew}>",
        rect(cx - half, 50, wall_b, top - 50, steel),
        rect(cx + half - wall_b, 50, wall_b, top - 50, steel),
        "</g>",
    ]
    if pad_d > 0 and pad_t > 0:
        thick, reach = max(2 * pad_t * s, 3.0), pad_d * s / 2
        if reach > half:
            parts += [
                rect(cx - reach, top - thick, reach - half, thick, amber),
                rect(cx + half, top - thick, reach - half, thick, amber),
            ]
        if sleeve:
            parts.append(rect(cx - reach, bottom, 2 * reach, thick, amber))
        y = top + wall + 26
        parts += [
            f'<path d="M{cx - reach:.1f} {y - 8:.1f}v16M{cx + reach:.1f} {y - 8:.1f}v16M{cx - reach:.1f} {y:.1f}H{cx + reach:.1f}" '
            'stroke="#C27C0E" stroke-width="1.5" fill="none"/>',
            text(cx, y + 22, f"{_t('draw_sleeve' if sleeve else 'draw_pad')} {us.fmt_length(pad_d)} × {us.fmt_length(pad_t)}"),
        ]
    branch_name, run_name = _t("branch"), _t("run")
    if branch:
        branch_name += f" Ø {us.fmt_length(od_b)} × {us.fmt_length(wt_b, 2)}"
    if known:
        run_name += f" Ø {us.fmt_length(od_r)} × {us.fmt_length(wt_r, 2)}"
    parts += [text(cx, 30, branch_name), text(cx, bottom - wall - 16, run_name)]
    opacity = 1 if known else 0.55
    return (
        f'<svg viewBox="0 0 480 {bottom + 24:.0f}" role="img" aria-label="{escape(_t("drawing"))}" '
        f'style="width:100%;max-height:420px;opacity:{opacity};font-family:inherit">{"".join(parts)}</svg>'
    )


def _area_bar(ar: Dict[str, Any], us: UnitSystem) -> str:
    """Mevcut alan bileşenlerini gerekli alan çizgisiyle birlikte gösterir."""
    need = float(ar.get("A_req") or 0)
    parts = [
        (_t("run"), float(ar.get("A1") or 0), "#7F95B3"),
        (_t("bar_branch_weld"), float(ar.get("A2") or 0) + float(ar.get("A3") or 0), "#4A6488"),
        (_t("bar_reinforcement"), float(ar.get("A4") or 0), "#E39A1D"),
    ]
    have = sum(p[1] for p in parts)
    scale = 100.0 / (max(need, have, 1.0) * 1.08)
    segments = "".join(f'<div style="width:{v * scale:.2f}%;background:{c}"></div>' for _, v, c in parts)
    if have < need:
        segments += f'<div class="steps-gap" style="width:{(need - have) * scale:.2f}%"></div>'
    legend = "".join(f'<span><i style="background:{c}"></i>{escape(n)}</span>' for n, v, c in parts if v > 0)
    if have < need:
        legend += f'<span><i class="steps-gap"></i>{escape(_t("bar_missing", v=us.fmt_area(need - have)))}</span>'
    return (
        f'<div class="steps-area"><b>{escape(_t("area_title"))}</b>'
        f'<span>{escape(_t("area_numbers", have=us.fmt_area(have), need=us.fmt_area(need)))}</span></div>'
        f'<div class="steps-bar">{segments}<u style="left:{need * scale:.2f}%"></u></div>'
        f'<div class="steps-legend">{legend}</div>'
    )


# ---------------------------------------------------------------------------
# Karar ve öneri
# ---------------------------------------------------------------------------
def verdict(ar: Dict[str, Any], sour_ok: bool = True) -> str:
    """'pass' | 'conditional' | 'fail'. Ekşi servis motorun overall_pass'ına dahil değildir."""
    if ar.get("overall_pass") is False or not sour_ok:
        return "fail"
    if ar.get("branch_angle_warning") or ar.get("status") == "WARNING":
        return "conditional"
    return "pass"


def propose_pad_fix(ar: Dict[str, Any], analyse: Callable[[Dict[str, Any]], Optional[Dict[str, Any]]], us: UnitSystem):
    """Eksik alanı kapatan ped ölçüsünü motorla doğrulayıp döndürür; çözüm yoksa None."""
    if ar.get("pad_prohibited"):
        return None
    auto = ar.get("auto_pad") or {}
    if not (ar.get("Need_Reinf") and auto.get("needed")):
        return None

    def up(mm: float) -> float:
        return float(math.ceil(mm)) if us.is_metric else length_in_to_mm(math.ceil(length_mm_to_in(mm) * 100) / 100)

    candidates = []
    if not auto.get("exceeds_zone"):
        candidates.append({"has_pad": True, "T_pad": up(auto["T_pad_min"]), "D_pad": up(auto["D_pad_min"])})
    # Kalınlık yetersiz veya dış kaynak zon dışına düştüyse: maksimum zon genişliğinde (2·d_opening) gereken T_pad dene
    d_open = float(ar.get("d_opening") or ar.get("d_hole") or 0.0)
    max_wp = float(auto.get("max_eff_Wp") or 0.0)
    f_slv = max(0.1, float(ar.get("f_sleeve") or 1.0))
    if d_open > 0.0 and max_wp > 0.0:
        inner_a = 0.0
        comps = (ar.get("area_details") or {}).get("components") or []
        for comp in comps:
            if comp.get("code") == "A3":
                # Muhafazakâr: dış kaynak zon dışına düşebileceği için mevcut T_pad için yalnız eksik + A4/A3 payını ekle
                break
        need_from_pad = max(0.0, float(ar.get("A_req") or 0.0) - float(ar.get("A1") or 0.0) - float(ar.get("A2") or 0.0))
        t_needed = need_from_pad / (2.0 * max_wp * f_slv)
        d_floor = float(math.floor(2.0 * d_open)) if us.is_metric else length_in_to_mm(math.floor(length_mm_to_in(2.0 * d_open) * 100) / 100)
        l_max = float(ar.get("L1") or 0.0)
        if l_max <= 0.0 or t_needed <= l_max:
            candidates.append({"has_pad": True, "T_pad": up(t_needed), "D_pad": d_floor})
        if l_max > 0.0 and math.ceil(t_needed) <= l_max:
            candidates.append({"has_pad": True, "T_pad": up(t_needed) + (1.0 if us.is_metric else 0.0), "D_pad": d_floor})

    for pad in candidates:
        if pad["T_pad"] > 0 and pad["D_pad"] > 0:
            result = analyse(pad)
            if result and result.get("overall_pass"):
                return pad
    return None


def _checks(ar: Dict[str, Any], us: UnitSystem) -> List[Tuple[str, str, bool]]:
    """Kararı belirleyen kontroller: (ad, değer, geçti mi)."""
    def wall(key):
        return _t("have_need", have=us.fmt_length(ar[f"wt_{key}_net"], 2), need=us.fmt_length(ar[f"t_{key}_mm"], 2))

    rows = [
        (_t("chk_run"), wall("h"), bool(ar.get("pressure_adequate_h", True))),
        (_t("chk_branch"), wall("b"), bool(ar.get("pressure_adequate_b", True))),
    ]
    if ar.get("is_exempt"):
        rows.append((_t("area_title"), _t("exempt"), True))
    else:
        rows.append((
            _t("area_title"),
            _t("have_need", have=us.fmt_area(ar["A_avail"]), need=us.fmt_area(ar["A_req"])),
            not ar.get("Need_Reinf"),
        ))
    stress = ar.get("combined_stress") or {}
    if stress:
        rows.append((
            _t("chk_stress"),
            _t("value_limit", value=us.fmt_stress(stress["von_mises_mpa"]), limit=us.fmt_stress(stress["allowable_mpa"])),
            bool(stress.get("pass", True)),
        ))
    hot = ar.get("hot_tap") or {}
    if hot:
        rows.append((
            _t("chk_hot_tap"),
            _t("value_limit", value=us.fmt_pressure(ar["P_MPa"]), limit=us.fmt_pressure(float(hot.get("P_safe_MPa") or 0))),
            hot.get("pass") is not False,
        ))
    split = ar.get("split_tee") or {}
    if split:
        rows.append((_t("chk_sleeve"), us.fmt_length(float(split.get("T_sleeve_mm") or 0)), bool(split.get("thickness_pass", True))))
    if ar.get("pad_prohibited"):
        rows.append(("Para 831.4.2(a)", "Lokal ped/eyer yasak", False))
    if ar.get("pad_exceeds_half_circ"):
        rows.append(("Para 831.4.2(h)", "Pad > π·D/2", False))
    if ar.get("hot_tap_factory_tee_prohibited"):
        rows.append(("Hot Tap", "Fabrika Tee yasak", False))
    if ar.get("olet_weak_material"):
        rows.append(("Para 831.4.2(k)(2)", "Olet SMYS < Ana Hat", False))
    rows.append((
        _t("angle"), _t("angle_limit", v=f"{float(ar.get('branch_angle_deg') or 90):.0f}"),
        ar.get("branch_angle_warning") != "CRITICAL_FEA_REQUIRED",
    ))
    return sorted(rows, key=lambda r: r[2])


# ---------------------------------------------------------------------------
# Ekranlar
# ---------------------------------------------------------------------------
def _page_conditions(us: UnitSystem, missing: List[str]) -> None:
    st.markdown(f"## {_t('q_conditions')}")
    st.caption(_t("q_conditions_sub"))
    choose = _t("choose")

    c1, c2 = st.columns(2)
    with c1:
        st.radio(
            _t("op_type"), ["New Construction", "Hot Tap"], horizontal=True, key=_PFX + "tech_op_type",
            format_func=lambda v: _t("op_new") if v == "New Construction" else _t("op_hot"),
        )
    with c2:
        if us.is_metric:
            p1, p2 = st.columns([2, 1.2])
            p1.number_input(_t("pressure"), value=None, min_value=0.0, step=1.0, key=_PFX + "tech_p_val", placeholder=_t("enter"))
            p2.selectbox(_t("unit"), ["Barg", "MPa", "PSI", "Bara"], key=_PFX + "tech_p_unit")
        else:
            st.number_input(f"{_t('pressure')} (psi-g)", value=None, min_value=0.0, step=10.0, key=_PFX + "tech_p_val_imperial", placeholder=_t("enter"))
        _required("tech_p_val" if us.is_metric else "tech_p_val_imperial", missing)

    tech = _tech_values(us)
    c1, c2 = st.columns(2)
    with c1:
        st.selectbox(_t("location"), list(engine.LOCATION_CLASSES), index=None, key=_PFX + "tech_location", placeholder=choose)
        _required("tech_location", missing)
        if tech["F"] is not None:
            st.caption(_t("f_value", v=f"{tech['F']:.2f}"))
    with c2:
        st.number_input(f"{_t('temp')} ({us.TEMP_UNIT[us.system]})", value=None, step=5.0, key=f"{_PFX}tech_design_temp_{us.system}", placeholder=_t("enter"))
        _required(f"tech_design_temp_{us.system}", missing)
        if tech["T_factor"] is not None:
            st.caption(_t("t_value", v=f"{tech['T_factor']:.3f}"))

    c1, c2, c3 = st.columns([1.3, 0.8, 1])
    with c1:
        st.selectbox(_t("facility"), list(engine.FACILITY_TYPES), index=None, key=_PFX + "tech_facility", placeholder=choose)
        _required("tech_facility", missing)
    with c2:
        st.number_input(f"{_t('ca')} ({_unit(us)})", min_value=0.0, step=0.1 if us.is_metric else 0.01, key=f"{_PFX}tech_ca_{us.system}")
        _required(f"tech_ca_{us.system}", missing)
    with c3:
        st.radio(_t("sour"), [False, True], index=None, horizontal=True, key=_PFX + "tech_is_sour", format_func=lambda v: _t("yes") if v else _t("no"))
        _required("tech_is_sour", missing)
        if _get("tech_is_sour"):
            st.number_input(_t("h2s"), value=None, min_value=0.0, step=1.0, key=_PFX + "h2s_ppm", placeholder=_t("enter"))
            _required("h2s_ppm", missing)

    if _get("tech_op_type") == "Hot Tap":
        with st.container(border=True):
            st.markdown(f"**{_t('hot_title')}**")
            h1, h2, h3 = st.columns(3)
            h1.selectbox(_t("fluid"), ["gas", "liquid"], key=_PFX + "tech_hot_fluid", format_func=lambda v: _t("fluid_gas") if v == "gas" else _t("fluid_liquid"))
            with h2:
                st.number_input(f"{_t('flow')} (m/s)", value=None, min_value=0.0, step=0.5, key=_PFX + "tech_hot_flow", placeholder=_t("enter"))
                _required("tech_hot_flow", missing)
                st.caption(_t("flow_gas") if _get("tech_hot_fluid") == "gas" else _t("flow_liquid"))
            with h3:
                st.number_input(f"{_t('dpen')} (mm)", value=None, min_value=0.0, max_value=8.0, step=0.5, key=_PFX + "tech_hot_dpen", placeholder=_t("enter"))
                _required("tech_hot_dpen", missing)
                st.caption(_t("dpen_hint"))

    with st.expander(_t("assumptions")):
        a1, a2 = st.columns(2)
        a1.number_input(_t("angle"), min_value=30.0, max_value=90.0, step=5.0, key=_PFX + "tech_branch_angle")
        a2.number_input(_t("mill_tol"), min_value=0.0, max_value=25.0, step=0.5, key=_PFX + "tech_mill_tol")
        a1.selectbox(_t("basis"), ["nominal", "minimum"], key=_PFX + "tech_thickness_basis", format_func=lambda v: _t(f"basis_{v}") if v in ("nominal", "minimum") else v)
        a2.selectbox(_t("hole"), ["ID", "OD"], key=_PFX + "d_hole_type", format_func=lambda v: _t("hole_id") if v == "ID" else _t("hole_od"))
        if a1.checkbox(_t("custom_f"), key=_PFX + "tech_custom_f"):
            st.session_state.setdefault(_PFX + "tech_f_value", 0.72)
            a1.selectbox("F", [0.80, 0.72, 0.60, 0.50, 0.40], key=_PFX + "tech_f_value")
            if tech["location_class"] and tech["facility_type"]:
                auto_F = engine.evaluate_design_factor(tech["location_class"], tech["facility_type"])[0]
                if _get("tech_f_value") > auto_F:
                    a1.warning(_t("custom_f_high", v=f"{auto_F:.2f}"))
        if a2.checkbox(_t("custom_t"), key=_PFX + "tech_custom_t"):
            st.session_state.setdefault(_PFX + "tech_t_value", 1.0)
            a2.number_input("T", min_value=0.01, max_value=1.0, step=0.01, key=_PFX + "tech_t_value")
    st.caption(_t(
        "assumptions_now", tol=_get("tech_mill_tol"), angle=_get("tech_branch_angle"),
        basis=_t("basis_nominal") if _get("tech_thickness_basis") == "nominal" else _t("basis_minimum"),
        hole=_t("hole_id") if _get("d_hole_type") == "ID" else _t("hole_od"),
    ))


def _pipe_column(pfx: str, title: str, us: UnitSystem, missing: List[str], preview: Optional[Dict[str, Any]]) -> None:
    choose = _t("choose")
    st.markdown(f"#### {title}")
    standards = list(db.PIPE_MATERIALS_BY_STANDARD)
    if _get(f"{pfx}s") not in standards:
        _put(f"{pfx}s", standards[0])
    c1, c2 = st.columns([1.2, 1])
    std = c1.selectbox(_t("standard"), standards, key=f"{_PFX}{pfx}s")
    grades = list(db.PIPE_MATERIALS_BY_STANDARD[std])
    if _get(f"{pfx}g") not in grades:
        _put(f"{pfx}g", None)
    with c2:
        grade = st.selectbox(_t("grade"), grades, index=None, key=f"{_PFX}{pfx}g", placeholder=choose)
        _required(f"{pfx}g", missing)

    if _get("manual"):
        for field, name, step in (("od", "od", 1.0), ("wt", "wall", 0.1)):
            key = f"dim_{pfx}{field}_{_unit(us)}"
            st.number_input(f"{_t(name)} ({_unit(us)})", value=None, min_value=0.0, step=step if us.is_metric else step / 10, key=_PFX + key, placeholder=_t("enter"))
            _required(key, missing)
    else:
        sizes = [n for n in db.get_sorted_nps_list() if n in db.PIPE_SCHEDULES]
        if _get(f"{pfx}n") not in sizes:
            _put(f"{pfx}n", None)
        nps = st.selectbox(_t("size"), sizes, index=None, key=f"{_PFX}{pfx}n", placeholder=choose, format_func=lambda n: f"NPS {n}")
        _required(f"{pfx}n", missing)
        walls = get_wt_options(nps, db.PIPE_SCHEDULES) if nps else []
        if _get(f"{pfx}ws") not in walls:
            _put(f"{pfx}ws", None)
        st.selectbox(_t("wall"), walls, index=None, key=f"{_PFX}{pfx}ws", placeholder=choose if nps else _t("size_first"), disabled=not nps)
        if nps:
            _required(f"{pfx}ws", missing)
    if preview:
        side = "h" if pfx == "r" else "b"
        ok = bool(preview.get(f"pressure_adequate_{side}", True))
        numbers = _t("net_need", net=us.fmt_length(preview[f"wt_{side}_net"], 2), need=us.fmt_length(preview[f"t_{side}_mm"], 2))
        st.markdown(f":green[✓ {numbers}]" if ok else f":red[**✕ {numbers}: {_t('insufficient')}**]")

    st.selectbox(_t("seam"), list(engine.JOINT_FACTORS), index=None, key=f"{_PFX}{pfx}_seam", placeholder=choose)
    _required(f"{pfx}_seam", missing)
    if grade:
        catalog = float(db.PIPE_MATERIALS_BY_STANDARD[std][grade])
        key = _smys_key(pfx, std, grade, us)
        with st.popover(_t("smys_button", v=us.fmt_stress(_from_stress(_get(key), us) if _get(key) else catalog, 0))):
            st.session_state.setdefault(_PFX + key, us.pressure(catalog))
            st.number_input(f"SMYS ({us.PRESSURE_UNIT[us.system]})", min_value=us.pressure(50.0), max_value=us.pressure(1200.0), step=5.0 if us.is_metric else 500.0, key=_PFX + key)
            st.caption(_t("smys_help", v=us.fmt_stress(catalog, 0)))


def _page_pipes(us: UnitSystem, missing: List[str], preview: Optional[Dict[str, Any]]) -> None:
    st.markdown(f"## {_t('q_pipes')}")
    st.caption(_t("q_pipes_sub"))
    left, right = st.columns(2, gap="medium")
    with left:
        _pipe_column("r", _t("run"), us, missing, preview)
    with right:
        _pipe_column("b", _t("branch"), us, missing, preview)
    st.checkbox(_t("manual"), key=_PFX + "manual")


@st.cache_data(show_spinner=False)
def _thumbnail(path: str) -> str:
    from PIL import Image  # Streamlit ile gelir

    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((150, 100))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def _fitting_label(fitting: str) -> str:
    path = fitting_asset_path(fitting)
    image = f"![]({_thumbnail(path)}) " if path else ""
    return f"{image}**{_t(_FIT_TEXT[fitting])}**"


def _dimension_fields(fitting: str, spec: Dict[str, Any], proposal: Dict[str, Any]) -> List[Tuple[str, str, float, float]]:
    """Seçilen tipin ölçü alanları: (anahtar, etiket, en az mm, başlangıç mm)."""
    pad, sleeve, weld = (proposal.get(k) or {} for k in ("pad", "sleeve", "weld"))
    fields = []
    if spec["pad"]:
        diameter = float(sleeve.get("L_sleeve_min_mm") or pad.get("D_pad_min") or 0)
        thickness = float(sleeve.get("T_recommended_mm") or pad.get("T_pad_min") or 0)
        names = ("sleeve_length", "sleeve_thickness") if sleeve else ("pad_diameter", "pad_thickness")
        fields += [("pad_d", names[0], diameter, math.ceil(diameter)), ("pad_t", names[1], thickness, math.ceil(thickness))]
    if spec["weld"] != "none":
        inner = float(weld.get("w_inner_min") or 6.0)
        fields.append(("w_in", "weld_inner" if spec["weld"] == "dual" else "weld_branch", inner, math.ceil(inner)))
    if spec["weld"] == "dual":
        outer = float(weld.get("w_outer_min") or 6.0)
        fields.append(("w_out", "weld_outer", outer, math.ceil(outer)))
    return fields


def _dimension_key(name: str, fitting: str, minimum: float, us: UnitSystem) -> str:
    # En az değer anahtarın parçasıdır: girdiler değişince ölçü yeni en az değerden başlar.
    return f"dim_{name}_{_FIT_TEXT[fitting]}_{minimum:.2f}_{_unit(us)}"


def _material(fitting: str, run: Dict[str, Any], design_temp: float, us: UnitSystem) -> Tuple[str, str, float]:
    """Seçili bağlantı malzemesi; ilk değer boruya uygun malzeme önerisidir."""
    choices = db.get_fitting_material_choices(fitting)
    preferred = FittingMaterials.get_compatible_material(run["Standard"], run["Grade"], design_temp)
    spec = preferred.get("ButtWeld") if "TEE" in fitting.upper() else preferred.get("Forged")
    std, grade = db.parse_fitting_spec_label(spec) if spec else (None, None)
    if std not in choices or grade not in choices[std]:
        std = next(iter(choices))
        grade = next(iter(choices[std]))
    suffix = f"{_FIT_TEXT[fitting]}_{run['Standard']}_{run['Grade']}"
    st.session_state.setdefault(f"{_PFX}mstd_{suffix}", std)
    std = _get(f"mstd_{suffix}")
    if std == _MANUAL:
        key = f"{_PFX}msmys_{suffix}_{us.system}"
        st.session_state.setdefault(key, us.pressure(240.0))
        return std, "", _from_stress(st.session_state[key], us)
    if _get(f"mgrd_{suffix}") not in choices[std]:
        _put(f"mgrd_{suffix}", grade if grade in choices[std] else next(iter(choices[std])))
    grade = _get(f"mgrd_{suffix}")
    return std, grade, float(choices[std][grade])


def _material_editor(fitting: str, run: Dict[str, Any], material: Tuple[str, str, float], us: UnitSystem) -> None:
    std, grade, smys = material
    choices = db.get_fitting_material_choices(fitting)
    suffix = f"{_FIT_TEXT[fitting]}_{run['Standard']}_{run['Grade']}"
    st.caption(_t("material_now", std=std, grade=grade, smys=us.fmt_stress(smys, 0)))
    with st.expander(_t("material_edit")):
        m1, m2 = st.columns(2)
        m1.selectbox(_t("standard"), [*choices, _MANUAL], key=f"{_PFX}mstd_{suffix}")
        if std == _MANUAL:
            m2.number_input(f"SMYS ({us.PRESSURE_UNIT[us.system]})", min_value=us.pressure(50.0), step=5.0 if us.is_metric else 500.0, key=f"{_PFX}msmys_{suffix}_{us.system}")
            return
        m2.selectbox(_t("grade"), list(choices[std]), key=f"{_PFX}mgrd_{suffix}")
        for line in compare_pipe_fitting_materials(db.make_run_pipe_key(run["Standard"], run["Grade"]), std, grade) or []:
            if line.strip() != "---":
                st.markdown(line)


def _page_fitting(ctx: Dict[str, Any], us: UnitSystem, missing: List[str]) -> None:
    dm = ctx["dm"]
    st.markdown(f"## {_t('q_fitting')}")
    st.caption(_t("q_fitting_sub", stress=f"{dm['Stress_Ratio'] * 100:.1f}", d=f"{dm['d_ratio']:.2f}"))
    recommended = ctx["recommended"]
    show_all = _get("all_types") or not recommended or (_get("fitting") and _get("fitting") not in recommended)
    options = recommended + [f for f in ctx["options"] if f not in recommended] if show_all else recommended
    captions = [_t(_FIT_TEXT[f] + "_need") + ("" if f in recommended else f" · {_t('not_in_table')}") for f in options]
    st.radio(_t("fitting"), options, index=None, key=_PFX + "fitting", format_func=_fitting_label, captions=captions, label_visibility="collapsed")
    _required("fitting", missing)
    st.checkbox(_t("show_all"), key=_PFX + "all_types")

    fitting = _get("fitting")
    if fitting and ctx["fields"]:
        st.markdown(f"#### {_t('dimensions', name=_t(_FIT_TEXT[fitting]))}")
        columns = st.columns(len(ctx["fields"]))
        for column, (name, label, minimum, _start) in zip(columns, ctx["fields"]):
            key = _dimension_key(name, fitting, minimum, us)
            with column:
                st.number_input(f"{_t(label)} ({_unit(us)})", min_value=0.0, step=1.0 if us.is_metric else 0.05, key=_PFX + key)
                hint = _t("at_least", v=us.fmt_length(minimum, 2))
                if us.length(minimum) - float(_get(key) or 0) > 0.005:
                    st.markdown(f":red[**{hint}**]")
                else:
                    st.caption(hint)
    if fitting and ctx["spec"]["sleeve_radio"]:
        st.radio(_t("sleeve"), ["basınçlı", "takviye"], index=None, key=_PFX + "sleeve", format_func=lambda v: _t("sleeve_pressure") if v == "basınçlı" else _t("sleeve_reinforce"))
        _required("sleeve", missing)
    if fitting:
        _material_editor(fitting, ctx["run"], ctx["material"], us)
    with st.expander(_t("show_matrix")):
        st.plotly_chart(create_decision_matrix_figure(dm["Stress_Ratio"], dm["d_ratio"], ctx["tech"]["op_type"]), width="stretch")


def _apply_fix(keys: Dict[str, float]) -> None:
    for key, value in keys.items():
        _put(key, value)


def _go(page: int) -> None:
    st.session_state.steps_page = page
    st.session_state.steps_errors = False


def _page_result(ctx: Dict[str, Any], us: UnitSystem) -> None:
    ar, fitting = ctx["ar"], _get("fitting")
    if not ar:
        st.error(_t("no_result"))
        for message in (ctx["dm"] or {}).get("errors", []):
            st.error(message)
        return
    sour = None
    if ctx["tech"]["is_sour_service"]:
        sour = evaluate_sour_result(ar, ctx["run"], ctx["kwargs"], float(_get("h2s_ppm") or 0))
    sour_ok = sour is None or bool(sour["compliant"])
    state = ctx["verdict"] = verdict(ar, sour_ok)
    checks = _checks(ar, us)
    if sour is not None:
        checks.insert(len(checks) if sour_ok else 0, (_t("chk_sour"), f"{_get('h2s_ppm'):g} ppm H₂S", sour_ok))
    failed = [name for name, _value, ok in checks if not ok]

    if state == "fail":
        detail = _t("fail_area", v=us.fmt_area(float(ar.get("Missing") or 0))) if ar.get("Need_Reinf") else _t("fail_checks", names=", ".join(failed))
    elif state == "conditional":
        detail = _t("conditional_detail")
    elif ar.get("is_exempt"):
        detail = _t("pass_exempt")
    else:
        surplus = ar["A_avail"] - ar["A_req"]
        detail = _t("pass_area", v=us.fmt_area(surplus), pct=f"{surplus / ar['A_req'] * 100:.1f}" if ar["A_req"] else "0")
    box = {"pass": st.success, "conditional": st.warning, "fail": st.error}[state]
    box(f"## {_t('verdict_' + state)}\n\n{detail}")

    if state == "fail":
        fix = propose_pad_fix(ar, ctx["analyse"], us) if fitting in ("REINFORCING PAD", "SADDLE (Half-Sleeve)") else None
        if fix:
            keys = {}
            for name, _label_key, minimum, _start in ctx["fields"]:
                if name in ("pad_d", "pad_t"):
                    keys[_dimension_key(name, fitting, minimum, us)] = round(us.length(fix["D_pad" if name == "pad_d" else "T_pad"]), 3)
            with st.container(border=True):
                f1, f2 = st.columns([1.6, 1], vertical_alignment="center")
                f1.markdown(f"**{_t('fix_title', d=us.fmt_length(fix['D_pad']), t=us.fmt_length(fix['T_pad']))}**\n\n{_t('fix_detail' if sour_ok else 'fix_detail_sour')}")
                f2.button(_t("fix_apply"), key="steps_apply_fix", type="primary", width="stretch", on_click=_apply_fix, args=(keys,))
        elif not ar.get("Pressure_Adequate", True):
            st.info(_t("hint_wall"))
        elif ar.get("overall_pass") is False:
            st.info(_t("hint_fitting"))

        if not sour_ok:
            reasons = [f"{c['Parameter']}: {c['Value']} ({c['Limit']})" for c in sour["checks"] if not c["Pass"] and "PWHT" not in c["Parameter"]]
            if sour["pwht_required"]:
                reasons.append(_t("pwht"))
            st.info("\n\n".join([_t("hint_sour"), *reasons]))

    table = [f"| {_t('chk')} | {_t('chk_value')} | {_t('chk_status')} |", "|:--|--:|:--|"]
    for name, value, ok in checks:
        status = f":green[**✓ {_t('ok')}**]" if ok else f":red[**✕ {_t('not_met')}**]"
        table.append(f"| {name} | {value} | {status} |")
    st.markdown("\n".join(table))

    warnings = list(ctx["validation_warnings"])
    warnings += [m.get("text", "") for m in ar.get("messages", []) if m.get("level") in ("warning", "error")]
    if fitting not in ctx["recommended"]:
        warnings.insert(0, _t("warn_not_in_table"))
    for message in dict.fromkeys(warnings):
        st.warning(message)
    st.caption(_t("result_scope") + ("" if sour is not None else " " + _t("result_no_sour")))

    panels = {"calc": _t("panel_calc"), "view3d": _t("panel_3d"), "section": _t("panel_section"), "report": _t("panel_report")}
    st.pills(_t("panel_label"), list(panels), key="steps_panel", format_func=panels.get)


def _render_result_panel(ctx: Dict[str, Any]) -> None:
    """Sonuç ekranında istenince açılan ayrıntı; tam genişlikte gösterilir."""
    ar, fitting, kwargs = ctx["ar"], _get("fitting"), ctx["kwargs"]
    panel = st.session_state.get("steps_panel")
    if not ar or not panel:
        return
    pad, weld, angle = kwargs["pad_props"], kwargs["weld_legs"], kwargs["branch_angle_deg"]
    with st.container(border=True):
        if panel == "calc":
            sour = ctx["tech"]["is_sour_service"]
            _render_detail_tabs(ar, ctx["dm"], ctx["run"], ctx["branch"], fitting, kwargs, "steps_det", h2s_ppm=float(_get("h2s_ppm") or 0) if sour else 0.0)
        elif panel == "view3d":
            render_branch_3d(ctx["run"], ctx["branch"], ar, fitting, pad, weld, angle, height=540)
        elif panel == "section":
            svg = build_section_svg(ctx["run"], ctx["branch"], ar, fitting, pad, weld, angle, width_px=960)
            # Yüksekliği sabit kutu, çizimin tamamının sığmasını sağlar
            st.components.v1.html(f'<div style="height:600px">{svg}</div>', height=620, scrolling=False)
        else:
            _render_report_panel(ar, ctx["run"], ctx["branch"], fitting, kwargs, "steps_rep")


# ---------------------------------------------------------------------------
# Hesap bağlamı ve ana akış
# ---------------------------------------------------------------------------
def _build_context(us: UnitSystem) -> Dict[str, Any]:
    """Tamamlanan girdilerden motor sonuçlarını toplar; eksik adım varsa sonraki alanlar boş kalır."""
    tech = _tech_values(us)
    ctx: Dict[str, Any] = {
        "tech": tech, "run": _pipe_data("r", us), "branch": _pipe_data("b", us), "d_hole": _get("d_hole_type"),
        "missing": {1: _missing_conditions(us), 2: _missing_pipes(us), 3: [], 4: []},
        "dm": None, "ar": None, "preview": None, "kwargs": {}, "fields": [], "recommended": [], "options": [],
        "spec": None, "material": None, "errors": [], "validation_warnings": [],
    }
    if ctx["missing"][1] or ctx["missing"][2]:
        return ctx
    run, branch = ctx["run"], ctx["branch"]
    ctx["errors"], ctx["validation_warnings"] = InputValidator.validate(
        P_val=tech["P_val"], P_unit=tech["P_unit"], F=tech["F"], E=tech["E"], T=tech["T_factor"], CA_mm=tech["CA_mm"],
        run_data=run, branch_data=branch, mill_tol_percent=tech["mill_tol_percent"],
        thickness_basis=tech["thickness_basis"], branch_angle_deg=tech["branch_angle_deg"], lang=get_language(),
    )
    if ctx["errors"]:
        return ctx

    inputs = {k: v for k, v in tech.items() if k != "is_sour_service"}

    def calculate(fitting, **extra):
        return compute_live_studio_preview(
            **inputs, run_data=run, branch_data=branch, selected_fitting=fitting,
            d_hole_type=ctx["d_hole"], lang=get_language(), **extra,
        )

    ctx["preview"], ctx["dm"], _ = calculate("WELDING TEE (Factory)")
    if not ctx["dm"] or ctx["dm"].get("status") == "FAIL":
        ctx["errors"] = (ctx["dm"] or {}).get("errors") or [_t("no_result")]
        ctx["dm"] = None
        return ctx
    recs = ctx["dm"].get("Recommendations", [])
    # Soket kaynaklı tip yalnızca NPS 2 ve altı branşman içindir (motor da aynı sınırda uyarır)
    small = branch["OD_mm"] <= db.NPS_OD_MM["2"] + 0.1
    ctx["options"] = [f for f in _FITTING_OPTIONS if small or not f.startswith("SOCKOLET")]
    if _get("fitting") not in ctx["options"]:
        _put("fitting", None)
    ctx["recommended"] = [
        f for f in ctx["options"]
        if _evaluate_selected_fitting_against_recommendations(f, recs)["matches_decision_matrix"]
    ]

    fitting = _get("fitting")
    if fitting not in _FIT_TEXT:
        ctx["missing"][3] = ["fitting"]
        return ctx
    ctx["spec"] = spec = get_fitting_form_spec(fitting)
    ctx["material"] = _material(fitting, run, tech["design_temp"], us)
    smys = ctx["material"][2]
    proposal = _cached_fitting_dimensions(
        run=run, branch=branch, dm_res=ctx["dm"], d_hole_type=ctx["d_hole"], selected_fitting=fitting,
        weld_legs={"inner": 0.0, "outer": 0.0}, pad_props={"has_pad": spec["pad"]}, op_type=tech["op_type"],
        P_mpa=convert_pressure_to_mpa(tech["P_val"], tech["P_unit"]), F=tech["F"], E=tech["E"], T=tech["T_factor"],
        fitting_smys=smys, sleeve_pressure_containing=tech["sleeve_pressure_containing"],
        branch_angle_deg=tech["branch_angle_deg"],
    )
    ctx["fields"] = _dimension_fields(fitting, spec, proposal or {})
    size = {}
    for name, _label_key, minimum, start in ctx["fields"]:
        key = _dimension_key(name, fitting, minimum, us)
        st.session_state.setdefault(_PFX + key, float(start) if us.is_metric else math.ceil(length_mm_to_in(minimum) * 20) / 20)
        size[name] = _to_mm(float(_get(key) or 0), us)
    if spec["sleeve_radio"] and _get("sleeve") is None:
        ctx["missing"][3] = ["sleeve"]
    pad = {"has_pad": True, "T_pad": size["pad_t"], "D_pad": size["pad_d"]} if spec["pad"] else {"has_pad": False}
    weld = {"inner": size.get("w_in", 0.0), "outer": size.get("w_out", 0.0)}

    ctx["analyse"] = lambda new_pad: calculate(fitting, pad_props=new_pad, weld_legs=weld, fitting_smys=smys)[0]
    ctx["ar"], _dm, kwargs = calculate(fitting, pad_props=pad, weld_legs=weld, fitting_smys=smys)
    ctx["kwargs"] = dict(kwargs, is_sour_service=tech["is_sour_service"]) if kwargs else {}
    ctx["pad"] = pad if spec["pad"] else None
    return ctx


def _save_results(ctx: Dict[str, Any]) -> None:
    """Sonuç güncelse diğer modlar ve kayıt defteriyle paylaşır, değilse siler."""
    if ctx["ar"] and not ctx["missing"][3]:
        _sync_state(ctx["dm"], ctx["ar"], ctx["kwargs"], ctx["run"], ctx["branch"], _get("fitting"))
        return
    st.session_state.dm_results = ctx["dm"]
    st.session_state.analysis_results = None
    st.session_state.analysis_eng_kwargs = None


def _stepper(page: int, ctx: Dict[str, Any], us: UnitSystem) -> str:
    tech, run, branch = ctx["tech"], ctx["run"], ctx["branch"]
    summary = {1: "", 2: "", 3: ""}
    if not ctx["missing"][1]:
        temp = us.temp(tech["design_temp"])
        summary[1] = f"{tech['P_val']:g} {tech['P_unit']}, F {tech['F']:.2f}, {temp:.0f} {us.TEMP_UNIT[us.system]}"
    if run and branch:
        summary[2] = f"{run['NPS']} {run['Grade']} / {branch['NPS']} {branch['Grade']}"
    if _get("fitting") in _FIT_TEXT:
        summary[3] = _t(_FIT_TEXT[_get("fitting")])
    items = []
    for number, name in enumerate(("step_conditions", "step_pipes", "step_fitting", "step_result"), 1):
        done = number < page
        cls = "done" if done else ("on" if number == page else "")
        current = ' aria-current="step"' if number == page else ""
        note = summary.get(number, "") if done else (_t("here") if number == page else "")
        items.append(
            f'<li class="{cls}"{current}><i>{"✓" if done else number}</i>'
            f"<div><b>{escape(_t(name))}</b><small>{escape(note)}</small></div></li>"
        )
    return f'<ol class="steps-nav">{"".join(items)}</ol>'


def _side_panel(page: int, ctx: Dict[str, Any], us: UnitSystem) -> None:
    fitting = _get("fitting") if page >= 3 else None
    spec = ctx["spec"] if fitting else None
    st.markdown(f"**{_t('drawing')}**")
    # st.html SVG etiketlerini temizler; markdown korur
    st.markdown(section_svg(
        ctx["run"] if page >= 2 else None, ctx["branch"] if page >= 2 else None, us,
        ctx.get("pad") if spec else None, bool(spec and spec["sleeve_radio"]), float(_get("tech_branch_angle") or 90),
    ), unsafe_allow_html=True)
    st.caption(_t("drawing_note"))
    if page >= 3 and ctx["ar"] and not ctx["ar"].get("is_exempt"):
        st.html(_area_bar(ctx["ar"], us))
    elif page == 2 and ctx["dm"]:
        st.markdown(_t("ratios", d=f"{ctx['dm']['d_ratio']:.2f}", stress=f"{ctx['dm']['Stress_Ratio'] * 100:.1f}"))


def _scroll_to_top(page: int) -> None:
    """Ekran değişince sayfayı başa alır; içerik ekran numarasıyla değiştiği için yalnızca o an çalışır."""
    st.components.v1.html(
        f"<script>/* {page} */const m = window.parent.document.querySelector('[data-testid=\"stMain\"]');"
        "if (m) m.scrollTo(0, 0);</script>",
        height=1,
    )


def _footer(page: int, ctx: Dict[str, Any]) -> None:
    names = {1: "step_conditions", 2: "step_pipes", 3: "step_fitting"}
    missing = ctx["missing"][page]
    with st.container(key="steps_footer"):
        back, note, forward = st.columns([1, 2.4, 1], vertical_alignment="center")
        if page > 1:
            back.button(f"← {_t(names[page - 1])}", key="steps_back", width="stretch", on_click=_go, args=(page - 1,))
        if page == 4:
            forward.button(
                _t("make_report"), key="steps_report", width="stretch", disabled=not ctx["ar"],
                type="primary" if ctx.get("verdict") in ("pass", "conditional") else "secondary",
                on_click=lambda: st.session_state.__setitem__("steps_panel", "report"),
            )
            return
        if missing and st.session_state.get("steps_errors"):
            note.markdown(f":red[**{_t('missing_list', names=', '.join(_label(k) for k in missing))}**]")
        if forward.button(f"{_t(('to_pipes', 'to_fitting', 'to_result')[page - 1])} →", key="steps_next", type="primary", width="stretch"):
            blocked = bool(missing) or (page == 2 and bool(ctx["errors"]))
            if blocked:
                st.session_state.steps_errors = True
            else:
                _go(page + 1)
            st.rerun()


def render_steps_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Adım Adım: Koşullar → Borular → Bağlantı → Sonuç."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    st.session_state.setdefault("steps_page", 1)
    _load_shared_inputs()
    _convert_units(us)

    ctx = _build_context(us)
    # Önceki adımda eksik kaldıysa (ör. dosya yükleme sonrası) o adıma dön
    page = int(st.session_state.steps_page)
    for earlier in range(1, page):
        if ctx["missing"][earlier] or (earlier == 2 and ctx["errors"]):
            page = st.session_state.steps_page = earlier
            break

    head, tools = st.columns([3, 1.3], vertical_alignment="center")
    head.html(_stepper(page, ctx, us))
    with tools:
        _render_top_popovers("steps")

    main, side = st.columns([1.6, 1], gap="large")
    with main:
        if page == 1:
            _page_conditions(us, ctx["missing"][1])
        elif page == 2:
            _page_pipes(us, ctx["missing"][2], ctx["preview"])
            if not ctx["missing"][1] and not ctx["missing"][2]:
                for message in ctx["errors"]:
                    st.error(message)
        elif page == 3:
            _page_fitting(ctx, us, ctx["missing"][3])
        else:
            _page_result(ctx, us)
    with side:
        _side_panel(page, ctx, us)
    if page == 4:
        _render_result_panel(ctx)
    _footer(page, ctx)
    _scroll_to_top(page)

    _save_results(ctx)
    _store_shared_inputs()
    return tuple(ctx["tech"].values()), ctx["run"], ctx["branch"], ctx["d_hole"]
