"""
Tema ve Arayüz Modu yönetimi — Açık / Koyu / Sistem + Vurgu Rengi + Arayüz Modu.

İki katman:
1. Streamlit config katmanı: `theme.base` (light/dark/None=sistem).
2. Merkezî CSS katmanı: uygulama sınıfları (`rec-card`, `highlight-box`,
   `rec-caption`) ve seçilen arayüz moduna (`classic`, `wizard`, `studio`, `field`)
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
    "wizard": "theme.mode_wizard",
    "studio": "theme.mode_studio",
    "field": "theme.mode_field",
    "cockpit": "theme.mode_cockpit",
}

_UI_MODE_FALLBACKS: Dict[str, str] = {
    "classic": "Klasik (Tek Sayfa)",
    "wizard": "Kılavuzlu Sihirbaz",
    "studio": "Canlı CAD Stüdyosu",
    "field": "Saha / Tablet Modu",
    "cockpit": "Bölünmüş Kokpit (Önizleme B)",
}

UI_MODE_LABELS: Dict[str, str] = {
    "classic": "Klasik / Classic",
    "wizard": "Kılavuzlu Sihirbaz / Guided Wizard",
    "studio": "Canlı CAD Stüdyosu / Live CAD Studio",
    "field": "Saha / Tablet Modu (Field)",
    "cockpit": "Bölünmüş Kokpit (Önizleme B) / Split Cockpit",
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
    """Arayüz moduna özgü CSS blokları."""
    if ui_mode == "wizard":
        return """
    .step-bar { display: none !important; }
    .wizard-stepper {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin: 8px 0 14px 0;
        padding: 10px 14px;
        border-radius: 12px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
    }
    .wizard-step {
        flex: 1 1 180px;
        padding: 8px 12px;
        border-radius: 9px;
        border: 1px solid rgba(128, 128, 128, 0.28);
        font-size: 0.9rem;
        font-weight: 600;
    }
    .wizard-step.active {
        background: var(--primary-color);
        color: #ffffff;
        border-color: var(--primary-color);
    }
    .wizard-step.done {
        border-color: var(--primary-color);
    }
    .wizard-kpi-strip {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-bottom: 12px;
    }
    .wizard-kpi {
        flex: 1 1 140px;
        padding: 8px 12px;
        border-radius: 10px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
    }
    .wizard-kpi .k-lbl { font-size: 0.75rem; opacity: 0.72; }
    .wizard-kpi .k-val { font-size: 1.05rem; font-weight: 700; }
        """
    if ui_mode == "studio":
        return """
    .step-bar { display: none !important; }
    .studio-kpi-strip {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        padding: 10px 12px;
        margin: 6px 0 12px 0;
        border-radius: 10px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.28);
        border-left: 4px solid var(--primary-color);
    }
    .studio-kpi {
        flex: 1 1 130px;
        padding: 4px 8px;
        border-right: 1px solid rgba(128, 128, 128, 0.2);
    }
    .studio-kpi:last-child { border-right: none; }
    .studio-kpi .s-lbl { font-size: 0.74rem; opacity: 0.72; }
    .studio-kpi .s-val { font-size: 1rem; font-weight: 700; }
    .studio-panel-title {
        font-size: 1.05rem;
        font-weight: 700;
        padding-bottom: 4px;
        border-bottom: 2px solid var(--primary-color);
        margin-bottom: 8px;
    }
        """
    if ui_mode == "field":
        return """
    .step-bar { display: none !important; }
    [data-testid="stMain"] button,
    [data-testid="stMain"] [role="tab"] {
        min-height: 48px !important;
        font-size: 1.02rem !important;
        font-weight: 600 !important;
    }
    [data-testid="stMain"] [data-baseweb="select"] > div {
        min-height: 46px !important;
    }
    [data-testid="stMain"] label {
        font-size: 0.98rem !important;
    }
    .field-gate-card {
        border-radius: 12px;
        padding: 14px 18px;
        margin: 8px 0 14px 0;
        border: 1px solid rgba(128, 128, 128, 0.3);
        background: var(--secondary-background-color);
    }
    .field-gate-card.pass { border-left: 6px solid #16A34A; }
    .field-gate-card.warn { border-left: 6px solid #D97706; }
    .field-gate-card.fail { border-left: 6px solid #DC2626; }
    .field-gate-card h3 { margin: 0 0 6px 0; font-size: 1.18rem; }
        """
    if ui_mode == "cockpit":
        return """
    .step-bar { display: none !important; }
    .cockpit-topbar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        padding: 10px 14px;
        margin: 6px 0 12px 0;
        border-radius: 12px;
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
    }
    .cockpit-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.8rem;
        background: var(--background-color);
        border: 1px solid rgba(128, 128, 128, 0.28);
        font-variant-numeric: tabular-nums;
    }
    .cockpit-badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 700;
    }
    .cockpit-badge.pass {
        background: rgba(22, 163, 74, 0.14);
        color: #15803D;
        border: 1px solid rgba(22, 163, 74, 0.35);
    }
    .cockpit-badge.warn {
        background: rgba(217, 119, 6, 0.14);
        color: #B45309;
        border: 1px solid rgba(217, 119, 6, 0.35);
    }
    .cockpit-badge.fail {
        background: rgba(220, 38, 38, 0.14);
        color: #B91C1C;
        border: 1px solid rgba(220, 38, 38, 0.35);
    }
    .cockpit-badge.exempt {
        background: rgba(37, 99, 235, 0.14);
        color: #1D4ED8;
        border: 1px solid rgba(37, 99, 235, 0.35);
    }
    .cockpit-progress {
        width: 100%;
        height: 8px;
        border-radius: 999px;
        background: rgba(128, 128, 128, 0.2);
        overflow: hidden;
        margin: 4px 0 8px 0;
    }
    .cockpit-progress > div {
        height: 100%;
        border-radius: 999px;
    }
    .cockpit-area-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.86rem;
        font-variant-numeric: tabular-nums;
        margin: 6px 0 8px 0;
    }
    .cockpit-area-table td {
        padding: 5px 8px;
        border-bottom: 1px solid rgba(128, 128, 128, 0.18);
    }
    .cockpit-area-table tr:last-child td { border-bottom: none; }
    .cockpit-area-table td:last-child { text-align: right; font-weight: 700; }
    .cockpit-stepper {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-bottom: 8px;
    }
    [data-testid="stMainBlockContainer"],
    section.main .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2.5rem !important;
    }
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
