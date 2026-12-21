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
    get_fitting_form_spec,
    render_analysis_results,
    render_fitting_analysis,
)
from ui.ui_recommendations import (
    render_step1_recommendations,
    render_step2_recommendations,
)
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
