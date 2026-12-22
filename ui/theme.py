"""
Tema ve Arayüz Modu yönetimi — Açık / Koyu / Sistem + Vurgu Rengi + Arayüz Modu.

İki katman:
1. Streamlit config katmanı: `theme.base` (light/dark/None=sistem).
2. Merkezî CSS katmanı: uygulama sınıfları (`rec-card`, `highlight-box`,
   `rec-caption`) ve seçilen arayüz moduna (`classic`, `workbench`, `sheet`, `guided`, `steps`)
   özel düzen/ergonomi stilleri.
"""

from typing import Dict

import streamlit as st

from i18n import t

try:  # pragma: no cover - bazı ortamlarda config modülü kısıtlı olabilir
    from streamlit import config as _st_config
except Exception:  # pragma: no cover
    _st_config = None

THEME_OPTIONS: Dict[str, str] = {
    "system": "Sistem",
    "light": "Açık",
    "dark": "Koyu",
}

ACCENTS: Dict[str, str] = {
    "green": "#15803D",
    "blue": "#2563EB",
    "orange": "#EA580C",
    "slate": "#475569",
}

ACCENT_LABELS: Dict[str, str] = {
    "green": "Yeşil (varsayılan)",
    "blue": "Mavi",
    "orange": "Turuncu",
    "slate": "Antrasit",
}

UI_MODES: Dict[str, str] = {
    "classic": "theme.mode_classic",
    "workbench": "theme.mode_workbench",
    "sheet": "theme.mode_sheet",
    "guided": "theme.mode_guided",
    "steps": "theme.mode_steps",
}

_UI_MODE_FALLBACKS: Dict[str, str] = {
    "classic": "Orijinal / Klasik (Tek Sayfa)",
    "workbench": "1 · CAD Workbench (Canlı Stüdyo)",
    "sheet": "2 · Mühendislik Hesap Defteri",
    "guided": "3 · Kılavuzlu Komut Merkezi",
    "steps": "4 · Adım Adım (Dört Ekran)",
}

UI_MODE_LABELS: Dict[str, str] = {
    "classic": "Orijinal / Klasik (Tek Sayfa)",
    "workbench": "1 · CAD Workbench (Onshape / ANSYS)",
    "sheet": "2 · Mühendislik Hesap Defteri (Mathcad / Linear)",
    "guided": "3 · Kılavuzlu Komut Merkezi (Modern Akış)",
    "steps": "4 · Adım Adım (Dört Ekran)",
}

_STATE_KEY = "theme_mode"
_ACCENT_KEY = "theme_accent"
_APPLIED_KEY = "_theme_base_applied"
_UI_MODE_KEY = "ui_layout_mode"
_UI_MODE_APPLIED_KEY = "_ui_layout_mode_applied"


def get_theme_mode() -> str:
    mode = st.session_state.get(_STATE_KEY, "system")
    return mode if mode in THEME_OPTIONS else "system"


def get_accent() -> str:
    accent = st.session_state.get(_ACCENT_KEY, "green")
    return accent if accent in ACCENTS else "green"


def get_ui_mode() -> str:
    mode = st.session_state.get(_UI_MODE_KEY, "classic")
    return mode if mode in UI_MODES else "classic"


def _base_for_mode(mode: str):
    """Sistem modunda Streamlit varsayılanına (None) bırakılır."""
    return None if mode == "system" else mode


def _resolved_theme_type() -> str:
    """Streamlit'in o an çözümlediği tema tipi ('light' | 'dark')."""
    try:
        theme = st.context.theme
        t_val = getattr(theme, "type", None)
        if t_val in ("light", "dark"):
            return t_val
    except Exception:  # pragma: no cover - context yoksa (ör. test)
        pass
    return "light"


def _mode_css(ui_mode: str) -> str:
    """Yeni ergonomik arayüz modlarına (workbench, sheet, guided, steps) özgü CSS."""
    if ui_mode == "steps":
        return """
    .step-bar { display: none !important; }
    [data-testid="stMainBlockContainer"] { padding-top: 3.2rem !important; padding-bottom: 1rem !important; }
    [data-testid="stMain"] h2 { font-size: 1.7rem; padding: 0.2rem 0 0 0; }
    .steps-nav { display: flex; gap: 8px; list-style: none; margin: 0 !important; padding: 0 !important; }
    .steps-nav li { flex: 1; display: flex; gap: 10px; align-items: center; margin: 0; padding: 6px 4px 8px 0; border-bottom: 4px solid rgba(128, 128, 128, 0.25); }
    .steps-nav li.on { border-bottom-color: var(--primary-color); }
    .steps-nav i { flex: none; width: 30px; height: 30px; display: grid; place-items: center; font-style: normal; font-weight: 700; border-radius: 50%; border: 2px solid rgba(128, 128, 128, 0.5); }
    .steps-nav li.on i { background: var(--primary-color); border-color: var(--primary-color); color: #ffffff; }
    .steps-nav b, .steps-nav small { display: block; line-height: 1.25; }
    .steps-nav small { font-size: 0.82rem; opacity: 0.8; min-height: 1.25em; }
    .steps-area { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
    .steps-bar { position: relative; display: flex; height: 26px; margin: 10px 0; background: rgba(128, 128, 128, 0.15); }
    .steps-bar u { position: absolute; top: -5px; bottom: -5px; width: 3px; background: currentColor; }
    .steps-gap { box-sizing: border-box; border: 2px dashed #DC2626; background: rgba(220, 38, 38, 0.15); }
    .steps-legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 0.85rem; }
    .steps-legend i { display: inline-block; width: 12px; height: 12px; margin-right: 6px; }
    .st-key-sf_fitting img { height: 46px !important; max-height: none !important; width: 69px !important; object-fit: cover; margin-right: 8px; vertical-align: middle; }
    .st-key-sf_fitting [role="radiogroup"] { display: grid; grid-template-columns: 1fr 1fr; }
    [data-testid="stLayoutWrapper"]:has(> .st-key-steps_footer) { position: sticky; bottom: 0; z-index: 50; }
    .stApp *:has(.st-key-steps_footer), .st-key-steps_footer { background-color: inherit; }
    .st-key-steps_footer { padding: 12px 0; border-top: 1px solid rgba(128, 128, 128, 0.3); }
    .st-key-steps_footer button { min-height: 46px; }
        """
    if ui_mode in ("workbench", "sheet", "guided"):
        extra = ""
        if ui_mode == "sheet":
            extra = """
    .ux-sheet-rail {
        padding: 4px 0;
        border-right: 1px solid rgba(128, 128, 128, 0.2);
    }
            """
        elif ui_mode == "guided":
            extra = """
    .ux-fit-card-meta {
        font-size: 0.78rem;
        opacity: 0.78;
        margin-top: 2px;
    }
            """
        return f"""
    .step-bar {{ display: none !important; }}
    .ux-topbar {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 8px 14px;
        margin: 0 0 10px 0;
        border-radius: 10px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.24);
    }}
    .ux-mode-tag {{
        font-size: 0.92rem;
        font-weight: 700;
        letter-spacing: -0.01em;
    }}
    .ux-pill {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        background: var(--background-color);
        border: 1px solid rgba(128, 128, 128, 0.28);
        font-variant-numeric: tabular-nums;
    }}
    .ux-badge {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
    }}
    .ux-badge.pass {{
        background: rgba(22, 163, 74, 0.14);
        color: #15803D;
        border: 1px solid rgba(22, 163, 74, 0.35);
    }}
    .ux-badge.warn {{
        background: rgba(217, 119, 6, 0.14);
        color: #B45309;
        border: 1px solid rgba(217, 119, 6, 0.35);
    }}
    .ux-badge.fail {{
        background: rgba(220, 38, 38, 0.14);
        color: #B91C1C;
        border: 1px solid rgba(220, 38, 38, 0.35);
    }}
    .ux-badge.exempt {{
        background: rgba(37, 99, 235, 0.14);
        color: #1D4ED8;
        border: 1px solid rgba(37, 99, 235, 0.35);
    }}
    @media (prefers-color-scheme: dark) {{
        .ux-badge.pass {{ background: rgba(34, 197, 94, 0.22); color: #86EFAC; border-color: rgba(74, 222, 128, 0.5); }}
        .ux-badge.warn {{ background: rgba(245, 158, 11, 0.22); color: #FCD34D; border-color: rgba(251, 191, 36, 0.5); }}
        .ux-badge.fail {{ background: rgba(239, 68, 68, 0.22); color: #FCA5A5; border-color: rgba(248, 113, 113, 0.5); }}
        .ux-badge.exempt {{ background: rgba(59, 130, 246, 0.22); color: #93C5FD; border-color: rgba(96, 165, 250, 0.5); }}
    }}
    .ux-progress {{
        width: 100%;
        height: 8px;
        border-radius: 999px;
        background: rgba(128, 128, 128, 0.2);
        overflow: hidden;
        margin: 4px 0 8px 0;
    }}
    .ux-progress > div {{
        height: 100%;
        border-radius: 999px;
    }}
    .ux-area-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.84rem;
        font-variant-numeric: tabular-nums;
        margin: 4px 0 8px 0;
    }}
    .ux-area-table td {{
        padding: 4px 6px;
        border-bottom: 1px solid rgba(128, 128, 128, 0.18);
    }}
    .ux-area-table tr:last-child td {{ border-bottom: none; }}
    .ux-area-table td:last-child {{ text-align: right; font-weight: 700; }}
    .ux-card-subtle {{
        padding: 8px 12px;
        border-radius: 8px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.2);
        font-size: 0.82rem;
    }}
    [data-testid="stMainBlockContainer"],
    section.main .block-container {{
        padding-top: 1.1rem !important;
        padding-bottom: 2.2rem !important;
    }}
    {extra}
        """
    return ""


def build_css(accent: str = "green", ui_mode: str = "classic") -> str:
    """Uygulamaya özgü merkezî CSS'i üretir (mod sınıfları dahil)."""
    color = ACCENTS.get(accent, ACCENTS["green"])
    resolved_mode = ui_mode if ui_mode in UI_MODES else "classic"
    extra_mode_css = _mode_css(resolved_mode)
    return f"""
    <style>
    :root, .stApp {{
        --primary-color: {color};
    }}
    .rec-card {{
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-left: 4px solid var(--primary-color);
        border-radius: 10px;
        padding: 12px 14px;
        margin: 8px 0;
        background: var(--secondary-background-color);
    }}
    .highlight-box {{
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-left: 4px solid var(--primary-color);
        border-radius: 8px;
        padding: 10px 14px;
        margin: 6px 0 12px 0;
        background: var(--secondary-background-color);
    }}
    .highlight-box h5 {{ margin: 0 0 4px 0; }}
    .rec-caption {{ opacity: 0.75; font-size: 0.85rem; }}
    .step-bar {{
        position: fixed;
        bottom: 0;
        left: 21rem;
        right: 0;
        z-index: 9999;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: center;
        gap: 8px;
        padding: 10px 16px;
        background: var(--background-color, #ffffff);
        border-top: 1px solid rgba(128, 128, 128, 0.3);
        box-shadow: 0 -2px 10px rgba(0, 0, 0, 0.08);
    }}
    .step-bar .step-item {{
        text-decoration: none;
        color: var(--text-color, inherit);
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.35);
        border-radius: 999px;
        padding: 10px 18px;
        font-size: 0.95rem;
        line-height: 1.2;
        min-height: 44px;
        display: inline-flex;
        align-items: center;
        white-space: nowrap;
        cursor: pointer;
    }}
    .step-bar .step-item:hover {{
        border-color: var(--primary-color);
    }}
    .step-bar .step-item.active {{
        background: var(--primary-color);
        color: #ffffff;
        border-color: var(--primary-color);
        font-weight: 700;
    }}
    .step-bar .step-item.done {{ opacity: 0.9; }}
    .step-bar .step-reset {{
        background: transparent;
        border-color: rgba(217, 83, 79, 0.6);
        color: #d9534f;
        font-weight: 600;
    }}
    .step-bar .step-reset:hover {{
        background: rgba(217, 83, 79, 0.12);
        border-color: #d9534f;
    }}
    .stApp:has([data-testid="stSidebar"][aria-expanded="false"]) .step-bar {{
        left: 0;
    }}
    @media (max-width: 900px) {{
        .step-bar {{
            left: 0;
            justify-content: flex-start;
            overflow-x: auto;
        }}
    }}
    #step-1, #step-2, #step-3 {{
        scroll-margin-top: 5rem;
    }}
    html {{
        scroll-behavior: smooth;
    }}
    [data-testid="stMainBlockContainer"],
    section.main .block-container,
    [data-testid="stMain"] > .block-container {{
        padding-bottom: 6rem !important;
    }}
    .theme-chip {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.75rem;
        border: 1px solid var(--primary-color);
        color: var(--primary-color);
    }}
    {extra_mode_css}
    </style>
    """


def _set_config(base, primary: str) -> None:
    """Streamlit config'ini sessizce günceller (kısıtlıysa yut)."""
    if _st_config is None:
        return
    try:
        _st_config.set_option("theme.base", base)
        _st_config.set_option("theme.primaryColor", primary)
    except Exception:  # pragma: no cover
        pass


def _desired() -> tuple:
    return (_base_for_mode(get_theme_mode()), ACCENTS.get(get_accent(), ACCENTS["green"]))


def apply_theme() -> None:
    """
    Merkezî CSS'i uygular ve config'i mevcut seçimle senkronlar.

    Not: Bu fonksiyon `st.rerun()` ÇAĞIRMAZ (widget'lardan önce çalışır).
    """
    desired = _desired()
    if st.session_state.get(_APPLIED_KEY, "unset") != desired:
        st.session_state[_APPLIED_KEY] = desired
        _set_config(*desired)

    cur_ui_mode = get_ui_mode()
    if st.session_state.get(_UI_MODE_APPLIED_KEY, "unset") != cur_ui_mode:
        st.session_state[_UI_MODE_APPLIED_KEY] = cur_ui_mode

    st.markdown(build_css(get_accent(), cur_ui_mode), unsafe_allow_html=True)


def render_theme_selector() -> None:
    """Sidebar görünüm seçicisi (tema, vurgu rengi ve arayüz modu); değişimde rerun."""
    st.divider()
    st.subheader(t("theme.title"))
    st.radio(
        t("theme.mode"),
        list(THEME_OPTIONS.keys()),
        format_func=lambda k: THEME_OPTIONS.get(k, k),
        key=_STATE_KEY,
        horizontal=True,
    )
    st.selectbox(
        t("theme.accent"),
        list(ACCENTS.keys()),
        format_func=lambda k: ACCENT_LABELS.get(k, k),
        key=_ACCENT_KEY,
    )
    st.selectbox(
        t("theme.ui_mode", "Arayüz Modu"),
        list(UI_MODES.keys()),
        format_func=lambda k: UI_MODE_LABELS.get(k, k),
        key=_UI_MODE_KEY,
    )

    desired = _desired()
    cur_ui_mode = get_ui_mode()
    theme_changed = st.session_state.get(_APPLIED_KEY) != desired
    mode_changed = st.session_state.get(_UI_MODE_APPLIED_KEY) != cur_ui_mode
    if theme_changed or mode_changed:
        st.session_state[_APPLIED_KEY] = desired
        st.session_state[_UI_MODE_APPLIED_KEY] = cur_ui_mode
        _set_config(*desired)
        st.rerun()
