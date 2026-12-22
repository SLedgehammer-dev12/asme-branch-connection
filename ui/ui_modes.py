"""
ASME B31.8 Pipeline Designer — Yeni Ergonomik Arayüz Mimarileri
(`workbench`: CAD Workbench, `sheet`: Mühendislik Hesap Defteri, `guided`: Kılavuzlu Komut Merkezi)

Sorumluluk sınırı: Bu modül yalnızca mevcut motor ve görselleştirme bileşenlerini
farklı ergonomik yerleşimlerde (kademeli açılım / progressive disclosure + üst popover
araç çubuğu) düzenler. Mühendislik formülleri veya kod hesaplamaları burada yeniden yazılmaz.
"""

from datetime import datetime
from html import escape
import logging
import os
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

import streamlit as st

import engine
import fitting_database as db
from engine import (
    FittingMaterials,
    InputValidator,
    PipelineExpertEngine,
    _evaluate_selected_fitting_against_recommendations,
    compare_pipe_fitting_materials,
    convert_pressure_to_mpa,
    evaluate_sour_service_compliance,
    propose_fitting_dimensions,
)
from i18n import LANGUAGE_LABELS, get_language, t
from reporting.pdf import ReportMeta, build_pdf_report
from ui.theme import ACCENT_LABELS, ACCENTS, THEME_OPTIONS, UI_MODE_LABELS, UI_MODES
from ui.ui_2d_section import build_section_svg
from ui.ui_3d_viewer import render_branch_3d
from ui.ui_analysis import (
    _cached_fitting_dimensions,
    _cached_html_report,
    _safe_filename,
    discard_stale_analysis,
    get_fitting_form_spec,
    render_whatif_comparison,
)
from ui.ui_decision_matrix import (
    create_decision_matrix_figure,
    create_fitting_comparison_table,
    create_rule_explanation_table,
    extract_clause_ids,
    format_clause_reference,
    get_clause_note,
    get_fitting_details,
)
from ui.ui_utils import (
    fitting_asset_path,
    get_wt_options,
    parse_wt,
    render_recommendation_card,
    render_trace_block,
    show_engine_messages,
)
from units import (
    UnitSystem,
    length_in_to_mm,
    length_mm_to_in,
    pressure_from_mpa,
    pressure_to_mpa,
    temp_c_to_f,
    temp_f_to_c,
)
from version import __version_label__

_FITTING_OPTIONS = [
    "REINFORCING PAD",
    "WELDOLET / SOCKOLET / OLET",
    "SOCKOLET (Socket-Weld, ≤ NPS 2)",
    "WELDING TEE (Factory)",
    "SPLIT TEE",
    "FULL ENCIRCLEMENT SLEEVE",
    "SADDLE (Half-Sleeve)",
    "FABRICATED BRANCH (Takviyesiz)",
]


def _map_rec_to_fitting_option(rec_type: str) -> str:
    """Karar matrisi öneri dizesini seçilebilir fitting seçeneğine eşler."""
    up = (rec_type or "").upper()
    if "SPLIT TEE" in up:
        return "SPLIT TEE"
    if "SOCKOLET" in up:
        return "SOCKOLET (Socket-Weld, ≤ NPS 2)"
    if "FACTORY WELDING TEE" in up or "B16.9" in up:
        return "WELDING TEE (Factory)"
    if "SLEEVE" in up or "FULL ENCIRCLEMENT" in up:
        return "FULL ENCIRCLEMENT SLEEVE"
    if "PAD" in up:
        return "REINFORCING PAD"
    if "SADDLE" in up:
        return "SADDLE (Half-Sleeve)"
    if "WELDOLET" in up:
        return "WELDOLET / SOCKOLET / OLET"
    if "FABRICATED" in up:
        return "FABRICATED BRANCH (Takviyesiz)"
    return "REINFORCING PAD"


def compute_live_studio_preview(
    P_val: float,
    P_unit: str,
    F: float,
    E: float,
    T_factor: float,
    CA_mm: float,
    op_type: str,
    design_temp: float,
    run_data: Optional[Dict[str, Any]],
    branch_data: Optional[Dict[str, Any]],
    selected_fitting: str,
    pad_props: Optional[Dict[str, Any]] = None,
    weld_legs: Optional[Dict[str, Any]] = None,
    fitting_smys: float = 240.0,
    mill_tol_percent: float = 12.5,
    thickness_basis: str = "nominal",
    branch_angle_deg: float = 90.0,
    location_class: Optional[str] = None,
    facility_type: Optional[str] = None,
    seam_type: Optional[str] = None,
    hot_tap_flow_ms: Optional[float] = None,
    hot_tap_fluid: str = "gas",
    hot_tap_d_pen_mm: float = 2.0,
    sleeve_pressure_containing: bool = True,
    d_hole_type: str = "ID",
    lang: str = "tr",
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], Dict[str, Any]]:
    """Canlı önizleme için motor çıktısını yan etkisiz hesaplar (hata durumunda None döner)."""
    if not run_data or not branch_data:
        return None, None, {}
    try:
        val_errors, _val_warnings = InputValidator.validate(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
            run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, lang=lang,
        )
        if val_errors:
            return None, {"status": "FAIL", "overall_pass": False, "errors": val_errors, "Recommendations": []}, {}

        spec = get_fitting_form_spec(selected_fitting)
        eff_pad = dict(pad_props) if isinstance(pad_props, dict) else {"has_pad": bool(spec["pad"])}
        eff_weld = dict(weld_legs) if isinstance(weld_legs, dict) else {"inner": 0.0, "outer": 0.0}

        eng_dm = PipelineExpertEngine(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
            op_type=op_type, weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=design_temp,
            fitting_smys=fitting_smys, d_hole_type=d_hole_type,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, lang=lang,
        )
        dm_res = eng_dm.evaluate_decision_matrix(run_data, branch_data)
        if not isinstance(dm_res, dict) or dm_res.get("status") == "FAIL":
            return None, dm_res, {}

        if (pad_props is None and spec["pad"]) or (weld_legs is None and spec["weld"] != "none"):
            prop = propose_fitting_dimensions(
                run=run_data, branch=branch_data, dm_res=dm_res,
                d_hole_type=d_hole_type, selected_fitting=selected_fitting,
                weld_legs={"inner": 0.0, "outer": 0.0},
                pad_props={"has_pad": bool(spec["pad"])},
                op_type=op_type, P_mpa=convert_pressure_to_mpa(P_val, P_unit),
                F=F, E=E, T=T_factor, fitting_smys=fitting_smys,
                sleeve_pressure_containing=sleeve_pressure_containing,
                branch_angle_deg=branch_angle_deg,
            )
            w_prop = prop.get("weld", {})
            if weld_legs is None:
                eff_weld = {
                    "inner": float(w_prop.get("w_inner_min", 6.0) or 6.0) if spec["weld"] != "none" else 0.0,
                    "outer": float(w_prop.get("w_outer_min", 6.0) or 6.0) if spec["weld"] == "dual" else 0.0,
                }
            if pad_props is None and spec["pad"]:
                slv_p = prop.get("sleeve", {})
                pad_p = prop.get("pad", {})
                eff_pad = {
                    "has_pad": True,
                    "T_pad": float(slv_p.get("T_recommended_mm") or pad_p.get("T_pad_min") or 10.0),
                    "D_pad": float(
                        slv_p.get("L_sleeve_min_mm")
                        or pad_p.get("D_pad_min")
                        or float(branch_data.get("OD_mm", 200.0)) * 1.6
                    ),
                }

        eng = PipelineExpertEngine(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
            op_type=op_type, weld_legs=eff_weld, pad_props=eff_pad,
            design_temp=design_temp, fitting_smys=fitting_smys,
            d_hole_type=d_hole_type, mill_tol_percent=mill_tol_percent,
            thickness_basis=thickness_basis, branch_angle_deg=branch_angle_deg,
            location_class=location_class, facility_type=facility_type,
            seam_type=seam_type, hot_tap_flow_ms=hot_tap_flow_ms,
            hot_tap_fluid=hot_tap_fluid, hot_tap_d_pen_mm=hot_tap_d_pen_mm,
            sleeve_pressure_containing=sleeve_pressure_containing, lang=lang,
        )
        ar = eng.analyze(run_data, branch_data, selected_fitting)
        if not isinstance(ar, dict) or ar.get("status") == "FAIL":
            return None, (ar if isinstance(ar, dict) else dm_res), {}
        eff_kwargs = {
            "P_val": P_val, "P_unit": P_unit, "F": F, "E": E, "T_factor": T_factor,
            "CA_mm": CA_mm, "op_type": op_type, "design_temp": design_temp,
            "weld_legs": eff_weld, "pad_props": eff_pad, "fitting_smys": fitting_smys,
            "mill_tol_percent": mill_tol_percent, "thickness_basis": thickness_basis,
            "branch_angle_deg": branch_angle_deg, "location_class": location_class,
            "facility_type": facility_type, "seam_type": seam_type,
            "hot_tap_flow_ms": hot_tap_flow_ms, "hot_tap_fluid": hot_tap_fluid,
            "hot_tap_d_pen_mm": hot_tap_d_pen_mm,
            "sleeve_pressure_containing": sleeve_pressure_containing,
            "d_hole_type": d_hole_type,
        }
        return ar, dm_res, eff_kwargs
    except Exception:
        return None, None, {}


# ---------------------------------------------------------------------------
# ORTAK YARDIMCILAR: Üst Popover Araç Çubuğu + Kademeli Açılım Girdi Motoru
# ---------------------------------------------------------------------------
def _render_top_popovers(prefix: str) -> None:
    """Kalıcı sol menü kalabalığı olmadan Ayarlar ve Geçmiş açılır panelleri.

    Widget anahtarları her render'da kanonik session_state anahtarlarından
    senkronize edilir; böylece sidebar'dan yapılan bir değişiklik sonraki rerun'da
    popover tarafından geri yazılmaz.
    """
    cp1, cp2 = st.columns(2)
    with cp1:
        with st.popover("⚙️ Ayarlar", width="stretch"):
            modes = list(UI_MODES.keys())
            cur_mode = st.session_state.get("ui_layout_mode", "classic")
            if cur_mode not in modes:
                cur_mode = "classic"
            st.session_state[f"{prefix}_pop_ui_mode"] = cur_mode

            themes = list(THEME_OPTIONS.keys())
            cur_theme = st.session_state.get("theme_mode", "system")
            if cur_theme not in themes:
                cur_theme = "system"
            st.session_state[f"{prefix}_pop_theme_mode"] = cur_theme

            accents = list(ACCENTS.keys())
            cur_acc = st.session_state.get("theme_accent", "green")
            if cur_acc not in accents:
                cur_acc = "green"
            st.session_state[f"{prefix}_pop_accent"] = cur_acc

            cur_unit = st.session_state.get("unit_system", "metric")
            st.session_state[f"{prefix}_pop_unit"] = cur_unit

            cur_lang = get_language()
            st.session_state[f"{prefix}_pop_lang"] = cur_lang

            def _sync_pop(src_key: str, dst_key: str) -> None:
                st.session_state[dst_key] = st.session_state[src_key]

            st.selectbox(
                "Sayfa Mimarisi",
                modes,
                format_func=lambda k: UI_MODE_LABELS.get(k, k),
                key=f"{prefix}_pop_ui_mode",
                on_change=_sync_pop,
                args=(f"{prefix}_pop_ui_mode", "ui_layout_mode"),
            )
            st.radio(
                "Tema",
                themes,
                format_func=lambda k: THEME_OPTIONS.get(k, k),
                horizontal=True,
                key=f"{prefix}_pop_theme_mode",
                on_change=_sync_pop,
                args=(f"{prefix}_pop_theme_mode", "theme_mode"),
            )
            st.selectbox(
                "Vurgu Rengi",
                accents,
                format_func=lambda k: ACCENT_LABELS.get(k, k),
                key=f"{prefix}_pop_accent",
                on_change=_sync_pop,
                args=(f"{prefix}_pop_accent", "theme_accent"),
            )
            st.radio(
                "Birim Sistemi",
                ["metric", "imperial"],
                format_func=lambda k: "Metrik" if k == "metric" else "Imperial",
                horizontal=True,
                key=f"{prefix}_pop_unit",
                on_change=_sync_pop,
                args=(f"{prefix}_pop_unit", "unit_system"),
            )
            st.selectbox(
                "Dil / Language",
                ["tr", "en"],
                format_func=lambda k: LANGUAGE_LABELS.get(k, k),
                key=f"{prefix}_pop_lang",
                on_change=_sync_pop,
                args=(f"{prefix}_pop_lang", "lang"),
            )
            st.caption(f"ASME B31.8-2025 · {__version_label__}")
    with cp2:
        with st.popover("📂 Geçmiş", width="stretch"):
            lb = st.session_state.get("logbook")
            if lb is not None:
                summary = lb.get_summary()
                st.caption(f"Toplam: **{summary['total_runs']}** · Başarı: **%{summary['success_rate']:.0f}**")
                for e in summary.get("recent_runs", [])[:4]:
                    st.caption(f"• {e.get('timestamp', '')[:10]} — {e.get('pressure', '')} {e.get('pressure_unit', '')} ({e.get('status', '')})")
            else:
                st.caption("Kayıtlı geçmiş bulunamadı.")


def _default_pipe_state(is_run: bool) -> Dict[str, Any]:
    std = "API 5L" if "API 5L" in db.PIPE_MATERIALS_BY_STANDARD else next(iter(db.PIPE_MATERIALS_BY_STANDARD))
    grades = list(db.PIPE_MATERIALS_BY_STANDARD[std].keys())
    pref_grd = "X60" if is_run else "Grade B"
    grd = pref_grd if pref_grd in grades else grades[0]
    nps = "24" if is_run else "12"
    wt_opts = get_wt_options(nps, db.PIPE_SCHEDULES)
    wt = parse_wt(wt_opts[0]) if wt_opts else (12.7 if is_run else 9.53)
    return {
        "OD_mm": db.NPS_OD_MM.get(nps, 609.6 if is_run else 323.8),
        "WT_mm": wt,
        "SMYS_MPa": float(db.PIPE_MATERIALS_BY_STANDARD[std][grd]),
        "Grade": grd,
        "Standard": std,
        "NPS": nps,
        "seam_type": next(iter(engine.JOINT_FACTORS.keys())),
        "E": 1.0,
    }


def _persist_inputs_snapshot(tech_tuple, run_data, branch_data, d_hole_type):
    st.session_state["_modes_last_inputs"] = (tech_tuple, run_data, branch_data, d_hole_type)
    st.session_state.run_data = run_data
    st.session_state.branch_data = branch_data


_TECH_FIELDS = (
    "design_temp", "op_type", "P_val", "P_unit", "F", "E", "T_factor", "CA_mm",
    "mill_tol_percent", "thickness_basis", "branch_angle_deg", "is_sour_service",
    "facility_type", "seam_type", "location_class",
    "hot_tap_flow_ms", "hot_tap_fluid", "hot_tap_d_pen_mm", "sleeve_pressure_containing",
)
_SHARED_INPUT_KEYS = ("rs", "rg", "rn", "rws", "r_seam", "bs", "bg", "bn", "bws", "b_seam", "d_hole_type")


_KEEP_SUFFIXES = (
    "_selected_fitting", "_fstd", "_fgrd", "_slv_press", "_h2s",
    "_proj", "_doc", "_rev", "_prep", "_chk", "_app",
)
_KEEP_SUBSTRINGS = ("_wi_", "_wo_", "_pt_", "_pd_", "_fsmys_")
_KEEP_FORBIDDEN = ("_ch_", "_prev", "_next", "_pick_", "_s1", "_s2", "_s3", "_s4", "_reset_", "_pdf_btn", "_dl")


def _keep_inputs_alive() -> None:
    """Girdi ekranda değilken Streamlit'in değerini silmesini önler (aşamalı modlar).

    Buton anahtarlarına st.session_state ataması Streamlit politikasına aykırıdır;
    yalnızca değer taşıyan girdi widget anahtarları korunur.
    """
    for key in list(st.session_state.keys()):
        ks = str(key)
        if any(f in ks for f in _KEEP_FORBIDDEN):
            continue
        if (
            key in _SHARED_INPUT_KEYS
            or ks.startswith("tech_")
            or ks.endswith(_KEEP_SUFFIXES)
            or any(sub in ks for sub in _KEEP_SUBSTRINGS)
        ):
            st.session_state[key] = st.session_state[key]


def _preview_from_tuple(tech_tuple, run_data, branch_data, d_hole_type, selected_fitting, pad_props=None, weld_legs=None, fitting_smys=240.0, sleeve_pressure_containing=None):
    """tech_tuple'dan tek kaynakla compute_live_studio_preview çağrısı (parametre düşmesini önler)."""
    slv_p = tech_tuple[18] if sleeve_pressure_containing is None else bool(sleeve_pressure_containing)
    ar, dm_res, eff_kw = compute_live_studio_preview(
        P_val=tech_tuple[2], P_unit=tech_tuple[3], F=tech_tuple[4], E=tech_tuple[5],
        T_factor=tech_tuple[6], CA_mm=tech_tuple[7], op_type=tech_tuple[1],
        design_temp=tech_tuple[0], run_data=run_data, branch_data=branch_data,
        selected_fitting=selected_fitting, pad_props=pad_props, weld_legs=weld_legs,
        fitting_smys=fitting_smys, mill_tol_percent=tech_tuple[8],
        thickness_basis=tech_tuple[9], branch_angle_deg=tech_tuple[10],
        location_class=tech_tuple[14], facility_type=tech_tuple[12],
        seam_type=tech_tuple[13], hot_tap_flow_ms=tech_tuple[15],
        hot_tap_fluid=tech_tuple[16], hot_tap_d_pen_mm=tech_tuple[17],
        sleeve_pressure_containing=slv_p, d_hole_type=d_hole_type, lang=get_language(),
    )
    if eff_kw:
        eff_kw["is_sour_service"] = tech_tuple[11]
    return ar, dm_res, eff_kw


def _analysis_inputs(tech_tuple, run_data, branch_data, d_hole_type) -> Dict[str, Any]:
    """Bayatlık kontrolü için girdiler (manşon seçimi hariç: onu fitting formu belirler)."""
    current = dict(zip(_TECH_FIELDS, tech_tuple), run_data=run_data, branch_data=branch_data, d_hole_type=d_hole_type)
    current.pop("sleeve_pressure_containing")
    return current


def _get_inputs_snapshot():
    snap = st.session_state.get("_modes_last_inputs")
    if snap:
        return snap
    ek = st.session_state.get("eng_kwargs") or {}
    tech_tuple = (
        ek.get("design_temp", 20.0),
        ek.get("op_type", "New Construction"),
        ek.get("P_val", 70.0),
        ek.get("P_unit", "Barg"),
        ek.get("F", 0.72),
        ek.get("E", 1.0),
        ek.get("T_factor", 1.0),
        ek.get("CA_mm", 1.5),
        ek.get("mill_tol_percent", 12.5),
        ek.get("thickness_basis", "nominal"),
        ek.get("branch_angle_deg", 90.0),
        ek.get("is_sour_service", False),
        ek.get("facility_type", next(iter(engine.FACILITY_TYPES.keys()))),
        ek.get("seam_type", "Seamless (SMLS)"),
        ek.get("location_class", next(iter(engine.LOCATION_CLASSES.keys()))),
        ek.get("hot_tap_flow_ms"),
        ek.get("hot_tap_fluid", "gas"),
        ek.get("hot_tap_d_pen_mm", 2.0),
        ek.get("sleeve_pressure_containing", True),
    )
    run_data = st.session_state.get("run_data") or _default_pipe_state(True)
    branch_data = st.session_state.get("branch_data") or _default_pipe_state(False)
    d_hole_type = st.session_state.get("d_hole_type", "ID")
    return tech_tuple, run_data, branch_data, d_hole_type


def _render_pipe_compact(is_run: bool, us: UnitSystem, avail_nps: List[str], two_col: bool = False) -> Dict[str, Any]:
    pfx = "r" if is_run else "b"
    title = "Ana Hat (Header)" if is_run else "Branşman (Branch)"
    std_keys = list(db.PIPE_MATERIALS_BY_STANDARD.keys())
    default_nps = "24" if is_run else "12"
    default_grd = "X60" if is_run else "Grade B"

    st.markdown(f"**{title}**")
    if two_col:
        c1, c2 = st.columns(2)
        std = c1.selectbox("Standart", std_keys, key=f"{pfx}s")
        grades = list(db.PIPE_MATERIALS_BY_STANDARD[std].keys())
        g_idx = grades.index(default_grd) if default_grd in grades else 0
        grd = c2.selectbox("Grade", grades, index=g_idx, key=f"{pfx}g")
        c3, c4 = st.columns(2)
        n_idx = avail_nps.index(default_nps) if default_nps in avail_nps else 0
        nps = c3.selectbox("Çap (NPS)", avail_nps, index=n_idx, key=f"{pfx}n")
        wt_str = c4.selectbox("Et Kalınlığı", get_wt_options(nps, db.PIPE_SCHEDULES), key=f"{pfx}ws")
    else:
        c1, c2 = st.columns(2)
        std = c1.selectbox("Standart", std_keys, key=f"{pfx}s", label_visibility="collapsed")
        grades = list(db.PIPE_MATERIALS_BY_STANDARD[std].keys())
        g_idx = grades.index(default_grd) if default_grd in grades else 0
        grd = c2.selectbox("Grade", grades, index=g_idx, key=f"{pfx}g", label_visibility="collapsed")
        c3, c4 = st.columns(2)
        n_idx = avail_nps.index(default_nps) if default_nps in avail_nps else 0
        nps = c3.selectbox("NPS", avail_nps, index=n_idx, key=f"{pfx}n", label_visibility="collapsed")
        wt_str = c4.selectbox("WT", get_wt_options(nps, db.PIPE_SCHEDULES), key=f"{pfx}ws", label_visibility="collapsed")

    nominal_smys = float(db.PIPE_MATERIALS_BY_STANDARD[std][grd])
    return {
        "OD_mm": db.NPS_OD_MM.get(nps, 0),
        "WT_mm": parse_wt(wt_str),
        "SMYS_MPa": nominal_smys,
        "Grade": grd,
        "Standard": std,
        "NPS": nps,
        "seam_type": st.session_state.get(f"{pfx}_seam", next(iter(engine.JOINT_FACTORS.keys()))),
        "E": engine.get_joint_factor(st.session_state.get(f"{pfx}_seam", next(iter(engine.JOINT_FACTORS.keys())))),
    }


def _render_compact_inputs(variant: str = "workbench"):
    """Kademeli açılımlı girdi motoru: 6-8 temel alan önde, geri kalanı tek çekmecede."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    avail_nps = [n for n in db.get_sorted_nps_list() if n in db.PIPE_SCHEDULES]
    loc_list = list(engine.LOCATION_CLASSES.keys())
    fac_list = list(engine.FACILITY_TYPES.keys())
    seam_opts = list(engine.JOINT_FACTORS.keys())

    if variant == "guided":
        cr, cb = st.columns(2, gap="medium")
        with cr:
            with st.container(border=True):
                run_data = _render_pipe_compact(True, us, avail_nps, two_col=True)
        with cb:
            with st.container(border=True):
                branch_data = _render_pipe_compact(False, us, avail_nps, two_col=True)
        with st.container(border=True):
            op1, op2, op3, op4 = st.columns([1.2, 0.8, 1.2, 1.4])
            if us.is_metric:
                P_val = op1.number_input("Basınç", value=70.0, min_value=0.01, step=1.0, key="tech_p_val")
                P_unit = op2.selectbox("Birim", ["Barg", "MPa", "PSI", "Bara"], key="tech_p_unit")
            else:
                P_val = op1.number_input("Basınç (psi-g)", value=1015.0, min_value=0.1, step=10.0, key="tech_p_val_imperial")
                P_unit = "PSI"
                op2.caption("psi-g")
            op_type = op3.selectbox("İşlem Tipi", ["New Construction", "Hot Tap"], key="tech_op_type")
            location_class = op4.selectbox("Konum Sınıfı", loc_list, index=0, key="tech_location")
    elif variant == "sheet":
        c1, c2, c3 = st.columns([1.2, 0.8, 1.4])
        if us.is_metric:
            P_val = c1.number_input("Tasarım Basıncı", value=70.0, min_value=0.01, step=1.0, key="tech_p_val")
            P_unit = c2.selectbox("Birim", ["Barg", "MPa", "PSI", "Bara"], key="tech_p_unit")
        else:
            P_val = c1.number_input("Basınç (psi-g)", value=1015.0, min_value=0.1, step=10.0, key="tech_p_val_imperial")
            P_unit = "PSI"
            c2.caption("psi-g")
        op_type = c3.selectbox("İşlem Tipi", ["New Construction", "Hot Tap"], key="tech_op_type")
        location_class = st.selectbox("Konum Sınıfı", loc_list, index=0, key="tech_location")
        cr, cb = st.columns(2, gap="medium")
        with cr:
            with st.container(border=True):
                run_data = _render_pipe_compact(True, us, avail_nps, two_col=True)
        with cb:
            with st.container(border=True):
                branch_data = _render_pipe_compact(False, us, avail_nps, two_col=True)
    else:
        # Workbench: sol dar sütun — etiketli kompakt yerleşim
        run_data = _render_pipe_compact(True, us, avail_nps, two_col=True)
        branch_data = _render_pipe_compact(False, us, avail_nps, two_col=True)
        p1, p2 = st.columns([1.3, 1.0])
        if us.is_metric:
            P_val = p1.number_input("Basınç", value=70.0, min_value=0.01, step=1.0, key="tech_p_val")
            P_unit = p2.selectbox("Birim", ["Barg", "MPa", "PSI", "Bara"], key="tech_p_unit")
        else:
            P_val = p1.number_input("Basınç (psi)", value=1015.0, min_value=0.1, step=10.0, key="tech_p_val_imperial")
            P_unit = "PSI"
            p2.caption("psi-g")
        op_type = st.selectbox("İşlem Tipi", ["New Construction", "Hot Tap"], key="tech_op_type")
        location_class = st.selectbox("Konum Sınıfı", loc_list, index=0, key="tech_location")

    # Gelişmiş parametreler çekmecesi (progressive disclosure)
    with st.expander("⚙️ Gelişmiş Parametreler (Sıcaklık, F/T, CA, β, Tol., Sour)", expanded=(op_type == "Hot Tap")):
        g1, g2 = st.columns(2)
        if us.is_metric:
            design_temp = g1.number_input("Sıcaklık (°C)", value=20.0, step=5.0, key=f"tech_design_temp_{us.system}")
            CA_mm = g2.number_input("Korozyon Payı (mm)", value=1.5, min_value=0.0, step=0.1, key=f"tech_ca_{us.system}")
        else:
            design_temp = temp_f_to_c(
                g1.number_input("Sıcaklık (°F)", value=round(temp_c_to_f(20.0), 1), step=10.0, key=f"tech_design_temp_{us.system}")
            )
            CA_mm = length_in_to_mm(
                g2.number_input("Korozyon Payı (in)", value=0.06, min_value=0.0, step=0.01, key=f"tech_ca_{us.system}")
            )
        g3, g4 = st.columns(2)
        branch_angle_deg = g3.number_input("Branş Açısı β (°)", value=90.0, min_value=30.0, max_value=90.0, step=5.0, key="tech_branch_angle")
        mill_tol_percent = g4.number_input("Hadde Tol. (%)", value=12.5, min_value=0.0, max_value=25.0, step=0.5, key="tech_mill_tol")

        g5, g6 = st.columns(2)
        thickness_basis = g5.selectbox("Kalınlık Bazı", ["nominal", "minimum"], index=0, key="tech_thickness_basis")
        facility_type = g6.selectbox("Tesis Tipi", fac_list, index=0, key="tech_facility")

        g7, g8 = st.columns(2)
        d_hole_type = g7.radio("d_hole Bazı", ["ID", "OD"], index=0, horizontal=True, key="d_hole_type")
        is_sour_service = g8.checkbox("Ekşi Gaz (NACE)", value=False, key="tech_is_sour")

        s1, s2 = st.columns(2)
        r_seam = s1.selectbox("Ana Hat Dikiş", seam_opts, index=0, key="r_seam")
        b_seam = s2.selectbox("Branşman Dikiş", seam_opts, index=0, key="b_seam")
        run_data["seam_type"] = r_seam
        run_data["E"] = engine.get_joint_factor(r_seam)
        branch_data["seam_type"] = b_seam
        branch_data["E"] = engine.get_joint_factor(b_seam)

        calc_F, _ = engine.evaluate_design_factor(location_class, facility_type)
        use_custom_F = st.checkbox("Özel F Faktörü", value=False, key="tech_custom_f")
        F = st.selectbox("F", [0.80, 0.72, 0.60, 0.50, 0.40], index=1, key="tech_f_value") if use_custom_F else calc_F
        auto_T, _ = engine.get_temperature_derating_factor(design_temp)
        use_custom_T = st.checkbox("Özel T Faktörü", value=False, key="tech_custom_t")
        T_factor = st.number_input("T", value=float(auto_T), min_value=0.01, max_value=1.0, step=0.01, key="tech_t_value") if use_custom_T else auto_T

        hot_tap_flow_ms = None
        hot_tap_fluid = "gas"
        hot_tap_d_pen_mm = 2.0
        sleeve_pressure_containing = True
        if op_type == "Hot Tap":
            st.markdown("**Hot Tap Güvenlik (API RP 2201)**")
            ht1, ht2 = st.columns(2)
            hot_tap_fluid = ht1.selectbox("Akışkan", ["gas", "liquid"], key="tech_hot_fluid")
            hot_tap_flow_ms = ht2.number_input("Akış Hızı (m/s)", value=5.0, min_value=0.0, step=0.5, key="tech_hot_flow")
            hot_tap_d_pen_mm = st.number_input("d_pen (mm)", value=2.0, min_value=0.0, max_value=8.0, step=0.5, key="tech_hot_dpen")
            sleeve_pressure_containing = st.radio(
                "Manşon Basınç Sınırı",
                ["basınçlı", "takviye"],
                index=0,
                horizontal=True,
                key="tech_sleeve_pressure_radio",
            ) == "basınçlı"

    tech_tuple = (
        design_temp, op_type, P_val, P_unit, F, 1.0, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, run_data["seam_type"], location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    )
    _persist_inputs_snapshot(tech_tuple, run_data, branch_data, d_hole_type)
    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# ORTAK GÖRÜNÜMLER: Karar Özeti, Fitting Konfigürasyon, Detay Sekmeleri, Rapor
# ---------------------------------------------------------------------------
def _verdict_meta(ar: Dict[str, Any]):
    is_exempt = bool(ar.get("is_exempt", False))
    need_reinf = bool(ar.get("Need_Reinf", False))
    overall_pass = ar.get("overall_pass")
    angle_cond = (
        (overall_pass is not False)
        and (not need_reinf)
        and (ar.get("branch_angle_warning") == "INDIVIDUAL_STUDY_REQUIRED")
    )
    if is_exempt and (overall_pass is not False):
        return "exempt", "Standart Ürün Muafiyeti", "#2563EB"
    if need_reinf or overall_pass is False:
        return "fail", ("Takviye Gerekli (FAIL)" if need_reinf else "Yetersiz / Kontrol (FAIL)"), "#DC2626"
    if angle_cond:
        return "warn", "Koşullu Uygun (β < 85°)", "#D97706"
    return "pass", "Yeterli (PASS)", "#16A34A"


def _render_verdict_card(ar: Optional[Dict[str, Any]], dm_res: Optional[Dict[str, Any]], selected_fitting: str, us: UnitSystem, compact: bool = False) -> None:
    if not ar:
        st.info("Hesaplama bekleniyor.")
        return
    badge_cls, verdict_txt, bar_col = _verdict_meta(ar)
    a_req = float(ar.get("A_req", 0.0) or 0.0)
    a_avail = float(ar.get("A_avail", 0.0) or 0.0)
    margin_pct = ((a_avail - a_req) / a_req * 100.0) if a_req > 0 else 0.0
    dm_pill = ""
    if dm_res and selected_fitting:
        cmp_res = _evaluate_selected_fitting_against_recommendations(selected_fitting, dm_res.get("Recommendations", []))
        dm_pill = "DM Uyumlu" if cmp_res.get("matches_decision_matrix", True) else "DM Öneri Dışı"

    st.markdown(
        f'<span class="ux-badge {badge_cls}">{escape(verdict_txt)}</span> '
        + (f'<span class="ux-pill">{escape(dm_pill)}</span>' if dm_pill else ""),
        unsafe_allow_html=True,
    )
    ratio_pct = max(0.0, min(100.0, (a_avail / a_req * 100.0) if a_req > 0 else 100.0))
    _is_exempt_v = bool(ar.get("is_exempt", False))
    if _is_exempt_v:
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;font-size:0.83rem;margin-top:8px;">'
            f'<span>Alan Telafisi</span><span><strong>Muaf</strong> (Standart Ürün)</span></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;font-size:0.83rem;margin-top:8px;">'
            f'<span>Alan Telafisi</span>'
            f'<span><strong>{escape(us.fmt_area(a_avail, 0))}</strong> / {escape(us.fmt_area(a_req, 0))} ({margin_pct:+.1f}%)</span></div>'
            f'<div class="ux-progress"><div style="width:{ratio_pct:.1f}%;background:{bar_col};"></div></div>',
            unsafe_allow_html=True,
        )
    if ar.get("reinf_waiver_clause"):
        st.caption(f"Takviye Muafiyeti: ASME B31.8-2025 Para {ar['reinf_waiver_clause']} (A1–A4 bilgilendirme amaçlı)")
    if not compact:
        k1, k2 = st.columns(2)
        k1.metric("Gerekli (A_req)", us.fmt_area(a_req, 1))
        k2.metric("Mevcut (A_avail)", us.fmt_area(a_avail, 1))
        k3, k4 = st.columns(2)
        k3.metric("Delik (d_hole)", us.fmt_length(ar.get("d_hole", 0.0), 1))
        k4.metric("Etkin Zon (L_eff)", us.fmt_length(ar.get("L_eff", 0.0), 1))
    st.markdown(
        f'<table class="ux-area-table">'
        f'<tr><td>A1 — Ana Boru</td><td>{escape(us.fmt_area(float(ar.get("A1", 0) or 0), 1))}</td></tr>'
        f'<tr><td>A2 — Branşman</td><td>{escape(us.fmt_area(float(ar.get("A2", 0) or 0), 1))}</td></tr>'
        f'<tr><td>A3 — Kaynak</td><td>{escape(us.fmt_area(float(ar.get("A3", 0) or 0), 1))}</td></tr>'
        f'<tr><td>A4 — Pad / Sleeve</td><td>{escape(us.fmt_area(float(ar.get("A4", 0) or 0), 1))}</td></tr>'
        f'</table>',
        unsafe_allow_html=True,
    )
    if not ar.get("Pressure_Adequate", True):
        st.error("Barlow basınç dayanımı yetersiz.")
    auto_pad = ar.get("auto_pad", {})
    _is_olet_sel = "OLET" in str(selected_fitting or "").upper()
    if ar.get("Need_Reinf") and auto_pad.get("needed") and not ar.get("split_tee") and not _is_olet_sel and not ar.get("pad_prohibited"):
        if auto_pad.get("exceeds_zone") or not auto_pad.get("feasible", True):
            st.warning(
                f"Mevcut kalınlıkta gereken genişlik (D={us.fmt_length(auto_pad['D_pad_min'])}) zon/yükseklik limitini aşıyor; "
                f"daha kalın ped veya **Split Tee** seçin."
            )
        else:
            st.warning(f"Önerilen min. ped: **T={us.fmt_length(auto_pad['T_pad_min'])}**, **D={us.fmt_length(auto_pad['D_pad_min'])}**")
    ad = ar.get("area_details") or {}
    if ad.get("zone") or ad.get("components"):
        with st.expander("🧮 Sayısal İkame Detayı", expanded=False):
            for z in ad.get("zone", []):
                st.markdown(f"- {z.get('formula', '')}")
            for c in ad.get("components", []):
                vr = c.get("value")
                vs = us.fmt_area(float(vr)) if isinstance(vr, (int, float)) else "-"
                st.markdown(f"- **{c.get('code', '')}** = {vs}: `{c.get('formula', '')}`")


def _render_fitting_config_compact(
    key_prefix: str,
    dm_res: Optional[Dict[str, Any]],
    run_data: Dict[str, Any],
    branch_data: Dict[str, Any],
    tech_tuple: Tuple[Any, ...],
    d_hole_type: str,
    us: UnitSystem,
) -> Tuple[str, Dict[str, Any], Dict[str, Any], float, bool]:
    """Fitting tipi, otomatik boyut önerisi, kaynak/pad ve malzeme girdileri."""
    (
        design_temp, op_type, P_val, P_unit, F, E, T_factor, _CA_mm,
        _mill_tol, _basis, branch_angle_deg, _is_sour, _fac, _seam, _loc,
        _ht_flow, _ht_fluid, _ht_dpen, sleeve_pressure_pre,
    ) = tech_tuple
    rec_types = [r.get("Type", "") for r in (dm_res or {}).get("Recommendations", [])]
    rec_opts = {_map_rec_to_fitting_option(rt) for rt in rec_types if rt}

    sel_key = f"{key_prefix}_selected_fitting"
    if sel_key not in st.session_state:
        st.session_state[sel_key] = st.session_state.get("selected_fitting") or _FITTING_OPTIONS[0]
    if st.session_state[sel_key] not in _FITTING_OPTIONS:
        st.session_state[sel_key] = _FITTING_OPTIONS[0]

    selected_fitting = st.selectbox(
        "Bağlantı Tipi",
        _FITTING_OPTIONS,
        format_func=lambda x: f"⭐ {x}" if x in rec_opts else x,
        key=sel_key,
    )
    st.session_state.selected_fitting = selected_fitting
    spec = get_fitting_form_spec(selected_fitting)

    mat_choices = db.get_fitting_material_choices(selected_fitting)
    mat_list = list(mat_choices.keys()) + ["Manuel/Diğer"]
    pref_map = FittingMaterials.get_compatible_material(run_data.get("Standard"), run_data.get("Grade"), design_temp)
    pref_spec = pref_map.get("ButtWeld") if "TEE" in selected_fitting.upper() else pref_map.get("Forged")
    pref_std, pref_grd = db.parse_fitting_spec_label(pref_spec) if pref_spec else ("Manuel/Diğer", "Custom")

    _cur_fstd = st.session_state.get(f"{key_prefix}_fstd", pref_std)
    _pre_smys = 240.0
    if _cur_fstd in mat_choices:
        _c_grds = list(mat_choices[_cur_fstd].keys())
        _c_fgrd = st.session_state.get(f"{key_prefix}_fgrd", pref_grd if pref_grd in _c_grds else _c_grds[0])
        if _c_fgrd in mat_choices[_cur_fstd]:
            _pre_smys = float(mat_choices[_cur_fstd][_c_fgrd])
    elif pref_std in mat_choices and pref_grd in mat_choices[pref_std]:
        _pre_smys = float(mat_choices[pref_std][pref_grd])

    _is_split_tee_sel = "SPLIT TEE" in selected_fitting.upper()
    _default_slv_press = True if (op_type == "Hot Tap" or _is_split_tee_sel) else False
    sleeve_pressure = _default_slv_press if not spec["sleeve_radio"] else sleeve_pressure_pre
    if spec["sleeve_radio"]:
        st.session_state.setdefault(f"{key_prefix}_slv_press", "basınçlı" if _default_slv_press else "takviye")
        sleeve_pressure = st.radio(
            "Manşon Basınç Sınırı",
            ["basınçlı", "takviye"],
            horizontal=True,
            key=f"{key_prefix}_slv_press",
        ) == "basınçlı"
        st.session_state["sleeve_pressure_containing"] = sleeve_pressure

    try:
        proposal = _cached_fitting_dimensions(
            run=run_data, branch=branch_data, dm_res=dm_res or {},
            d_hole_type=d_hole_type, selected_fitting=selected_fitting,
            weld_legs={"inner": 0.0, "outer": 0.0}, pad_props={"has_pad": spec["pad"]},
            op_type=op_type, P_mpa=convert_pressure_to_mpa(P_val, P_unit),
            F=F, E=E, T=T_factor, fitting_smys=_pre_smys,
            sleeve_pressure_containing=sleeve_pressure,
            branch_angle_deg=branch_angle_deg,
        )
    except Exception:
        proposal = {}

    if proposal:
        st.caption(f"Oto: d_hole={us.fmt_length(proposal.get('d_hole_mm', 0))} · A_req={us.fmt_area(proposal.get('A_req_mm2', 0))}")

    weld_legs = {"inner": 0.0, "outer": 0.0}
    pad_props = {"has_pad": False}
    wp = (proposal or {}).get("weld", {})

    if spec["weld"] != "none":
        w_in_def = float(wp.get("w_inner_min", 6.0) or 6.0)
        w_out_def = float(
            (wp.get("hot_tap_leg_min") if (op_type == "Hot Tap" and sleeve_pressure and wp.get("hot_tap_leg_min")) else None)
            or wp.get("w_outer_min", 6.0)
            or 6.0
        )
        if spec["weld"] == "dual":
            cw1, cw2 = st.columns(2)
            wi = cw1.number_input(f"İç Bacak W₁ ({us.LENGTH_UNIT[us.system]})", value=w_in_def if us.is_metric else length_mm_to_in(w_in_def), min_value=0.0, step=0.5 if us.is_metric else 0.05, key=f"{key_prefix}_wi_{selected_fitting[:6]}_{us.system}")
            wo = cw2.number_input(f"Dış Bacak ({us.LENGTH_UNIT[us.system]})", value=w_out_def if us.is_metric else length_mm_to_in(w_out_def), min_value=0.0, step=0.5 if us.is_metric else 0.05, key=f"{key_prefix}_wo_{selected_fitting[:6]}_{us.system}")
            weld_legs["inner"] = wi if us.is_metric else length_in_to_mm(wi)
            weld_legs["outer"] = wo if us.is_metric else length_in_to_mm(wo)
        else:
            wi = st.number_input(f"Kaynak Bacağı W₁ ({us.LENGTH_UNIT[us.system]})", value=w_in_def if us.is_metric else length_mm_to_in(w_in_def), min_value=0.0, step=0.5 if us.is_metric else 0.05, key=f"{key_prefix}_wi_{selected_fitting[:6]}_{us.system}")
            weld_legs["inner"] = wi if us.is_metric else length_in_to_mm(wi)

    if spec["pad"]:
        pad_props["has_pad"] = True
        pp = (proposal or {}).get("pad", {})
        sp = (proposal or {}).get("sleeve", {})
        pt_def = float(sp.get("T_recommended_mm") or pp.get("T_pad_min") or 10.0)
        pd_def = float(sp.get("L_sleeve_min_mm") or pp.get("D_pad_min") or 350.0)
        cp1, cp2 = st.columns(2)
        pt = cp1.number_input(f"T_pad / T_s ({us.LENGTH_UNIT[us.system]})", value=pt_def if us.is_metric else length_mm_to_in(pt_def), min_value=0.0, step=1.0 if us.is_metric else 0.05, key=f"{key_prefix}_pt_{selected_fitting[:6]}_{us.system}")
        pd = cp2.number_input(f"D_pad / L_s ({us.LENGTH_UNIT[us.system]})", value=pd_def if us.is_metric else length_mm_to_in(pd_def), min_value=0.0, step=10.0 if us.is_metric else 0.5, key=f"{key_prefix}_pd_{selected_fitting[:6]}_{us.system}")
        pad_props["T_pad"] = pt if us.is_metric else length_in_to_mm(pt)
        pad_props["D_pad"] = pd if us.is_metric else length_in_to_mm(pd)

    mc1, mc2 = st.columns(2)
    f_std = mc1.selectbox("Fitting Std", mat_list, index=mat_list.index(pref_std) if pref_std in mat_list else 0, key=f"{key_prefix}_fstd")
    if f_std == "Manuel/Diğer":
        smys_in = mc2.number_input(
            f"SMYS ({us.PRESSURE_UNIT[us.system]})",
            value=240.0 if us.is_metric else pressure_from_mpa(240.0, "PSI"),
            min_value=1.0,
            step=5.0 if us.is_metric else 500.0,
            key=f"{key_prefix}_fsmys_m_{us.system}",
        )
        fitting_smys = smys_in if us.is_metric else pressure_to_mpa(smys_in, "PSI")
    else:
        grds = list(mat_choices[f_std].keys())
        f_grd = mc2.selectbox("Grade", grds, index=grds.index(pref_grd) if pref_grd in grds else 0, key=f"{key_prefix}_fgrd")
        fitting_smys = float(mat_choices[f_std][f_grd])
        run_key = db.make_run_pipe_key(run_data.get("Standard", ""), run_data.get("Grade", ""))
        compat = compare_pipe_fitting_materials(run_key, f_std, f_grd)
        if compat:
            with st.expander("🔍 Malzeme Uyumluluğu", expanded=False):
                for ln in compat:
                    if ln.strip() != "---":
                        st.markdown(ln)

    return selected_fitting, weld_legs, pad_props, fitting_smys, sleeve_pressure


def _render_recommendations_and_clauses(dm_res: Dict[str, Any]) -> None:
    """Mevcut render_recommendation_card bileşeni (Teknik temsil görseli korunur)."""
    for idx, rec in enumerate(dm_res.get("Recommendations", []), 1):
        render_recommendation_card(rec, idx)
    clause_trace = dm_res.get("ClauseTrace", [])
    clause_ids = sorted(set(extract_clause_ids(clause_trace)))
    if clause_ids:
        with st.expander("📜 ASME B31.8 Kloz Referansları", expanded=False):
            for cid in clause_ids:
                info = format_clause_reference(cid)
                if isinstance(info, dict):
                    st.markdown(f"**{info['id']}** — {info['title']}: {info['description']}")
                    note = get_clause_note(clause_trace, info["id"])
                    if note:
                        st.caption(f"Neden: {note}")


def _render_comparison_panel(dm_res: Dict[str, Any]) -> None:
    comp_table = create_fitting_comparison_table(dm_res.get("Recommendations", []))
    st.dataframe(comp_table, width="stretch")
    for ftype in sorted({r.get("Type") for r in dm_res.get("Recommendations", []) if r.get("Type")}):
        chars = get_fitting_details(ftype)
        if not chars:
            continue
        with st.expander(f"🔧 {ftype}", expanded=False):
            dc1, dc2 = st.columns(2)
            with dc1:
                st.markdown("**Avantajları:**")
                for adv in chars.get("advantages", []):
                    st.write(f"✅ {adv}")
            with dc2:
                st.markdown("**Dezavantajları:**")
                for dis in chars.get("disadvantages", []):
                    st.write(f"❌ {dis}")


def evaluate_sour_result(ar: Dict[str, Any], run_data: Dict[str, Any], eng_kwargs: Dict[str, Any], h2s_ppm: float) -> Dict[str, Any]:
    """Ana hat malzemesi için ekşi servis (NACE MR0175) değerlendirmesi."""
    rk = db.make_run_pipe_key(run_data.get("Standard", ""), run_data.get("Grade", ""))
    rp = db.PIPE_MATERIALS_PROPS.get(rk, {})
    return evaluate_sour_service_compliance(
        rp.get("Chem") or {"C": 0.12, "Mn": 1.20, "Si": 0.30, "S": 0.003, "P": 0.015},
        rp.get("Mech") or {"Hardness": "197 HB max"},
        is_sour_service=bool(eng_kwargs.get("is_sour_service", False)),
        wt_mm=float(ar.get("wt_h_net", 0) or 0),
        h2s_ppm=h2s_ppm, pressure_mpa=float(ar.get("P_MPa", 0) or 0), lang=get_language(),
    )


def _render_detail_tabs(ar: Dict[str, Any], dm_res: Optional[Dict[str, Any]], run_data: Dict[str, Any], branch_data: Dict[str, Any], selected_fitting: str, eng_kwargs: Dict[str, Any], key_prefix: str, h2s_ppm: Optional[float] = None) -> None:
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    ad = ar.get("area_details") or {}
    t1, t2, t3, t4, t5 = st.tabs([
        "📑 Hesap İzi",
        "🛡️ Kaynak & Hidrotest",
        "🔬 Metalurji & Sour",
        "📜 Clause Trace",
        "🆚 What-If",
    ])
    with t1:
        ca, cb = st.columns(2)
        with ca:
            st.markdown("**Takviye Bölgesi Limitleri**")
            for z in ad.get("zone") or []:
                st.markdown(f"- {z.get('formula', '')}")
            if not ad.get("zone"):
                st.markdown(f"- **L_eff = {us.fmt_length(ar.get('L_eff', 0))}**")
            st.markdown(f"- f_branch = {float(ar.get('f_branch', 1.0) or 1.0):.3f} · f_sleeve = {float(ar.get('f_sleeve', 1.0) or 1.0):.3f}")
        with cb:
            st.markdown(f"**Kalınlık Analizi ({str(eng_kwargs.get('thickness_basis', 'nominal')).upper()})**")
            st.markdown(f"- t_req (Ana Hat) = {us.fmt_length(ar.get('t_h_mm', 0), 3)} · Satın Alma: **{us.fmt_length(ar.get('t_order_h_mm', 0), 3)}**")
            st.markdown(f"- t_req (Branşman) = {us.fmt_length(ar.get('t_b_mm', 0), 3)} · Satın Alma: **{us.fmt_length(ar.get('t_order_b_mm', 0), 3)}**")
            st.markdown(f"- WT_net (h/b) = {us.fmt_length(ar.get('wt_h_net', 0), 3)} / {us.fmt_length(ar.get('wt_b_net', 0), 3)}")
    with t2:
        min_w = ar.get("min_welds", {})
        hydro = ar.get("hydrotest", {})
        cw1, cw2 = st.columns(2)
        cw1.info(
            f"**Kaynak (Fig. I-1.1-1)**\n"
            f"- Min Boğaz: **{us.fmt_length(min_w.get('t_c_min', 0))}**\n"
            f"- Min W₁: **{us.fmt_length(min_w.get('w_inner_min', 0))}**\n"
            f"- Min w_outer: **{us.fmt_length(min_w.get('w_outer_min', 0))}**"
        )
        tp_s = us.fmt_pressure_bar(hydro.get("P_test_bar", 0)) if us.is_metric else us.fmt_pressure(hydro.get("P_test_MPa", 0))
        cw2.info(
            f"**Hidrotest (Para 841.3.2)**\n"
            f"- Basınç: **{tp_s}** ({hydro.get('test_factor', 1.25)}× MAOP)\n"
            f"- Gerilme: **%{float(hydro.get('stress_smys_ratio', 0) or 0) * 100:.1f} SMYS**\n"
            f"- Durum: **{hydro.get('status', 'OK')}**"
        )
        if eng_kwargs.get("op_type") == "Hot Tap" and ar.get("hot_tap"):
            ht = ar["hot_tap"]
            flow = ht.get("flow_assessment") or {}
            st.markdown("**Hot Tap Güvenlik (API RP 2201 / Battelle)**")
            st.caption(
                f"Barlow P_safe={us.fmt_pressure(ht.get('P_safe_MPa', 0))} · "
                f"Shell P_max={us.fmt_pressure(ht.get('P_safe_shell_MPa', ht.get('P_safe_MPa', 0)))} · "
                f"t_eff={us.fmt_length(ht.get('t_effective_mm', 0))} · "
                f"Ön ısıtma ≥ {ht.get('preheat_min_c', '-')} °C · "
                f"Maks. ısı ≤ {ht.get('max_heat_input_kj_mm', '-')} kJ/mm · "
                f"Cutter ≤ {us.fmt_length(ht.get('cutter_max_od_mm', 0))}"
            )
            if ht.get("pass") is False:
                st.error("İşletme basıncı Barlow P_safe sınırını aşıyor — basınç düşürme zorunludur.")
            st.caption(f"Soğuma: {flow.get('cooling', '-')} · Burn-through: {flow.get('burn_through_risk', '-')} · HICC: {flow.get('hicc_risk', '-')}")
        st_res = ar.get("split_tee")
        if st_res:
            st.markdown("**Split Tee / Full Encirclement Sleeve (Appendix F)**")
            pe = st_res.get("pressurized") or {}
            st.caption(
                f"A_R={us.fmt_area(float(st_res.get('A_R', 0)))} · A_avail={us.fmt_area(float(st_res.get('A_avail', 0)))} · "
                f"T_s={us.fmt_length(float(st_res.get('T_sleeve_mm', 0)))} / L_s={us.fmt_length(float(st_res.get('sleeve_length_mm', 0)))}"
            )
            if pe:
                st.caption(
                    f"t_hoop={us.fmt_length(float(pe.get('t_hoop_mm', 0)))} · E={pe.get('E_factor', '-')} · "
                    f"Uç kaynak: {us.fmt_length(float(pe.get('end_fillet_leg_min_mm', 0)))}–{us.fmt_length(float(pe.get('end_fillet_leg_max_mm', 0)))}"
                )
                if not pe.get("pass", True):
                    st.error(pe.get("recommendation", "Basınçlı manşon kriteri sağlanmıyor."))
        sif = ar.get("sif") or {}
        cs = ar.get("combined_stress") or {}
        if sif or cs:
            st.caption(
                f"SIF: ii={sif.get('ii', '-')}, io={sif.get('io', '-')} · "
                f"Von Mises={cs.get('von_mises_mpa', '-')} / İzin verilen={cs.get('allowable_mpa', '-')} MPa"
            )
        if ("PAD" in str(selected_fitting or "").upper() or "SADDLE" in str(selected_fitting or "").upper()) and ar.get("weep_hole_spec"):
            st.caption(f"Vent deliği (weep hole): {ar['weep_hole_spec']}")
        if ar.get("Final_Action"):
            st.info(f"**Nihai Aksiyon:** {ar['Final_Action']}")
    with t3:
        if h2s_ppm is None:
            h2s_ppm = st.number_input("H₂S (ppm)", value=0.0, min_value=0.0, step=1.0, key=f"{key_prefix}_h2s")
        sr = evaluate_sour_result(ar, run_data, eng_kwargs, h2s_ppm)
        st.markdown(f"- **CE_IIW:** `{sr['ce_data']['CE_IIW']}` · **P_cm:** `{sr['ce_data']['P_cm']}`")
        st.markdown(f"- **NACE MR0175:** `{'UYGUN' if sr['compliant'] else 'UYGUN DEĞİL'}` · **PWHT:** `{'ZORUNLU' if sr['pwht_required'] else 'Hayır'}`")
    with t4:
        if ar.get("messages"):
            show_engine_messages(ar["messages"])
        render_trace_block(ar.get("ClauseTrace", []), ar.get("Assumptions", []), title="Standart Referansları")
    with t5:
        render_whatif_comparison(ar, run_data, branch_data, selected_fitting, eng_kwargs)


def _render_report_panel(ar: Dict[str, Any], run_data: Dict[str, Any], branch_data: Dict[str, Any], selected_fitting: str, eng_kwargs: Dict[str, Any], key_prefix: str) -> None:
    r1, r2, r3 = st.columns(3)
    proj_name = r1.text_input("Proje Adı", value="Doğalgaz Boru Hattı Branşman Tasarımı", key=f"{key_prefix}_proj")
    doc_no = r2.text_input("Doküman No", value="CALC-ASME-B31.8-001", key=f"{key_prefix}_doc")
    rev_no = r3.text_input("Revizyon", value="0", key=f"{key_prefix}_rev")
    r4, r5, r6 = st.columns(3)
    prep_by = r4.text_input("Hazırlayan", value="Boru Hattı Tasarım Mühendisi", key=f"{key_prefix}_prep")
    checked_by = r5.text_input("Kontrol Eden", value="Kontrol Mühendisi", key=f"{key_prefix}_chk")
    approved_by = r6.text_input("Onaylayan", value="Onay Mühendisi", key=f"{key_prefix}_app")

    c1, c2 = st.columns(2)
    with c1:
        try:
            html_report = _cached_html_report(
                eng_kwargs.get("P_val", 0), eng_kwargs.get("P_unit", "Barg"),
                eng_kwargs.get("F", 0.72), eng_kwargs.get("E", 1.0),
                eng_kwargs.get("T_factor", 1.0), eng_kwargs.get("CA_mm", 0.0),
                eng_kwargs.get("op_type", "New Construction"), eng_kwargs.get("design_temp", 20.0),
                eng_kwargs.get("mill_tol_percent", 12.5), eng_kwargs.get("thickness_basis", "nominal"),
                eng_kwargs.get("branch_angle_deg", 90.0), eng_kwargs.get("location_class"),
                eng_kwargs.get("facility_type"), eng_kwargs.get("seam_type"),
                eng_kwargs.get("fitting_smys", 240.0), eng_kwargs.get("hot_tap_flow_ms"),
                eng_kwargs.get("hot_tap_fluid", "gas"), eng_kwargs.get("hot_tap_d_pen_mm", 2.0),
                eng_kwargs.get("sleeve_pressure_containing", True),
                eng_kwargs.get("weld_legs", {"inner": 0.0, "outer": 0.0}),
                eng_kwargs.get("pad_props", {"has_pad": False}),
                run_data, branch_data, ar,
                proj_name, doc_no, rev_no, prep_by, checked_by, approved_by, lang=get_language(),
                d_hole_type=eng_kwargs.get("d_hole_type", st.session_state.get("d_hole_type", "ID")),
            )
            st.download_button(
                "📥 HTML Hesap Dosyasını İndir",
                data=html_report.encode("utf-8"),
                file_name=f"{_safe_filename(doc_no)}_ASME_B31.8.html",
                mime="text/html; charset=utf-8",
                width="stretch",
                type="primary",
                key=f"{key_prefix}_html_dl",
            )
        except Exception as exc:
            logging.getLogger(__name__).info("HTML rapor hatasi: %s", exc)
            st.error("HTML rapor oluşturulamadı.")
    with c2:
        if st.button("📄 PDF Hesap Föyü Oluştur", width="stretch", key=f"{key_prefix}_pdf_btn"):
            try:
                meta = ReportMeta(
                    project_name=proj_name, doc_number=doc_no, revision=rev_no,
                    prepared_by=prep_by, checked_by=checked_by, approved_by=approved_by,
                    revision_history=[{"rev": rev_no, "date": "2026", "desc": "Revizyon"}],
                )
                with tempfile.TemporaryDirectory() as tmpdir:
                    p = os.path.join(tmpdir, f"{_safe_filename(doc_no)}_dossier.pdf")
                    res = build_pdf_report(
                        ar, meta, p, run_data=run_data, branch_data=branch_data,
                        pad_props=eng_kwargs.get("pad_props", {}),
                        weld_legs=eng_kwargs.get("weld_legs", {}),
                        fitting_type=selected_fitting,
                    )
                    if res["error"]:
                        st.warning(res["error"])
                    else:
                        with open(p, "rb") as f:
                            st.download_button(
                                "⬇️ PDF İndir",
                                data=f.read(),
                                file_name=f"{_safe_filename(doc_no)}_dossier.pdf",
                                mime="application/pdf",
                                width="stretch",
                                key=f"{key_prefix}_pdf_dl",
                            )
            except Exception as exc:
                logging.getLogger(__name__).info("PDF rapor hatasi: %s", exc)
                st.error("PDF oluşturulamadı.")


def _sync_state(dm_res, ar, eff_kwargs, run_data, branch_data, selected_fitting):
    st.session_state.dm_results = dm_res
    st.session_state.analysis_results = ar
    if eff_kwargs:
        st.session_state.eng_kwargs = eff_kwargs
        st.session_state.analysis_eng_kwargs = eff_kwargs
        st.session_state.analysis_snapshot = dict(
            eff_kwargs, selected_fitting=selected_fitting, run_data=run_data, branch_data=branch_data
        )
    st.session_state.run_data = run_data
    st.session_state.branch_data = branch_data
    st.session_state.selected_fitting = selected_fitting


# ---------------------------------------------------------------------------
# MİMARİ 1: CAD WORKBENCH (Onshape / Shapr3D / ANSYS — 3 Sütunlu Canlı)
# ---------------------------------------------------------------------------
def render_workbench_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Kalıcı sol menü kalabalığı olmadan 3 sütunlu anlık tepkili CAD çalışma alanı."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    tb_l, tb_r = st.columns([3.0, 1.4])
    with tb_r:
        _render_top_popovers("wb")

    col_in, col_mid, col_out = st.columns([1.2, 1.85, 1.1], gap="small")
    with col_in:
        with st.container(border=True):
            st.markdown("##### Tasarım Girdileri")
            tech_tuple, run_data, branch_data, d_hole_type = _render_compact_inputs("workbench")
            (
                design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
                mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
                facility_type, seam_type, location_class,
                hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
            ) = tech_tuple
            # Fitting formu için güncel dm_res'i ÖNCE hesapla (bayat/None dm_res hatasını önler)
            _wb_sel_pre = st.session_state.get("wb_selected_fitting") or st.session_state.get("selected_fitting") or _FITTING_OPTIONS[0]
            _, _wb_dm_pre, _ = _preview_from_tuple(tech_tuple, run_data, branch_data, d_hole_type, _wb_sel_pre)
            st.markdown("---")
            sel_fit, weld_legs, pad_props, fitting_smys, slv_press = _render_fitting_config_compact(
                "wb", _wb_dm_pre, run_data, branch_data, tech_tuple, d_hole_type, us
            )

    ar, dm_res, eff_kw = _preview_from_tuple(
        tech_tuple, run_data, branch_data, d_hole_type, sel_fit,
        pad_props=pad_props, weld_legs=weld_legs, fitting_smys=fitting_smys,
        sleeve_pressure_containing=slv_press,
    )
    _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)

    with tb_l:
        st.markdown(
            f'<div class="ux-topbar">'
            f'<span class="ux-mode-tag">B31.8 Designer · CAD Workbench</span>'
            f'<span class="ux-pill">{escape(str(run_data["NPS"]))}" {escape(str(run_data["Grade"]))} × '
            f'{escape(str(branch_data["NPS"]))}" {escape(str(branch_data["Grade"]))} · '
            f'{P_val} {escape(str(P_unit))} · β={branch_angle_deg:.0f}°</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col_mid:
        with st.container(border=True):
            t2d, t3d, tdm, tcmp = st.tabs([
                "📐 2D Kesit", "🧊 3D CAD", "📊 Karar Matrisi", "📋 Öneriler & Tablo",
            ])
            with t2d:
                if ar:
                    svg = build_section_svg(run_data, branch_data, ar, sel_fit, pad_props, weld_legs, branch_angle_deg, width_px=820)
                    st.components.v1.html(svg, height=580, scrolling=False)
                else:
                    st.info("Geçerli geometri ile 2D kesit anında çizilir.")
            with t3d:
                if ar:
                    render_branch_3d(run_data, branch_data, ar, sel_fit, pad_props, weld_legs, branch_angle_deg, height=540)
            with tdm:
                if dm_res and dm_res.get("status") != "FAIL":
                    st.plotly_chart(create_decision_matrix_figure(dm_res["Stress_Ratio"], dm_res["d_ratio"], op_type), width="stretch")
                elif dm_res and dm_res.get("errors"):
                    for err in dm_res["errors"]:
                        st.error(err)
            with tcmp:
                if dm_res and dm_res.get("status") != "FAIL":
                    _render_comparison_panel(dm_res)
                    _render_recommendations_and_clauses(dm_res)

    with col_out:
        with st.container(border=True):
            st.markdown("##### Canlı Sonuç")
            _render_verdict_card(ar, dm_res, sel_fit, us, compact=True)
            if ar:
                with st.popover("📥 Rapor İndir (HTML / PDF)", width="stretch"):
                    _render_report_panel(ar, run_data, branch_data, sel_fit, eff_kw, "wb_rep")
                with st.expander("🔍 Tüm Detay Sekmeleri", expanded=False):
                    _render_detail_tabs(ar, dm_res, run_data, branch_data, sel_fit, eff_kw, "wb_det")

    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MİMARİ 2: MÜHENDİSLİK HESAP DEFTERİ (Mathcad / Linear / Notion)
# ---------------------------------------------------------------------------
def render_sheet_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Solda 4 sakin bölüm başlığı, sağda bol boşluklu tek odaklı mühendislik kağıdı."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    _keep_inputs_alive()
    if "sheet_chapter" not in st.session_state:
        st.session_state.sheet_chapter = 1
    ch = int(st.session_state.sheet_chapter)

    tb_l, tb_r = st.columns([3.0, 1.4])
    with tb_r:
        _render_top_popovers("sh")

    rail, sheet = st.columns([0.28, 1.0], gap="medium")
    with rail:
        with st.container(border=True):
            st.markdown("**Bölümler**")
            chapters = [
                (1, "01 · Hat ve İşletme"),
                (2, "02 · Matris ve Fitting"),
                (3, "03 · Alan Telafisi & Kesit"),
                (4, "04 · Güvenlik & Rapor"),
            ]
            for num, label in chapters:
                if st.button(label, key=f"sh_ch_{num}", width="stretch", type="primary" if ch == num else "secondary"):
                    st.session_state.sheet_chapter = num
                    st.rerun()
            st.caption(f"Birim: {us.describe()['system'].capitalize()} · {__version_label__}")

    with sheet:
        with st.container(border=True):
            if ch == 1:
                st.markdown("#### 01 · Hat ve İşletme Parametreleri")
                tech_tuple, run_data, branch_data, d_hole_type = _render_compact_inputs("sheet")
                sel_fit = st.session_state.get("selected_fitting") or _FITTING_OPTIONS[0]
                ar, dm_res, eff_kw = compute_live_studio_preview(
                    tech_tuple[2], tech_tuple[3], tech_tuple[4], tech_tuple[5], tech_tuple[6], tech_tuple[7],
                    tech_tuple[1], tech_tuple[0], run_data, branch_data, sel_fit,
                    mill_tol_percent=tech_tuple[8], thickness_basis=tech_tuple[9],
                    branch_angle_deg=tech_tuple[10], location_class=tech_tuple[14],
                    facility_type=tech_tuple[12], seam_type=tech_tuple[13],
                    hot_tap_flow_ms=tech_tuple[15], hot_tap_fluid=tech_tuple[16],
                    hot_tap_d_pen_mm=tech_tuple[17], sleeve_pressure_containing=tech_tuple[18],
                    d_hole_type=d_hole_type, lang=get_language(),
                )
                eff_kw["is_sour_service"] = tech_tuple[11]
                _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)
            else:
                tech_tuple, run_data, branch_data, d_hole_type = _get_inputs_snapshot()
                dm_res = st.session_state.get("dm_results")
                ar = st.session_state.get("analysis_results")
                eff_kw = st.session_state.get("analysis_eng_kwargs") or {}
                sel_fit = st.session_state.get("selected_fitting") or _FITTING_OPTIONS[0]

                if ch == 2:
                    st.markdown("#### 02 · Karar Matrisi ve Fitting Seçimi")
                    if not dm_res:
                        ar, dm_res, eff_kw = _preview_from_tuple(tech_tuple, run_data, branch_data, d_hole_type, sel_fit)
                        _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)
                    c_l, c_r = st.columns([1.2, 1.0], gap="medium")
                    with c_l:
                        if dm_res and dm_res.get("status") != "FAIL":
                            st.plotly_chart(create_decision_matrix_figure(dm_res["Stress_Ratio"], dm_res["d_ratio"], tech_tuple[1]), width="stretch")
                            _render_comparison_panel(dm_res)
                            with st.expander("📖 Detaylı Öneriler (Teknik Temsil Görselleri)", expanded=False):
                                _render_recommendations_and_clauses(dm_res)
                        elif dm_res and dm_res.get("errors"):
                            for err in dm_res["errors"]:
                                st.error(err)
                    with c_r:
                        sel_fit, wl, pp, fs, sp = _render_fitting_config_compact("sh", dm_res, run_data, branch_data, tech_tuple, d_hole_type, us)
                        ar, dm_res, eff_kw = _preview_from_tuple(
                            tech_tuple, run_data, branch_data, d_hole_type, sel_fit,
                            pad_props=pp, weld_legs=wl, fitting_smys=fs, sleeve_pressure_containing=sp,
                        )
                        _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)

                elif ch == 3:
                    st.markdown("#### 03 · Alan Telafisi ve Kesit Doğrulaması")
                    if ar:
                        _render_verdict_card(ar, dm_res, sel_fit, us)
                        vm = st.radio("Görünüm", ["2D Kesit", "3D CAD"], horizontal=True, label_visibility="collapsed", key="sh_vis_mode")
                        if vm == "2D Kesit":
                            svg = build_section_svg(run_data, branch_data, ar, sel_fit, eff_kw.get("pad_props", {}), eff_kw.get("weld_legs", {}), tech_tuple[10], width_px=860)
                            st.components.v1.html(svg, height=600, scrolling=False)
                        else:
                            render_branch_3d(run_data, branch_data, ar, sel_fit, eff_kw.get("pad_props", {}), eff_kw.get("weld_legs", {}), tech_tuple[10], height=560)
                    else:
                        st.info("Önce Bölüm 01 ve 02'de girdileri kontrol edin.")

                elif ch == 4:
                    st.markdown("#### 04 · Güvenlik, Metalurji ve Resmi Rapor")
                    if ar:
                        _render_detail_tabs(ar, dm_res, run_data, branch_data, sel_fit, eff_kw, "sh_det")
                        st.markdown("---")
                        st.markdown("##### Raporlama ve İndirme")
                        _render_report_panel(ar, run_data, branch_data, sel_fit, eff_kw, "sh_rep")
                    else:
                        st.info("Rapor için önce analiz tamamlanmalıdır.")

            st.markdown("---")
            fn1, fn2, fn3 = st.columns([1, 2, 1])
            if fn1.button("← Önceki Bölüm", key="sh_prev", disabled=(ch == 1), width="stretch"):
                st.session_state.sheet_chapter = ch - 1
                st.rerun()
            fn2.caption(f"Bölüm {ch} / 4")
            if fn3.button("Sonraki Bölüm →", key="sh_next", disabled=(ch == 4), type="primary", width="stretch"):
                st.session_state.sheet_chapter = ch + 1
                st.rerun()

    badge_html = ""
    if ar:
        bc, vt, _ = _verdict_meta(ar)
        badge_html = f'<span class="ux-badge {bc}">{escape(vt)}</span>'
    with tb_l:
        st.markdown(
            f'<div class="ux-topbar">'
            f'<span class="ux-mode-tag">ASME B31.8 Hesap Defteri</span>'
            f'{badge_html}'
            f'<span class="ux-pill">{escape(str(run_data["NPS"]))}" × {escape(str(branch_data["NPS"]))}" · {tech_tuple[2]} {escape(str(tech_tuple[3]))}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MİMARİ 3: KILAVUZLU KOMUT MERKEZİ (Stripe / Modern 4 Adımlı Akış)
# ---------------------------------------------------------------------------
def render_guided_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Her ekranda tek bir net görev + tıklanabilir görsel fitting seçim kartları."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    _keep_inputs_alive()
    if "guided_stage" not in st.session_state:
        st.session_state.guided_stage = 1
    gs = int(st.session_state.guided_stage)

    # Üst minimal 4'lü ilerleme çubuğu + Ayarlar/Geçmiş popover'ları
    n1, n2, n3, n4, npop = st.columns([1, 1, 1, 1, 1.35])
    if n1.button("1. Boru & Basınç", key="gd_s1", width="stretch", type="primary" if gs == 1 else "secondary"):
        st.session_state.guided_stage = 1
        st.rerun()
    if n2.button("2. Fitting Seçimi", key="gd_s2", width="stretch", type="primary" if gs == 2 else "secondary"):
        st.session_state.guided_stage = 2
        st.rerun()
    if n3.button("3. Doğrulama & CAD", key="gd_s3", width="stretch", type="primary" if gs == 3 else "secondary"):
        st.session_state.guided_stage = 3
        st.rerun()
    if n4.button("4. Rapor", key="gd_s4", width="stretch", type="primary" if gs == 4 else "secondary"):
        st.session_state.guided_stage = 4
        st.rerun()
    with npop:
        _render_top_popovers("gd")

    if gs == 1:
        tech_tuple, run_data, branch_data, d_hole_type = _render_compact_inputs("guided")
        r_od = float(run_data.get("OD_mm", 0) or 0)
        b_od = float(branch_data.get("OD_mm", 0) or 0)
        dd_pct = (b_od / r_od * 100.0) if r_od > 0 else 0.0
        p_mpa = float(convert_pressure_to_mpa(tech_tuple[2], tech_tuple[3]) or 0.0)
        _wt_nom = float(run_data.get("WT_mm", 1) or 1)
        _ca = float(tech_tuple[7] or 0.0)
        _tol_f = max(0.01, 1.0 - float(tech_tuple[8] or 0.0) / 100.0)
        wt = max((_wt_nom * _tol_f - _ca) if tech_tuple[9] == "minimum" else (_wt_nom - _ca), 0.1)
        smys = max(float(run_data.get("SMYS_MPa", 240) or 240), 1.0)
        hsr_est = (p_mpa * r_od / (2.0 * wt * smys)) * 100.0

        f1, f2 = st.columns([2, 1])
        f1.markdown(
            f'<div class="ux-card-subtle">'
            f'<span class="ux-pill">d/D = %{dd_pct:.1f}</span> '
            f'<span class="ux-pill">Ön Hoop Stres ≈ %{hsr_est:.1f} SMYS</span> '
            f'<span class="ux-pill">F = {tech_tuple[4]:.2f} · T = {tech_tuple[6]:.3f}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if f2.button(
            "Uygun Fittingleri Gör →",
            type="primary",
            width="stretch",
            key="gd_next_1",
            on_click=lambda: st.session_state.__setitem__("guided_stage", 2),
        ):
            pass
        # Stage 1'den çıkarken mevcut girdiler snapshot'a kaydedildi; hesap Stage 2'de otomatik yapılır
        return tech_tuple, run_data, branch_data, d_hole_type

    tech_tuple, run_data, branch_data, d_hole_type = _get_inputs_snapshot()
    sel_fit = st.session_state.get("selected_fitting") or _FITTING_OPTIONS[0]
    if discard_stale_analysis(dict(
        _analysis_inputs(tech_tuple, run_data, branch_data, d_hole_type), selected_fitting=sel_fit
    )):
        st.session_state.dm_results = None
    dm_res = st.session_state.get("dm_results")
    ar = st.session_state.get("analysis_results")
    eff_kw = st.session_state.get("analysis_eng_kwargs") or {}

    if not dm_res:
        ar, dm_res, eff_kw = _preview_from_tuple(tech_tuple, run_data, branch_data, d_hole_type, sel_fit)
        _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)

    if gs == 2:
        recs = (dm_res or {}).get("Recommendations", [])
        if recs:
            st.markdown("##### Önerilen Fittingler (Seçmek için kart butonuna tıklayın)")
            card_cols = st.columns(min(3, len(recs)))
            for i, rec in enumerate(recs[:3]):
                with card_cols[i]:
                    with st.container(border=True):
                        img_p = rec.get("Img", "") or fitting_asset_path(rec.get("Type", ""))
                        if img_p and os.path.exists(img_p):
                            st.image(img_p, width="stretch")
                        st.markdown(f"**{rec.get('Type', '-')}**")
                        st.caption(f"Öncelik: {rec.get('Priority', '-')} · Teknik temsil (öneri)")
                        mapped = _map_rec_to_fitting_option(rec.get("Type", ""))
                        def _pick_gd_fit(m=mapped):
                            st.session_state["gd_selected_fitting"] = m
                            st.session_state["selected_fitting"] = m
                        st.button("Seç", key=f"gd_pick_{i}", width="stretch", type="primary" if sel_fit == mapped else "secondary", on_click=_pick_gd_fit)

        cl, cr = st.columns([1.15, 1.0], gap="medium")
        with cl:
            with st.container(border=True):
                tm, tc, tr = st.tabs(["📊 Karar Matrisi", "📋 Karşılaştırma", "📖 Detaylı Öneriler & Klozlar"])
                with tm:
                    if dm_res and dm_res.get("status") != "FAIL":
                        st.plotly_chart(create_decision_matrix_figure(dm_res["Stress_Ratio"], dm_res["d_ratio"], tech_tuple[1]), width="stretch")
                    elif dm_res and dm_res.get("errors"):
                        for err in dm_res["errors"]:
                            st.error(err)
                with tc:
                    if dm_res and dm_res.get("status") != "FAIL":
                        _render_comparison_panel(dm_res)
                with tr:
                    if dm_res and dm_res.get("status") != "FAIL":
                        _render_recommendations_and_clauses(dm_res)
        with cr:
            with st.container(border=True):
                st.markdown("##### Seçili Bağlantı Ölçüleri")
                sel_fit, wl, pp, fs, sp = _render_fitting_config_compact("gd", dm_res, run_data, branch_data, tech_tuple, d_hole_type, us)
                if st.button("Analizi Doğrula →", type="primary", width="stretch", key="gd_next_2"):
                    ar, dm_res, eff_kw = _preview_from_tuple(
                        tech_tuple, run_data, branch_data, d_hole_type, sel_fit,
                        pad_props=pp, weld_legs=wl, fitting_smys=fs, sleeve_pressure_containing=sp,
                    )
                    _sync_state(dm_res, ar, eff_kw, run_data, branch_data, sel_fit)
                    st.session_state.guided_stage = 3
                    st.rerun()

    elif gs == 3:
        if ar:
            cl, cr = st.columns([1.22, 1.0], gap="medium")
            with cl:
                with st.container(border=True):
                    vm = st.radio("Görünüm", ["2D Kesit", "3D CAD"], horizontal=True, label_visibility="collapsed", key="gd_vis_mode")
                    if vm == "2D Kesit":
                        svg = build_section_svg(run_data, branch_data, ar, sel_fit, eff_kw.get("pad_props", {}), eff_kw.get("weld_legs", {}), tech_tuple[10], width_px=860)
                        st.components.v1.html(svg, height=580, scrolling=False)
                    else:
                        render_branch_3d(run_data, branch_data, ar, sel_fit, eff_kw.get("pad_props", {}), eff_kw.get("weld_legs", {}), tech_tuple[10], height=560)
            with cr:
                with st.container(border=True):
                    st.markdown("##### Doğrulama Özeti")
                    _render_verdict_card(ar, dm_res, sel_fit, us)
            with st.container(border=True):
                _render_detail_tabs(ar, dm_res, run_data, branch_data, sel_fit, eff_kw, "gd_det")
        else:
            st.info("Önce Fitting Seçimi adımında doğrulamayı çalıştırın.")
        b1, b2 = st.columns(2)
        if b1.button("← Fitting Seçimi", key="gd_prev_3", width="stretch"):
            st.session_state.guided_stage = 2
            st.rerun()
        if b2.button("Raporlamaya Geç →", key="gd_next_3", type="primary", width="stretch"):
            st.session_state.guided_stage = 4
            st.rerun()

    elif gs == 4:
        with st.container(border=True):
            st.markdown("#### Raporlama ve Resmi Hesap Föyü")
            if ar:
                _render_report_panel(ar, run_data, branch_data, sel_fit, eff_kw, "gd_rep")
            else:
                st.info("Rapor oluşturmak için önce analizi tamamlayın.")
        b1, b2 = st.columns(2)
        if b1.button("← Doğrulama & CAD", key="gd_prev_4", width="stretch"):
            st.session_state.guided_stage = 3
            st.rerun()
        if b2.button("🔄 Yeni Analiz Başlat", key="gd_reset_4", width="stretch"):
            for _k in ("_modes_last_inputs", "selected_fitting", "gd_selected_fitting", "analysis_snapshot"):
                st.session_state.pop(_k, None)
            st.session_state.guided_stage = 1
            st.session_state.step = 1
            st.session_state.dm_results = None
            st.session_state.analysis_results = None
            st.rerun()

    return tech_tuple, run_data, branch_data, d_hole_type
