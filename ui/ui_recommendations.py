"""
UI Tavsiye Bölümleri - ASME B31.8 Pipeline Designer V3.1
"""

import streamlit as st
from engine import PipelineExpertEngine, InputValidator
from i18n import t, get_language
from units import UnitSystem
from ui.ui_utils import show_engine_messages, render_trace_block, render_recommendation_card
from ui.ui_decision_matrix import (
    create_decision_matrix_figure,
    create_rule_explanation_table,
    create_fitting_comparison_table,
    get_fitting_details,
    extract_clause_ids,
    get_clause_note,
    format_clause_reference,
)

_DM_TECH_KEYS = (
    "P_val", "P_unit", "F", "E", "T_factor", "CA_mm", "op_type",
    "design_temp", "mill_tol_percent", "thickness_basis", "branch_angle_deg",
    "location_class", "facility_type", "seam_type", "is_sour_service", "d_hole_type",
)


def _dm_inputs_stale(eng_kwargs, run_data, branch_data, current):
    """True if current technical/geometry inputs differ from the cached DM snapshot.

    `eng_kwargs`: the Step-1 snapshot dict; may carry "run_data"/"branch_data"
        keys holding the geometry at the time of the DM evaluation.
    `run_data` / `branch_data`: current pipe geometry dicts.
    `current`: dict of current technical inputs keyed like `eng_kwargs`.
    """
    if not eng_kwargs:
        return True
    for key in _DM_TECH_KEYS:
        if (current or {}).get(key) != eng_kwargs.get(key):
            return True
    if (run_data or {}) != (eng_kwargs.get("run_data") or {}):
        return True
    if (branch_data or {}) != (eng_kwargs.get("branch_data") or {}):
        return True
    if "lang" in (current or {}) and eng_kwargs.get("lang") and eng_kwargs.get("lang") != current.get("lang"):
        return True
    return False


def render_step1_recommendations(
    P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data,
    mill_tol_percent=12.5, thickness_basis="nominal", branch_angle_deg=90.0,
    location_class=None, facility_type=None, seam_type=None, is_sour_service=False,
    d_hole_type="ID"
):
    """Aşama 1: Karar matrisi önerilerini render eder."""
    if st.button(t("recs.btn_step1", "Adım 1: Tavsiyeleri al (çözüm matrisi)"), type="primary", width="stretch"):
        val_errors, val_warnings = InputValidator.validate(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
            run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg,
            lang=get_language()
        )

        for warning_text in val_warnings:
            st.warning(f"⚠️ {warning_text}")

        if val_errors:
            st.caption(t("ux4.validation_help", "Aşağıdaki değerleri düzeltip tekrar deneyin. Hata mesajı ilgili alanı gösterir."))
            for error_text in val_errors:
                st.error(f"❌ {error_text}")
        else:
            eng = PipelineExpertEngine(
                P_val=P_val,
                P_unit=P_unit,
                F=F,
                E=E,
                T=T_factor,
                CA_mm=CA_mm,
                op_type=op_type,
                weld_legs={"inner": 0.0, "outer": 0.0},
                pad_props={"has_pad": False},
                design_temp=design_temp,
                fitting_smys=240.0,
                d_hole_type=d_hole_type,
                mill_tol_percent=mill_tol_percent,
                thickness_basis=thickness_basis,
                branch_angle_deg=branch_angle_deg,
                location_class=location_class,
                facility_type=facility_type,
                seam_type=seam_type,
                lang=get_language(),
            )
            dm_res = eng.evaluate_decision_matrix(run_data, branch_data)
            show_engine_messages(dm_res.get("messages", []))

            if dm_res["status"] == "FAIL":
                for error_text in dm_res["errors"]:
                    st.error(f"❌ {error_text}")
            else:
                st.session_state.dm_results = dm_res
                st.session_state.eng_kwargs = {
                    "P_val": P_val,
                    "P_unit": P_unit,
                    "F": F,
                    "E": E,
                    "T_factor": T_factor,
                    "CA_mm": CA_mm,
                    "op_type": op_type,
                    "design_temp": design_temp,
                    "mill_tol_percent": mill_tol_percent,
                    "thickness_basis": thickness_basis,
                    "branch_angle_deg": branch_angle_deg,
                    "location_class": location_class,
                    "facility_type": facility_type,
                    "seam_type": seam_type,
                    "is_sour_service": is_sour_service,
                    "d_hole_type": d_hole_type,
                    "lang": get_language(),
                    "run_data": run_data,
                    "branch_data": branch_data,
                }
                st.session_state.run_data = run_data
                st.session_state.branch_data = branch_data
                st.session_state.step = 2
                st.rerun()


def render_step2_recommendations(
    P_val, P_unit, F, E, T_factor, CA_mm, op_type, design_temp, run_data, branch_data,
    mill_tol_percent=12.5, thickness_basis="nominal", branch_angle_deg=90.0,
    location_class=None, facility_type=None, seam_type=None, is_sour_service=False,
    hot_tap_flow_ms=None, hot_tap_fluid="gas", hot_tap_d_pen_mm=2.0,
    sleeve_pressure_containing=True, d_hole_type="ID"
):
    """Aşama 2: Karar matrisi sonuçlarını tekrar render eder."""
    st.success(t("recs.step1_complete", "✅ Adım 1 tamamlandı."))

    col_back, _ = st.columns([1, 5])
    with col_back:
        if st.button(t("recs.btn_back", "⬅️ Parametrelere Dön"), key="back_to_step1"):
            st.session_state.step = 1
            st.session_state.dm_results = None
            st.session_state.analysis_results = None
            st.rerun()

    st.markdown("---")

    _us = UnitSystem(st.session_state.get("unit_system", "metric"))
    st.caption(
        t(
            "ux6.input_summary",
            "Özet: Ana Hat {run_nps} · Branşman {branch_nps} · P={p} {p_unit} · F={f} · E={e} · T={t_factor} · CA={ca} · β={beta}°",
            run_nps=run_data.get("NPS", "-"),
            branch_nps=branch_data.get("NPS", "-"),
            p=P_val,
            p_unit=P_unit,
            f=F,
            e=f"{run_data.get('E', E):.2f}/{branch_data.get('E', E):.2f}",
            t_factor=T_factor,
            ca=_us.fmt_length(CA_mm),
            beta=f"{branch_angle_deg:.0f}",
        )
    )

    val_errors, val_warnings = InputValidator.validate(
        P_val=P_val, P_unit=P_unit, F=F, E=E, T=T_factor, CA_mm=CA_mm,
        run_data=run_data, branch_data=branch_data,
        mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
        branch_angle_deg=branch_angle_deg,
        lang=get_language()
    )

    if val_errors:
        st.caption(t("ux4.validation_help", "Aşağıdaki değerleri düzeltip tekrar deneyin. Hata mesajı ilgili alanı gösterir."))
        for error_text in val_errors:
            st.error(f"❌ {error_text}")
        st.stop()

    for warning_text in val_warnings:
        st.warning(f"⚠️ {warning_text}")

    current_inputs = {
        "P_val": P_val,
        "P_unit": P_unit,
        "F": F,
        "E": E,
        "T_factor": T_factor,
        "CA_mm": CA_mm,
        "op_type": op_type,
        "design_temp": design_temp,
        "mill_tol_percent": mill_tol_percent,
        "thickness_basis": thickness_basis,
        "branch_angle_deg": branch_angle_deg,
        "location_class": location_class,
        "facility_type": facility_type,
        "seam_type": seam_type,
        "is_sour_service": is_sour_service,
        "d_hole_type": d_hole_type,
        "lang": get_language(),
    }

    dm_res = st.session_state.get("dm_results")
    if not dm_res or _dm_inputs_stale(
        st.session_state.get("eng_kwargs"), run_data, branch_data, current_inputs
    ):
        # Step 1 girdileri değiştiğinde Step 3 bayat sonuçları geçersizleştirilir
        if st.session_state.get("eng_kwargs"):
            st.session_state.analysis_results = None
            st.session_state.analysis_eng_kwargs = None
        # dm_results yoksa veya teknik/geometri girdileri bayatsa karar matrisi yeniden hesaplanır
        temp_eng = PipelineExpertEngine(
            P_val=P_val,
            P_unit=P_unit,
            F=F,
            E=E,
            T=T_factor,
            CA_mm=CA_mm,
            op_type=op_type,
            weld_legs={"inner": 0.0, "outer": 0.0},
            pad_props={"has_pad": False},
            design_temp=design_temp,
            fitting_smys=240.0,
            d_hole_type=d_hole_type,
            mill_tol_percent=mill_tol_percent,
            thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg,
            location_class=location_class,
            facility_type=facility_type,
            seam_type=seam_type,
            lang=get_language(),
        )
        dm_res = temp_eng.evaluate_decision_matrix(run_data, branch_data)
        st.session_state.dm_results = dm_res

    st.session_state.eng_kwargs = {
        "P_val": P_val,
        "P_unit": P_unit,
        "F": F,
        "E": E,
        "T_factor": T_factor,
        "CA_mm": CA_mm,
        "op_type": op_type,
        "design_temp": design_temp,
        "mill_tol_percent": mill_tol_percent,
        "thickness_basis": thickness_basis,
        "branch_angle_deg": branch_angle_deg,
        "location_class": location_class,
        "facility_type": facility_type,
        "seam_type": seam_type,
        "is_sour_service": is_sour_service,
        "hot_tap_flow_ms": hot_tap_flow_ms,
        "hot_tap_fluid": hot_tap_fluid,
        "hot_tap_d_pen_mm": hot_tap_d_pen_mm,
        "sleeve_pressure_containing": sleeve_pressure_containing,
        "d_hole_type": d_hole_type,
        "lang": get_language(),
        "run_data": run_data,
        "branch_data": branch_data,
    }

    if dm_res["status"] == "FAIL":
        st.caption(t("ux4.dm_fail_help", "Karar matrisi uygulanamıyor. Yukarıdaki girdileri düzeltip tekrar deneyin."))
        for error_text in dm_res["errors"]:
            st.error(f"❌ {error_text}")
        st.stop()

    if dm_res.get("status") == "WARNING":
        for warn_text in [m.get("text", "") for m in dm_res.get("messages", []) if m.get("level") == "warning"]:
            st.warning(f"⚠️ {warn_text}")
        st.warning(
            t(
                "recs.warn_pressure_insufficient",
                "⚠️ **Basınç Dayanımı Yetersiz (WARNING):** Ana hat ve/veya branşman net et kalınlığı gerekli "
                "Barlow kalınlığının altındadır. Hesaplama bilgilendirme amaçlı sürdürüldü; tasarım standarda uygun DEĞİLDİR.",
            )
        )

    st.subheader(t("recs.h_dm_analysis", "1. Karar Matrisi Analizi"))
    
    # İnteraktif karar matrisi haritası
    st.markdown(t("recs.dm_map_heading", "#### ASME B31.8 Table 831.4.2-1 Karar Matris Haritası"))
    stress_ratio = dm_res["Stress_Ratio"]
    d_ratio = dm_res["d_ratio"]
    fig = create_decision_matrix_figure(
        current_stress_ratio=stress_ratio,
        current_d_ratio=d_ratio,
        op_type=op_type
    )
    st.plotly_chart(fig, width="stretch")

    # C5: yıldız işaretinin anlamı
    first_type = dm_res["Recommendations"][0]["Type"] if dm_res.get("Recommendations") else ""
    if first_type:
        st.caption(t(
            "ux2.star_caption",
            "★ = mevcut tasarım noktanız; içinde bulunduğu bölge **{type}** önerir.",
            type=first_type,
        ))

    with st.expander(t("ux13.dm_howto_title", "🧭 Karar matrisi nasıl okunur?"), expanded=False):
        st.markdown(t(
            "ux13.dm_howto_body",
            "**Eksenler**\n"
            "- **X ekseni (d/D):** Branşman dış çapı / ana hat dış çapı. Sağa gittikçe branşman büyür.\n"
            "- **Y ekseni:** Hoop gerilmesi / SMYS. Yukarı gittikçe tasarım daha kritik.\n\n"
            "**Bölgeler**\n"
            "- Her renkli kutu, Tablo 831.4.2-1'in bir hücresidir ve o hücrenin önerdiği fitting tipini gösterir.\n"
            "- **Sağ üst** (yüksek stres + büyük branş) en kısıtlayıcı bölgedir; lokal ped/eyer yasak olabilir.\n"
            "- **★** mevcut tasarım noktanızdır; içinde bulunduğu kutu öneriyi belirler.",
        ))

    # C6: sayıları sözel özete çevir (stres / d-D kategorileri, bölge, fitting ailesi)
    _hsr = dm_res["Stress_Ratio"] * 100
    _dr = dm_res["d_ratio"] * 100
    if _hsr > 50:
        s_cat = t("recs.cat_high", "Yüksek")
    elif _hsr >= 20:
        s_cat = t("recs.cat_medium", "Orta")
    else:
        s_cat = t("recs.cat_low", "Düşük")
    if _dr > 50:
        d_cat = t("ux2.d_cat_large", "Büyük")
    elif _dr > 25:
        d_cat = t("ux2.d_cat_medium", "Orta")
    else:
        d_cat = t("ux2.d_cat_small", "Küçük")
    bucket = t("ux2.bucket", "{stress_cat} stres + {d_cat} çap", stress_cat=s_cat, d_cat=d_cat)
    family = first_type or "-"
    summary_body = t(
        "ux2.summary_body",
        "Stres oranı **{stress:.1%}** ({stress_cat}), d/D **{d_ratio:.1%}** ({d_cat}) → **{bucket}** bölgesi. Önerilen fitting ailesi: **{family}**.",
        stress=dm_res["Stress_Ratio"], d_ratio=dm_res["d_ratio"],
        stress_cat=s_cat, d_cat=d_cat, bucket=bucket, family=family,
    )
    if _hsr > 50 and _dr > 50:
        next_action = t("ux2.next_action_pad", "→ Pad/manşon değerlendirin")
    else:
        next_action = t("ux2.next_action_fitting", "→ Fitting seçimine geçin")
    st.info(
        f"{t('ux2.summary_title', '🔍 Bu ne anlama geliyor?')}\n\n{summary_body}\n\n{next_action}"
    )

    # Karar matrisi kuralları tablosu
    with st.expander(t("recs.expander_rules", "📋 Karar Matrisi Kuralları (Tüm Bölgeler)"), expanded=False):
        rule_table = create_rule_explanation_table()
        st.dataframe(rule_table, width="stretch")

    render_trace_block(
        dm_res.get("ClauseTrace", []),
        dm_res.get("Assumptions", []),
        title=t("card.trace_title", "📜 Clause Trace / Notlar"),
    )

    # ASME Kloz Referans Paneli
    with st.expander(t("recs.expander_clause_refs", "📜 ASME B31.8 Kloz Referansları"), expanded=False):
        st.markdown(t("recs.clause_heading", "#### Uygulanabilir ASME Klozları"))

        # C7: yöneten koşul bağlamı
        st.caption(t(
            "ux2.clause_governing",
            "Bu klozlar, stres oranı {stress:.0%} ve d/D {d_ratio:.0%} ({op_type}) kombinasyonu için Table 831.4.2-1 tarafından atanır.",
            stress=dm_res["Stress_Ratio"], d_ratio=dm_res["d_ratio"], op_type=op_type,
        ))

        # Clause trace'ten klozları çıkar
        clause_trace = dm_res.get("ClauseTrace", [])
        clause_ids = extract_clause_ids(clause_trace)
        
        if clause_ids:
            # Benzersiz klozları al
            unique_clauses = list(set(clause_ids))
            
            for clause_id in sorted(unique_clauses):
                clause_info = format_clause_reference(clause_id)
                
                if isinstance(clause_info, dict):
                    with st.expander(
                        f"**{clause_info['id']}** - {clause_info['title']}",
                        expanded=False
                    ):
                        _desc_lbl = t("recs.lbl_description", "**Açıklama:**\n")
                        st.markdown(f"{_desc_lbl}{clause_info['description']}")
                        clause_note = get_clause_note(clause_trace, clause_info["id"])
                        if clause_note:
                            st.markdown(t("ux2.clause_why", "Neden: {note}", note=clause_note))
                        
                        if clause_info['requirements']:
                            st.markdown(t("recs.lbl_requirements", "**Gereklilikler:**"))
                            for req in clause_info['requirements']:
                                st.markdown(f"- {req}")
        else:
            st.info(t("recs.no_clause_ref", "Bu analiz için belirli ASME kloz referansı bulunmamaktadır."))

    st.subheader(t("recs.h_dm_recommendations", "2. Karar Matrisi Önerileri"))

    k1, k2, k3 = st.columns(3)
    hsr_val = dm_res["Stress_Ratio"] * 100
    dr_val = dm_res["d_ratio"] * 100

    # Stres kategorisi
    if hsr_val > 50:
        stress_cat = t("recs.cat_high", "Yüksek")
        stress_icon = "🔴"
    elif hsr_val >= 20:
        stress_cat = t("recs.cat_medium", "Orta")
        stress_icon = "🟡"
    else:
        stress_cat = t("recs.cat_low", "Düşük")
        stress_icon = "🟢"

    # Çap kategorisi
    if dr_val > 50:
        diameter_cat = t("recs.cat_large", "Büyük")
        diam_icon = "🔴"
    else:
        diameter_cat = t("recs.cat_small_medium", "Küçük/Orta")
        diam_icon = "🟢"

    k1.metric(
        label="Hoop Stress Ratio",
        value=f"%{hsr_val:.1f}",
        delta=f"{stress_icon} {stress_cat}",
    )
    k2.metric(
        label=t("recs.lbl_d_ratio", "Çap Oranı (d/D)"),
        value=f"%{dr_val:.1f}",
        delta=f"{diam_icon} {diameter_cat}",
    )
    k3.metric(
        label=t("recs.lbl_op_type", "İşlem Tipi"),
        value=op_type,
    )

    if hsr_val > 50 and dr_val > 50:
        st.warning(t("recs.warn_critical_combo", "⚠️ **Kritik kombinasyon:** Yüksek stres + büyük çap → Full encirclement / split tee tercih edilmelidir."))
    elif hsr_val > 50:
        st.info(t("recs.info_high_stress", "ℹ️ **Yüksek stres durumu:** Güçlendirilmiş fitting (pad/weldolet) tercih edilmelidir."))
    elif hsr_val < 20:
        st.success(t("recs.success_low_stress", "✅ **Düşük stres:** Geniş seçenek aralığı (fabricated branch, tee, olet vb.)"))

    st.markdown("---")
    st.subheader(t("recs.h_periodize", "3. Tavsiyeleri Dönemlendir"))

    # Fitting karşılaştırma tablosu
    with st.expander(t("recs.expander_comparison", "📊 Uygun Fitting Türlerinin Karşılaştırması"), expanded=True):
        comparison_table = create_fitting_comparison_table(dm_res["Recommendations"])
        st.dataframe(comparison_table, width="stretch")
        st.caption(t("ux3.priority_caption", "Öncelik ve maliyet arttıkça genellikle dayanım ve tolerans artar; nihai seçim karar matrisini ve alan telafisini sağlamalıdır."))
        
        st.markdown(t("recs.fitting_details_heading", "#### Fitting Detayları"))
        fitting_types = set(rec.get("Type") for rec in dm_res["Recommendations"])
        
        for fitting_type in sorted(fitting_types):
            chars = get_fitting_details(fitting_type)
            if not chars:
                continue
            
            with st.expander(f"🔧 {fitting_type}", expanded=False):
                col1, col2 = st.columns(2)
                
                with col1:
                    st.markdown(t("recs.lbl_advantages", "**Avantajları:**"))
                    for adv in chars.get("advantages", []):
                        st.write(f"✅ {adv}")
                
                with col2:
                    st.markdown(t("recs.lbl_disadvantages", "**Dezavantajları:**"))
                    for dis in chars.get("disadvantages", []):
                        st.write(f"❌ {dis}")

    st.markdown("---")
    st.subheader(t("recs.h_detailed_recs", "4. Detaylı Teknik Öneriler"))

    # C8: önerilerin "neden"i + öncelik lejantı
    st.info(t(
        "ux2.why_recommendations",
        "Neden bu öneriler? Stres {stress:.0%} ({stress_cat}), d/D {d_ratio:.0%} ({d_cat}), işlem tipi = {op_type} → Table 831.4.2-1 bölgesi.",
        stress=dm_res["Stress_Ratio"], d_ratio=dm_res["d_ratio"],
        stress_cat=s_cat, d_cat=d_cat, op_type=op_type,
    ))
    st.caption(t(
        "ux2.priority_legend",
        "Öncelik: Mandatory=zorunlu, Recommended=önerilen, Primary=birincil, Alternative=alternatif.",
    ))

    for index, recommendation in enumerate(dm_res["Recommendations"], 1):
        render_recommendation_card(recommendation, index)

    return dm_res
