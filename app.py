"""
ASME B31.8 Pipeline Designer - Streamlit Arayüzü (2D/3D CAD & Multiplatform Release)
"""

import json
import logging
from datetime import datetime
from html import escape
import streamlit as st

from version import APP_TITLE, APP_NAME, __version_label__, STANDARD_LABEL
from i18n import t

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.WARNING, format='[%(levelname)s] %(name)s: %(message)s')

from ui.ui_inputs import render_pipe_inputs, render_sidebar_settings, render_technical_inputs
from ui.ui_recommendations import render_step1_recommendations, render_step2_recommendations
from ui.ui_analysis import render_fitting_analysis, render_analysis_results
from ui.ui_utils import validate_saved_inputs, get_wt_options, parse_wt
import engine
import fitting_database as db
from ui.ui_update import render_update_section
from ui.theme import apply_theme, render_theme_selector
from logs.logbook_manager import LogbookManager

def _apply_pipe_widget_state(data, std_key, grade_key, nps_key, wt_key, seam_key):
    """Seed pipe selectboxes from loaded data before they are instantiated."""
    if not isinstance(data, dict):
        return
    std = data.get("Standard")
    grade = data.get("Grade")
    nps = data.get("NPS")
    if std in db.PIPE_MATERIALS_BY_STANDARD:
        st.session_state[std_key] = std
        if grade in db.PIPE_MATERIALS_BY_STANDARD.get(std, {}):
            st.session_state[grade_key] = grade
    if nps in db.get_sorted_nps_list() and nps in db.PIPE_SCHEDULES:
        st.session_state[nps_key] = nps
        wt = data.get("WT_mm")
        if isinstance(wt, (int, float)):
            match = next(
                (o for o in get_wt_options(nps, db.PIPE_SCHEDULES) if abs(parse_wt(o) - float(wt)) < 0.01),
                None,
            )
            if match:
                st.session_state[wt_key] = match
    seam = data.get("seam_type")
    if seam in engine.JOINT_FACTORS:
        st.session_state[seam_key] = seam


# --- STATE MANAGEMENT ---
# Initialize session state variables to control the application flow
if "step" not in st.session_state:
    st.session_state.step = 1
if "dm_results" not in st.session_state:
    st.session_state.dm_results = None
if "eng_kwargs" not in st.session_state:
    st.session_state.eng_kwargs = None
if "run_data" not in st.session_state:
    st.session_state.run_data = None
if "branch_data" not in st.session_state:
    st.session_state.branch_data = None
if "saved_inputs" not in st.session_state:
    st.session_state.saved_inputs = None
if "analysis_results" not in st.session_state:
    st.session_state.analysis_results = None
if "logbook" not in st.session_state:
    st.session_state.logbook = LogbookManager()

# --- UI SETUP ---
icon_file = "assets/app_icon.png"
st.set_page_config(
    page_title=f"{APP_NAME} {__version_label__}",
    layout="wide",
    page_icon=icon_file if __import__("os").path.exists(icon_file) else "⚡",
)

st.title(APP_TITLE)
st.markdown(t("app.standard_line"))

with st.expander(t("ux5.howto_title", "ℹ️ 3 adımda kullanım ve terimler"), expanded=False):
    st.markdown(t("ux5.howto_body", """**3 adımda kullanım**
1. **Girdiler:** Ana hat/branşman boru özelliklerini, basıncı ve tasarım faktörlerini girin.
2. **Fitting:** Karar matrisi önerilerine göre bağlantı tipini seçin; kaynak/pad ölçülerini girin.
3. **Sonuçlar:** Alan telafisi ve güvenlik kontrollerini okuyun; HTML/PDF raporu indirin.

**Terimler**
- **A_req / A_avail:** Gerekli / mevcut takviye alanı.
- **d/D:** Branşman çapının ana hat çapına oranı (karar matrisi bölgesini belirler).
- **Gerilme oranı:** Hoop gerilmesi / SMYS (yüksek = daha kritik).
- **L_eff:** Etkin takviye zonu uzunluğu.
- **SIF:** Gerilme yoğunlaşma faktörü.
- **MAOP:** İzin verilen maksimum işletme basıncı.
- **Hot Tap:** Basınçlı hat üzerinde canlı bağlantı."""))

# Tema (config + merkezî CSS) — içerikten önce uygulanır
apply_theme()

run_data = st.session_state.run_data
branch_data = st.session_state.branch_data

# --- ANA EKRAN: TEKNİK GİRDİLER (sidebar sadeleştirildi) ---
with st.expander(t("inputs.section_title"), expanded=(st.session_state.get("step", 1) == 1)):
    (
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing
    ) = render_technical_inputs()

# --- SIDEBAR: AYARLAR, VERİ, LOGBOOK, TEMA, GÜNCELLEME ---
with st.sidebar:
    # Global proje ayarları (birim sistemi)
    render_sidebar_settings()

    st.markdown("---")
    st.header(t("sidebar.data_mgmt"))

    # Kaydet
    if st.button("Girdileri Kaydet"):
        data = {
            "design_temp": design_temp,
            "op_type": op_type,
            "P_val": P_val,
            "P_unit": P_unit,
            "F": F,
            "E": E,
            "T_factor": T_factor,
            "CA_mm": CA_mm,
            "mill_tol_percent": mill_tol_percent,
            "thickness_basis": thickness_basis,
            "branch_angle_deg": branch_angle_deg,
            "is_sour_service": is_sour_service,
            "facility_type": facility_type,
            "seam_type": seam_type,
            "location_class": location_class,
            "hot_tap_flow_ms": hot_tap_flow_ms,
            "hot_tap_fluid": hot_tap_fluid,
            "hot_tap_d_pen_mm": hot_tap_d_pen_mm,
            "sleeve_pressure_containing": sleeve_pressure_containing,
            "d_hole_type": st.session_state.get("d_hole_type", "ID"),
            "run_data": run_data,
            "branch_data": branch_data
        }
        json_data = json.dumps(data, indent=4, ensure_ascii=False)
        st.download_button(
            label="JSON Dosyasını İndir",
            data=json_data,
            file_name="pipeline_inputs.json",
            mime="application/json",
            key="download_json"
        )

    # Yükle
    uploaded_file = st.file_uploader("JSON Dosyası Yükle", type="json")
    if uploaded_file is not None and st.button("Girdileri Yükle"):
        try:
            data = json.load(uploaded_file)
            sanitized, errors = validate_saved_inputs(data)
            if errors:
                st.error(" ".join(errors))
            else:
                st.session_state.saved_inputs = sanitized
                st.session_state.step = 1
                st.session_state.dm_results = None
                st.session_state.analysis_results = None
                st.rerun()
        except json.JSONDecodeError:
            st.error("Geçersiz JSON dosyası.")

    # Yüklenen verileri uygula
    if st.session_state.saved_inputs:
        data = st.session_state.saved_inputs
        design_temp = data.get("design_temp", design_temp)
        op_type = data.get("op_type", op_type)
        P_val = data.get("P_val", P_val)
        P_unit = data.get("P_unit", P_unit)
        F = data.get("F", F)
        E = data.get("E", E)
        T_factor = data.get("T_factor", T_factor)
        CA_mm = data.get("CA_mm", CA_mm)
        mill_tol_percent = data.get("mill_tol_percent", mill_tol_percent)
        thickness_basis = data.get("thickness_basis", thickness_basis)
        branch_angle_deg = data.get("branch_angle_deg", branch_angle_deg)
        is_sour_service = data.get("is_sour_service", is_sour_service)
        facility_type = data.get("facility_type", facility_type)
        seam_type = data.get("seam_type", seam_type)
        location_class = data.get("location_class", location_class)
        hot_tap_flow_ms = data.get("hot_tap_flow_ms", hot_tap_flow_ms)
        hot_tap_fluid = data.get("hot_tap_fluid", hot_tap_fluid)
        hot_tap_d_pen_mm = data.get("hot_tap_d_pen_mm", hot_tap_d_pen_mm)
        sleeve_pressure_containing = data.get("sleeve_pressure_containing", sleeve_pressure_containing)
        # Widget oluşturulmadan önce session_state'e yazılır (radio key="d_hole_type")
        if "d_hole_type" in data:
            st.session_state["d_hole_type"] = data["d_hole_type"]
        _apply_pipe_widget_state(data.get("run_data"), "rs", "rg", "rn", "rws", "r_seam")
        _apply_pipe_widget_state(data.get("branch_data"), "bs", "bg", "bn", "bws", "b_seam")
        run_data = data.get("run_data", run_data)
        branch_data = data.get("branch_data", branch_data)
        st.session_state.saved_inputs = None
        st.info(t("ux11.loaded", "Yüklenen girdiler uygulandı."))

    st.markdown("---")
    st.header(t("sidebar.logbook"))

    # Logbook Summary
    summary = st.session_state.logbook.get_summary()
    st.metric("Toplam Çalışma", summary["total_runs"])
    st.metric("Başarı Oranı", f"{summary['success_rate']:.1f}%")

    if summary["total_runs"] > 0:
        _status_labels = {
            "OK": t("ux4.status_ok", "Uygun"),
            "WARNING": t("ux4.status_warning", "Uyarılı"),
            "FAIL": t("ux4.status_fail", "Uygun Değil"),
        }
        with st.expander(t("ux4.log_title", "Son 5 Çalışma ({total} toplam)", total=summary["total_runs"]), expanded=False):
            for entry in summary["recent_runs"]:
                _raw_status = str(entry['status'])
                _status_label = _status_labels.get(_raw_status, escape(_raw_status))
                with st.expander(f"📅 {entry['timestamp'][:10]} - {_status_label}"):
                    st.write(f"**{t('ux4.log_pressure', 'Basınç')}:** {escape(str(entry['pressure']))} {escape(str(entry.get('pressure_unit', P_unit)))}")
                    st.write(f"**{t('ux4.log_temp', 'Tasarım Sıcaklığı')}:** {escape(str(entry['design_temp']))}°C")
                    st.write(f"**{t('ux4.log_status', 'Durum')}:** {_status_label}")
                    if entry.get("analysis_result"):
                        st.write(f"**{t('ux4.log_recs', 'Öneriler')}:** {len(entry['analysis_result'].get('Recommendations', []))}")
                    if st.button(t("ux4.log_load", "Bu çalışmanın girdilerini forma yükle"), key=f"load_entry_{entry['timestamp']}", help=t("ux4.log_load_help", "Basınç, faktörler ve boru geometrisini forma geri yükler; sonuçlar yeniden hesaplanır.")):
                        st.session_state.saved_inputs = {
                            "design_temp": entry.get("design_temp"),
                            "op_type": entry.get("analysis_result", {}).get("op_type", op_type),
                            "P_val": entry.get("pressure"),
                            "P_unit": entry.get("pressure_unit", P_unit),
                            "F": entry.get("design_factors", {}).get("F", F),
                            "E": entry.get("design_factors", {}).get("E", E),
                            "T_factor": entry.get("design_factors", {}).get("T", T_factor),
                            "CA_mm": entry.get("corrosion_allowance", CA_mm),
                            "run_data": entry.get("run_fitting_data"),
                            "branch_data": entry.get("branch_fitting_data"),
                        }
                        st.session_state.step = 1
                        st.session_state.dm_results = None
                        st.session_state.analysis_results = None
                        st.rerun()

    # Logbook Actions
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Kaydet", key="save_to_logbook", width="stretch"):
            if run_data and branch_data and st.session_state.dm_results:
                try:
                    entry = st.session_state.logbook.add_run(
                        design_temp=design_temp,
                        pressure=P_val,
                        pressure_unit=P_unit,
                        design_factors={"F": F, "E": E, "T": T_factor},
                        corrosion_allowance=CA_mm,
                        run_fitting_data=run_data,
                        branch_fitting_data=branch_data,
                        analysis_result=st.session_state.dm_results,
                        status=st.session_state.dm_results.get("status", "OK")
                    )
                    st.success("Kaydedildi!")
                    st.session_state.logbook.save()
                except Exception as e:
                    st.error(f"Hata: {e}")
            else:
                st.warning("Analiz henüz mevcut değil.")

    with col2:
        if st.button("Temizle", key="clear_logbook", width="stretch"):
            if st.session_state.logbook.clear():
                st.session_state.logbook.save()
                st.success("Temizlendi!")
            else:
                st.error("Temizlenemedi.")

    # Export/Import
    if st.session_state.logbook.get_entry_count() > 0:
        st.divider()
        st.subheader("📤/📥 Dosya İşlemleri")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Logbook'u Dışa Aktar", key="export_logbook"):
                output_path = f"logs/project_logbook_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                st.session_state.logbook.export_to_file(output_path)
                st.success(f"Logbook dışa aktarıldı: {output_path}")
        with col2:
            uploaded_logbook = st.file_uploader("Logbook Dosyası Yükle", type="json")
            if uploaded_logbook is not None and st.button("Logbook'u İçe Aktar", key="import_logbook"):
                try:
                    data = json.load(uploaded_logbook)
                    if isinstance(data, dict) and "run_history" in data:
                        entries = data["run_history"]
                    elif isinstance(data, list):
                        entries = data
                    else:
                        raise ValueError("Geçersiz logbook formatı")
                    if st.session_state.logbook.merge_entries(entries):
                        st.session_state.logbook.save()
                        st.success("Logbook içe aktarıldı!")
                    else:
                        st.error("Logbook içe aktarılamadı.")
                except Exception as e:
                    st.error(f"İçe aktarma hatası: {e}")

    # Görünüm / tema seçici
    render_theme_selector()

    # Güncelleme kontrolü (açılışta sessiz kontrol, opt-out)
    render_update_section()

# 1. adım: boru formu gösterilir. 2./3. adım: session state geometrisi kullanılır (G-1).
if st.session_state.get("step", 1) == 1:
    run_data, branch_data, d_hole_type = render_pipe_inputs()
else:
    d_hole_type = st.session_state.get("d_hole_type", "ID")
    if not run_data or not branch_data:
        # logbook geri yükleme / deep link: geometri yoksa formu göster (çökme önlemi)
        run_data, branch_data, d_hole_type = render_pipe_inputs()

st.markdown("---")


# --- STATE MACHINE LOGIC ---
def run_application():
    """
    Centralized State Machine to control the application flow.
    """
    current_step = st.session_state.get("step", 1)

    # Progress indicator
    steps = t("app.step_names").split(",")
    step_labels = ["1️⃣ " + steps[0], "2️⃣ " + steps[1], "3️⃣ " + steps[2]]

    if current_step == 1:
        step_idx = 0
    elif current_step == 2:
        step_idx = 1
    else:
        step_idx = 2

    st.progress((step_idx + 1) / 3)
    cols = st.columns(3)
    for i, label in enumerate(step_labels):
        if i < step_idx:
            cols[i].markdown(f"~~{label}~~ ✅")
        elif i == step_idx:
            cols[i].markdown(f"**{label}**")
        else:
            cols[i].markdown(f"*{label}*")

    st.markdown("---")
    # Step 1: Input & Initial Recommendations
    if st.session_state.step == 1:
        st.header(t("app.step1_header"))
        st.caption(t("ux1.step1_caption", "Ana Hat ve Branşman geometrisini, işletme parametrelerini ve tasarım faktörlerini (F, T, CA) tanımlayın; ardından karar matrisi önerilerini alın."))
        render_step1_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            d_hole_type=d_hole_type
        )

    # Step 2: Core Analysis & Results Display
    elif st.session_state.step == 2:
        st.header(t("app.step2_header"))
        st.caption(t("ux1.step2_caption", "Karar matrisi önerilerine göre fitting seçin; kaynak bacak ve takviye pedi/manşon boyutlarını girin, alan hesabını tamamlayın."))

        # 1. Core Calculation Execution
        dm_res = render_step2_recommendations(
            P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
            op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
            hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
            d_hole_type=d_hole_type
        )
        st.session_state.dm_results = dm_res

        # 2. Fitting Configuration Inputs (Step 2 form exclusively)
        render_fitting_analysis(
            dm_res=dm_res, P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor,
            CA_mm=CA_mm, op_type=op_type, design_temp=design_temp,
            run_data=run_data, branch_data=branch_data,
            mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
            branch_angle_deg=branch_angle_deg, location_class=location_class,
            facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
            hot_tap_flow_ms=hot_tap_flow_ms, hot_tap_fluid=hot_tap_fluid,
            hot_tap_d_pen_mm=hot_tap_d_pen_mm, sleeve_pressure_containing=sleeve_pressure_containing,
            d_hole_type=d_hole_type
        )

    # Step 3: Completion/Review — temiz sonuç ve raporlama ekranı
    elif st.session_state.step == 3:
        st.header(t("app.step3_header"))
        st.caption(t("app.step3_caption"))

        if st.session_state.analysis_results is not None and st.session_state.dm_results is not None:
            render_analysis_results(
                st.session_state.analysis_results,
                st.session_state.dm_results,
                st.session_state.run_data,
                st.session_state.branch_data,
                st.session_state.get("selected_fitting", ""),
                st.session_state.eng_kwargs or {},
            )
        else:
            st.warning(t("app.analysis_missing"))
            st.caption(t("ux4.missing_next", "Adım 2'ye dönüp fitting seçimini tamamlayın; ardından sonuçlar burada görünür."))

        st.markdown("---")
        c_edit, c_reset = st.columns(2)
        with c_edit:
            if st.button(t("app.btn_edit_config"), key="edit_config", width="stretch"):
                st.session_state.step = 2
                st.rerun()
        with c_reset:
            if st.button(t("app.btn_reset"), key="reset", width="stretch"):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()


# --- MAIN EXECUTION ---
run_application()
