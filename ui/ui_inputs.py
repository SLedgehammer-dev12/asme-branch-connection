"""
UI Girdi Bölümleri - ASME B31.8 Pipeline Designer V3.1
"""

import os
import streamlit as st
import fitting_database as db
import engine
from ui.ui_utils import asset_path, get_wt_options, parse_wt
from units import (
    UnitSystem,
    temp_c_to_f,
    temp_f_to_c,
    length_mm_to_in,
    length_in_to_mm,
    pressure_to_mpa,
    pressure_from_mpa,
)
from i18n import t, get_language, LANGUAGE_LABELS

PIPE_MATERIALS_DB = db.PIPE_MATERIALS_BY_STANDARD
NPS_OD_MM = db.NPS_OD_MM
PIPE_DATA_FULL = db.PIPE_SCHEDULES



def render_sidebar_settings():
    """Sidebar: global proje ayarları (birim sistemi) ve kısa yönlendirme."""
    app_icon = asset_path("assets/app_icon.png")
    tee_icon = asset_path("assets/tee.png")
    logo_path = app_icon if os.path.exists(app_icon) else tee_icon
    if os.path.exists(logo_path):
        st.image(logo_path, caption="ASME B31.8 Pipeline Engineering", width="stretch")

    st.header(t("sidebar.project_settings"))
    st.radio(
        t("sidebar.unit_system"),
        ["metric", "imperial"],
        index=0,
        format_func=lambda x: t("sidebar.unit_metric") if x == "metric" else t("sidebar.unit_imperial"),
        key="unit_system",
        help=t("inputs.unit_system_help", "Girdi ve sonuçlar seçilen birim sistemine göre dönüştürülür (motor daima metric hesaplar)."),
    )

    st.selectbox(
        t("sidebar.language", "Dil / Language"),
        ["tr", "en"],
        index=0 if get_language() == "tr" else 1,
        format_func=lambda k: LANGUAGE_LABELS.get(k, k),
        key="lang",
    )

    st.caption(t("sidebar.hint"))


def render_technical_inputs():
    """Ana ekran: teknik girdiler (operasyon, faktörler, tolerans, Hot Tap)."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    st.header(t("inputs.h_operations"))

    if us.is_metric:
        design_temp = st.number_input(
            t("inputs.design_temp_c"),
            value=20.0,
            step=5.0,
            key=f"tech_design_temp_{us.system}",
            help=t("inputs.design_temp_c_help", "Minimum metal sıcaklığı (MDMT) ve maksimum işletme sıcaklığı"),
        )
    else:
        _design_temp_f = st.number_input(
            t("inputs.design_temp_f"),
            value=round(temp_c_to_f(20.0), 1),
            step=10.0,
            key=f"tech_design_temp_{us.system}",
            help=t("inputs.design_temp_f_help", "Girilen °F değeri motorda °C'ye çevrilir."),
        )
        design_temp = temp_f_to_c(_design_temp_f)

    op_type = st.radio(
        t("inputs.op_type"),
        ["New Construction", "Hot Tap"],
        key="tech_op_type",
        help=t("inputs.op_type_help", "Yeni imalat mı yoksa basınçlı canlı hat (Hot Tap) mı?"),
    )

    if us.is_metric:
        c1, c2 = st.columns([2, 1])
        P_val = c1.number_input(t("inputs.pressure"), value=70.0, step=1.0, key="tech_p_val")
        P_unit = c2.selectbox(t("inputs.unit_label"), ["Barg", "MPa", "PSI", "Bara"], key="tech_p_unit")
    else:
        # Imperial: psi-g cinsinden giriş; motora PSI birimi ile aktarılır
        P_val = st.number_input(t("inputs.pressure_psi"), value=1015.0, step=10.0, key="tech_p_val_imperial")
        P_unit = "PSI"
        st.caption(t("inputs.pressure_psi_caption", "Basınç psi-g olarak girilir; hesaplarda MPa'ya çevrilir."))

    st.divider()
    st.subheader(t("inputs.h_factors"))

    # Konum Sınıfı ve Tesis Tipi
    loc_list = list(engine.LOCATION_CLASSES.keys())
    location_class = st.selectbox(t("inputs.location_class"), loc_list, index=0, key="tech_location")

    facility_list = list(engine.FACILITY_TYPES.keys())
    facility_type = st.selectbox(t("inputs.facility_type"), facility_list, index=0, key="tech_facility")

    # Otomatik F faktörü hesabı
    calc_F, f_warns = engine.evaluate_design_factor(location_class, facility_type)
    for fw in f_warns:
        st.caption(f"ℹ️ {fw}")

    use_custom_F = st.checkbox(
        t("inputs.custom_f_label", "Özel F Faktörü Girişi"),
        value=False,
        key="tech_custom_f",
        help=t("ux1.f_help", "F, Barlow et kalınlığını doğrudan ölçekler (F arttıkça gerekli et kalınlığı azalır); konum sınıfı ve tesis tipi üst sınırı belirler."),
    )
    if use_custom_F:
        F = st.selectbox("Design Factor (F)", [0.80, 0.72, 0.60, 0.50, 0.40], index=1, key="tech_f_value")
    else:
        F = calc_F
        st.info(t("inputs.f_info", "Tasarım Faktörü: **F = {F}**", F=F))
    st.caption(t("ux1.f_range", "Konum sınıfı F üst sınırını belirler: Class 1 Div 1 → 0.80 … Class 4 → 0.40. Seçilen sınıf/tip daha yüksek F'yi sınırlar (Para 841.1.9)."))

    # Sıcaklık Faktörü (T) Otomatik
    auto_T, t_warn = engine.get_temperature_derating_factor(design_temp)
    if t_warn:
        st.warning(t_warn)
    use_custom_T = st.checkbox(
        t("inputs.custom_t_label", "Özel T Faktörü Girişi"),
        value=False,
        key="tech_custom_t",
        help=t("ux1.t_help", "T, sıcaklıkla izin verilen gerilmeyi azaltır; gerekli et kalınlığını artırır."),
    )
    if use_custom_T:
        T_factor = st.number_input(t("inputs.t_factor_label", "Sıcaklık Faktörü (T)"), value=float(auto_T), step=0.01, max_value=1.0, key="tech_t_value")
    else:
        T_factor = auto_T
        st.caption(t("inputs.t_caption", "Sıcaklık Düşürme Faktörü: **T = {T_factor}** (Table 841.1.8-1)", T_factor=T_factor))
    st.caption(t("ux1.t_range", "≤ 121 °C: T = 1.000; üzerinde standart derating değerleri uygulanır (Table 841.1.8-1)."))

    st.divider()
    st.subheader(t("inputs.h_tolerance"))

    c_ca, c_ang = st.columns(2)
    if us.is_metric:
        CA_mm = c_ca.number_input(
            t("inputs.ca_mm"), value=1.5, min_value=0.0, step=0.1,
            key=f"tech_ca_{us.system}",
            help=t("ux1.ca_help", "Korozyon payı gerekli et kalınlığına eklenir; servis/akışkan korozifliğine göre seçilir, arttıkça satın alma kalınlığı artar."),
        )
    else:
        CA_mm = length_in_to_mm(
            c_ca.number_input(
                t("inputs.ca_in"), value=0.06, min_value=0.0, step=0.01,
                key=f"tech_ca_{us.system}",
                help=t("ux1.ca_help", "Korozyon payı gerekli et kalınlığına eklenir; servis/akışkan korozifliğine göre seçilir, arttıkça satın alma kalınlığı artar."),
            )
        )
    branch_angle_deg = c_ang.number_input(
        t("inputs.angle"), value=90.0, min_value=30.0, max_value=90.0, step=5.0,
        key="tech_branch_angle",
        help=t("inputs.angle_help", "Branş açısı açıklık geometrisini ve gerekli alanı etkiler. ≥45° önerilir; Para 831.4.1(l): β < 85° bireysel mühendislik çalışması, β < 45° için FEA doğrulaması gerekir (repo yorumu)."),
    )

    c_tol, c_basis = st.columns(2)
    mill_tol_percent = c_tol.number_input(t("inputs.mill_tol"), value=12.5, min_value=0.0, max_value=25.0, step=0.5, key="tech_mill_tol", help=t("inputs.mill_tol_help", "API 5L Spec standardı %12.5"))
    thickness_basis = c_basis.selectbox(t("inputs.thickness_basis"), ["nominal", "minimum"], index=0, key="tech_thickness_basis", help=t("inputs.thickness_basis_help", "nominal: WT − CA kullanır (ASME B31.8'de tasarım faktörü F hadde alttoleransını zaten kapsar). minimum: WT × (1 − tol%) − CA ile ek muhafazakâr net kalınlık hesaplar."))

    is_sour_service = st.checkbox(t("inputs.sour_label", "Ekşi Gaz Servisi (NACE MR0175 / Sour)"), value=False, key="tech_is_sour", help=t("inputs.sour_help", "H2S içeren ortam için metalurji ve sertlik kontrolleri"))

    # Hot Tap: akış (heat sink), penetrasyon ve split tee tipi
    hot_tap_flow_ms = None
    hot_tap_fluid = "gas"
    hot_tap_d_pen_mm = 2.0
    sleeve_pressure_containing = True
    if op_type == "Hot Tap":
        st.divider()
        st.subheader(t("inputs.hot_tap_subheader", "Hot Tap Güvenlik Parametreleri"))
        hc1, hc2 = st.columns(2)
        hot_tap_fluid = hc1.selectbox(
            t("inputs.fluid_label", "Akışkan tipi"),
            ["gas", "liquid"],
            key="tech_hot_fluid",
            format_func=lambda x: t("inputs.fluid_gas", "Gaz (Doğalgaz vb.)") if x == "gas" else t("inputs.fluid_liquid", "Sıvı (Ham Petrol / Rafine Ürün)"),
        )
        hot_tap_flow_ms = hc2.number_input(
            t("inputs.flow_label", "Akış hızı (m/s) - heat sink"),
            value=5.0,
            min_value=0.0,
            step=0.5,
            key="tech_hot_flow",
            help=t("inputs.flow_help", "Canlı hat kaynağı sırasındaki akışkan hızı (opsiyonel; 0 = değerlendirilmez)"),
        )
        st.caption(t("inputs.flow_caption", "Gaz için önerilen ~1.5-15 m/s, sıvı için ~0.4-2.5 m/s."))
        hot_tap_d_pen_mm = st.number_input(
            t("inputs.d_pen_label", "Elektrot penetrasyon derinliği d_pen (mm)"),
            value=2.0,
            min_value=0.0,
            max_value=8.0,
            step=0.5,
            key="tech_hot_dpen",
            help=t("inputs.d_pen_help", "API RP 2201 / Battelle: tipik ~1.5-2.5 mm"),
        )
        sleeve_pressure_containing = st.radio(
            t("inputs.sleeve_label", "Manşon basınç sınırı (ASME B31.8-2025)"),
            ["basınçlı", "takviye"],
            index=0,
            key="tech_sleeve_pressure_radio",
            format_func=lambda x: (
                t("inputs.sleeve_pressure", "Basınçlı hot tap tee manşonu (uçları çevresel kaynaklı) — 831.4.2(j)")
                if x == "basınçlı"
                else t("inputs.sleeve_reinforce", "Basınç tutmayan takviye manşonu (complete encirclement) — 831.4.2(c)/(f)")
            ),
        ) == "basınçlı"

    return (
        design_temp, op_type, P_val, P_unit, F, 1.0, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, "Seamless (SMLS)", location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing
    )


def render_pipe_inputs():
    """Ana boru girdi bölümlerini render eder ve run_data, branch_data döndürür."""
    us = UnitSystem(st.session_state.get("unit_system", "metric"))
    st.markdown(
        f'<div class="highlight-box"><h5>{t("inputs.pipe_section_title", "Boru özellikleri")}</h5>'
        f'<div class="rec-caption">{t("inputs.pipe_section_caption", "Ana Hat ve Branşman seçimlerini yapın veya standart dışı geometriyi manuel girin.")}</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    col_run, col_br = st.columns(2)

    avail_nps = db.get_sorted_nps_list()
    avail_nps = [n for n in avail_nps if n in PIPE_DATA_FULL]

    with col_run:
        st.markdown(f"### {t('inputs.run_header', 'Ana Hat (Header)')}")
        r_std = st.selectbox(t("inputs.material_standard", "Malzeme standardı"), list(PIPE_MATERIALS_DB.keys()), key="rs")

        grade_list = list(PIPE_MATERIALS_DB[r_std].keys())
        default_run_grade = "X60" if "X60" in grade_list else (grade_list[0] if grade_list else "")
        r_grd_idx = grade_list.index(default_run_grade) if default_run_grade in grade_list else 0
        r_grd = st.selectbox("Grade", grade_list, index=r_grd_idx, key="rg")

        default_run_nps = "24"
        r_nps_idx = avail_nps.index(default_run_nps) if default_run_nps in avail_nps else 0
        r_nps = st.selectbox(t("inputs.nps_label", "Çap (NPS)"), avail_nps, index=r_nps_idx, key="rn")
        r_wt_str = st.selectbox(t("inputs.wt_label", "Et kalınlığı"), get_wt_options(r_nps, PIPE_DATA_FULL), key="rws")

        seam_options = list(engine.JOINT_FACTORS.keys())
        r_seam = st.selectbox(t("inputs.seam_type_label", "Dikiş / İmalat Tipi (Seam Type)"), seam_options, index=0, key="r_seam")
        r_E = engine.get_joint_factor(r_seam)

        r_nominal_smys = float(PIPE_MATERIALS_DB[r_std][r_grd])
        r_smys_help = t("inputs.smys_help", "Standart katalogdan otomatik doldurulur; derated veya özel boru için değiştirilebilir.")
        r_smys_key = f"r_smys_{r_std}_{r_grd}_{us.system}"
        if us.is_metric:
            r_smys_input = st.number_input(
                t("inputs.run_smys_mpa", "Ana Hat SMYS (MPa)"),
                min_value=50.0,
                max_value=1200.0,
                value=r_nominal_smys,
                step=5.0,
                key=r_smys_key,
                help=r_smys_help,
            )
            r_smys = r_smys_input
        else:
            r_smys_input = st.number_input(
                t("inputs.run_smys_psi", "Ana Hat SMYS (psi)"),
                min_value=pressure_from_mpa(50.0, "PSI"),
                max_value=pressure_from_mpa(1200.0, "PSI"),
                value=pressure_from_mpa(r_nominal_smys, "PSI"),
                step=pressure_from_mpa(5.0, "PSI"),
                key=r_smys_key,
                help=r_smys_help,
            )
            r_smys = pressure_to_mpa(r_smys_input, "PSI")

        run_data = {
            "OD_mm": NPS_OD_MM.get(r_nps, 0),
            "WT_mm": parse_wt(r_wt_str),
            "SMYS_MPa": r_smys,
            "Grade": r_grd,
            "Standard": r_std,
            "NPS": r_nps,
            "seam_type": r_seam,
            "E": r_E,
        }
        st.caption(f"OD: {us.fmt_length(run_data['OD_mm'])} | WT: {us.fmt_length(run_data['WT_mm'], 3)} | SMYS: {us.fmt_stress(run_data['SMYS_MPa'], 0)} | E_h: {r_E:.2f}")
        if abs(float(r_smys) - float(r_nominal_smys)) > 1e-6:
            st.caption(t("ux11.smys_override", "SMYS katalog değerinden farklı: {val} (katalog {cat}).", val=us.fmt_stress(r_smys, 0), cat=us.fmt_stress(r_nominal_smys, 0)))

    with col_br:
        st.markdown(f"### {t('inputs.branch_header', 'Branşman (Branch)')}")
        b_std = st.selectbox(t("inputs.material_standard", "Malzeme standardı"), list(PIPE_MATERIALS_DB.keys()), key="bs")

        b_grade_list = list(PIPE_MATERIALS_DB[b_std].keys())
        default_branch_grade = "Grade B" if "Grade B" in b_grade_list else (b_grade_list[0] if b_grade_list else "")
        b_grd_idx = b_grade_list.index(default_branch_grade) if default_branch_grade in b_grade_list else 0
        b_grd = st.selectbox("Grade", b_grade_list, index=b_grd_idx, key="bg")

        default_branch_nps = "12"
        b_nps_idx = avail_nps.index(default_branch_nps) if default_branch_nps in avail_nps else 0
        b_nps = st.selectbox(t("inputs.nps_label", "Çap (NPS)"), avail_nps, index=b_nps_idx, key="bn")
        b_wt_str = st.selectbox(t("inputs.wt_label", "Et kalınlığı"), get_wt_options(b_nps, PIPE_DATA_FULL), key="bws")

        b_seam = st.selectbox(t("inputs.seam_type_label", "Dikiş / İmalat Tipi (Seam Type)"), seam_options, index=0, key="b_seam")
        b_E = engine.get_joint_factor(b_seam)

        b_nominal_smys = float(PIPE_MATERIALS_DB[b_std][b_grd])
        b_smys_help = t("inputs.smys_help", "Standart katalogdan otomatik doldurulur; derated veya özel boru için değiştirilebilir.")
        b_smys_key = f"b_smys_{b_std}_{b_grd}_{us.system}"
        if us.is_metric:
            b_smys_input = st.number_input(
                t("inputs.branch_smys_mpa", "Branşman SMYS (MPa)"),
                min_value=50.0,
                max_value=1200.0,
                value=b_nominal_smys,
                step=5.0,
                key=b_smys_key,
                help=b_smys_help,
            )
            b_smys = b_smys_input
        else:
            b_smys_input = st.number_input(
                t("inputs.branch_smys_psi", "Branşman SMYS (psi)"),
                min_value=pressure_from_mpa(50.0, "PSI"),
                max_value=pressure_from_mpa(1200.0, "PSI"),
                value=pressure_from_mpa(b_nominal_smys, "PSI"),
                step=pressure_from_mpa(5.0, "PSI"),
                key=b_smys_key,
                help=b_smys_help,
            )
            b_smys = pressure_to_mpa(b_smys_input, "PSI")

        branch_data = {
            "OD_mm": NPS_OD_MM.get(b_nps, 0),
            "WT_mm": parse_wt(b_wt_str),
            "SMYS_MPa": b_smys,
            "Grade": b_grd,
            "Standard": b_std,
            "NPS": b_nps,
            "seam_type": b_seam,
            "E": b_E,
        }
        st.caption(
            f"OD: {us.fmt_length(branch_data['OD_mm'])} | WT: {us.fmt_length(branch_data['WT_mm'], 3)} | SMYS: {us.fmt_stress(branch_data['SMYS_MPa'], 0)} | E_b: {b_E:.2f}"
        )
        if abs(float(b_smys) - float(b_nominal_smys)) > 1e-6:
            st.caption(t("ux11.smys_override", "SMYS katalog değerinden farklı: {val} (katalog {cat}).", val=us.fmt_stress(b_smys, 0), cat=us.fmt_stress(b_nominal_smys, 0)))

    st.divider()
    use_manual = st.checkbox(
        t("inputs.manual_label", "Manuel çap / kalınlık girişi (standart dışı)"),
        help=t("inputs.manual_help", "Listede olmayan borular için OD ve WT elle girilir."),
    )

    if use_manual:
        lu = us.LENGTH_UNIT[us.system]
        od_min = 10.0 if us.is_metric else length_mm_to_in(10.0)
        wt_min = 1.0 if us.is_metric else length_mm_to_in(1.0)
        od_step = 1.0 if us.is_metric else 0.1
        wt_step = 0.1 if us.is_metric else 0.01
        r_od_val = float(run_data["OD_mm"]) if us.is_metric else length_mm_to_in(run_data["OD_mm"])
        r_wt_val = float(run_data["WT_mm"]) if us.is_metric else length_mm_to_in(run_data["WT_mm"])
        b_od_val = float(branch_data["OD_mm"]) if us.is_metric else length_mm_to_in(branch_data["OD_mm"])
        b_wt_val = float(branch_data["WT_mm"]) if us.is_metric else length_mm_to_in(branch_data["WT_mm"])

        c1, c2, c3, c4 = st.columns(4)
        r_od_manual = c1.number_input(t("inputs.run_od_label", "Ana Hat OD ({lu})", lu=lu), min_value=od_min, value=r_od_val, step=od_step)
        r_wt_manual = c2.number_input(t("inputs.run_wt_label", "Ana Hat WT ({lu})", lu=lu), min_value=wt_min, value=r_wt_val, step=wt_step)
        b_od_manual = c3.number_input(t("inputs.branch_od_label", "Branşman OD ({lu})", lu=lu), min_value=od_min, value=b_od_val, step=od_step)
        b_wt_manual = c4.number_input(t("inputs.branch_wt_label", "Branşman WT ({lu})", lu=lu), min_value=wt_min, value=b_wt_val, step=wt_step)

        r_od_manual_mm = r_od_manual if us.is_metric else length_in_to_mm(r_od_manual)
        r_wt_manual_mm = r_wt_manual if us.is_metric else length_in_to_mm(r_wt_manual)
        b_od_manual_mm = b_od_manual if us.is_metric else length_in_to_mm(b_od_manual)
        b_wt_manual_mm = b_wt_manual if us.is_metric else length_in_to_mm(b_wt_manual)

        run_data["OD_mm"] = r_od_manual_mm
        run_data["WT_mm"] = r_wt_manual_mm
        run_data["NPS"] = f"Manuel {r_od_manual_mm:.1f}mm"
        branch_data["OD_mm"] = b_od_manual_mm
        branch_data["WT_mm"] = b_wt_manual_mm
        branch_data["NPS"] = f"Manuel {b_od_manual_mm:.1f}mm"

    st.caption(t("ux1.d_d_ratio_hint", "d/D (branşman/ana hat çap oranı) karar matrisi hücresini ve fitting seçimini belirler; oran büyüdükçe daha güçlü takviye gerekir."))

    if us.is_metric:
        st.caption(t("inputs.analyze_run", "Analiz edilecek Ana Hat: {od} x {wt} mm", od=run_data['OD_mm'], wt=run_data['WT_mm']))
        st.caption(t("inputs.analyze_branch", "Analiz edilecek Branşman: {od} x {wt} mm", od=branch_data['OD_mm'], wt=branch_data['WT_mm']))
    else:
        r_od_in = f"{length_mm_to_in(run_data['OD_mm']):.2f}"
        r_wt_in = f"{length_mm_to_in(run_data['WT_mm']):.3f}"
        b_od_in = f"{length_mm_to_in(branch_data['OD_mm']):.2f}"
        b_wt_in = f"{length_mm_to_in(branch_data['WT_mm']):.3f}"
        st.caption(
            t("inputs.analyze_run_in", "Analiz edilecek Ana Hat: {od} x {wt} mm ({od_in} x {wt_in} in)",
              od=run_data['OD_mm'], wt=run_data['WT_mm'], od_in=r_od_in, wt_in=r_wt_in)
        )
        st.caption(
            t("inputs.analyze_branch_in", "Analiz edilecek Branşman: {od} x {wt} mm ({od_in} x {wt_in} in)",
              od=branch_data['OD_mm'], wt=branch_data['WT_mm'], od_in=b_od_in, wt_in=b_wt_in)
        )
    if use_manual:
        st.caption(f"Nominal-equivalent Run NPS: {db.describe_nominal_equivalent_nps(run_data['NPS'])}")
        st.caption(f"Nominal-equivalent Branch NPS: {db.describe_nominal_equivalent_nps(branch_data['NPS'])}")

    # A_req delik çapı (d_hole) kabulü — ASME B31.8-2025 Para 831.4.1(c)
    # Widget key="d_hole_type" session_state'i otomatik kalıcı tutar.
    d_hole_type = st.radio(
        t("inputs.d_hole_label", "A_req delik çapı (d_hole) kabulü"),
        ["ID", "OD"],
        index=0,
        key="d_hole_type",
        help=t("inputs.d_hole_help", "Para 831.4.1(c): d = korozyon sonrası açıklık/branşman iç çapı; A_req (gerekli alan) hesabını belirler. Varsayılan ID. (Karar matrisi d/D oranı nominal NPS çaplarıyla hesaplanır.)"),
    )
    st.caption(t("inputs.d_hole_caption", "ID = iç çap (B31.8 varsayılanı) · OD = dış çap (set-in, muhafazakâr)"))

    return run_data, branch_data, d_hole_type
