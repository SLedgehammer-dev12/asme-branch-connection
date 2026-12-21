"""
ASME B31.8 Pipeline Designer — Ayarlanabilir Arayüz Modları
(`wizard`: Kılavuzlu Sihirbaz, `studio`: Canlı CAD Stüdyosu, `field`: Saha / Tablet Modu)

Sorumluluk sınırı: Bu modül yalnızca mevcut motor ve UI bileşenlerini farklı
ergonomik yerleşimlerde düzenler. Mühendislik formülleri veya kod hesaplamaları
burada yeniden yazılmaz; tüm değerler `engine.PipelineExpertEngine` çıktılarından okunur.
"""

from html import escape
from typing import Any, Callable, Dict, List, Optional, Tuple

import streamlit as st

from engine import (
    PipelineExpertEngine,
    convert_pressure_to_mpa,
    propose_fitting_dimensions,
)
from i18n import get_language, t
from ui.ui_2d_section import build_section_svg
from ui.ui_3d_viewer import render_branch_3d
from ui.ui_analysis import (
    FITTING_FORM_SPEC,
    _cached_html_report,
    _render_fitting_form,
    _safe_filename,
    get_fitting_form_spec,
    render_analysis_results,
    render_fitting_analysis,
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
from ui.ui_recommendations import (
    _dm_inputs_stale,
    render_step1_recommendations,
    render_step2_recommendations,
)
from ui.ui_utils import (
    render_recommendation_card,
    render_trace_block,
    show_engine_messages,
)
from engine import (
    PipelineExpertEngine,
    _evaluate_selected_fitting_against_recommendations,
    convert_pressure_to_mpa,
    evaluate_sour_service_compliance,
    propose_fitting_dimensions,
)
from reporting.pdf import ReportMeta, build_pdf_report
import fitting_database as db
import logging
import os
import tempfile
from datetime import datetime
from version import __version_label__
from units import UnitSystem

_PREVIEW_FITTINGS = [
    "REINFORCING PAD",
    "WELDOLET / SOCKOLET / OLET",
    "SOCKOLET (Socket-Weld, ≤ NPS 2)",
    "WELDING TEE (Factory)",
    "SPLIT TEE",
    "FULL ENCIRCLEMENT SLEEVE",
    "SADDLE (Half-Sleeve)",
    "FABRICATED BRANCH (Takviyesiz)",
]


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

        # Öntanımlı ölçüler girilmemişse motor önerisinden doldur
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
                    "D_pad": float(slv_p.get("L_sleeve_min_mm") or pad_p.get("D_pad_min") or float(branch_data.get("OD_mm", 200.0)) * 1.6),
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
        eff_kwargs = {
            "P_val": P_val, "P_unit": P_unit, "F": F, "E": E, "T_factor": T_factor,
            "CA_mm": CA_mm, "op_type": op_type, "design_temp": design_temp,
            "weld_legs": eff_weld, "pad_props": eff_pad, "fitting_smys": fitting_smys,
            "branch_angle_deg": branch_angle_deg, "d_hole_type": d_hole_type,
        }
        return ar, dm_res, eff_kwargs
    except Exception:
        return None, None, {}


def build_field_safety_summary(
    ar: Optional[Dict[str, Any]],
    dm_res: Optional[Dict[str, Any]],
    run_data: Optional[Dict[str, Any]],
    P_val: float,
    P_unit: str,
    op_type: str,
) -> Dict[str, Any]:
    """Saha / Tablet Güvenlik Kapısı için özet sözlük üretir (motor değerlerini okur)."""
    p_op_mpa = float(convert_pressure_to_mpa(P_val, P_unit) or 0.0)
    wt_h_net = float((ar or {}).get("wt_h_net") or (run_data or {}).get("WT_mm") or 0.0)
    ht = (ar or {}).get("hot_tap") if isinstance((ar or {}).get("hot_tap"), dict) else None
    notes: List[str] = []

    if ht:
        p_safe = float(ht.get("P_safe_MPa", 0.0) or 0.0)
        t_eff = float(ht.get("t_eff_mm", wt_h_net) or wt_h_net)
        burn_risk = wt_h_net < 4.8 or (ht.get("pass") is False)
        p_limit_label = "Hot Tap P_safe"
        p_limit_mpa = p_safe
        if ht.get("pass") is False or (ar or {}).get("overall_pass") is False:
            level = "fail"
            headline = f"DURDUR / BASINÇ DÜŞÜR — P_op ({p_op_mpa:.2f} MPa) > P_safe ({p_safe:.2f} MPa)"
        elif wt_h_net < 6.4:
            level = "warn"
            headline = f"KOŞULLU İZİN — İnce Et Kalınlığı ({wt_h_net:.2f} mm), Kalifiye In-Service WPS Gerekli"
        else:
            level = "pass"
            headline = f"HOT TAP GÜVENLİ — P_op ({p_op_mpa:.2f} MPa) ≤ P_safe ({p_safe:.2f} MPa)"
        notes.append(f"t_eff = {t_eff:.2f} mm | Derating = %{float(ht.get('derating_pct', 0.0) or 0.0):.1f}")
    else:
        p_limit_label = "Hidrotest (1.25×/MAOP)"
        hydro = (ar or {}).get("hydrotest") if isinstance((ar or {}).get("hydrotest"), dict) else {}
        p_limit_mpa = float(hydro.get("P_test_MPa") or p_op_mpa)
        t_eff = wt_h_net
        burn_risk = False
        if not ar:
            level = "warn"
            headline = "Ön analiz bekleniyor — hat parametreleri girilip hesap başlatılabilir"
        elif ar.get("overall_pass") is False or (not ar.get("is_exempt") and ar.get("Need_Reinf")):
            level = "fail"
            headline = "EK TAKVİYE / REVİZYON GEREKLİ — Güvenlik veya alan telafisi sağlanmadı"
        elif ar.get("status") == "WARNING" or ar.get("branch_angle_warning"):
            level = "warn"
            headline = "KOŞULLU UYGUN — Mühendislik uyarılarını kontrol edin"
        else:
            level = "pass"
            headline = "SAHA UYGULAMASINA UYGUN — Tüm ASME B31.8 kapıları geçti"

    if ar:
        sr = float(ar.get("Stress_Ratio", 0.0) or 0.0) * 100.0
        notes.append(f"Gerilme Oranı = %{sr:.1f} | d/D = {float(ar.get('d_ratio', 0.0) or 0.0):.3f}")
        if ar.get("is_exempt"):
            notes.append("Standart ürün muafiyeti aktif (Para 831.4.2 / MSS SP-97)")
        elif ar.get("A_req"):
            notes.append(f"Alan Telafisi: {float(ar.get('A_avail', 0.0) or 0.0):.0f} / {float(ar.get('A_req', 0.0) or 0.0):.0f} mm²")

    return {
        "level": level,
        "headline": headline,
        "p_op_mpa": p_op_mpa,
        "p_limit_mpa": p_limit_mpa,
        "p_limit_label": p_limit_label,
        "wt_h_net": wt_h_net,
        "t_eff": t_eff,
        "burn_through_risk": burn_risk,
        "notes": notes,
    }


def _render_kpi_strip(
    us: UnitSystem,
    P_val: float,
    P_unit: str,
    F: float,
    run_data: Optional[Dict[str, Any]],
    branch_data: Optional[Dict[str, Any]],
    ar: Optional[Dict[str, Any]],
    dm_res: Optional[Dict[str, Any]],
    css_class: str = "wizard-kpi-strip",
    item_class: str = "wizard-kpi",
    lbl_class: str = "k-lbl",
    val_class: str = "k-val",
) -> None:
    """Üst mühendislik özet şeridi."""
    p_mpa = convert_pressure_to_mpa(P_val, P_unit)
    p_disp = f"{p_mpa:.2f} MPa" if us.is_metric else us.fmt_pressure(p_mpa)
    d_rat = "-"
    if run_data and branch_data and float(run_data.get("OD_mm", 0) or 0) > 0:
        d_rat = f"{float(branch_data.get('OD_mm', 0) or 0) / float(run_data['OD_mm']):.3f}"
    sr_disp = f"%{float(ar.get('Stress_Ratio', 0.0) or 0.0) * 100:.1f}" if ar else (
        f"%{float(dm_res.get('Stress_Ratio', 0.0) or 0.0) * 100:.1f}" if dm_res else "-"
    )
    if ar:
        if ar.get("is_exempt") and ar.get("overall_pass") is not False:
            stat_disp = "🔵 MUAF"
        elif ar.get("overall_pass") is False or (not ar.get("is_exempt") and ar.get("Need_Reinf")):
            stat_disp = "🔴 KONTROL"
        else:
            stat_disp = "🟢 UYGUN"
    elif dm_res:
        stat_disp = "🟡 ADIM 2"
    else:
        stat_disp = "⚪ HAZIR"

    items = [
        ("Basınç (P)", p_disp),
        ("Tasarım F", f"{F:.2f}"),
        ("d / D Oranı", d_rat),
        ("Gerilme (% SMYS)", sr_disp),
        ("Durum", stat_disp),
    ]
    cards = "".join(
        f'<div class="{item_class}"><div class="{lbl_class}">{escape(lbl)}</div>'
        f'<div class="{val_class}">{escape(val)}</div></div>'
        for lbl, val in items
    )
    st.markdown(f'<div class="{css_class}">{cards}</div>', unsafe_allow_html=True)


def _collect_inputs(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
    expanded: bool = True,
    expander_title: Optional[str] = None,
):
    """Teknik + boru girdilerini tek bir katlanabilir kart içinde toplar (key'leri korur)."""
    title = expander_title or t("modes.wizard_inputs_edit", "⚙️ Boru ve İşletme Parametreleri")
    with st.expander(title, expanded=expanded):
        tech_tuple = inputs_renderer()
        st.markdown("---")
        run_data, branch_data, d_hole_type = pipe_renderer()
    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MOD 1: KILAVUZLU SİHİRBAZ (3 Adımlı Odaklanmış Akış)
# ---------------------------------------------------------------------------
def render_wizard_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Kılavuzlu Sihirbaz: 3 net adım + otomatik adım ilerlemesi + üst KPI şeridi."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    if "wizard_step" not in st.session_state:
        st.session_state.wizard_step = 1

    has_dm = st.session_state.get("dm_results") is not None
    has_ar = st.session_state.get("analysis_results") is not None
    raw_step = st.session_state.get("step", 1)
    if raw_step != st.session_state.get("_wiz_last_raw_step"):
        st.session_state["_wiz_last_raw_step"] = raw_step
        if raw_step == 3 and has_ar:
            st.session_state.wizard_step = 3
        elif raw_step == 2 and has_dm:
            st.session_state.wizard_step = 2

    w_step = int(st.session_state.wizard_step)
    if w_step == 2 and not has_dm:
        w_step = 1
    if w_step == 3 and not has_ar:
        w_step = 2 if has_dm else 1
    st.session_state.wizard_step = w_step

    # Görsel Stepper Başlığı
    step_labels = [
        ("1️⃣ Hat & İşletme Girdileri", True, has_dm),
        ("2️⃣ Fitting, Kaynak & Takviye", has_dm, has_ar),
        ("3️⃣ Onay, CAD & Rapor", has_ar, False),
    ]
    step_html = "".join(
        f'<div class="wizard-step {"active" if (idx + 1) == w_step else ("done" if done else "")}">'
        f'{escape(lbl)}{" ✅" if done else ""}</div>'
        for idx, (lbl, _avail, done) in enumerate(step_labels)
    )
    st.markdown(f'<div class="wizard-stepper">{step_html}</div>', unsafe_allow_html=True)

    c_nav1, c_nav2, c_nav3 = st.columns(3)
    if c_nav1.button("1. Hat & İşletme", width="stretch", key="wiz_btn_1", type="primary" if w_step == 1 else "secondary"):
        st.session_state.wizard_step = 1
        st.rerun()
    if c_nav2.button("2. Fitting & Kaynak", width="stretch", key="wiz_btn_2", disabled=not has_dm, type="primary" if w_step == 2 else "secondary"):
        st.session_state.wizard_step = 2
        st.rerun()
    if c_nav3.button("3. Sonuç & Rapor", width="stretch", key="wiz_btn_3", disabled=not has_ar, type="primary" if w_step == 3 else "secondary"):
        st.session_state.wizard_step = 3
        st.rerun()

    # Widget'ları tüm adımlarda canlı tutmak için her çalıştırmada render et (2/3. adımda daraltılmış)
    tech_tuple, run_data, branch_data, d_hole_type = _collect_inputs(
        inputs_renderer, pipe_renderer, expanded=(w_step == 1)
    )
    (
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    ) = tech_tuple

    _render_kpi_strip(
        us, P_val, P_unit, F, run_data, branch_data,
        st.session_state.get("analysis_results"), st.session_state.get("dm_results"),
    )

    if w_step == 1:
        render_step1_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            d_hole_type=d_hole_type,
        )
        if st.session_state.get("dm_results") is not None:
            if st.button(t("modes.wizard_next", "Sonraki Adıma Geç →"), type="primary", width="stretch", key="wiz_next_1"):
                st.session_state.wizard_step = 2
                st.rerun()

    elif w_step == 2 and has_dm:
        dm_res = render_step2_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
            hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
            d_hole_type=d_hole_type,
        )
        st.session_state.dm_results = dm_res
        render_fitting_analysis(
            dm_res=dm_res, P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor,
            CA_mm=CA_mm, op_type=op_type, design_temp=design_temp,
            run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
            hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
            d_hole_type=d_hole_type,
        )
        b_col1, b_col2 = st.columns(2)
        if b_col1.button(t("modes.wizard_prev", "← Önceki Adım"), key="wiz_prev_2", width="stretch"):
            st.session_state.wizard_step = 1
            st.rerun()
        if has_ar and b_col2.button(t("modes.wizard_next", "Sonraki Adıma Geç →"), key="wiz_next_2", type="primary", width="stretch"):
            st.session_state.wizard_step = 3
            st.rerun()

    elif w_step == 3 and has_ar and has_dm:
        if st.button(t("modes.wizard_prev", "← Önceki Adım"), key="wiz_prev_3"):
            st.session_state.wizard_step = 2
            st.rerun()
        render_analysis_results(
            st.session_state.analysis_results,
            st.session_state.dm_results,
            st.session_state.run_data or run_data,
            st.session_state.branch_data or branch_data,
            st.session_state.get("selected_fitting", ""),
            st.session_state.get("analysis_eng_kwargs") or st.session_state.eng_kwargs or {},
        )

    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MOD 2: CANLI CAD STÜDYOSU (Sol Kontrol Paneli + Sağ Canlı 2D/3D Stüdyo)
# ---------------------------------------------------------------------------
def render_studio_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Canlı CAD Stüdyosu: sol kontrol paneli + sağ canlı hesaplı 2D/3D görünüm."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    col_left, col_right = st.columns([0.44, 0.56], gap="large")

    with col_left:
        st.markdown('<div class="studio-panel-title">🎛️ Tasarım Kontrolleri</div>', unsafe_allow_html=True)
        tech_tuple, run_data, branch_data, d_hole_type = _collect_inputs(
            inputs_renderer, pipe_renderer, expanded=(st.session_state.get("dm_results") is None)
        )
        (
            design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
            mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
            facility_type, seam_type, location_class,
            hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        ) = tech_tuple

        render_step1_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            d_hole_type=d_hole_type,
        )

        if st.session_state.get("dm_results") is not None:
            dm_res = render_step2_recommendations(
                P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
                op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
                mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg, location_class=location_class,
                facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
                d_hole_type=d_hole_type,
            )
            st.session_state.dm_results = dm_res
            render_fitting_analysis(
                dm_res=dm_res, P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor,
                CA_mm=CA_mm, op_type=op_type, design_temp=design_temp,
                run_data=run_data, branch_data=branch_data,
                mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg, location_class=location_class,
                facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
                d_hole_type=d_hole_type,
            )

    with col_right:
        st.markdown(f'<div class="studio-panel-title">{escape(t("modes.studio_live_title", "🖥️ Canlı Mühendislik ve CAD Önizlemesi"))}</div>', unsafe_allow_html=True)
        cur_kwargs = st.session_state.get("current_eng_kwargs") or {}
        if st.session_state.get("dm_results") is not None:
            active_fitting = st.session_state.get("selected_fitting") or _PREVIEW_FITTINGS[0]
        else:
            active_fitting = st.selectbox(
                "Canlı CAD Fitting Önizleme Tipi",
                _PREVIEW_FITTINGS,
                key="studio_preview_fitting",
            )

        committed_ar = st.session_state.get("analysis_results")
        if committed_ar and st.session_state.get("dm_results") is not None:
            live_ar = committed_ar
            live_dm = st.session_state.get("dm_results")
            live_kw = st.session_state.get("analysis_eng_kwargs") or cur_kwargs
            is_live_prelim = False
        else:
            live_ar, live_dm, live_kw = compute_live_studio_preview(
                P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
                op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
                selected_fitting=active_fitting,
                pad_props=cur_kwargs.get("pad_props"),
                weld_legs=cur_kwargs.get("weld_legs"),
                fitting_smys=float(cur_kwargs.get("fitting_smys", 240.0) or 240.0),
                mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg, location_class=location_class,
                facility_type=facility_type, seam_type=seam_type,
                hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                hot_tap_d_pen_mm=hot_tap_d_pen_mm,
                sleeve_pressure_containing=sleeve_pressure_containing,
                d_hole_type=d_hole_type, lang=get_language(),
            )
            is_live_prelim = True

        _render_kpi_strip(
            us, P_val, P_unit, F, run_data, branch_data, live_ar, live_dm,
            css_class="studio-kpi-strip", item_class="studio-kpi", lbl_class="s-lbl", val_class="s-val",
        )
        if is_live_prelim:
            st.caption(t("modes.studio_preview_note", "Adım 2 henüz gönderilmedi — aşağıdaki çizim ve HUD, seçili fitting için anlık ön hesaplamayı gösterir."))

        if live_ar:
            a_req = float(live_ar.get("A_req", 0.0) or 0.0)
            a_avail = float(live_ar.get("A_avail", 0.0) or 0.0)
            if not live_ar.get("is_exempt") and a_req > 1e-6:
                ratio = max(0.0, min(1.0, a_avail / a_req))
                st.progress(ratio, text=f"Alan Telafisi: A_avail = {us.fmt_area(a_avail)} / A_req = {us.fmt_area(a_req)} (%{(a_avail / a_req * 100.0):.0f})")

            cad_2d, cad_3d = st.tabs(["📐 2D Ölçekli Kesit + Hesap HUD", "🧊 3D CAD + Hesap HUD"])
            with cad_2d:
                svg_2d = build_section_svg(
                    run_data, branch_data, live_ar, active_fitting,
                    live_kw.get("pad_props", {}), live_kw.get("weld_legs", {}),
                    branch_angle_deg, width_px=820,
                )
                st.components.v1.html(svg_2d, height=620, scrolling=False)
            with cad_3d:
                render_branch_3d(
                    run_data, branch_data, live_ar, active_fitting,
                    live_kw.get("pad_props", {}), live_kw.get("weld_legs", {}),
                    branch_angle_deg=branch_angle_deg, height=580,
                )
        else:
            st.info("Canlı CAD önizlemesi için geçerli boru ve basınç parametreleri bekleniyor.")

    if st.session_state.get("analysis_results") is not None and st.session_state.get("dm_results") is not None:
        with st.expander("📑 Tam Mühendislik Raporu, Tablolar & Metalurji (HTML / PDF)", expanded=False):
            render_analysis_results(
                st.session_state.analysis_results,
                st.session_state.dm_results,
                st.session_state.run_data or run_data,
                st.session_state.branch_data or branch_data,
                st.session_state.get("selected_fitting", ""),
                st.session_state.get("analysis_eng_kwargs") or st.session_state.eng_kwargs or {},
            )

    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MOD 3: SAHA / TABLET MODU (Yüksek Kontrast Güvenlik Kapısı + Dokunmatik Sekmeler)
# ---------------------------------------------------------------------------
def render_field_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Saha / Tablet Modu: Büyük dokunmatik kontroller, saha güvenlik kapısı ve kontrol listesi."""
    tab_inp, tab_fit, tab_cad = st.tabs([
        "1️⃣ Hat & Basınç Girdileri",
        "2️⃣ Fitting & Alan Hesabı",
        "3️⃣ 2D/3D CAD & Rapor",
    ])

    with tab_inp:
        tech_tuple = inputs_renderer()
        st.markdown("---")
        run_data, branch_data, d_hole_type = pipe_renderer()
        (
            design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
            mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
            facility_type, seam_type, location_class,
            hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        ) = tech_tuple
        render_step1_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            d_hole_type=d_hole_type,
        )

    # Canlı / kayıtlı sonuçtan Saha Güvenlik Kapısını besle
    active_ar = st.session_state.get("analysis_results")
    active_dm = st.session_state.get("dm_results")
    active_fitting = st.session_state.get("selected_fitting") or "SPLIT TEE"
    active_kw = st.session_state.get("analysis_eng_kwargs") or {}
    if active_ar is None:
        active_ar, live_dm, active_kw = compute_live_studio_preview(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            selected_fitting=active_fitting, mill_tol_percent=mill_tol_percent,
            thickness_basis=thickness_basis, branch_angle_deg=branch_angle_deg,
            location_class=location_class, facility_type=facility_type, seam_type=seam_type,
            hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
            hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
            d_hole_type=d_hole_type, lang=get_language(),
        )
        active_dm = active_dm or live_dm

    gate = build_field_safety_summary(active_ar, active_dm, run_data, P_val, P_unit, op_type)

    with tab_fit:
        notes_html = "".join(f"<li>{escape(n)}</li>" for n in gate["notes"])
        st.markdown(
            f'<div class="field-gate-card {gate["level"]}">'
            f'<h3>{escape(t("modes.field_gate_title", "🦺 Saha / Hot Tap Güvenlik Kapısı"))}</h3>'
            f'<div><b>{escape(gate["headline"])}</b></div>'
            f'<div>P_op: {gate["p_op_mpa"]:.2f} MPa · {escape(gate["p_limit_label"])}: {gate["p_limit_mpa"]:.2f} MPa · '
            f'WT_net: {gate["wt_h_net"]:.2f} mm</div>'
            f'<ul style="margin:6px 0 0 18px;">{notes_html}</ul></div>',
            unsafe_allow_html=True,
        )

        with st.expander(t("modes.field_checklist_title", "✅ Saha Uygulama Ön Kontrol Listesi"), expanded=True):
            c1, c2 = st.columns(2)
            k1 = c1.checkbox("UT et kalınlığı taraması yapıldı (korozyon/laminasyon yok)", key="field_chk_ut")
            k2 = c2.checkbox("Hat basıncı / P_safe sınırı saha manometresinde doğrulandı", key="field_chk_press")
            k3 = c1.checkbox("Düşük hidrojen / In-Service WPS ve elektrot kurutma hazır", key="field_chk_wps")
            k4 = c2.checkbox("Pad weep hole / sızdırmazlık testi hazırlığı tamamlandı", key="field_chk_weep")
            done_cnt = sum(bool(x) for x in (k1, k2, k3, k4))
            st.caption(f"Tamamlanan saha kontrolü: {done_cnt} / 4")

        if st.session_state.get("dm_results") is not None:
            dm_res = render_step2_recommendations(
                P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
                op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
                mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg, location_class=location_class,
                facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
                d_hole_type=d_hole_type,
            )
            st.session_state.dm_results = dm_res
            render_fitting_analysis(
                dm_res=dm_res, P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor,
                CA_mm=CA_mm, op_type=op_type, design_temp=design_temp,
                run_data=run_data, branch_data=branch_data,
                mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg, location_class=location_class,
                facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
                d_hole_type=d_hole_type,
            )
        else:
            st.info("Önce 1. sekmede 'Tavsiyeleri al' düğmesine basarak karar matrisi önerilerini oluşturun.")

    with tab_cad:
        if st.session_state.get("analysis_results") is not None and st.session_state.get("dm_results") is not None:
            render_analysis_results(
                st.session_state.analysis_results,
                st.session_state.dm_results,
                st.session_state.run_data or run_data,
                st.session_state.branch_data or branch_data,
                st.session_state.get("selected_fitting", ""),
                st.session_state.get("analysis_eng_kwargs") or st.session_state.eng_kwargs or {},
            )
        elif active_ar:
            st.caption(t("modes.studio_preview_note", "Adım 2 henüz gönderilmedi — aşağıdaki çizim ve HUD, seçili fitting için anlık ön hesaplamayı gösterir."))
            svg_2d = build_section_svg(
                run_data, branch_data, active_ar, active_fitting,
                active_kw.get("pad_props", {}), active_kw.get("weld_legs", {}),
                branch_angle_deg, width_px=840,
            )
            st.components.v1.html(svg_2d, height=620, scrolling=False)
            render_branch_3d(
                run_data, branch_data, active_ar, active_fitting,
                active_kw.get("pad_props", {}), active_kw.get("weld_legs", {}),
                branch_angle_deg=branch_angle_deg, height=560,
            )

    return tech_tuple, run_data, branch_data, d_hole_type


# ---------------------------------------------------------------------------
# MOD 4: BÖLÜNMÜŞ KOKPİT (Önizleme B — Minimum Scroll, Aktif Alan Kullanımı)
# ---------------------------------------------------------------------------
def _ensure_cockpit_dm(
    P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp,
    run_data, branch_data, mill_tol_percent, thickness_basis,
    branch_angle_deg, location_class, facility_type, seam_type,
    is_sour_service, hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm,
    sleeve_pressure_containing, d_hole_type,
):
    """Karar matrisinin mevcut girdilerle güncel olduğundan emin olur."""
    current_inputs = {
        "P_val": P_val, "P_unit": P_unit, "F": F, "E": E, "T_factor": T_factor,
        "CA_mm": CA_mm, "op_type": op_type, "design_temp": design_temp,
        "mill_tol_percent": mill_tol_percent, "thickness_basis": thickness_basis,
        "branch_angle_deg": branch_angle_deg, "location_class": location_class,
        "facility_type": facility_type, "seam_type": seam_type,
        "is_sour_service": is_sour_service, "d_hole_type": d_hole_type,
        "lang": get_language(),
    }
    dm_res = st.session_state.get("dm_results")
    if not dm_res or _dm_inputs_stale(st.session_state.get("eng_kwargs"), run_data, branch_data, current_inputs):
        if st.session_state.get("eng_kwargs"):
            st.session_state.analysis_results = None
            st.session_state.analysis_eng_kwargs = None
        eng = PipelineExpertEngine(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
            op_type=op_type, weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False}, design_temp=design_temp,
            fitting_smys=240.0, d_hole_type=d_hole_type,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, lang=get_language(),
        )
        dm_res = eng.evaluate_decision_matrix(run_data, branch_data)
        st.session_state.dm_results = dm_res

    st.session_state.eng_kwargs = dict(
        current_inputs,
        hot_tap_flow_ms=hot_tap_flow_ms,
        hot_tap_fluid=hot_tap_fluid,
        hot_tap_d_pen_mm=hot_tap_d_pen_mm,
        sleeve_pressure_containing=sleeve_pressure_containing,
        run_data=run_data,
        branch_data=branch_data,
    )
    return dm_res


def _render_cockpit_step3(
    ar: Dict[str, Any],
    dm_res: Dict[str, Any],
    run_data: Dict[str, Any],
    branch_data: Dict[str, Any],
    selected_fitting: str,
    eng_kwargs: Dict[str, Any],
) -> None:
    """Önizleme B — Bölünmüş Kokpit Adım 3 (sıfır bilgi kaybı, düşük scroll)."""
    if not ar or ar.get("status") not in ("OK", "WARNING"):
        st.warning(t("app.analysis_missing"))
        return

    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    is_exempt = bool(ar.get("is_exempt", False))
    need_reinf = bool(ar.get("Need_Reinf", False))
    overall_pass = ar.get("overall_pass")
    missing = float(ar.get("Missing", 0.0) or 0.0)
    a_req = float(ar.get("A_req", 0.0) or 0.0)
    a_avail = float(ar.get("A_avail", 0.0) or 0.0)
    margin_pct = ((a_avail - a_req) / a_req * 100.0) if a_req > 0 else 0.0
    op_type = eng_kwargs.get("op_type", "New Construction")
    P_val = eng_kwargs.get("P_val", 0)
    P_unit = eng_kwargs.get("P_unit", "MPa")
    F = eng_kwargs.get("F", 0.72)
    E = eng_kwargs.get("E", 1.0)
    T_factor = eng_kwargs.get("T_factor", 1.0)
    CA_mm = eng_kwargs.get("CA_mm", 0.0)
    design_temp = eng_kwargs.get("design_temp", 20.0)
    branch_angle_deg = float(eng_kwargs.get("branch_angle_deg", 90.0) or 90.0)
    mill_tol_percent = eng_kwargs.get("mill_tol_percent", 12.5)
    thickness_basis = eng_kwargs.get("thickness_basis", "nominal")
    is_sour = eng_kwargs.get("is_sour_service", False)
    pad_p = eng_kwargs.get("pad_props", {})
    weld_l = eng_kwargs.get("weld_legs", {})
    ad = ar.get("area_details") or {}
    angle_cond = (
        (overall_pass is not False)
        and (not need_reinf)
        and (ar.get("branch_angle_warning") == "INDIVIDUAL_STUDY_REQUIRED")
    )

    if is_exempt and (overall_pass is not False):
        badge_cls, verdict_txt = "exempt", t("analysis.exempt", "Standart Ürün Muafiyeti")
        bar_col = "#2563EB"
    elif need_reinf or overall_pass is False:
        badge_cls = "fail"
        verdict_txt = t("analysis.fail", "Takviye Gerekli (FAIL)") if need_reinf else t("analysis.overall_fail", "Yetersiz / Kontrol (FAIL)")
        bar_col = "#DC2626"
    elif angle_cond:
        badge_cls, verdict_txt = "warn", t("analysis.conditional_angle", "Koşullu Uygun (β < 85°)")
        bar_col = "#D97706"
    else:
        badge_cls, verdict_txt = "pass", t("analysis.pass", "Yeterli (PASS)")
        bar_col = "#16A34A"

    dm_match_ok = True
    dm_cmp = None
    if dm_res and selected_fitting:
        dm_cmp = _evaluate_selected_fitting_against_recommendations(
            selected_fitting, dm_res.get("Recommendations", [])
        )
        dm_match_ok = bool(dm_cmp.get("matches_decision_matrix", True))
    dm_pill = "DM Uyumlu" if dm_match_ok else "DM Öneri Dışı"

    # ÜST BÖLÜNMÜŞ KOKPİT: Sol (2D/3D Görsel Sahne) | Sağ (Telafi Özeti)
    col_vis, col_sum = st.columns([1.22, 1.0], gap="medium")

    with col_vis:
        with st.container(border=True):
            hv1, hv2 = st.columns([1.2, 1.0])
            hv1.markdown("#### Kesit ve Telafi Alanı")
            view_mode = hv2.radio(
                "Görünüm",
                ["2D Kesit", "3D CAD"],
                horizontal=True,
                label_visibility="collapsed",
                key="cockpit_s3_view_mode",
            )
            if view_mode == "2D Kesit":
                try:
                    svg_2d = build_section_svg(
                        run_data, branch_data, ar, selected_fitting,
                        pad_p, weld_l, branch_angle_deg, width_px=860,
                    )
                    st.components.v1.html(svg_2d, height=580, scrolling=False)
                except Exception as exc:
                    st.warning(f"2D Kesit şeması çizilirken hata oluştu: {exc}")
            else:
                try:
                    render_branch_3d(
                        run_data, branch_data, ar, selected_fitting,
                        pad_p, weld_l, branch_angle_deg, height=560,
                    )
                except Exception as exc:
                    st.warning(f"3D CAD modeli çizilirken hata oluştu: {exc}")

    with col_sum:
        with st.container(border=True):
            st.markdown("#### Telafi Özeti")
            st.markdown(
                f'<span class="cockpit-badge {badge_cls}">{escape(verdict_txt)}</span> '
                f'<span class="cockpit-pill">{escape(dm_pill)}</span> '
                f'<span class="cockpit-pill">{escape(selected_fitting or "-")}</span>',
                unsafe_allow_html=True,
            )
            st.caption(
                f"ASME B31.8-2025 · {__version_label__} · {datetime.now().strftime('%Y-%m-%d %H:%M')} · "
                f"{run_data.get('NPS', '-')} → {branch_data.get('NPS', '-')} · P={P_val} {P_unit} · β={branch_angle_deg:.0f}°"
            )

            if not ar.get("Pressure_Adequate", True):
                st.error(t("analysis.pressure_inadequate", "❌ **Basınç Dayanımı Yetersiz (WARNING)**"))

            ratio_pct = max(0.0, min(100.0, (a_avail / a_req * 100.0) if a_req > 0 else 100.0))
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;font-size:0.86rem;margin-top:6px;">'
                f'<span><strong>Alan Telafisi</strong></span>'
                f'<span><strong>{escape(us.fmt_area(a_avail, 0))}</strong> / {escape(us.fmt_area(a_req, 0))} '
                f'({margin_pct:+.1f}%)</span></div>'
                f'<div class="cockpit-progress"><div style="width:{ratio_pct:.1f}%;background:{bar_col};"></div></div>',
                unsafe_allow_html=True,
            )

            km1, km2 = st.columns(2)
            km1.metric(t("analysis.a_req", "Gerekli Alan (A_req)"), us.fmt_area(a_req, 1))
            km2.metric(t("analysis.a_avail", "Mevcut Alan (A_avail)"), us.fmt_area(a_avail, 1))
            km3, km4 = st.columns(2)
            km3.metric(t("analysis.d_hole", "Delik Çapı (d_hole)"), us.fmt_length(ar.get("d_hole", 0.0), 1))
            km4.metric(t("analysis.l_eff", "Etkin Zon (L_eff)"), us.fmt_length(ar.get("L_eff", 0.0), 1))

            st.markdown(
                f'<table class="cockpit-area-table">'
                f'<tr><td>A1 — Ana Boru</td><td>{escape(us.fmt_area(float(ar.get("A1", 0) or 0), 1))}</td></tr>'
                f'<tr><td>A2 — Branşman</td><td>{escape(us.fmt_area(float(ar.get("A2", 0) or 0), 1))}</td></tr>'
                f'<tr><td>A3 — Kaynak</td><td>{escape(us.fmt_area(float(ar.get("A3", 0) or 0), 1))}</td></tr>'
                f'<tr><td>A4 — Pad / Sleeve</td><td>{escape(us.fmt_area(float(ar.get("A4", 0) or 0), 1))}</td></tr>'
                f'</table>',
                unsafe_allow_html=True,
            )

            auto_pad = ar.get("auto_pad", {})
            if need_reinf and auto_pad.get("needed") and not ar.get("split_tee"):
                st.warning(
                    f"💡 Önerilen min. ped: **T_pad={us.fmt_length(auto_pad['T_pad_min'])}**, "
                    f"**D_pad={us.fmt_length(auto_pad['D_pad_min'])}** (Eksik: {us.fmt_area(missing)})"
                )

            if ad.get("zone") or ad.get("components"):
                with st.expander("🧮 Sayısal İkame Detayı (area_details)", expanded=False):
                    for z in ad.get("zone", []):
                        st.markdown(f"- {z.get('formula', '')}")
                    for c in ad.get("components", []):
                        val_raw = c.get("value")
                        val_str = us.fmt_area(float(val_raw)) if isinstance(val_raw, (int, float)) else "-"
                        st.markdown(f"- **{c.get('code', '')}** ({c.get('label', '')}) = {val_str}: `{c.get('formula', '')}`")
                    if ad.get("basis"):
                        st.caption(ad["basis"])

            with st.expander(t("ux8.checklist_title", "✅ Sonuçları kontrol etme sırası"), expanded=False):
                st.markdown(t("ux8.checklist_body", "- Alan telafisi, kaynak/pad, hidrotest, malzeme ve clause trace kontrol edildi mi?"))

            if ar.get("Final_Action"):
                st.caption(f"📌 {ar['Final_Action']}")

    # ALT 6 SEKME: Tüm ikincil teknik detaylar (sıfır bilgi kaybı)
    tab_calc, tab_safety, tab_metal, tab_trace, tab_whatif, tab_report = st.tabs([
        "📑 Hesap İzi & Kalınlıklar",
        "🛡️ Kaynak & Hidrotest",
        "🔬 Metalurji & Sour",
        "📜 Clause Trace & Uyarılar",
        "🆚 What-If Senaryoları",
        "📄 Rapor Künyesi & İndir",
    ])

    with tab_calc:
        ca, cb = st.columns(2)
        with ca:
            st.markdown("**Takviye Bölgesi Limitleri:**")
            _zone = ad.get("zone") or []
            if _zone:
                for z in _zone:
                    st.markdown(f"- {z.get('formula', '')}")
            else:
                st.markdown(f"- L₁ = 2.5 × wt_h_net = {us.fmt_length(ar.get('L1', 0))}")
                st.markdown(f"- L₂ = 2.5 × wt_b_net + T_s = {us.fmt_length(ar.get('L2', 0))}")
                st.markdown(f"- **L_eff = min(L₁, L₂) = {us.fmt_length(ar.get('L_eff', 0))}**")
            st.markdown(f"- f_branch = {float(ar.get('f_branch', 1.0) or 1.0):.3f} | f_sleeve = {float(ar.get('f_sleeve', 1.0) or 1.0):.3f}")
            st.markdown(f"- Branş Açısı β = {branch_angle_deg}° (d_opening = {us.fmt_length(ar.get('d_opening', ar.get('d_hole', 0)))})")
        with cb:
            st.markdown(f"**Kalınlık ve Dikiş Analizi ({str(thickness_basis).upper()} Baz):**")
            st.markdown(f"- t_req (Ana Hat) = {us.fmt_length(ar.get('t_h_mm', 0), 3)} (E_h = {float(ar.get('E_h', 1.0) or 1.0):.2f}) | Satın Alma: **{us.fmt_length(ar.get('t_order_h_mm', 0), 3)}**")
            st.markdown(f"- t_req (Branşman) = {us.fmt_length(ar.get('t_b_mm', 0), 3)} (E_b = {float(ar.get('E_b', 1.0) or 1.0):.2f}) | Satın Alma: **{us.fmt_length(ar.get('t_order_b_mm', 0), 3)}**")
            st.markdown(f"- WT_net (Ana Hat / Branşman) = {us.fmt_length(ar.get('wt_h_net', 0), 3)} / {us.fmt_length(ar.get('wt_b_net', 0), 3)} (Tol: %{mill_tol_percent})")
            st.markdown(f"- W_p (Efektif Pad Genişliği) = {us.fmt_length(ar.get('W_p', 0))}")

    with tab_safety:
        min_w = ar.get("min_welds", {})
        hydro = ar.get("hydrotest", {})
        cw1, cw2 = st.columns(2)
        with cw1:
            st.info(
                f"**Kaynak Boyutlandırma (Fig. I-1.1-1):**\n"
                f"- Min. Kaynak Boğazı: **{us.fmt_length(min_w.get('t_c_min', 0))}**\n"
                f"- Min. Branşman Bacağı (W₁): **{us.fmt_length(min_w.get('w_inner_min', 0))}**\n"
                f"- Min. Pad/Manşon Bacağı (w_outer): **{us.fmt_length(min_w.get('w_outer_min', 0))}**"
            )
        with cw2:
            test_p_str = us.fmt_pressure_bar(hydro.get("P_test_bar", 0)) if us.is_metric else us.fmt_pressure(hydro.get("P_test_MPa", 0))
            st.info(
                f"**Hidrostatik Saha Testi (Para 841.3.2):**\n"
                f"- Test Basıncı: **{test_p_str}** ({hydro.get('test_factor', 1.25)}x MAOP)\n"
                f"- Test Gerilmesi: **{us.fmt_stress(hydro.get('test_stress_MPa', 0))}** (%{float(hydro.get('stress_smys_ratio', 0) or 0) * 100:.1f} SMYS)\n"
                f"- Durum: **{hydro.get('status', 'OK')}**"
            )
        if ar.get("weep_hole_spec"):
            st.caption(f"ℹ️ Vent / Weep Hole Standardı: {ar['weep_hole_spec']}")
        if op_type == "Hot Tap" and ar.get("hot_tap"):
            ht = ar["hot_tap"]
            flow = ht.get("flow_assessment") or {}
            hc1, hc2, hc3 = st.columns(3)
            hc1.metric("Hot Tap P_safe", us.fmt_pressure(ht.get("P_safe_shell_MPa", ht.get("P_safe_MPa", 0))))
            hc2.metric("Etkili Kalan Kalınlık (t_eff)", us.fmt_length(ht.get("t_effective_mm", 0)))
            hc3.metric("Min. Ön Isıtma", f"≥ {us.temp(ht['preheat_min_c'])} {us.TEMP_UNIT[us.system]}" if isinstance(ht.get("preheat_min_c"), (int, float)) else str(ht.get("preheat_min_c", "-")))
            st.caption(f"Burn-through riski: **{flow.get('burn_through_risk', '-')}** · HICC riski: **{flow.get('hicc_risk', '-')}** · Akış hızı: {ht.get('flow_velocity_ms', '-')} m/s")
        st_res = ar.get("split_tee")
        if st_res:
            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Split Tee A_req", us.fmt_area(float(st_res.get("A_R", 0) or 0)))
            sc2.metric("Split Tee A_avail", us.fmt_area(float(st_res.get("A_avail", 0) or 0)))
            sc3.metric("Manşon (T / Boy)", f"{us.fmt_length(float(st_res.get('T_sleeve_mm', 0) or 0))} / {us.fmt_length(float(st_res.get('sleeve_length_mm', 0) or 0))}")

    with tab_metal:
        run_pipe_key = db.make_run_pipe_key(run_data.get("Standard", ""), run_data.get("Grade", ""))
        run_props = db.PIPE_MATERIALS_PROPS.get(run_pipe_key, {})
        pipe_chem = run_props.get("Chem") or {"C": 0.12, "Mn": 1.20, "Si": 0.30, "S": 0.003, "P": 0.015}
        pipe_mech = run_props.get("Mech") or {"Hardness": "197 HB max"}
        mh1, mh2 = st.columns([1, 2])
        h2s_ppm = mh1.number_input("H₂S Konsantrasyonu (ppm)", value=0.0, min_value=0.0, step=1.0, key="cockpit_h2s_ppm")
        sour_res = evaluate_sour_service_compliance(
            pipe_chem, pipe_mech, is_sour_service=is_sour, wt_mm=float(ar.get("wt_h_net", 0) or 0),
            h2s_ppm=h2s_ppm, pressure_mpa=float(ar.get("P_MPa", 0.0) or 0.0), lang=get_language(),
        )
        with mh2:
            sc = sour_res.get("sour_class")
            if sc:
                (st.warning if sc["is_sour"] else st.success)(sc["message"])
            else:
                st.caption("H₂S konsantrasyonu girilmedi — sour sınıflandırması yapılmadı.")
        cm1, cm2 = st.columns(2)
        cm1.markdown(
            f"- **CE_IIW:** `{sour_res['ce_data']['CE_IIW']}` (Maks. 0.43)\n"
            f"- **P_cm:** `{sour_res['ce_data']['P_cm']}` (Maks. 0.22)\n"
            f"- **Ön Isıtma:** `{'Gerekli' if sour_res['ce_data']['preheat_needed'] else 'Standart'}`"
        )
        cm2.markdown(
            f"- **NACE MR0175:** `{'UYGUN' if sour_res['compliant'] else 'UYGUN DEĞİL'}`\n"
            f"- **PWHT:** `{'ZORUNLU' if sour_res['pwht_required'] else 'Gerekli Değil'}`\n"
            f"- **Maks. Sertlik:** `22 HRC / 248 HV`"
        )

    with tab_trace:
        if dm_cmp:
            if dm_cmp.get("matches_decision_matrix"):
                st.success(f"✅ Seçilen fitting ({selected_fitting}) karar matrisi önerileri ile uyumlu.")
            else:
                st.warning(f"⚠️ Seçilen fitting ({selected_fitting}) öneri dışı. Önerilenler: {', '.join(dm_cmp.get('recommended_types', [])[:3])}")
        msgs = ar.get("messages", [])
        if msgs:
            show_engine_messages(msgs)
        render_trace_block(ar.get("ClauseTrace", []), ar.get("Assumptions", []), title="📜 Clause Trace ve Standart Referansları")

    with tab_whatif:
        render_whatif_comparison(ar, run_data, branch_data, selected_fitting, eng_kwargs)

    with tab_report:
        r1, r2, r3 = st.columns(3)
        proj_name = r1.text_input("Proje Adı", value="Doğalgaz Boru Hattı Branşman Tasarımı", key="cp_rep_project")
        doc_no = r2.text_input("Doküman No", value="CALC-ASME-B31.8-001", key="cp_rep_doc")
        rev_no = r3.text_input("Revizyon", value="0", key="cp_rep_rev")
        r4, r5, r6 = st.columns(3)
        prep_by = r4.text_input("Hazırlayan Mühendis", value="Boru Hattı Tasarım Mühendisi", key="cp_rep_prepared")
        checked_by = r5.text_input("Kontrol Eden Mühendis", value="Kontrol Mühendisi", key="cp_rep_checked")
        approved_by = r6.text_input("Onaylayan Mühendis", value="Onay Mühendisi", key="cp_rep_approved")

        bc1, bc2, bc3 = st.columns([2, 2, 1])
        with bc1:
            try:
                html_report = _cached_html_report(
                    P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp,
                    mill_tol_percent, thickness_basis, branch_angle_deg,
                    eng_kwargs.get("location_class"), eng_kwargs.get("facility_type"), eng_kwargs.get("seam_type"),
                    eng_kwargs.get("fitting_smys", 240.0),
                    eng_kwargs.get("hot_tap_flow_ms"), eng_kwargs.get("hot_tap_fluid", "gas"),
                    eng_kwargs.get("hot_tap_d_pen_mm", 2.0), eng_kwargs.get("sleeve_pressure_containing", True),
                    weld_l or {"inner": 0.0, "outer": 0.0},
                    pad_p or {"has_pad": False},
                    run_data, branch_data, ar,
                    proj_name, doc_no, rev_no, prep_by, checked_by, approved_by,
                    lang=get_language(),
                )
                run_nps_safe = _safe_filename(str(run_data.get("NPS", "") or "run"))
                br_nps_safe = _safe_filename(str(branch_data.get("NPS", "") or "branch"))
                st.download_button(
                    label="📥 HTML Rapor İndir",
                    data=html_report.encode("utf-8"),
                    file_name=f"{_safe_filename(doc_no)}_ASME_B31.8_{run_nps_safe}x{br_nps_safe}.html",
                    mime="text/html; charset=utf-8",
                    width="stretch",
                    type="primary",
                    key="cp_html_dl",
                )
            except Exception as exc:
                logging.getLogger(__name__).info("Rapor oluşturulamadı: %s", exc)
                st.error("Rapor oluşturulamadı.")
        with bc2:
            if st.button("📄 PDF Hesap Föyü Oluştur", width="stretch", key="cp_pdf_btn"):
                try:
                    meta = ReportMeta(
                        project_name=proj_name, doc_number=doc_no, revision=rev_no,
                        prepared_by=prep_by, checked_by=checked_by, approved_by=approved_by,
                        revision_history=[{"rev": rev_no, "date": "2026", "desc": "Revizyon"}],
                    )
                    with tempfile.TemporaryDirectory() as tmpdir:
                        pdf_path = os.path.join(tmpdir, f"{_safe_filename(doc_no)}_dossier.pdf")
                        pdf_res = build_pdf_report(
                            ar, meta, pdf_path, run_data=run_data, branch_data=branch_data,
                            pad_props=pad_p, weld_legs=weld_l, fitting_type=selected_fitting,
                        )
                        if pdf_res["error"]:
                            st.warning(pdf_res["error"])
                        else:
                            with open(pdf_path, "rb") as f:
                                st.download_button(
                                    label="⬇️ PDF İndir",
                                    data=f.read(),
                                    file_name=f"{_safe_filename(doc_no)}_dossier.pdf",
                                    mime="application/pdf",
                                    width="stretch",
                                    key="cp_pdf_dl",
                                )
                except Exception as exc:
                    logging.getLogger(__name__).info("PDF oluşturulamadı: %s", exc)
                    st.error("PDF oluşturulamadı.")
        with bc3:
            if st.button("🔄 Yeni Analiz", width="stretch", key="cp_reset_btn"):
                st.session_state.step = 1
                st.session_state.cockpit_step = 1
                st.session_state.dm_results = None
                st.session_state.analysis_results = None
                st.rerun()


def render_cockpit_mode(
    inputs_renderer: Callable[[], Tuple[Any, ...]],
    pipe_renderer: Callable[[], Tuple[Dict, Dict, str]],
):
    """Bölünmüş Kokpit (Önizleme B): 3 adımlı, düşük scroll'lu, yan yana düzen."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    if "cockpit_step" not in st.session_state:
        st.session_state.cockpit_step = 1

    has_dm = st.session_state.get("dm_results") is not None
    has_ar = st.session_state.get("analysis_results") is not None
    raw_step = st.session_state.get("step", 1)
    if raw_step != st.session_state.get("_cp_last_raw_step"):
        st.session_state["_cp_last_raw_step"] = raw_step
        if raw_step == 3 and has_ar:
            st.session_state.cockpit_step = 3
        elif raw_step == 2 and has_dm:
            st.session_state.cockpit_step = 2

    c_step = int(st.session_state.cockpit_step)
    if c_step == 2 and not has_dm:
        c_step = 1
    if c_step == 3 and not has_ar:
        c_step = 2 if has_dm else 1
    st.session_state.cockpit_step = c_step

    # Üst Adım Gezinme Şeridi
    n1, n2, n3 = st.columns(3)
    if n1.button(
        "1. Tasarım Girdileri" + (" ✅" if has_dm else ""),
        key="cp_nav_1", width="stretch", type="primary" if c_step == 1 else "secondary",
    ):
        st.session_state.cockpit_step = 1
        st.rerun()
    if n2.button(
        "2. Karar Matrisi & Fitting" + (" ✅" if has_ar else ""),
        key="cp_nav_2", width="stretch", disabled=not has_dm,
        type="primary" if c_step == 2 else "secondary",
    ):
        st.session_state.cockpit_step = 2
        st.rerun()
    if n3.button(
        "3. Sonuçlar & Raporlama",
        key="cp_nav_3", width="stretch", disabled=not has_ar,
        type="primary" if c_step == 3 else "secondary",
    ):
        st.session_state.cockpit_step = 3
        st.rerun()

    # Step 1: 50/50 split cockpit (widget'lar doğrudan kartların içinde)
    if c_step == 1:
        col_l, col_r = st.columns([1, 1], gap="medium")
        with col_l:
            with st.container(border=True):
                tech_tuple = inputs_renderer()
        with col_r:
            with st.container(border=True):
                run_data, branch_data, d_hole_type = pipe_renderer()
                (
                    design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
                    mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
                    facility_type, seam_type, location_class,
                    hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
                ) = tech_tuple
                st.markdown("---")
                _render_kpi_strip(
                    us, P_val, P_unit, F, run_data, branch_data,
                    st.session_state.get("analysis_results"), st.session_state.get("dm_results"),
                )
                render_step1_recommendations(
                    P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
                    op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
                    mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                    branch_angle_deg=branch_angle_deg, location_class=location_class,
                    facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                    d_hole_type=d_hole_type,
                )
        return tech_tuple, run_data, branch_data, d_hole_type

    # Step 2 ve Step 3'te widget durumunu canlı tutmak için katlanmış hızlı düzenleme bandı
    tech_tuple, run_data, branch_data, d_hole_type = _collect_inputs(
        inputs_renderer, pipe_renderer, expanded=False,
        expander_title="⚙️ Girdileri Hızlı Düzenle (Parametreleri Değiştir)",
    )
    (
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    ) = tech_tuple

    # Canlı Bağlam Şeridi
    _dd_txt = (
        f"%{(float(branch_data.get('OD_mm', 0) or 0) / float(run_data['OD_mm']) * 100):.1f}"
        if run_data and branch_data and float(run_data.get("OD_mm", 0) or 0) > 0
        else "-"
    )
    st.markdown(
        f'<div class="cockpit-topbar">'
        f'<span class="cockpit-pill"><strong>{escape(str(run_data.get("NPS", "-")))}</strong> → '
        f'<strong>{escape(str(branch_data.get("NPS", "-")))}</strong></span>'
        f'<span class="cockpit-pill">P = {P_val} {escape(str(P_unit))}</span>'
        f'<span class="cockpit-pill">F = {F:.2f} · T = {T_factor:.3f} · β = {branch_angle_deg:.0f}°</span>'
        f'<span class="cockpit-pill">d/D = {_dd_txt} · {escape(str(op_type))}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if c_step == 2:
        dm_res = _ensure_cockpit_dm(
            P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp,
            run_data, branch_data, mill_tol_percent, thickness_basis,
            branch_angle_deg, location_class, facility_type, seam_type,
            is_sour_service, hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm,
            sleeve_pressure_containing, d_hole_type,
        )
        if dm_res.get("status") == "FAIL":
            for err in dm_res.get("errors", []):
                st.error(f"❌ {err}")
            return tech_tuple, run_data, branch_data, d_hole_type

        col_l, col_r = st.columns([1.15, 1.0], gap="medium")
        with col_l:
            with st.container(border=True):
                st.markdown("#### Karar Matrisi ve Öneriler")
                t_mat, t_cmp, t_rec = st.tabs([
                    "📊 Karar Matrisi",
                    "📋 Fitting Karşılaştırma",
                    "📖 Öneriler & Klozlar",
                ])
                with t_mat:
                    fig = create_decision_matrix_figure(
                        current_stress_ratio=dm_res["Stress_Ratio"],
                        current_d_ratio=dm_res["d_ratio"],
                        op_type=op_type,
                    )
                    st.plotly_chart(fig, width="stretch")
                    mk1, mk2, mk3 = st.columns(3)
                    mk1.metric("Hoop Stress", f"%{dm_res['Stress_Ratio'] * 100:.1f}")
                    mk2.metric("d/D Oranı", f"%{dm_res['d_ratio'] * 100:.1f}")
                    mk3.metric("İşlem Tipi", op_type)
                    first_type = dm_res["Recommendations"][0]["Type"] if dm_res.get("Recommendations") else "-"
                    st.info(f"★ Bölge önerisi: **{first_type}** (Table 831.4.2-1)")
                    with st.expander("📋 Tüm Karar Matrisi Kuralları", expanded=False):
                        st.dataframe(create_rule_explanation_table(), width="stretch")

                with t_cmp:
                    comp_table = create_fitting_comparison_table(dm_res.get("Recommendations", []))
                    st.dataframe(comp_table, width="stretch")
                    st.caption(t("ux3.priority_caption", "Öncelik ve maliyet arttıkça genellikle dayanım ve tolerans artar."))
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

                with t_rec:
                    # Mevcut render_recommendation_card birebir kullanılır — "Teknik temsil (öneri):" görselleri korunur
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

        with col_r:
            with st.container(border=True):
                st.markdown("#### Fiziksel Bağlantı Yapılandırması")
                _render_fitting_form(
                    dm_res=dm_res, P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor,
                    CA_mm=CA_mm, op_type=op_type, design_temp=design_temp,
                    run_data=run_data, branch_data=branch_data,
                    mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
                    branch_angle_deg=branch_angle_deg, location_class=location_class,
                    facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
                    hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
                    hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
                    d_hole_type=d_hole_type,
                )

    elif c_step == 3 and has_ar and has_dm:
        _render_cockpit_step3(
            st.session_state.analysis_results,
            st.session_state.dm_results,
            st.session_state.run_data or run_data,
            st.session_state.branch_data or branch_data,
            st.session_state.get("selected_fitting", ""),
            st.session_state.get("analysis_eng_kwargs") or st.session_state.eng_kwargs or {},
        )

    return tech_tuple, run_data, branch_data, d_hole_type
