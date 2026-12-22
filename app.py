"""
ASME B31.8 Pipeline Designer - Streamlit Arayüzü (2D/3D CAD & Multiplatform Release)
"""

import json
import logging
import os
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
from ui.ui_utils import asset_path, validate_saved_inputs, get_wt_options, parse_wt
from units import temp_c_to_f, length_mm_to_in, pressure_from_mpa
import engine
import fitting_database as db
from ui.ui_update import render_update_section
from ui.theme import apply_theme, render_theme_selector, get_ui_mode
from ui.ui_modes import (
    render_guided_mode,
    render_sheet_mode,
    render_workbench_mode,
)
from ui.ui_steps import render_steps_mode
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


def _preapply_saved_inputs():
    """Seed technical widgets + pipe selectboxes from saved_inputs BEFORE they render."""
    data = st.session_state.get("saved_inputs")
    if not data:
        return
    is_metric = st.session_state.get("unit_system", "metric") != "imperial"
    _suffix = "metric" if is_metric else "imperial"

    # design_temp saved in °C → widget value in current unit (°C metric / °F imperial)
    if data.get("design_temp") is not None:
        st.session_state[f"tech_design_temp_{_suffix}"] = (
            data["design_temp"] if is_metric else temp_c_to_f(data["design_temp"])
        )

    # CA_mm saved in mm → widget value in current unit (mm metric / in imperial)
    if data.get("CA_mm") is not None:
        st.session_state[f"tech_ca_{_suffix}"] = (
            data["CA_mm"] if is_metric else length_mm_to_in(data["CA_mm"])
        )

    # Basınç: metrik = aynı değer/birim, imperial = PSI'ya çevir
    if data.get("P_val") is not None:
        p_unit = data.get("P_unit", "Barg")
        if is_metric:
            st.session_state["tech_p_val"] = data["P_val"]
            st.session_state["tech_p_unit"] = (
                p_unit if p_unit in ("Barg", "MPa", "PSI", "Bara") else "Barg"
            )
        else:
            st.session_state["tech_p_unit"] = "PSI"
            st.session_state["tech_p_val_imperial"] = pressure_from_mpa(
                engine.convert_pressure_to_mpa(data["P_val"], p_unit), "PSI"
            )

    # Doğrudan eşlenen alanlar
    _direct = {
        "op_type": "tech_op_type",
        "mill_tol_percent": "tech_mill_tol",
        "thickness_basis": "tech_thickness_basis",
        "branch_angle_deg": "tech_branch_angle",
        "is_sour_service": "tech_is_sour",
        "facility_type": "tech_facility",
        "location_class": "tech_location",
        "hot_tap_fluid": "tech_hot_fluid",
        "hot_tap_flow_ms": "tech_hot_flow",
        "hot_tap_d_pen_mm": "tech_hot_dpen",
    }
    for field, key in _direct.items():
        if data.get(field) is not None:
            st.session_state[key] = data[field]

    if data.get("sleeve_pressure_containing") is not None:
        _sleeve = bool(data["sleeve_pressure_containing"])
        _sleeve_lbl = "basınçlı" if _sleeve else "takviye"
        st.session_state["tech_sleeve_pressure_radio"] = _sleeve_lbl
        st.session_state["sleeve_pressure_form_radio"] = _sleeve_lbl
        st.session_state["sleeve_pressure_containing"] = _sleeve

    # F faktörü: kayıtlı değer otomatik hesaptan farklıysa özel girişi aç
    calc_F, _ = engine.evaluate_design_factor(data.get("location_class"), data.get("facility_type"))
    saved_F = data.get("F")
    if (
        saved_F is not None
        and saved_F in (0.80, 0.72, 0.60, 0.50, 0.40)
        and abs(saved_F - calc_F) > 1e-9
    ):
        st.session_state["tech_custom_f"] = True
        st.session_state["tech_f_value"] = saved_F

    # T faktörü: kayıtlı değer otomatik derating'ten farklıysa özel girişi aç
    _temp_c = data.get("design_temp") if data.get("design_temp") is not None else 20.0
    auto_T, _ = engine.get_temperature_derating_factor(_temp_c)
    saved_T = data.get("T_factor")
    if saved_T is not None and abs(float(saved_T) - auto_T) > 1e-9:
        st.session_state["tech_custom_t"] = True
        st.session_state["tech_t_value"] = float(saved_T)

    # Boru geometrisi (selectbox'lar widget oluşturulmadan seed edilir)
    _apply_pipe_widget_state(data.get("run_data"), "rs", "rg", "rn", "rws", "r_seam")
    _apply_pipe_widget_state(data.get("branch_data"), "bs", "bg", "bn", "bws", "b_seam")

    # A_req delik çapı kabulü (radio key="d_hole_type")
    if data.get("d_hole_type") in ("ID", "OD"):
        st.session_state["d_hole_type"] = data["d_hole_type"]

    st.session_state["_loaded_notice"] = True
    st.session_state.saved_inputs = None


# --- STATE MANAGEMENT ---
# Initialize session state variables to control the application flow
if "unit_system" not in st.session_state:
    st.session_state.unit_system = "metric"
if "step" not in st.session_state:
    st.session_state.step = 1
if "dm_results" not in st.session_state:
    st.session_state.dm_results = None
if "eng_kwargs" not in st.session_state:
    st.session_state.eng_kwargs = None
if "analysis_eng_kwargs" not in st.session_state:
    st.session_state.analysis_eng_kwargs = None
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

# Kayıtlı girdileri widget'lar oluşturulmadan önce seed et (tek seferlik)
_preapply_saved_inputs()

# --- SIFIRLAMA (?reset=1): hesaplama durumunu temizle, aynı sayfada kal ---
if st.query_params.get("reset") == "1":
    for _key in (
        "dm_results", "analysis_results", "eng_kwargs", "analysis_eng_kwargs",
        "analysis_snapshot", "run_data", "branch_data", "_modes_last_inputs",
        "selected_fitting", "sheet_chapter", "guided_stage", "steps_page",
    ):
        st.session_state.pop(_key, None)
    st.session_state.step = 1
    st.query_params.clear()
    st.rerun()

# --- UI SETUP ---
icon_file = asset_path("assets/app_icon.png")
st.set_page_config(
    page_title=f"{APP_NAME} {__version_label__}",
    layout="wide",
    initial_sidebar_state="collapsed" if get_ui_mode() != "classic" else "auto",
    page_icon=icon_file if os.path.exists(icon_file) else "⚡",
)

# Tema ve arayüz modu (config + merkezî CSS) — içerikten önce uygulanır
apply_theme()
_active_ui_mode = get_ui_mode()

if _active_ui_mode == "classic":
    st.title(APP_TITLE)
    st.markdown(t("app.standard_line"))

    with st.expander(t("ux5.howto_title", "ℹ️ 3 adımda kullanım ve terimler"), expanded=False):
        st.markdown(t("ux5.howto_body", """**3 adımda kullanım**
1. **Girdiler:** Ana hat/branşman boru özelliklerini, basıncı ve tasarım faktörlerini girin.
2. **Fitting:** Karar matrisi önerilerine göre bağlantı tipini seçin; kaynak/pad ölçülerini girin.
3. **Sonuçlar:** Alan telafisi ve güvenlik kontrollerini okuyun; HTML/PDF raporu indirin.

**Terimler**
- **A_req / A_avail:** Gerekli / mevcut takviye alanı.
- **d/D:** Branşman nominal çapının (NPS) ana hat nominal çapına oranı (Table 831.4.2-1 karar matrisi bölgesini belirler; özel OD'de dış çap oranı kullanılır).
- **Gerilme oranı:** Hoop gerilmesi / SMYS (yüksek = daha kritik).
- **L_eff:** Etkin takviye zonu uzunluğu.
- **SIF:** Gerilme yoğunlaşma faktörü.
- **MAOP:** İzin verilen maksimum işletme basıncı.
- **Hot Tap:** Basınçlı hat üzerinde canlı bağlantı."""))


def _render_sidebar(
    design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
    mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
    facility_type, seam_type, location_class,
    hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    sb_run_data, sb_branch_data,
):
    """Sidebar: ayarlar, JSON veri kaydet/yükle, logbook, tema/mod seçici ve güncelleme."""
    with st.sidebar:
        render_sidebar_settings()

        st.markdown("---")
        st.header(t("sidebar.data_mgmt"))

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
                "run_data": sb_run_data,
                "branch_data": sb_branch_data,
            }
            data = {key: value for key, value in data.items() if value is not None}
            json_data = json.dumps(data, indent=4, ensure_ascii=False)
            st.download_button(
                label="JSON Dosyasını İndir",
                data=json_data,
                file_name="pipeline_inputs.json",
                mime="application/json",
                key="download_json",
            )

        uploaded_file = st.file_uploader("JSON Dosyası Yükle", type="json")
        if uploaded_file is not None and st.button("Girdileri Yükle"):
            if getattr(uploaded_file, "size", 0) > 2 * 1024 * 1024:
                st.error("Dosya boyutu 2 MB sınırını aşıyor.")
            else:
                try:
                    data = json.load(uploaded_file)
                    sanitized, errors = validate_saved_inputs(data)
                    if errors:
                        st.error(" ".join(errors))
                    else:
                        st.session_state.saved_inputs = sanitized
                        st.session_state.step = 1
                        st.session_state.sheet_chapter = 1
                        st.session_state.guided_stage = 1
                        st.session_state.pop("_modes_last_inputs", None)
                        st.session_state.dm_results = None
                        st.session_state.analysis_results = None
                        st.session_state.analysis_snapshot = None
                        st.rerun()
                except json.JSONDecodeError:
                    st.error("Geçersiz JSON dosyası.")

        st.markdown("---")
        st.header(t("sidebar.logbook"))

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
                            from ui.ui_utils import build_logbook_restore_inputs

                            raw_entry_inputs = build_logbook_restore_inputs(
                                entry,
                                defaults={
                                    "op_type": op_type,
                                    "P_unit": P_unit,
                                    "F": F,
                                    "E": E,
                                    "T_factor": T_factor,
                                    "CA_mm": CA_mm,
                                },
                            )
                            sanitized_entry, _ = validate_saved_inputs(raw_entry_inputs)
                            st.session_state.saved_inputs = sanitized_entry
                            st.session_state.step = 1
                            st.session_state.sheet_chapter = 1
                            st.session_state.guided_stage = 1
                            st.session_state.pop("_modes_last_inputs", None)
                            st.session_state.dm_results = None
                            st.session_state.analysis_results = None
                            st.session_state.analysis_snapshot = None
                            st.rerun()

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Kaydet", key="save_to_logbook", width="stretch"):
                if sb_run_data and sb_branch_data and st.session_state.dm_results:
                    try:
                        dm_snapshot = dict(st.session_state.dm_results)
                        dm_snapshot.setdefault("op_type", op_type)
                        st.session_state.logbook.add_run(
                            design_temp=design_temp,
                            pressure=P_val,
                            pressure_unit=P_unit,
                            design_factors={"F": F, "E": E, "T": T_factor},
                            corrosion_allowance=CA_mm,
                            run_fitting_data=sb_run_data,
                            branch_fitting_data=sb_branch_data,
                            analysis_result=dm_snapshot,
                            status=st.session_state.dm_results.get("status", "OK"),
                        )
                        st.success("Kaydedildi!")
                    except Exception as e:
                        logging.getLogger(__name__).warning("Logbook kayit hatasi: %s", e)
                        st.error("Logbook kaydı başarısız oldu. Ayrıntılar loglarda.")
                else:
                    st.warning("Analiz henüz mevcut değil.")

        with col2:
            if st.button("Temizle", key="clear_logbook", width="stretch"):
                if st.session_state.logbook.clear():
                    st.success("Temizlendi!")
                else:
                    st.error("Temizlenemedi.")

        if st.session_state.logbook.get_entry_count() > 0:
            st.divider()
            st.subheader("📤/📥 Dosya İşlemleri")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Logbook'u Dışa Aktar", key="export_logbook"):
                    output_path = f"logs/project_logbook_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    if st.session_state.logbook.export_to_file(output_path):
                        st.success(f"Logbook dışa aktarıldı: {output_path}")
                    else:
                        st.error("Logbook dışa aktarılamadı.")
            with col2:
                uploaded_logbook = st.file_uploader("Logbook Dosyası Yükle", type="json")
                if uploaded_logbook is not None and st.button("Logbook'u İçe Aktar", key="import_logbook"):
                    if getattr(uploaded_logbook, "size", 0) > 2 * 1024 * 1024:
                        st.error("Logbook dosyası 2 MB sınırını aşıyor.")
                    else:
                        try:
                            data = json.load(uploaded_logbook)
                            if isinstance(data, dict) and "run_history" in data:
                                entries = data["run_history"]
                            elif isinstance(data, list):
                                entries = data
                            else:
                                raise ValueError("Geçersiz logbook formatı")
                            if st.session_state.logbook.merge_entries(entries):
                                st.success("Logbook içe aktarıldı!")
                            else:
                                st.error("Logbook içe aktarılamadı (geçersiz kayıt şeması).")
                        except Exception as e:
                            logging.getLogger(__name__).warning("Logbook ice aktarma hatasi: %s", e)
                            st.error("Logbook içe aktarılamadı. Geçerli bir JSON dosyası yükleyin.")

        render_theme_selector()
        render_update_section()


def _render_step_progress_bar():
    """Sabit alt gezinme çubuğu: 3 bölüme çapa bağlantısı + sıfırlama."""
    names = [s.strip() for s in t("app.step_names").split(",")]
    emojis = ["1️⃣", "2️⃣", "3️⃣"]
    has_dm = st.session_state.get("dm_results") is not None
    has_ar = st.session_state.get("analysis_results") is not None
    done_flags = [False, has_dm, has_ar]
    active_idx = 2 if has_ar else (1 if has_dm else 0)
    items = []
    for i in range(3):
        label = f"{emojis[i]} {names[i]}"
        cls = "step-item"
        if done_flags[i]:
            cls += " done"
            label += " ✅"
        if i == active_idx:
            cls += " active"
        items.append(f'<a class="{cls}" href="#step-{i + 1}">{escape(label)}</a>')
    reset_label = escape(t("app.reset_recalc", "Hesaplamayı sıfırla"))
    reset_link = f'<a class="step-item step-reset" href="?reset=1">{reset_label}</a>'
    st.markdown(
        f'<nav class="step-bar" role="navigation" aria-label="{escape(t("app.step_names"))}">{"".join(items)}{reset_link}</nav>',
        unsafe_allow_html=True,
    )


def run_application(
    design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
    mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
    facility_type, seam_type, location_class,
    hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    run_data, branch_data, d_hole_type,
):
    """Tek sayfa akışı: üç bölüm aynı sayfada sırayla gösterilir (adım kapısı yok)."""
    _render_step_progress_bar()

    render_step1_recommendations(
        P_val=P_val, P_unit=P_unit, F=F, E=E, T_factor=T_factor, CA_mm=CA_mm,
        op_type=op_type, design_temp=design_temp, run_data=run_data, branch_data=branch_data,
        mill_tol_percent=mill_tol_percent, thickness_basis=thickness_basis,
        branch_angle_deg=branch_angle_deg, location_class=location_class,
        facility_type=facility_type, seam_type=seam_type, is_sour_service=is_sour_service,
        d_hole_type=d_hole_type,
    )

    st.markdown("---")

    st.markdown('<div id="step-2"></div>', unsafe_allow_html=True)
    st.header(t("app.step2_header"))
    st.caption(t("ux1.step2_caption", "Karar matrisi önerilerine göre fitting seçin; kaynak bacak ve takviye pedi/manşon boyutlarını girin, alan hesabını tamamlayın."))

    if st.session_state.dm_results is not None:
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
        st.info(t("ux4.section2_placeholder", "Ön analiz henüz yapılmadı. Yukarıdaki 1. adımda 'Tavsiyeleri al' düğmesine basın; karar matrisi ve fitting seçimi burada görünür."))

    st.markdown("---")

    st.markdown('<div id="step-3"></div>', unsafe_allow_html=True)
    st.header(t("app.step3_header"))
    st.caption(t("app.step3_caption"))

    if st.session_state.analysis_results is not None and st.session_state.dm_results is not None:
        render_analysis_results(
            st.session_state.analysis_results,
            st.session_state.dm_results,
            st.session_state.run_data,
            st.session_state.branch_data,
            st.session_state.get("selected_fitting", ""),
            st.session_state.get("analysis_eng_kwargs") or st.session_state.eng_kwargs or {},
        )
    else:
        st.warning(t("app.analysis_missing"))
        st.caption(t("ux4.missing_next", "Adım 2'ye dönüp fitting seçimini tamamlayın; ardından sonuçlar burada görünür."))


# --- MAIN EXECUTION ---
if st.session_state.pop("_stale_notice", False):
    st.info(t("ux16.stale_removed"))

if _active_ui_mode == "classic":
    sb_run_data = st.session_state.run_data
    sb_branch_data = st.session_state.branch_data

    st.markdown('<div id="step-1"></div>', unsafe_allow_html=True)
    st.header(t("app.step1_header"))
    st.caption(t("ux1.step1_caption", "Ana Hat ve Branşman geometrisini, işletme parametrelerini ve tasarım faktörlerini (F, T, CA) tanımlayın; ardından karar matrisi önerilerini alın."))

    with st.expander(t("inputs.section_title"), expanded=True):
        (
            design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
            mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
            facility_type, seam_type, location_class,
            hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        ) = render_technical_inputs()

    run_data, branch_data, d_hole_type = render_pipe_inputs()

    _render_sidebar(
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        run_data, branch_data,
    )

    if st.session_state.pop("_loaded_notice", False):
        st.info(t("ux11.loaded", "Yüklenen girdiler uygulandı."))

    st.markdown("---")
    run_application(
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        run_data, branch_data, d_hole_type,
    )
else:
    _mode_dispatch = {
        "workbench": render_workbench_mode,
        "sheet": render_sheet_mode,
        "guided": render_guided_mode,
        "steps": render_steps_mode,
    }
    _mode_fn = _mode_dispatch.get(_active_ui_mode, render_guided_mode)
    tech_tuple, run_data, branch_data, d_hole_type = _mode_fn(
        render_technical_inputs, render_pipe_inputs
    )
    if st.session_state.pop("_loaded_notice", False):
        st.info(t("ux11.loaded", "Yüklenen girdiler uygulandı."))
    (
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
    ) = tech_tuple
    _render_sidebar(
        design_temp, op_type, P_val, P_unit, F, E, T_factor, CA_mm,
        mill_tol_percent, thickness_basis, branch_angle_deg, is_sour_service,
        facility_type, seam_type, location_class,
        hot_tap_flow_ms, hot_tap_fluid, hot_tap_d_pen_mm, sleeve_pressure_containing,
        run_data, branch_data,
    )
