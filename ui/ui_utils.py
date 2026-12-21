"""
UI Yardımcı Fonksiyonları - ASME B31.8 Pipeline Designer V3.1
"""

import math
import os
import sys
import streamlit as st

import engine
from i18n import t, get_language

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset_path(rel_path: str) -> str:
    """Resolve asset file path across normal runs and PyInstaller frozen bundles."""
    base = sys._MEIPASS if getattr(sys, "frozen", False) else _REPO_ROOT
    return os.path.join(base, rel_path)

# English translations for engine recommendation descriptions/assumptions.
# Keyed by the exact Turkish `Desc` emitted by DECISION_MATRIX_RULES; a test
# asserts full coverage so drift is caught.
RECOMMENDATION_I18N = {
    "Stres > %50, d/D <= %25. Pad/Saddle veya Weldolet tipi takviye uyumludur. Ref: 831.4.1, 831.4.2(c), 831.4.2(d), 831.4.2(e), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress > 50%, d/D <= 25%. Pad/saddle or weldolet-type reinforcement is acceptable. Ref: 831.4.1, 831.4.2(c), 831.4.2(d), 831.4.2(e), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Weld quality shall comply with QW-482.",
            "Pad/saddle design shall be compatible with the piping code.",
            "Weldolet shall be a factory product (ASTM B16.11 or MSS SP-97).",
        ],
    },
    "Stres > %50, d/D 25-50%. Dövme tee tercih edilir; tam manşon, eyer veya ped kullanılabilir. Ref: 831.4.1, 831.4.2(b), 831.4.2(e), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress > 50%, d/D 25-50%. A forged tee is preferred; a full sleeve, saddle or pad may be used. Ref: 831.4.1, 831.4.2(b), 831.4.2(e), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "A welding tee may be a factory product.",
            "Pad/saddle combination design shall be approved by the engineer.",
            "Weld inspection is mandatory due to high stress.",
        ],
    },
    "Stres > %50 ve d/D > %50 için Hot Tap uygulamasında complete encirclement split tee zorunludur. Lokal ped/eyer kesinlikle yasaktır. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)": {
        "desc": "For stress > 50% and d/D > 50% in hot-tap service, a complete-encirclement split tee is mandatory. Local pads/saddles are strictly prohibited. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Hot-tap operation shall be performed by a certified technician.",
            "Split-tee design shall be verified by FEA.",
            "The high-stress + hot-tap combination is the most critical case.",
            "API RP 2201 and API 1104 Annex B shall be applied.",
        ],
    },
    "Stres > %50 ve d/D > %50. Smoothly contoured dövme tee tercih edilir; localized pad/saddle KESİNLİKLE YASAKTIR. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress > 50% and d/D > 50%. A smoothly contoured forged tee is preferred; localized pad/saddle reinforcement is strictly prohibited. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "B16.9 welding tee shall comply with ASME B16.9.",
            "Factory product certificates and test reports shall be provided.",
            "For large branch sizes, a factory product should be preferred if available.",
        ],
    },
    "Fabrika tee mümkün değilse complete encirclement uygulanmalı. Lokal ped yasaktır. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)": {
        "desc": "If a factory tee is not feasible, complete encirclement shall be used. Local pads are prohibited. Ref: 831.4.1, 831.4.2(a), 831.4.2(e), 831.4.2(f), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "B16.9 welding tee shall comply with ASME B16.9.",
            "Factory product certificates and test reports shall be provided.",
            "For large branch sizes, a factory product should be preferred if available.",
        ],
    },
    "Stres 20-50% ve d/D <= %25. Tüm standart takviyeli tipler uygundur. Ref: 831.4.1, 831.4.2(d), 831.4.2(i), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress 20-50% and d/D <= 25%. All standard reinforced types are acceptable. Ref: 831.4.1, 831.4.2(d), 831.4.2(i), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Various fitting options are valid at medium stress.",
            "Cost optimization may be performed.",
            "Weld design may follow standard procedures.",
        ],
    },
    "Stres 20-50% ve d/D 25-50%. Tüm takviyeli tipler geçerlidir. Ref: 831.4.1, 831.4.2(i), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress 20-50% and d/D 25-50%. All reinforced types are valid. Ref: 831.4.1, 831.4.2(i), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Various options are available for medium-to-large branch sizes.",
            "Factory and field-fabricated tees are acceptable.",
            "A pad/saddle combination is an economical option.",
        ],
    },
    "Stres 20-50% ve d/D > %50 için Hot Tap'te complete encirclement önerilir. Ref: 831.4.1, 831.4.2(h), 831.4.2(i), 831.4.2(j), 831.4.2(k)": {
        "desc": "For stress 20-50% and d/D > 50% in hot-tap service, complete encirclement is recommended. Ref: 831.4.1, 831.4.2(h), 831.4.2(i), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Hot tap can be performed safely at medium stress.",
            "Split-tee design shall be verified analytically or by FEA.",
            "A certified hot-tap contractor shall be used.",
        ],
    },
    "Stres 20-50% ve d/D > %50. Complete encirclement veya tee seçenekleri değerlendirilmeli. Ref: 831.4.1, 831.4.2(h), 831.4.2(i), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress 20-50% and d/D > 50%. Complete encirclement or tee options should be evaluated. Ref: 831.4.1, 831.4.2(h), 831.4.2(i), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Design options are broad at medium stress and large diameter.",
            "A welding tee or sleeve combination may be preferred.",
            "Technical and economic optimization should be performed.",
        ],
    },
    "Stres <= %20, d/D <= %25. Bağlantı tipi üzerinde minimum kısıtlama vardır; 831.4.1 takviye kurallarına uyulmalıdır. Ref: 831.4.1, 831.4.2(g), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress <= 20%, d/D <= 25%. There is minimal restriction on connection type; 831.4.1 reinforcement rules shall be followed. Ref: 831.4.1, 831.4.2(g), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Maximum economy can be achieved at low stress.",
            "Suitable solutions exist for all branch sizes.",
            "Standard reinforcement designs may be used.",
        ],
    },
    "Stres <= %20, d/D 25-50%. Bağlantı tipi üzerinde minimum kısıtlama vardır; 831.4.1 takviye kurallarına uyulmalıdır. Ref: 831.4.1, 831.4.2(g), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress <= 20%, d/D 25-50%. There is minimal restriction on connection type; 831.4.1 reinforcement rules shall be followed. Ref: 831.4.1, 831.4.2(g), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Maximum economy can be achieved at low stress.",
            "Suitable solutions exist for all branch sizes.",
            "Standard reinforcement designs may be used.",
        ],
    },
    "Stres <= %20, d/D > %50. Bağlantı tipi üzerinde minimum kısıtlama vardır; ancak 831.4.2(h) gereği complete encirclement değerlendirilmelidir. Ref: 831.4.1, 831.4.2(h), 831.4.2(j), 831.4.2(k)": {
        "desc": "Stress <= 20%, d/D > 50%. There is minimal restriction on connection type; however, complete encirclement should be evaluated per 831.4.2(h). Ref: 831.4.1, 831.4.2(h), 831.4.2(j), 831.4.2(k)",
        "assumptions": [
            "Maximum economy can be achieved at low stress.",
            "Suitable solutions exist for all branch sizes.",
            "Standard reinforcement designs may be used.",
        ],
    },
    "Küçük çaplı branşman (≤ NPS 2, d/D ≤ %25): MSS SP-97 / ASME B16.11 soket kaynaklı Sockolet uygundur. Ref: 831.4.2(d), 831.4.2(k)": {
        "desc": "Small-bore branch (<= NPS 2, d/D <= 25%): MSS SP-97 / ASME B16.11 socket-weld Sockolet is suitable. Ref: 831.4.2(d), 831.4.2(k)",
        "assumptions": [
            "Socket-weld outlets are normally restricted to <= NPS 2 small-bore branches.",
            "Vibration and fatigue loads should be evaluated per Para 831.4.2(d).",
            "Integral reinforcement qualification relies on MSS SP-97.",
        ],
    },
}


# Seçilen fitting → teknik temsil görseli (Aşama 2 form + öneri kartı geri düşüşü).
FITTING_ASSET_MAP = {
    "REINFORCING PAD": "assets/repad.png",
    "WELDOLET / SOCKOLET / OLET": "assets/weldolet.png",
    "SOCKOLET (Socket-Weld, ≤ NPS 2)": "assets/sockolet.png",
    "WELDING TEE (Factory)": "assets/tee.png",
    "SPLIT TEE": "assets/split_tee.png",
    "FULL ENCIRCLEMENT SLEEVE": "assets/sleeve.png",
    "SADDLE (Half-Sleeve)": "assets/saddle.png",
    "FABRICATED BRANCH (Takviyesiz)": "assets/fabricated_branch.png",
}

# Öneri kartı Type alanları bileşik olduğu için (ör. "WELDING TEE / PAD / WELDOLET")
# motorun Img atamasını taklit eden öncelikli alt-dize eşlemesi.
_FITTING_ASSET_SUBSTR = [
    ("SPLIT TEE", "assets/split_tee.png"),
    ("SADDLE", "assets/saddle.png"),
    ("SLEEVE", "assets/sleeve.png"),
    ("PAD", "assets/repad.png"),
    ("SOCKOLET", "assets/sockolet.png"),
    ("OLET", "assets/weldolet.png"),
    ("TEE", "assets/tee.png"),
    ("FABRICATED", "assets/fabricated_branch.png"),
]


def fitting_asset_path(fitting_name: str):
    """Fitting/öneri tipi adı için teknik temsil görseli yolunu döndürür (yoksa None)."""
    if not fitting_name:
        return None
    asset = FITTING_ASSET_MAP.get(fitting_name)
    if asset:
        return asset_path(asset)
    up = fitting_name.upper()
    for token, path in _FITTING_ASSET_SUBSTR:
        if token in up:
            return asset_path(path)
    return None


def localize_recommendation(rec):
    """Return the recommendation with EN Desc/Assumptions when the app is in English."""
    if get_language() != "en":
        return rec
    entry = RECOMMENDATION_I18N.get(rec.get("Desc", ""))
    if not entry:
        return rec
    localized = dict(rec)
    localized["Desc"] = entry["desc"]
    if "Assumptions" in rec:
        localized["Assumptions"] = list(entry["assumptions"])
    return localized


def validate_saved_inputs(data):
    """Returns (sanitized_dict, errors). Rejects non-dict data and non-finite numeric fields."""
    if not isinstance(data, dict):
        return {}, ["Geçersiz girdi dosyası."]

    errors = []
    sanitized = dict(data)

    numeric_ranges = {
        "F": (0.0, 1.0, False, True),
        "E": (0.0, 1.0, False, True),
        "T_factor": (0.0, 1.0, False, True),
        "CA_mm": (0.0, None, True, False),
        "mill_tol_percent": (0.0, 25.0, True, True),
        "branch_angle_deg": (30.0, 90.0, True, True),
        "hot_tap_flow_ms": (0.0, None, True, False),
        "hot_tap_d_pen_mm": (0.0, 8.0, True, True),
    }
    numeric_fields = [
        "design_temp", "P_val", "F", "E", "T_factor", "CA_mm",
        "mill_tol_percent", "branch_angle_deg", "hot_tap_flow_ms", "hot_tap_d_pen_mm",
    ]
    for field in numeric_fields:
        if field in sanitized:
            raw = sanitized[field]
            try:
                if isinstance(raw, bool):
                    raise ValueError
                fval = float(raw)
                if not math.isfinite(fval):
                    raise ValueError
            except (TypeError, ValueError):
                errors.append(f"'{field}' alanı geçersiz sayısal değer; varsayılan kullanılacak.")
                sanitized.pop(field, None)
                continue
            if field in numeric_ranges:
                lo, hi, lo_inc, hi_inc = numeric_ranges[field]
                ok_lo = (fval >= lo) if lo_inc else (fval > lo)
                ok_hi = True if hi is None else ((fval <= hi) if hi_inc else (fval < hi))
                if not (ok_lo and ok_hi):
                    errors.append(f"'{field}' alanı izin verilen aralık dışında; varsayılan kullanılacak.")
                    sanitized.pop(field, None)

    enum_allowlists = {
        "op_type": ("New Construction", "Hot Tap"),
        "thickness_basis": ("nominal", "minimum"),
        "hot_tap_fluid": ("gas", "liquid"),
        "location_class": tuple(engine.LOCATION_CLASSES.keys()),
        "facility_type": tuple(engine.FACILITY_TYPES.keys()),
    }
    for field, allowed in enum_allowlists.items():
        if field in sanitized and sanitized[field] not in allowed:
            errors.append(f"'{field}' alanı geçersiz seçim; varsayılan kullanılacak.")
            sanitized.pop(field, None)

    for key in ("run_data", "branch_data"):
        if key in sanitized:
            value = sanitized[key]
            ok = isinstance(value, dict)
            if ok:
                for sub in ("OD_mm", "WT_mm", "SMYS_MPa"):
                    try:
                        v = float(value.get(sub))
                        if not math.isfinite(v) or v <= 0:
                            ok = False
                            break
                    except (TypeError, ValueError):
                        ok = False
                        break
            if not ok:
                errors.append(f"'{key}' alanı geçersiz (OD_mm, WT_mm, SMYS_MPa > 0 gerekli); atlandı.")
                sanitized.pop(key, None)

    if "d_hole_type" in sanitized and sanitized["d_hole_type"] not in ("ID", "OD"):
        errors.append("'d_hole_type' yalnızca 'ID' veya 'OD' olabilir; varsayılan kullanılacak.")
        sanitized.pop("d_hole_type", None)

    return sanitized, errors


def get_wt_options(nps, pipe_data_full):
    """Seçili NPS için et kalınlığı seçeneklerini döndürür."""
    if nps not in pipe_data_full:
        return []
    sorted_list = sorted(pipe_data_full[nps], key=lambda x: x[0])
    return [f"{wt:.2f} mm ({lbl})" for wt, lbl in sorted_list]


def parse_wt(selection):
    """Et kalınlığı seçim metninden sayısal değeri çıkarır."""
    try:
        return float(selection.split()[0])
    except (ValueError, IndexError, AttributeError):
        return 0.0


def show_engine_messages(messages):
    """Motor mesajlarını Streamlit UI'da gösterir."""
    for msg in messages:
        level = msg.get("level", "info")
        text = msg.get("text", "")
        if level == "warning":
            st.warning(f"⚠️ {text}")
        elif level == "error":
            st.error(f"❌ {text}")
        else:
            st.info(f"ℹ️ {text}")


def classify_comparison_line(line):
    """Normalize comparison text categories."""
    if any(token in line for token in ["✅", "Mukavemet OK", "Uyumlu."]):
        return "success"
    if any(token in line for token in ["⚠️", "Uyarısı", "kontrol edin"]):
        return "warning"
    if any(token in line for token in ["❌", "Uyumsuz"]):
        return "error"
    if "🔍" in line:
        return "title"
    if "---" in line:
        return "divider"
    return "info"


def render_trace_block(clause_trace=None, assumptions=None, title=None):
    """Render structured clause trace and repo notes."""
    trace_items = clause_trace or []
    assumption_items = assumptions or []
    if not trace_items and not assumption_items:
        return

    if title is None:
        title = t("card.trace_title", "Clause Trace ve Notlar")

    with st.expander(title):
        st.caption(t("ux3.trace_caption", "Standart maddeleri ASME B31.8'e atıftır; repo varsayımları muhafazakâr mühendislik yorumudur ve mühendis onayı gerektirir."))
        if trace_items:
            st.markdown("**Clause Trace**")
            for item in trace_items:
                trace_kind = (
                    t("ux3.trace_kind_clause", "Standart maddesi")
                    if item.get("type") == "clause"
                    else t("ux3.trace_kind_heuristic", "Repo varsayımı (standart değil)")
                )
                st.markdown(f"- `{trace_kind}` | `{item.get('ref', '-')}` | {item.get('note', '')}")

        if assumption_items:
            st.markdown(t("card.assumptions", "**Varsayımlar / Repo Notları**"))
            for note in assumption_items:
                st.markdown(f"- {note}")


def render_material_comparisons(comparisons):
    """Render material comparison lines with normalized statuses."""
    if not comparisons:
        return

    st.markdown(t("card.material_comparison_title", "#### Malzeme uyumluluk raporu"))
    for line in comparisons:
        line_type = classify_comparison_line(line)
        if line_type == "success":
            st.success(line)
        elif line_type == "warning":
            st.warning(line)
        elif line_type == "error":
            st.error(line)
        elif line_type == "title":
            st.markdown(f"**{line}**")
        elif line_type == "divider":
            st.divider()
        else:
            st.info(line)


def render_material_props(material_props):
    """Render fitting material property tables."""
    mp_data = material_props or {}
    if "Mech" in mp_data or "Desc" in mp_data or "Note" in mp_data:
        mp_data = {t("card.standard_props", "Standart özellikler"): mp_data}

    for mat_key, mp in mp_data.items():
        if isinstance(mp, dict) and ("Mech" in mp or "Desc" in mp):
            st.markdown(f"##### {mat_key} ({mp.get('Desc', '')})")
            c_m1, c_m2 = st.columns(2)
            with c_m1:
                st.markdown(t("card.mechanical", "*Mekanik*"))
                st.table(mp.get("Mech", {}))
            with c_m2:
                st.markdown(t("card.chemical", "*Kimyasal*"))
                st.table(mp.get("Chem", {}))


def render_recommendation_card(rec, index):
    """Render a single recommendation card with priority badge."""
    rec = localize_recommendation(rec)
    priority = rec.get("Priority", "")
    priority_badge = {
        "Mandatory": t("card.priority_mandatory", "🔴 Zorunlu"),
        "Primary": t("card.priority_primary", "🟡 Birincil"),
        "Recommended": t("card.priority_recommended", "🟢 Önerilen"),
        "Alternative": t("card.priority_alternative", "🔵 Alternatif"),
    }.get(priority, priority)

    with st.container(border=True):
        col_img, col_text = st.columns([1, 3])

        with col_img:
            img_path = rec.get("Img", "") or fitting_asset_path(rec.get("Type", ""))
            if img_path and os.path.exists(img_path):
                st.image(img_path, width="stretch")
                st.caption(t("ux15.rec_repr", "Teknik temsil (öneri): {name}", name=rec['Type']))

        with col_text:
            badge_html = f'<span style="font-size:0.8rem;opacity:0.8">{priority_badge}</span>'
            st.markdown(f"#### {index}. {rec['Type']}  {badge_html}", unsafe_allow_html=True)
            st.caption(t("ux2.dim_caption", "Önerilen boyut: {dims}", dims=rec.get("Dims", "-")))
            st.markdown(t("card.standard", "**Standart:** `{std}`", std=rec['Std']))
            st.info(rec['Desc'])
            render_trace_block(
                rec.get("ClauseTrace", []),
                rec.get("Assumptions", []),
                title=t("card.trace_title", "📜 Clause Trace / Notlar"),
            )

            if "DetailedData" in rec:
                with st.expander(t("card.details", "🔧 Detaylı teknik özellikler")):
                    d_data = rec["DetailedData"]
                    dims = d_data.get("Dimensions", {})
                    if dims:
                        st.markdown(t("card.dimensions", "**Boyutlar**"))
                        st.table(dims)

                    render_material_comparisons(d_data.get("Comparison", []))
                    render_material_props(d_data.get("MaterialProps", {}))


def build_logbook_restore_inputs(entry, defaults=None):
    """Build a raw_entry_inputs dict from a logbook run entry, preserving technical fields."""
    entry = entry if isinstance(entry, dict) else {}
    defaults = defaults if isinstance(defaults, dict) else {}
    factors = entry.get("design_factors") if isinstance(entry.get("design_factors"), dict) else {}
    ar = entry.get("analysis_result") if isinstance(entry.get("analysis_result"), dict) else {}

    def _pick(key, fallback=None):
        if key in entry and entry[key] is not None:
            return entry[key]
        if key in ar and ar[key] is not None:
            return ar[key]
        return defaults.get(key, fallback)

    out = {
        "design_temp": entry.get("design_temp", defaults.get("design_temp")),
        "op_type": _pick("op_type"),
        "P_val": entry.get("pressure", defaults.get("P_val")),
        "P_unit": entry.get("pressure_unit", defaults.get("P_unit")),
        "F": factors.get("F", defaults.get("F")),
        "E": factors.get("E", defaults.get("E")),
        "T_factor": factors.get("T", defaults.get("T_factor")),
        "CA_mm": entry.get("corrosion_allowance", defaults.get("CA_mm")),
        "run_data": entry.get("run_fitting_data"),
        "branch_data": entry.get("branch_fitting_data"),
    }
    for extra in ("branch_angle_deg", "mill_tol_percent", "thickness_basis"):
        val = _pick(extra)
        if val is not None:
            out[extra] = val
    return out
