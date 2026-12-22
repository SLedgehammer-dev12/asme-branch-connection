"""
UI Analiz Bölümleri - ASME B31.8 Pipeline Designer
"""

import logging
import os
import re
from datetime import datetime

import streamlit as st
from engine import (
    PipelineExpertEngine,
    FittingMaterials,
    _evaluate_selected_fitting_against_recommendations,
    _selected_fitting_matches_recommendation,
    evaluate_sour_service_compliance,
    compare_pipe_fitting_materials,
    propose_fitting_dimensions,
    convert_pressure_to_mpa,
)
from ui.ui_2d_section import build_section_svg
from ui.ui_3d_viewer import render_branch_3d
from ui.ui_utils import show_engine_messages, render_trace_block, fitting_asset_path
from engine_math import compare_scenarios
from units import UnitSystem, length_mm_to_in, length_in_to_mm, pressure_from_mpa, pressure_to_mpa
from reporting.pdf import ReportMeta, build_pdf_report
from version import __version_label__
from i18n import t, get_language
import fitting_database as db


@st.cache_data(show_spinner="Rapor hazırlanıyor...", max_entries=4)
def _cached_html_report(P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, mill_tol_percent, thickness_basis,
                        branch_angle_deg, location_class, facility_type, seam_type, fitting_smys,
                        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
                        weld_legs, pad_props, run_data, branch_data, ar,
                        project_name, doc_no, revision, prepared_by, checked_by, approved_by, lang="tr",
                        d_hole_type="ID"):
    eng = PipelineExpertEngine(
        P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm, op_type=op_type,
        weld_legs=weld_legs, pad_props=pad_props, design_temp=design_temp,
        fitting_smys=fitting_smys, d_hole_type=d_hole_type, mill_tol_percent=mill_tol_percent,
        thickness_basis=thickness_basis, branch_angle_deg=branch_angle_deg,
        location_class=location_class, facility_type=facility_type, seam_type=seam_type,
        hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
        hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
        lang=lang,
    )
    return eng.generate_html_report(
        run_data, branch_data, ar,
        project_name=project_name, doc_no=doc_no, revision=revision,
        prepared_by=prepared_by, checked_by=checked_by, approved_by=approved_by,
    )


@st.cache_data(show_spinner=False, max_entries=8)
def _cached_fitting_dimensions(run, branch, dm_res, d_hole_type, selected_fitting, weld_legs, pad_props, op_type, P_mpa, F, E, T, fitting_smys, sleeve_pressure_containing, branch_angle_deg):
    return propose_fitting_dimensions(
        run=run,
        branch=branch,
        dm_res=dm_res,
        d_hole_type=d_hole_type,
        selected_fitting=selected_fitting,
        weld_legs=weld_legs,
        pad_props=pad_props,
        op_type=op_type,
        P_mpa=P_mpa,
        F=F,
        E=E,
        T=T,
        fitting_smys=fitting_smys,
        sleeve_pressure_containing=sleeve_pressure_containing,
        branch_angle_deg=branch_angle_deg,
    )


def _safe_filename(value: str) -> str:
    """Serbest metin doc_no'yu dosya adı için güvenli hale getirir (path traversal koruması)."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", str(value or "report")).lstrip(".")[:100]
    return cleaned or "report"

# fitting -> form görünürlüğü (Aşama 2 dinamik form)
FITTING_FORM_SPEC = {
    "REINFORCING PAD": {"weld": "dual", "pad": True, "sleeve_radio": False},
    "WELDOLET / SOCKOLET / OLET": {"weld": "single", "pad": False, "sleeve_radio": False},
    "SOCKOLET (Socket-Weld, ≤ NPS 2)": {"weld": "single", "pad": False, "sleeve_radio": False},
    "WELDING TEE (Factory)": {"weld": "none", "pad": False, "sleeve_radio": False},
    "SPLIT TEE": {"weld": "dual", "pad": True, "sleeve_radio": True},
    "FULL ENCIRCLEMENT SLEEVE": {"weld": "dual", "pad": True, "sleeve_radio": True},
    "SADDLE (Half-Sleeve)": {"weld": "dual", "pad": True, "sleeve_radio": False},
    "FABRICATED BRANCH (Takviyesiz)": {"weld": "single", "pad": False, "sleeve_radio": False},
}


def get_fitting_form_spec(fitting_type: str) -> dict:
    """Return Stage-2 form visibility specification with safe fallback."""
    return FITTING_FORM_SPEC.get(fitting_type, {"weld": "single", "pad": False, "sleeve_radio": False})


def render_analysis_results(analysis_results, dm_res, run_data, branch_data, selected_fitting, eng_kwargs):
    """Analiz sonuçlarını (alan telafisi, 2D kesit, kaynak denetimi, hidrotest, metalurji, rapor) gösterir."""
    if not analysis_results or analysis_results.get("status") not in ("OK", "WARNING"):
        return

    st.markdown("---")
    st.subheader(t("analysis.header", "📊 ASME B31.8 Alan Telafisi ve Mühendislik Analizi"))

    ar = analysis_results
    _msgs = ar.get("messages", []) or []
    _n_warn = sum(1 for m in _msgs if m.get("level") == "warning")
    _n_err = sum(1 for m in _msgs if m.get("level") == "error")
    if _n_warn or _n_err:
        st.caption(
            t(
                "ux9.msg_summary",
                "Bu analizde {w} uyarı, {e} hata var. Ayrıntılar aşağıdaki sekmelerde.",
                w=_n_warn,
                e=_n_err,
            )
        )
    is_exempt = ar.get("is_exempt", False)
    need_reinf = ar.get("Need_Reinf", False)
    missing = ar.get("Missing", 0.0)
    op_type = eng_kwargs.get("op_type", "New Construction")
    P_val = eng_kwargs.get("P_val", 0)
    P_unit = eng_kwargs.get("P_unit", "MPa")
    F = eng_kwargs.get("F", 0.72)
    E = eng_kwargs.get("E", 1.0)
    T_factor = eng_kwargs.get("T_factor", 1.0)
    CA_mm = eng_kwargs.get("CA_mm", 0.0)
    design_temp = eng_kwargs.get("design_temp", 20.0)
    branch_angle_deg = eng_kwargs.get("branch_angle_deg", 90.0)
    mill_tol_percent = eng_kwargs.get("mill_tol_percent", 12.5)
    thickness_basis = eng_kwargs.get("thickness_basis", "nominal")
    is_sour = eng_kwargs.get("is_sour_service", False)

    # Faz 3: Birim sistemi bilgisi
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    st.caption(
        f"Birim Sistemi: **{us.describe()['system'].capitalize()}** "
        f"({us.describe()['length_unit']} / {us.describe()['pressure_unit']} / {us.describe()['temp_unit']})"
    )
    st.caption(
        t(
            "ux9.stamp",
            "Standart: ASME B31.8-2025 · Sürüm: {ver} · Tarih: {date}",
            ver=__version_label__,
            date=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
    )

    # Yönetici özeti (C10)
    a_req = float(ar.get("A_req", 0) or 0)
    a_avail = float(ar.get("A_avail", 0) or 0)
    overall_pass = ar.get("overall_pass")
    angle_cond = (
        (overall_pass is not False)
        and (not need_reinf)
        and (ar.get("branch_angle_warning") == "INDIVIDUAL_STUDY_REQUIRED")
    )
    margin_pct = ((a_avail - a_req) / a_req * 100.0) if a_req > 0 else 0.0
    if is_exempt and (overall_pass is not False):
        summary_verdict = t("analysis.exempt", "✅ Standart Ürün Muafiyeti")
        governing = t("ux3.exec_gov_exempt", "Standart Ürün Muafiyeti")
        next_action = t("ux3.exec_action_exempt", "Muaf — ek hesap gerekmez")
    elif need_reinf:
        summary_verdict = t("analysis.fail", "❌ Takviye Gerekli (FAIL)")
        governing = t("ux3.exec_gov_area", "Alan Telafisi")
        next_action = t("ux3.exec_action_reinf", "Takviye gerekli — pad/manşon boyutlandırın")
    elif overall_pass is False:
        summary_verdict = t("analysis.overall_fail", "❌ Yetersiz / Tasarım Kontrolü (FAIL)")
        governing = t("analysis.overall_fail_gov", "Manşon / Basınç / Gerilme Kontrolü")
        next_action = t("analysis.overall_fail_action", "Manşon kalınlığı, gerilme veya işletme limitlerini düzeltin")
    elif angle_cond:
        summary_verdict = t("analysis.conditional_angle", "⚠️ Koşullu Uygun (β < 85° — Bireysel Çalışma Gerekli)")
        governing = t("ux3.exec_gov_area", "Alan Telafisi")
        next_action = t("analysis.conditional_angle_action", "Alan yeterli; Para 831.4.1(l) gereği bireysel mühendislik çalışması ile doğrulayın")
    else:
        summary_verdict = t("analysis.pass", "✅ Yeterli (PASS)")
        governing = t("ux3.exec_gov_area", "Alan Telafisi")
        next_action = t("ux3.exec_action_pass", "Uygun — raporu indirebilirsiniz")
    st.markdown(t("ux3.exec_title", "#### 📋 Yönetici Özeti"))
    st.markdown(
        t(
            "ux3.exec_body",
            "**Sonuç: {verdict}** · Fitting: **{fitting}** · DM durumu: **{dm_status}** · Yöneten: **{governing}**\n\nSonraki adım: **{action}**",
            verdict=summary_verdict,
            fitting=selected_fitting or "-",
            dm_status=dm_res.get("status", "-"),
            governing=governing,
            action=next_action,
        )
    )
    em1, em2 = st.columns(2)
    em1.metric(t("ux3.exec_verdict", "Sonuç"), summary_verdict)
    _waiver = ar.get("reinf_waiver_clause")
    em2.metric(
        t("ux3.exec_margin", "Alan Marjı"),
        t("analysis.exempt_short", "Muaf") if is_exempt else f"{margin_pct:+.1f}%",
    )
    if _waiver:
        st.caption(f"Takviye Muafiyet Maddesi: ASME B31.8-2025 Para {_waiver} (A1–A4 bilgilendirme amaçlı korundu).")
    _first_rec = (dm_res.get("Recommendations") or [{}])[0].get("Type", "-")
    st.caption(
        t(
            "ux7.exec_ratios",
            "Önerilen: {rec} · Stres oranı: %{stress} · d/D: %{dd}",
            rec=_first_rec,
            stress=f"{float(dm_res.get('Stress_Ratio', 0) or 0) * 100:.1f}",
            dd=f"{float(dm_res.get('d_ratio', 0) or 0) * 100:.1f}",
        )
    )
    if selected_fitting and _first_rec != "-":
        _sel_match = _evaluate_selected_fitting_against_recommendations(
            selected_fitting, dm_res.get("Recommendations", [])
        )
        if _sel_match.get("matches_decision_matrix", True):
            st.caption(
                t(
                    "ux9.sel_match",
                    "Seçilen fitting ({sel}) karar matrisi önerileriyle uyumlu.",
                    sel=selected_fitting,
                )
            )
        else:
            st.caption(
                t(
                    "ux9.sel_mismatch",
                    "Seçilen fitting ({sel}) öneri dışı; önerilen: {rec}. Gerekçe rapora not edilmeli.",
                    sel=selected_fitting,
                    rec=_first_rec,
                )
            )
    st.caption(
        t(
            "ux6.result_inputs",
            "Analiz girdileri: Ana Hat {run_nps} · Branşman {branch_nps} · P={p} {p_unit} · F={f} · T={t_factor} · CA={ca} · β={beta}°",
            run_nps=run_data.get("NPS", "-"),
            branch_nps=branch_data.get("NPS", "-"),
            p=P_val,
            p_unit=P_unit,
            f=F,
            t_factor=T_factor,
            ca=us.fmt_length(CA_mm),
            beta=f"{branch_angle_deg:.0f}",
        )
    )
    with st.expander(t("ux8.checklist_title", "✅ Sonuçları kontrol etme sırası"), expanded=False):
        st.markdown(
            t(
                "ux8.checklist_body",
                "- **Alan telafisi:** A_avail ≥ A_req mi?\n"
                "- **Kaynak/pad:** Önerilen minimum bacak ve pad ölçüleri sağlanıyor mu?\n"
                "- **Hidrotest:** Test basıncı ve gerilme oranı uygun mu?\n"
                "- **Malzeme:** Boru-fitting uyumu, CE ve tokluk tamam mı?\n"
                "- **Rapor:** Clause trace ve varsayımları gözden geçirdiniz mi?",
            )
        )

    # Basınç dayanımı yetersizliği (uyarı + devam eden hesap)
    if not ar.get("Pressure_Adequate", True):
        st.error(
            t(
                "analysis.pressure_inadequate",
                "❌ **Basınç Dayanımı Yetersiz (WARNING):** Ana hat ve/veya branşman net et kalınlığı, ASME B31.8 "
                "Barlow gerekli kalınlığının altındadır. Hesaplama bilgilendirme amaçlı sürdürüldü; bu tasarım basınç "
                "dayanımı açısından UYGUN DEĞİLDİR ve onay amaçlı kullanılamaz.",
            )
        )

    # Durum kartı
    if is_exempt and (overall_pass is not False):
        st.success(
            t(
                "analysis.status_exempt",
                "✅ **Standart Ürün Muafiyeti:** {fitting} tipi için ASME B31.8 Para 831.4.2 "
                "gereği alan telafisi üretici garantisi altındadır. İlave takviye hesabı opsiyoneldir.",
                fitting=selected_fitting,
            )
        )
    elif not need_reinf and (overall_pass is not False):
        st.success(
            t(
                "analysis.status_pass",
                "✅ **Yeterli (PASS):** Mevcut alan ({a_avail}), gerekli alanı ({a_req}) tam olarak karşılamaktadır.",
                a_avail=us.fmt_area(ar["A_avail"]),
                a_req=us.fmt_area(ar["A_req"]),
            )
        )
    elif not need_reinf:
        st.error(
            t(
                "analysis.status_overall_fail",
                "❌ **Yetersiz / Tasarım Kriteri Sağlanmadı (FAIL):** Alan telafisi yeterli görünse de "
                "manşon hoop kalınlığı (T_sleeve < t_hoop), Hot Tap güvenlik sınırı, bileşke gerilme "
                "veya açı limiti nedeniyle tasarım UYGUN DEĞİLDİR.",
            )
        )
    else:
        st.error(
            t(
                "analysis.status_fail",
                "❌ **Takviye Gerekli (FAIL):** Eksik alan: {missing}. Mevcut: {a_avail} < Gerekli: {a_req}",
                missing=us.fmt_area(missing),
                a_avail=us.fmt_area(ar["A_avail"]),
                a_req=us.fmt_area(ar["A_req"]),
            )
        )

    # Otomatik Pad Boyutlandırma Önerisi (yasaklı bölge, Olet veya zon dışı durumlarda yanıltıcı öneri basma)
    auto_pad = ar.get("auto_pad", {})
    _is_olet_sel = "OLET" in str(selected_fitting or "").upper()
    if need_reinf and auto_pad.get("needed") and not ar.get("split_tee") and not _is_olet_sel and not ar.get("pad_prohibited"):
        if auto_pad.get("exceeds_zone") or not auto_pad.get("feasible", True):
            st.warning(
                f"💡 **Takviye Pedi Sınır Uyarısı:** Mevcut kalınlıkta gereken genişlik (D_pad = {us.fmt_length(auto_pad['D_pad_min'])}) "
                f"takviye bölgesi limitini (2·d_opening) veya yükseklik sınırını (L) aşıyor. "
                f"Daha kalın bir ped veya **Full Encirclement Split Tee** değerlendirin."
            )
        else:
            st.warning(
                f"💡 **Otomatik Takviye Pedi Önerisi (Auto-Size Pad):**\n"
                f"Eksik {us.fmt_area(missing)} alanı kapatmak için gereken minimum Takviye Pedi: "
                f"**T_pad = {us.fmt_length(auto_pad['T_pad_min'])}**, **D_pad = {us.fmt_length(auto_pad['D_pad_min'])}** (W_p = {us.fmt_length(auto_pad['W_p_min'])})."
            )

    # Ana metrikler (birim sistemi duyarlı; motor daima metric hesaplar)
    _len_txt = lambda v: us.fmt_length(v, 1)
    _area_txt = lambda v: us.fmt_area(v, 1)
    _len_help = (lambda v: f"{length_mm_to_in(v):.2f} in") if us.is_metric else (lambda v: f"{v:.1f} mm")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("analysis.a_req", "Gerekli Alan (A_req)"), _area_txt(ar['A_req']),
                help=f"Açı: {branch_angle_deg}° (d_opening = {_len_txt(ar.get('d_opening', ar.get('d_hole',0)))}) | {_len_help(ar.get('d_opening', ar.get('d_hole',0)))}")
    col2.metric(t("analysis.a_avail", "Mevcut Alan (A_avail)"), _area_txt(ar['A_avail']),
                delta=f"{t('analysis.pass', '✅ Yeterli') if not need_reinf else t('analysis.fail', '❌ Eksik') + ' ' + _area_txt(missing)}",
                help=t("ux4.a_avail_help", "Mevcut alan = A1 + A2 + A3 + A4; gerekli alanı karşılamalıdır."))
    col3.metric(t("analysis.d_hole", "Delik Çapı (d_hole)"), _len_txt(ar['d_hole']), help=_len_help(ar['d_hole']))
    col4.metric(t("analysis.l_eff", "Etkin Takviye Zonu (L_eff)"), _len_txt(ar['L_eff']),
                help="L_eff = min(L₁, L₂). A2 (branşman artı alanı) bu zon içinde sayılır. " + _len_help(ar['L_eff']))

    # Alan yorumu (C11)
    if is_exempt and (overall_pass is not False):
        st.info(t("ux3.area_note_exempt", "Bu durum için alan telafisi gerekmez (standart ürün muafiyeti — Para 831.4.2)."))
    elif overall_pass is False and not need_reinf:
        st.error(ar.get("Final_Action") or "Alan yeterli görünse de tasarım/güvenlik kriterleri sağlanmadı (FAIL).")
    elif need_reinf:
        st.warning(t("ux3.area_note_missing", "{missing} eksik; pad/manşon veya daha büyük fitting gerekir.", missing=us.fmt_area(missing)))
    elif angle_cond:
        st.warning(t("analysis.conditional_angle", "⚠️ Koşullu Uygun (β < 85° — Bireysel Çalışma Gerekli)"))
    else:
        st.success(t("ux3.area_note_adequate", "Mevcut alan gerekli alanı {surplus} aşıyor; seçilen fitting yeterli.", surplus=us.fmt_area(a_avail - a_req)))
    st.caption(
        f"{t('ux3.area_hint_label', 'Ne yapmalı?')} "
        + (
            t("ux3.area_hint_exempt", "Ek hesap gerekmez; üretici kalifikasyonu ve basınç sınıfını doğrulayın.")
            if (is_exempt and overall_pass is not False)
            else t("analysis.overall_fail_action", "Manşon kalınlığı, gerilme veya işletme limitlerini düzeltin")
            if (overall_pass is False and not need_reinf)
            else t("ux3.area_hint_missing", "Takviye pedi/manşon boyutlandırın veya daha büyük/güçlü fitting seçin.")
            if need_reinf
            else t("analysis.conditional_angle_action", "Alan yeterli; Para 831.4.1(l) gereği bireysel mühendislik çalışması ile doğrulayın")
            if angle_cond
            else t("ux3.area_hint_adequate", "Hesap uygun; raporlamaya ve mühendis onayına geçebilirsiniz.")
        )
    )

    # Alan bileşenleri
    st.markdown(f"#### {t('analysis.area_components', 'Alan Bileşenleri')}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t("analysis.a1", "A1 (Ana Boru)"), _area_txt(ar['A1']),
              help="Ana hat fazlalık alanı. Hot tap operasyonunda güvenlik için 0 alınır.")
    c2.metric(t("analysis.a2", "A2 (Branşman)"), _area_txt(ar['A2']),
              help="Branşman borusu fazlalık alanı (L_eff = min(L₁,L₂) zonu içinde)")
    c3.metric(t("analysis.a3", "A3 (Kaynak)"), _area_txt(ar['A3']),
              help="Kaynak dikişi katkısı")
    c4.metric(t("analysis.a4", "A4 (Pad/Sleeve)"), _area_txt(ar['A4']),
              help="Takviye pedi veya manşon katkısı")

    # Alan telafisi hesap detayları (motorun ürettiği sayısal ikame — area_details)
    ad = ar.get("area_details") or {}
    if ad.get("zone") or ad.get("components"):
        with st.expander("🧮 Alan Telafisi Hesap Detayları (sayısal ikame)", expanded=False):
            if ad.get("is_exempt"):
                st.info(
                    "Standart ürün muafiyeti: alan telafisi üretici kalifikasyonu kapsamındadır "
                    "(ASME B31.8-2025 Para 831.4.2). Aşağıdaki değerler yalnızca bilgilendirme amaçlıdır."
                )
            st.markdown("**Takviye Bölgesi Limitleri**")
            for z in ad.get("zone", []):
                st.markdown(f"- {z.get('formula', '')}")
            st.markdown("**Alan Bileşenleri**")
            for c in ad.get("components", []):
                note = f" — _{c['note']}_" if c.get("note") else ""
                val_raw = c.get("value")
                val_str = us.fmt_area(float(val_raw)) if isinstance(val_raw, (int, float)) else f"- {us.AREA_UNIT[us.system]}"
                st.markdown(
                    f"- **{c.get('code', '')}** ({c.get('label', '')}) = "
                    f"{val_str}: `{c.get('formula', '')}`{note}"
                )
            a_req_val = ad.get("A_req")
            a_avail_val = ad.get("A_avail")
            a_req_str = us.fmt_area(float(a_req_val)) if isinstance(a_req_val, (int, float)) else f"- {us.AREA_UNIT[us.system]}"
            a_avail_str = us.fmt_area(float(a_avail_val)) if isinstance(a_avail_val, (int, float)) else f"- {us.AREA_UNIT[us.system]}"
            st.caption(f"A_req = {a_req_str} | A_avail = {a_avail_str}")
            st.caption(ad.get("basis", ""))

    # 2D & 3D Dinamik CAD Çizim Sekmeleri
    tab_diag, tab_3d, tab_calc, tab_safety, tab_metal = st.tabs([
        t("analysis.tab_2d", "📐 2D Ölçekli Kesit Çizimi"),
        t("analysis.tab_3d", "🧊 3D CAD Modeli"),
        t("analysis.tab_calc", "📑 Hesap İzi ve Kalınlıklar"),
        t("analysis.tab_safety", "🛡️ Kaynak & Saha Testi Güvenliği"),
        t("analysis.tab_metal", "🔬 Metalurji & Sour Service"),
    ])
    st.caption(t("ux10.tabs_hint", "Sekmeler: 2D kesit · 3D model · hesap izi · kaynak/saha testi · metalurji. Önce yukarıdaki yönetici özetini okuyun."))
    pad_p = eng_kwargs.get("pad_props", {})
    weld_l = eng_kwargs.get("weld_legs", {})

    with tab_diag:
        st.markdown("##### ASME B31.8 Alan Telafisi 2D Kesit Görselleştirmesi")
        st.caption(t("ux4.diag_2d_caption", "Bu görsel kesit geometrisini ve A1-A4 takviye bölgelerini gösterir; ölçüler şematiktir, imalat öncesi üretici çizimiyle doğrulayın."))
        try:
            svg_2d = build_section_svg(
                run_data, branch_data, ar, selected_fitting,
                pad_p, weld_l, branch_angle_deg,
                width_px=860,
            )
            st.components.v1.html(svg_2d, height=660, scrolling=False)
        except Exception as e:
            st.warning(f"2D Kesit şeması çizilirken hata oluştu: {e}")

    with tab_3d:
        st.markdown("##### 3D CAD İnteraktif Boru & Branşman Modeli")
        st.caption(t("ux4.diag_3d_caption", "Bu model boru/branşman geometrisini ve fitting yerleşimini gösterir; imalat öncesi üretici çizimiyle doğrulayın."))
        try:
            render_branch_3d(
                run_data, branch_data, ar, selected_fitting,
                pad_p, weld_l, branch_angle_deg, height=620,
            )
        except Exception as e:
            st.warning(f"3D CAD modeli çizilirken hata oluştu: {e}")

    with tab_calc:
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**Takviye Bölgesi Limitleri:**")
            _zone = ad.get("zone") or []
            if _zone:
                for z in _zone:
                    txt = z.get("formula", "")
                    if z.get("code") == "Leff":
                        st.markdown(f"- **{txt}**")
                    else:
                        st.markdown(f"- {txt}")
            else:
                st.markdown(f"- L₁ = 2.5 × wt_h_net = {us.fmt_length(ar['L1'])}")
                st.markdown(f"- L₂ = 2.5 × wt_b_net + T_s = {us.fmt_length(ar['L2'])}")
                st.markdown(f"- **L_eff = min(L₁, L₂) = {us.fmt_length(ar['L_eff'])}**")
            st.markdown(f"- f_branch = {ar['f_branch']:.3f} | f_sleeve = {ar['f_sleeve']:.3f}")
            st.markdown(f"- Branş Açısı β = {branch_angle_deg}° (Açıklık d_opening = {us.fmt_length(ar.get('d_opening', ar.get('d_hole',0)))})")
        with col_b:
            st.markdown(f"**Kalınlık ve Dikiş Analizi ({thickness_basis.upper()} Baz):**")
            st.markdown(f"- t_req (Ana Hat) = {us.fmt_length(ar['t_h_mm'], 3)} (E_h = {ar.get('E_h', 1.0):.2f}) | Satın Alma: **{us.fmt_length(ar.get('t_order_h_mm', 0), 3)}**")
            st.markdown(f"- t_req (Branşman) = {us.fmt_length(ar['t_b_mm'], 3)} (E_b = {ar.get('E_b', 1.0):.2f}) | Satın Alma: **{us.fmt_length(ar.get('t_order_b_mm', 0), 3)}**")
            st.markdown(f"- WT_net (Ana Hat) = {us.fmt_length(ar['wt_h_net'], 3)} (Hadde tol: %{mill_tol_percent})")
            st.markdown(f"- WT_net (Branşman) = {us.fmt_length(ar['wt_b_net'], 3)} (Hadde tol: %{mill_tol_percent})")
            st.markdown(f"- W_p (Efektif Pad Genişliği) = {us.fmt_length(ar['W_p'])}")

    with tab_safety:
        st.markdown("##### ASME B31.8-2025 Fig. I-1.1-1 / I-1.1-4 Kaynak Boyutlandırma ve Saha Testi")
        min_w = ar.get("min_welds", {})
        hydro = ar.get("hydrotest", {})
        
        c_w1, c_w2 = st.columns(2)
        with c_w1:
            st.info(
                f"**Kaynak Boyutlandırma Kontrolü (ASME B31.8-2025 Fig. I-1.1-1):**\n"
                f"- Min. Kaynak Boğazı: **{us.fmt_length(min_w.get('t_c_min',0))}** (0.707 × bacak)\n"
                f"- Önerilen Min. Branşman Bacağı ($W_1$): **{us.fmt_length(min_w.get('w_inner_min',0))}** (3B/8, min {us.fmt_length(6.35)})\n"
                f"- Önerilen Min. Pad/Manşon Bacağı ($w_{{outer}}$): **{us.fmt_length(min_w.get('w_outer_min',0))}**"
            )
        with c_w2:
            test_p_str = us.fmt_pressure_bar(hydro.get('P_test_bar', 0)) if us.is_metric else us.fmt_pressure(hydro.get('P_test_MPa', 0))
            test_stress_str = us.fmt_stress(hydro.get('test_stress_MPa', 0))
            st.info(
                f"**Hidrostatik Saha Testi Analizi (Para 841.3.2):**\n"
                f"- Test Basıncı: **{test_p_str}** ({hydro.get('test_factor',1.25)}x MAOP)\n"
                f"- Test Gerilmesi: **{test_stress_str}** (%{hydro.get('stress_smys_ratio',0)*100:.1f} SMYS)\n"
                f"- Durum: **{hydro.get('status','OK')}**"
            )
        if ar.get("weep_hole_spec"):
            st.caption(f"ℹ️ **Vent / Weep Hole Standardı:** {ar['weep_hole_spec']}")

        # Hot Tap güvenlik & basınç analizi (yalnızca Hot Tap operasyonunda)
        if op_type == "Hot Tap":
            ht = ar.get("hot_tap") or {}
            flow = ht.get("flow_assessment") or {}
            st.markdown("---")
            st.markdown("##### 🔥 Hot Tap Güvenlik & Basınç Analizi (API RP 2201 / Battelle)")
            c1, c2 = st.columns(2)
            with c1:
                p_barlow = ht.get("P_safe_MPa", 0)
                p_shell = ht.get("P_safe_shell_MPa", p_barlow)
                p_barlow_str = us.fmt_pressure(p_barlow) if isinstance(p_barlow, (int, float)) else f"{p_barlow} MPa"
                t_eff_val = ht.get('t_effective_mm')
                t_eff_str = us.fmt_length(t_eff_val) if isinstance(t_eff_val, (int, float)) else f"{t_eff_val} mm"
                st.metric(
                    t("ux15.hot_tap_max_p", "Operasyon sırasında maks. basınç (P_safe)"),
                    p_barlow_str,
                    help="ASME / API RP 2201: P_safe = 2 × S_allow × (t_net − d_pen) / D",
                )
                st.caption(
                    t(
                        "ux15.hot_tap_method",
                        "Shell DEP 31.38.60.10 / ASME B31.3 (Y=0.4, tavan 7.0 MPa): {shell}. Kararı yöneten Barlow P_safe: {barlow}.",
                        shell=us.fmt_pressure(p_shell),
                        barlow=us.fmt_pressure(p_barlow),
                    )
                )
                st.metric("Etkili Kalan Kalınlık (t_eff)", t_eff_str)
                st.metric(t("analysis.hot_tap_pressure_ratio", "Basınç Emniyet Oranı (P_safe / P_op)"), f"{ht.get('derating_ratio','-')}x")
                op_p = ht.get("operating_pressure_MPa", 0.0)
                ht_pass = ht.get("pass")
                if ht_pass is False:
                    st.error(
                        t(
                            "ux15.hot_tap_reduce",
                            "İşletme basıncı {op}; kaynak sırasında izin verilen maks. basınç (Barlow P_safe) {p}. Operasyon öncesi basıncı en az {p} değerine düşürün.",
                            op=us.fmt_pressure(op_p),
                            p=us.fmt_pressure(p_barlow),
                        )
                    )
                elif ht.get("pass_shell") is False:
                    st.warning(
                        f"Barlow P_safe ({us.fmt_pressure(p_barlow)}) uygun ancak Shell DEP tavanı ({us.fmt_pressure(p_shell)}) aşılmaktadır."
                    )
                else:
                    st.success(t("ux15.hot_tap_ok", "İşletme basıncı, kaynak sırasında izin verilen maks. basıncın altında."))
            with c2:
                preheat_val = ht.get('preheat_min_c', '-')
                if isinstance(preheat_val, (int, float)):
                    preheat_str = f"≥ {us.temp(preheat_val)} {us.TEMP_UNIT[us.system]}"
                else:
                    preheat_str = f"≥ {preheat_val}"
                st.metric("Ön Isıtma (Min)", preheat_str)

                heat_val = ht.get('max_heat_input_kj_mm', '-')
                if isinstance(heat_val, (int, float)):
                    heat_str = f"≤ {heat_val} kJ/mm" if us.is_metric else f"≤ {heat_val * 25.4:.2f} kJ/in"
                else:
                    heat_str = f"≤ {heat_val}"
                st.metric("Azami Isı Girdisi", heat_str)

                flow_val = ht.get('flow_velocity_ms', '-')
                if isinstance(flow_val, (int, float)):
                    flow_str = f"{flow_val} m/s" if us.is_metric else f"{flow_val * 3.28084:.2f} ft/s"
                else:
                    flow_str = f"{flow_val}"
                st.metric("Akış Hızı (Heat Sink)", flow_str)

                st.caption(f"Önerilen aralık: {flow.get('recommended_range','-')}")
            st.info(
                f"**Akış / Soğuma Değerlendirmesi:** {flow.get('cooling','-')} — "
                f"Burn-through riski: **{flow.get('burn_through_risk','-')}**, "
                f"HICC riski: **{flow.get('hicc_risk','-')}**."
            )
            if ht.get("cutter_max_od_mm") is not None:
                st.caption(f"🛠️ Cutter: maks. cutter OD ≤ {us.fmt_length(ht['cutter_max_od_mm'])} (branşman ID)")

        # Split Tee / Full Encirclement Sleeve (ASME B31.8-2025)
        st_res = ar.get("split_tee")
        if st_res:
            st.markdown("---")
            st.markdown(t("analysis.split_tee_title", "##### 🧩 Split Tee / Full Encirclement Sleeve Doğrulaması (ASME B31.8-2025)"))
            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric(t("analysis.split_tee_a_req", "A_req (gerekli)"), us.fmt_area(float(st_res.get('A_R', 0))))
            with c2:
                st.metric(t("analysis.split_tee_a_avail", "A_avail (mevcut)"), us.fmt_area(float(st_res.get('A_avail', 0))),
                          delta=f"A1={us.fmt_area(float(st_res.get('A1', 0)))}, A2={us.fmt_area(float(st_res.get('A2', 0)))}, A3={us.fmt_area(float(st_res.get('A3', 0)))}, A4={us.fmt_area(float(st_res.get('A4', 0)))}")
            with c3:
                st.metric(t("analysis.split_tee_sleeve", "Manşon (T / boy)"), f"{us.fmt_length(float(st_res.get('T_sleeve_mm', 0)))} / {us.fmt_length(float(st_res.get('sleeve_length_mm', 0)))}")
            if st_res.get("pass") and st_res.get("thickness_pass", True):
                st.success(t("analysis.split_tee_pass", "✅ Alan yöntemi ve manşon tasarımı UYGUN (Appendix F)."))
            elif st_res.get("pass"):
                st.error(t("analysis.split_tee_thickness_fail", "❌ YETERSİZ (FAIL): Alan yöntemi sağlanıyor ancak basınçlı manşon kalınlığı / uç tasarımı (Para 831.4.2(j)) kriterini sağlamıyor."))
            else:
                st.error(t("analysis.split_tee_area_fail", "❌ YETERSİZ: Eksik alan {missing} — manşon kalınlığı/boyu artırılmalıdır.", missing=us.fmt_area(float(st_res.get('Missing', 0)))))
            pe = st_res.get("pressurized")
            if pe:
                st.markdown(t("analysis.split_tee_pressurized_title", "**831.4.2(j) Basınçlı Hot Tap Tee Manşon Uç Tasarımı (Fig. I-1.1-4):**"))
                pc1, pc2, pc3, pc4 = st.columns(4)
                pc1.metric(t("analysis.split_tee_hoop", "Hoop Kalınlığı (t_hoop)"), us.fmt_length(float(pe.get('t_hoop_mm', 0))))
                pc2.metric(t("analysis.split_tee_end_leg", "Uç Kaynak Bacağı"), f"{us.fmt_length(float(pe.get('end_fillet_leg_min_mm', 0)))}–{us.fmt_length(float(pe.get('end_fillet_leg_max_mm', 0)))}")
                pc3.metric(t("analysis.split_tee_throat", "Etkin Boğaz"), f"{us.fmt_length(float(pe.get('effective_throat_min_mm', 0)))}–{us.fmt_length(float(pe.get('effective_throat_max_mm', 0)))}")
                pc4.metric(t("analysis.split_tee_end_face", "Uç Yüz Limiti"), f"≤ {us.fmt_length(float(pe.get('end_face_limit_mm', 0)))}")
                t_slv = float(st_res.get("T_sleeve_mm") or 0.0)
                t_hp = float(pe.get("t_hoop_mm") or 0.0)
                hoop_ok = (t_slv >= t_hp) if t_hp > 0 else True
                if pe.get("pass") and hoop_ok:
                    st.success(f"✅ {pe.get('recommendation','')}")
                else:
                    rec_txt = pe.get('recommendation', '')
                    if (not hoop_ok) and pe.get("pass"):
                        msg_pe = t(
                            "analysis.split_tee_hoop_fail",
                            "Manşon et kalınlığı ({t_slv}) < t_hoop ({t_hp}). {rec}",
                            t_slv=us.fmt_length(t_slv),
                            t_hp=us.fmt_length(t_hp),
                            rec=rec_txt,
                        )
                    else:
                        msg_pe = rec_txt
                    st.error(f"❌ {msg_pe}")
            else:
                st.caption(t("analysis.split_tee_non_pressurized_note", "Basınç tutmayan takviye manşonu: alan yöntemi (Appendix F) uygulanır."))

    with tab_metal:
        st.markdown("##### NACE MR0175 / ISO 15156 Ekşi Gaz ve Karbon Eşdeğeri")
        run_pipe_key = db.make_run_pipe_key(run_data.get("Standard", ""), run_data.get("Grade", ""))
        run_props = db.PIPE_MATERIALS_PROPS.get(run_pipe_key, {})
        pipe_chem = run_props.get("Chem") or {"C": 0.12, "Mn": 1.20, "Si": 0.30, "S": 0.003, "P": 0.015}
        pipe_mech = run_props.get("Mech") or {"Hardness": "197 HB max"}
        st.caption(
            f"Kimyasal analiz kaynağı: {run_data.get('Standard','')} {run_data.get('Grade','')} "
            f"({run_pipe_key if run_props else 'katalogda yok - varsayılan kimya'})"
        )

        h2s_col, h2s_note = st.columns([1, 2])
        with h2s_col:
            h2s_ppm = st.number_input(
                "H₂S Konsantrasyonu (ppm)",
                value=0.0,
                min_value=0.0,
                step=1.0,
                help="H2S mol oranı (ppm). Girildiğinde p_H2S otomatik hesaplanır ve sour sınıfı belirlenir.",
            )
        sour_res = evaluate_sour_service_compliance(
            pipe_chem, pipe_mech, is_sour_service=is_sour, wt_mm=ar["wt_h_net"],
            h2s_ppm=h2s_ppm, pressure_mpa=ar.get("P_MPa", 0.0),
            lang=get_language(),
        )
        sour_class = sour_res.get("sour_class")
        with h2s_note:
            if sour_class is not None:
                if sour_class["is_sour"]:
                    st.warning(f"⚠️ {sour_class['message']}")
                else:
                    st.success(f"✅ {sour_class['message']}")
            else:
                st.caption("H₂S konsantrasyonu girilmedi — sour sınıflandırması yapılmadı.")

        cm1, cm2 = st.columns(2)
        with cm1:
            st.write(f"**Karbon Eşdeğeri (CE_IIW):** `{sour_res['ce_data']['CE_IIW']}` (Maks. 0.43)")
            st.write(f"**Ito-Bessyo (P_cm):** `{sour_res['ce_data']['P_cm']}` (Maks. 0.22)")
            st.write(f"**Ön Isıtma Gerekli mi?:** `{'Evet (Preheat Zorunlu)' if sour_res['ce_data']['preheat_needed'] else 'Hayır (Standart)'}`")
        with cm2:
            st.write(f"**Ekşi Gaz Uygunluğu (NACE MR0175):** `{'✅ UYGUN' if sour_res['compliant'] else '❌ UYGUN DEĞİL'}`")
            st.write(f"**PWHT (Isıl İşlem) Şartı:** `{'ZORUNLU' if sour_res['pwht_required'] else 'Gerekli Değil'}`")
            st.write(f"**Maks. Sertlik Limiti:** `22 HRC / 248 HV`")

    # Fitting seçimi vs DM karşılaştırması
    if dm_res and selected_fitting:
        comparison = _evaluate_selected_fitting_against_recommendations(
            selected_fitting, dm_res.get("Recommendations", [])
        )
        st.markdown(f"#### {t('analysis.dm_check', '🔍 Karar Matrisi Uyumluluk Kontrolü')}")
        if comparison["matches_decision_matrix"]:
            st.success(f"✅ Seçilen fitting ({selected_fitting}), karar matrisi önerileri ile tam uyumludur.")
        else:
            st.warning(
                f"⚠️ Seçilen fitting ({selected_fitting}), karar matrisi önerileri arasında bulunmamaktadır. "
                f"Önerilen tipler: {', '.join(comparison['recommended_types'][:3])}. "
                f"Mühendis onayı gereklidir."
            )

    # Mesajlar
    messages = ar.get("messages", [])
    if messages:
        with st.expander("📋 Sistem Mesajları ve Güvenlik Uyarıları", expanded=len([m for m in messages if m.get("level") == "warning"]) > 0):
            show_engine_messages(messages)

    # Clause trace
    render_trace_block(
        ar.get("ClauseTrace", []),
        ar.get("Assumptions", []),
        title="📜 Clause Trace ve Standart Referansları",
    )

    # Faz 3: What-If Senaryo Karşılaştırması
    render_whatif_comparison(ar, run_data, branch_data, selected_fitting, eng_kwargs)

    # Final Action
    if ar.get("Final_Action"):
        st.info(t("ux10.next_action", "📌 **Sonraki Mühendislik Aksiyonu:** {action}", action=ar['Final_Action']))

    # Raporlama bilgileri (HTML + PDF ortak tek kart)
    st.markdown("---")
    st.subheader(t("ux10.report_h", "📄 Raporlama Bilgileri ve Hesap Dosyası"))
    with st.container(border=True):
        r1, r2, r3 = st.columns(3)
        proj_name = r1.text_input("Proje Adı", value="Doğalgaz Boru Hattı Branşman Tasarımı", key="rep_project")
        doc_no = r2.text_input("Doküman No", value="CALC-ASME-B31.8-001", key="rep_doc")
        rev_no = r3.text_input("Revizyon", value="0", key="rep_rev")
        r4, r5, r6 = st.columns(3)
        prep_by = r4.text_input("Hazırlayan Mühendis", value="Boru Hattı Tasarım Mühendisi", key="rep_prepared")
        checked_by = r5.text_input("Kontrol Eden Mühendis", value="Kontrol Mühendisi", key="rep_checked")
        approved_by = r6.text_input("Onaylayan Mühendis", value="Onay Mühendisi", key="rep_approved")

    try:
        html_report = _cached_html_report(
            P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp,
            mill_tol_percent, thickness_basis, branch_angle_deg,
            eng_kwargs.get("location_class"), eng_kwargs.get("facility_type"), eng_kwargs.get("seam_type"),
            eng_kwargs.get("fitting_smys", 240.0),
            eng_kwargs.get("hot_tap_flow_ms"), eng_kwargs.get("hot_tap_fluid", "gas"),
            eng_kwargs.get("hot_tap_d_pen_mm", 2.0), eng_kwargs.get("sleeve_pressure_containing", True),
            eng_kwargs.get("weld_legs", {"inner": 0.0, "outer": 0.0}),
            eng_kwargs.get("pad_props", {"has_pad": False}),
            run_data, branch_data, ar,
            proj_name, doc_no, rev_no, prep_by, checked_by, approved_by,
            lang=get_language(),
            d_hole_type=eng_kwargs.get("d_hole_type", st.session_state.get("d_hole_type", "ID")),
        )
        run_nps_safe = _safe_filename(str(run_data.get('NPS', '') or 'run'))
        br_nps_safe = _safe_filename(str(branch_data.get('NPS', '') or 'branch'))
        st.download_button(
            label=t("ux10.html_download", "📥 Profesyonel Hesap Dosyasını (HTML / PDF Yazdırılabilir) İndir"),
            data=html_report.encode("utf-8"),
            file_name=f"{_safe_filename(doc_no)}_ASME_B31.8_{run_nps_safe}x{br_nps_safe}.html",
            mime="text/html; charset=utf-8",
            width="stretch",
            type="primary"
        )
        st.caption(t("ux8.html_desc", "HTML: tarayıcıda açılır ve yazdırılabilir; metadata ile tüm hesapları içerir."))
    except Exception as e:
        logging.getLogger(__name__).info("Rapor oluşturulamadı: %s", e)
        st.error("Rapor oluşturulamadı. Ayrıntılar loglarda.")

    # Doğrudan PDF hesap föyü (aynı metadata kartını kullanır)
    st.caption(t("ux10.pdf_caption", "İmzalı / kaşeli resmi PDF hesap föyü:"))
    if st.button(t("ux10.pdf_btn", "📄 PDF Hesap Föyü Oluştur ve İndir"), width="stretch"):
        try:
            import tempfile
            meta = ReportMeta(
                project_name=proj_name,
                doc_number=doc_no,
                revision=rev_no,
                prepared_by=prep_by,
                checked_by=checked_by,
                approved_by=approved_by,
                revision_history=[{"rev": rev_no, "date": "2026", "desc": "Revizyon"}],
            )
            with tempfile.TemporaryDirectory() as tmpdir:
                pdf_path = os.path.join(tmpdir, f"{_safe_filename(doc_no)}_dossier.pdf")
                with st.spinner("PDF hazırlanıyor..."):
                    pdf_res = build_pdf_report(
                        ar, meta, pdf_path,
                        run_data=run_data,
                        branch_data=branch_data,
                        pad_props=eng_kwargs.get("pad_props", {}),
                        weld_legs=eng_kwargs.get("weld_legs", {}),
                        fitting_type=selected_fitting,
                    )
                if pdf_res["error"]:
                    st.warning(pdf_res["error"])
                else:
                    with open(pdf_path, "rb") as f:
                        pdf_bytes = f.read()
                    st.download_button(
                        label=t("ux10.pdf_download", "⬇️ PDF Hesap Föyünü İndir"),
                        data=pdf_bytes,
                        file_name=f"{_safe_filename(doc_no)}_dossier.pdf",
                        mime="application/pdf",
                        width="stretch",
                        type="secondary",
                    )
                    st.caption(t("ux8.pdf_desc", "PDF: imzalı/kaşeli resmi hesap föyü olarak üretilir."))
        except Exception as e:
            logging.getLogger(__name__).info("PDF oluşturulamadı: %s", e)
            st.error("PDF oluşturulamadı. Ayrıntılar loglarda.")

    # Sıfırla
    if st.button(t("ux10.reset_btn", "🔄 Yeni Analiz Başlat"), width="stretch"):
        st.session_state.step = 1
        st.session_state.dm_results = None
        st.session_state.analysis_results = None
        st.rerun()


def render_fitting_analysis(dm_res, P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data, **extra_kwargs):
    """Fitting seçimi ve alan analizini render eder."""
    already_computed = st.session_state.get("analysis_results") is not None

    st.markdown("---")

    if already_computed:
        with st.expander(t("ux10.edit_config", "⚙️ Bağlantı Yapılandırmasını Düzenle"), expanded=False):
            _render_fitting_form(dm_res, P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data, **extra_kwargs)
    else:
        st.subheader(t("ux10.physical_config", "2. Fiziksel Bağlantı Yapılandırması"))
        _render_fitting_form(dm_res, P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data, **extra_kwargs)


def analysis_is_stale(snapshot, current) -> bool:
    """Son hesabın girdilerinden biri `current` içindekinden farklıysa True döner."""
    return any(k in (snapshot or {}) and snapshot[k] != v for k, v in current.items())


def discard_stale_analysis(current) -> bool:
    """Girdisi değişmiş sonucu siler; sildiyse True döner."""
    if st.session_state.get("analysis_results") is None:
        return False
    if not analysis_is_stale(st.session_state.get("analysis_snapshot"), current):
        return False
    st.session_state.analysis_results = None
    st.session_state.analysis_eng_kwargs = None
    st.session_state["_stale_notice"] = True
    return True


def run_fitting_analysis(kwargs, run_data, branch_data, selected_fitting):
    """Motoru çalıştırır, sonucu ve hesabın girdilerini session_state'e yazar."""
    eng_args = {k: v for k, v in kwargs.items() if k not in ("T_factor", "is_sour_service")}
    eng = PipelineExpertEngine(T=kwargs["T_factor"], lang=get_language(), **eng_args)
    st.session_state.run_data = run_data
    st.session_state.branch_data = branch_data
    st.session_state.analysis_eng_kwargs = dict(kwargs)
    st.session_state.analysis_snapshot = dict(
        kwargs, selected_fitting=selected_fitting, run_data=run_data, branch_data=branch_data
    )
    with st.spinner("Hesaplanıyor..."):
        res = eng.analyze(run_data, branch_data, selected_fitting)
    st.session_state.analysis_results = res
    st.session_state.step = 3
    return res


def _render_fitting_form(dm_res, P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data, **extra_kwargs):
    """Fitting seçim formunu render eden dahili fonksiyon."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))

    recommended_types = [rec.get("Type", "-") for rec in dm_res.get("Recommendations", [])]

    c1, c2 = st.columns(2)
    selected_fitting = c1.selectbox(
        t("ux6.select_fitting", "Uygulanacak kesin bağlantı tipini seçin:"),
        [
            "REINFORCING PAD",
            "WELDOLET / SOCKOLET / OLET",
            "SOCKOLET (Socket-Weld, ≤ NPS 2)",
            "WELDING TEE (Factory)",
            "SPLIT TEE",
            "FULL ENCIRCLEMENT SLEEVE",
            "SADDLE (Half-Sleeve)",
            "FABRICATED BRANCH (Takviyesiz)",
        ],
        format_func=lambda x: f"⭐ {x}" if any(_selected_fitting_matches_recommendation(x, rt) for rt in recommended_types) else x,
        help=t("ux6.select_fitting_help", "⭐ işaretli tipler karar matrisi önerileridir. Farklı bir tip seçerseniz gerekçenizi rapora not edin."),
    )
    st.session_state.selected_fitting = selected_fitting

    # Seçilen fitting'in teknik temsili (c2 sütunu): gerçekçi 3D kesit önizleme
    _beta_preview = extra_kwargs.get("branch_angle_deg", 90.0)
    _pad_preview = {"has_pad": bool(FITTING_FORM_SPEC.get(selected_fitting, {}).get("pad"))}
    try:
        with c2:
            render_branch_3d(
                run_data, branch_data, None, selected_fitting,
                _pad_preview, {"inner": 6.0, "outer": 6.0}, _beta_preview,
                height=260, compact=True,
            )
            st.caption(t("ux15.selected_repr", "Seçilen fitting teknik temsili: {name}", name=selected_fitting))
    except Exception:
        _sel_asset = fitting_asset_path(selected_fitting)
        if _sel_asset and os.path.exists(_sel_asset):
            c2.image(
                _sel_asset,
                caption=t("ux15.selected_repr", "Seçilen fitting teknik temsili: {name}", name=selected_fitting),
                width="stretch",
            )

    # d_hole tipi artık Aşama 1'de seçilir (session_state / extra_kwargs)
    d_hole_type = st.session_state.get("d_hole_type") or extra_kwargs.get("d_hole_type") or "ID"

    if recommended_types:
        st.caption(t("ux6.dm_recommended", "Karar matrisi önerileri: {recs}", recs=", ".join(recommended_types)))
        _match = _evaluate_selected_fitting_against_recommendations(
            selected_fitting, dm_res.get("Recommendations", [])
        )
        if _match.get("matches_decision_matrix", True):
            st.success(t("ux6.fitting_match", "✅ Seçilen fitting, karar matrisi önerileriyle uyumlu."))
        else:
            st.warning(
                t(
                    "ux6.fitting_mismatch",
                    "⚠️ Seçilen fitting, karar matrisi önerileriyle uyumlu değil. Öneriler: {recs}. Mühendislik gerekçesiyle devam ediyorsanız rapora not ekleyin.",
                    recs=", ".join(recommended_types),
                )
            )

    spec = get_fitting_form_spec(selected_fitting)

    # Malzeme ve manşon basınç sınırı seçimlerini proposal'dan önce çözümle (sabit 240 MPa hatasını önler)
    _is_split_tee_sel = "SPLIT TEE" in selected_fitting.upper()
    _default_slv_press = True if (op_type == "Hot Tap" or _is_split_tee_sel) else False
    sleeve_pressure_pre = _default_slv_press if not spec["sleeve_radio"] else bool(
        st.session_state.get(
            "sleeve_pressure_containing",
            extra_kwargs.get("sleeve_pressure_containing", _default_slv_press),
        )
    )
    material_choices = db.get_fitting_material_choices(selected_fitting)
    preferred_map = FittingMaterials.get_compatible_material(
        run_data.get("Standard"), run_data.get("Grade"), design_temp
    )
    preferred_spec = preferred_map.get("ButtWeld") if "TEE" in selected_fitting.upper() else preferred_map.get("Forged")
    if preferred_spec:
        preferred_std, preferred_grade = db.parse_fitting_spec_label(preferred_spec)
    else:
        preferred_std, preferred_grade = "Manuel/Diğer", "Custom"
    _cur_f_std = st.session_state.get("fs_std", preferred_std)
    _pre_smys = 240.0
    if _cur_f_std in material_choices:
        _cur_grds = list(material_choices[_cur_f_std].keys())
        _cur_f_grd = st.session_state.get("fs_grd", preferred_grade if preferred_grade in _cur_grds else _cur_grds[0])
        if _cur_f_grd in material_choices[_cur_f_std]:
            _pre_smys = float(material_choices[_cur_f_std][_cur_f_grd])
    elif preferred_std in material_choices and preferred_grade in material_choices[preferred_std]:
        _pre_smys = float(material_choices[preferred_std][preferred_grade])

    # Manşon basınç sınırı (ASME B31.8-2025) — proposal'dan önce okunur
    sleeve_pressure_containing = sleeve_pressure_pre
    if spec["sleeve_radio"]:
        sleeve_pressure_containing = st.radio(
            "Manşon basınç sınırı (ASME B31.8-2025)",
            ["basınçlı", "takviye"],
            index=0 if sleeve_pressure_pre else 1,
            key="sleeve_pressure_form_radio",
            format_func=lambda x: (
                "Basınçlı hot tap tee manşonu (uçları çevresel kaynaklı) — 831.4.2(j)"
                if (x == "basınçlı" and op_type == "Hot Tap")
                else "Basınçlı manşon (hoop kalınlığı) — Para 841.1.1"
                if x == "basınçlı"
                else "Basınç tutmayan takviye manşonu (complete encirclement) — Appendix F"
            ),
            help="Basınçlı: manşon basıncı taşır (Hot Tap: 831.4.2(j), Yeni İmalat: 841.1.1). Takviye: alan yöntemi (Appendix F).",
        ) == "basınçlı"
        st.session_state["sleeve_pressure_containing"] = sleeve_pressure_containing

    # Motor önerisi (Aşama 2 dinamik form varsayılanları — parite: engine.propose_fitting_dimensions)
    try:
        proposal = _cached_fitting_dimensions(
            run=run_data,
            branch=branch_data,
            dm_res=dm_res,
            d_hole_type=d_hole_type,
            selected_fitting=selected_fitting,
            weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": spec["pad"]},
            op_type=op_type,
            P_mpa=convert_pressure_to_mpa(P_val, P_unit),
            F=F,
            E=E,
            T=T_factor,
            fitting_smys=_pre_smys,
            sleeve_pressure_containing=sleeve_pressure_containing,
            branch_angle_deg=extra_kwargs.get("branch_angle_deg", 90.0),
        )
    except Exception:
        proposal = {}

    if proposal:
        st.caption(
            f"Otomatik hesaplanan: d_hole = {us.fmt_length(proposal.get('d_hole_mm', 0))} "
            f"({proposal.get('d_hole_basis', '?')}) | "
            f"A_req = {us.fmt_area(proposal.get('A_req_mm2', 0))} | "
            f"d_opening = {us.fmt_length(proposal.get('d_opening_mm', 0))}"
        )

    weld_legs = {"inner": 0.0, "outer": 0.0}
    pad_props = {"has_pad": False}
    weld_proposal = (proposal or {}).get("weld", {})

    if spec["weld"] != "none":
        st.markdown("##### Kaynak ölçüleri")
        if spec["weld"] == "dual":
            cw1, cw2 = st.columns(2)
            w_inner_default_mm = float(weld_proposal.get("w_inner_min", 6.0) or 6.0)
            w_outer_default_mm = float(
                (weld_proposal.get("hot_tap_leg_min") if (op_type == "Hot Tap" and sleeve_pressure_containing and weld_proposal.get("hot_tap_leg_min")) else None)
                or weld_proposal.get("w_outer_min", 6.0)
                or 6.0
            )
            w_inner = cw1.number_input(
                f"İç kaynak bacak boyu (branşman - pad/header) [{us.LENGTH_UNIT[us.system]}]",
                value=w_inner_default_mm if us.is_metric else length_mm_to_in(w_inner_default_mm),
                min_value=0.0,
                step=0.5 if us.is_metric else length_mm_to_in(0.5),
                help=f"Appendix I Fig. I-1.1-1 min = {us.fmt_length(weld_proposal.get('W1_min', 0))}",
            )
            w_outer = cw2.number_input(
                f"Dış kaynak bacak boyu (pad - ana hat) [{us.LENGTH_UNIT[us.system]}]",
                value=w_outer_default_mm if us.is_metric else length_mm_to_in(w_outer_default_mm),
                min_value=0.0,
                step=0.5 if us.is_metric else length_mm_to_in(0.5),
                help=f"Appendix I Fig. I-1.1-2 min = {us.fmt_length(weld_proposal.get('w_outer_min', 0))}",
            )
            weld_legs["inner"] = w_inner if us.is_metric else length_in_to_mm(w_inner)
            weld_legs["outer"] = w_outer if us.is_metric else length_in_to_mm(w_outer)
        else:
            w_inner_default_mm = float(weld_proposal.get("w_inner_min", 6.0) or 6.0)
            w_inner = st.number_input(
                f"Branşman kaynak bacak boyu [{us.LENGTH_UNIT[us.system]}]",
                value=w_inner_default_mm if us.is_metric else length_mm_to_in(w_inner_default_mm),
                min_value=0.0,
                step=0.5 if us.is_metric else length_mm_to_in(0.5),
                help=f"Appendix I Fig. I-1.1-1 min = {us.fmt_length(weld_proposal.get('W1_min', 0))}",
            )
            weld_legs["inner"] = w_inner if us.is_metric else length_in_to_mm(w_inner)
            weld_legs["outer"] = 0.0

        if weld_proposal.get("hot_tap_leg_min"):
            st.caption(
                f"Basınçlı hot tap uç fillet (Fig. I-1.1-4): "
                f"{us.fmt_length(weld_proposal['hot_tap_leg_min'])} – {us.fmt_length(weld_proposal['hot_tap_leg_max'])}"
            )

    if spec["pad"]:
        pad_props["has_pad"] = True
        st.markdown("##### Takviye pedi / manşon boyutları")
        pad_p = (proposal or {}).get("pad", {})
        slv_p = (proposal or {}).get("sleeve", {})
        if slv_p:
            st.caption(
                f"Otomatik hesaplanan manşon: L_min = {us.fmt_length(slv_p.get('L_sleeve_min_mm', 0), 0)} (2·d), "
                f"T_önerilen = {us.fmt_length(slv_p.get('T_recommended_mm', 0), 1)}"
                + (f", t_hoop = {us.fmt_length(slv_p['t_hoop_min_mm'], 1)}" if slv_p.get("t_hoop_min_mm") else "")
            )
        elif pad_p:
            st.caption(
                f"Otomatik hesaplanan ped: T_min = {us.fmt_length(pad_p.get('T_pad_min', 0), 1)}, "
                f"D_pad_min = {us.fmt_length(pad_p.get('D_pad_min', 0), 1)} (W_p = {us.fmt_length(pad_p.get('W_p_min', 0), 1)})"
            )
        cp1, cp2 = st.columns(2)
        pad_t_default_mm = float(slv_p.get("T_recommended_mm") or pad_p.get("T_pad_min") or 10.0)
        pad_d_default_mm = float(slv_p.get("L_sleeve_min_mm") or pad_p.get("D_pad_min") or 350.0)
        with cp1:
            pad_t = cp1.number_input(
                f"Pad/Sleeve et kalınlığı ({us.LENGTH_UNIT[us.system]})",
                value=pad_t_default_mm if us.is_metric else length_mm_to_in(pad_t_default_mm),
                min_value=0.0,
                step=1.0 if us.is_metric else length_mm_to_in(1.0),
            )
        with cp2:
            pad_d = cp2.number_input(
                (f"Pad dış çapı / manşon boyu ({us.LENGTH_UNIT[us.system]})" if slv_p
                 else f"Pad dış çapı / genişliği ({us.LENGTH_UNIT[us.system]})"),
                value=pad_d_default_mm if us.is_metric else length_mm_to_in(pad_d_default_mm),
                min_value=0.0,
                step=10.0 if us.is_metric else length_mm_to_in(10.0),
            )

        pad_props["T_pad"] = pad_t if us.is_metric else length_in_to_mm(pad_t)
        pad_props["D_pad"] = pad_d if us.is_metric else length_in_to_mm(pad_d)

    # Manşon basınç sınırı yukarıda proposal'dan önce okundu.
    st.markdown("#### Fitting / takviye malzemesi")
    f_std_c, f_grd_c, f_smys_c = st.columns(3)

    # Split Tee / Sleeve için genişletilmiş malzeme listesi (API 5L, EN P/L, A516/A537)
    mat_list = list(material_choices.keys())
    mat_list.append("Manuel/Diğer")
    default_std_index = mat_list.index(preferred_std) if preferred_std in mat_list else 0

    f_std = f_std_c.selectbox("Donanım standardı", mat_list, index=default_std_index, key="fs_std")

    if f_std == "Manuel/Diğer":
        f_grd = f_grd_c.text_input("Grade / sınıf (isteğe bağlı)", value="Custom", key="fs_grd_custom")
        fitting_smys = f_smys_c.number_input(
            f"Manuel SMYS [{us.PRESSURE_UNIT[us.system]}]",
            value=240.0 if us.is_metric else pressure_from_mpa(240.0, "PSI"),
            step=5.0 if us.is_metric else pressure_from_mpa(5.0, "PSI"),
            help="Otomatik seçim dışı hesaplamalar için kullanılır.",
        )
        fitting_smys = fitting_smys if us.is_metric else pressure_to_mpa(fitting_smys, "PSI")
    else:
        f_grade_list = list(material_choices[f_std].keys())
        default_grd_index = f_grade_list.index(preferred_grade) if preferred_grade in f_grade_list else 0
        f_grd = f_grd_c.selectbox("Grade / sınıf", f_grade_list, index=default_grd_index, key="fs_grd")
        default_smys = material_choices[f_std][f_grd]
        fitting_smys = f_smys_c.number_input(
            f"Oto / manuel SMYS [{us.PRESSURE_UNIT[us.system]}]",
            value=float(default_smys) if us.is_metric else pressure_from_mpa(float(default_smys), "PSI"),
            step=5.0 if us.is_metric else pressure_from_mpa(5.0, "PSI"),
            help="Alan hesabında kullanılır.",
        )
        fitting_smys = fitting_smys if us.is_metric else pressure_to_mpa(fitting_smys, "PSI")

    # Malzeme uyumluluk analizi (Boru vs Fitting: mukavemet / CE / tokluk)
    if f_std != "Manuel/Diğer":
        run_pipe_key = db.make_run_pipe_key(run_data.get("Standard", ""), run_data.get("Grade", ""))
        compat = compare_pipe_fitting_materials(run_pipe_key, f_std, f_grd)
        if compat:
            with st.expander("🔍 Malzeme Uyumluluk Analizi (Boru vs Fitting)", expanded=False):
                for line in compat:
                    if line.strip() == "---":
                        st.caption("—")
                    elif "❌" in line:
                        st.error(line.replace("🔍 **", "**").replace("**", ""))
                    elif "⚠️" in line:
                        st.warning(line.replace("🔍 **", "**").replace("**", ""))
                    else:
                        st.markdown(line)

    # Session state'e kaydetmek üzere kwargs topla
    st.session_state.current_eng_kwargs = {
        "P_val": P_val, "P_unit": P_unit, "F": F, "E": E, "T_factor": T_factor,
        "CA_mm": CA_mm, "op_type": op_type, "design_temp": design_temp,
        "weld_legs": weld_legs, "pad_props": pad_props, "fitting_smys": fitting_smys,
        "mill_tol_percent": extra_kwargs.get("mill_tol_percent", 12.5),
        "thickness_basis": extra_kwargs.get("thickness_basis", "nominal"),
        "branch_angle_deg": extra_kwargs.get("branch_angle_deg", 90.0),
        "location_class": extra_kwargs.get("location_class"),
        "facility_type": extra_kwargs.get("facility_type"),
        "seam_type": extra_kwargs.get("seam_type"),
        "is_sour_service": extra_kwargs.get("is_sour_service", False),
        "hot_tap_flow_ms": extra_kwargs.get("hot_tap_flow_ms"),
        "hot_tap_fluid": extra_kwargs.get("hot_tap_fluid", "gas"),
        "hot_tap_d_pen_mm": extra_kwargs.get("hot_tap_d_pen_mm", 2.0),
        "sleeve_pressure_containing": st.session_state.get("sleeve_pressure_containing", extra_kwargs.get("sleeve_pressure_containing", True)),
        "d_hole_type": d_hole_type,
    }

    discard_stale_analysis(dict(
        st.session_state.current_eng_kwargs,
        selected_fitting=selected_fitting, run_data=run_data, branch_data=branch_data,
    ))

    if st.button(t("recs.btn_step2", "Adım 2: Alan hesabını tamamla"), type="primary", width="stretch"):
        run_fitting_analysis(st.session_state.current_eng_kwargs, run_data, branch_data, selected_fitting)
        st.rerun()


def render_whatif_comparison(ar, run_data, branch_data, selected_fitting, eng_kwargs):
    """Faz 3: What-If senaryo karsilastirma bolumu."""
    if not ar or ar.get("status") not in ("OK", "WARNING"):
        return

    if "whatif_scenarios" not in st.session_state:
        st.session_state.whatif_scenarios = []

    st.markdown("---")
    st.subheader(t("ux12.title", "🆚 What-If Senaryo Karşılaştırması"))
    st.caption(t("ux12.caption", "Farklı basınç, çap veya fitting senaryolarını ekleyip yan yana karşılaştırın; her sütun o senaryonun hesaplanmış sonucudur. Senaryolar yalnızca bu oturumda tutulur."))

    c_add, c_clear, _ = st.columns([1, 1, 4])
    with c_add:
        if st.button(t("ux12.add_btn", "📌 Bu Senaryoyu Karşılaştırmaya Ekle"), key="whatif_add"):
            label = f"{eng_kwargs.get('P_val', 0)} {eng_kwargs.get('P_unit', 'MPa')} | {run_data.get('NPS','?')}→{branch_data.get('NPS','?')} | {selected_fitting or '--'}"
            st.session_state.whatif_scenarios.append(
                {"label": label, "result": ar}
            )
            st.success(t("ux12.added", "Eklendi!"))
    with c_clear:
        if st.button(t("ux12.clear_btn", "🗑️ Temizle"), key="whatif_clear"):
            st.session_state.whatif_scenarios = []
            st.rerun()

    scens = st.session_state.whatif_scenarios
    if scens:
        st.caption(t("ux12.count", "{n} senaryo karşılaştırılıyor.", n=len(scens)))
        for s in scens:
            st.caption(f"- {s['label']}")
        cmp = compare_scenarios([s["result"] for s in scens], lang=get_language())
        rows = []
        for row in cmp["rows"]:
            entry = {t("ux12.metric_col", "Metrik"): row["metrik"]}
            for i, name in enumerate(cmp["names"]):
                val = row.get(f"scenario_{i}")
                if isinstance(val, float):
                    val = f"{val:.2f}"
                entry[name] = val
            rows.append(entry)
        st.dataframe(rows, width="stretch")
    else:
        st.info(t("ux12.empty", "Henüz senaryo eklenmedi. Analiz sonuçlarını karşılaştırmak için ekleyin."))
