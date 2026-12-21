"""
i18n katmanı testleri (sözlük yükleme, geri düşüş, formatlama, anahtar eşliği).
"""

import ast
import json
import os

import i18n

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_INPUTS_PATH = os.path.join(REPO_ROOT, "ui", "ui_inputs.py")
UI_RECOMMENDATIONS_PATH = os.path.join(REPO_ROOT, "ui", "ui_recommendations.py")


def _load_locale(lang):
    path = os.path.join(REPO_ROOT, "locales", f"{lang}.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _t_keys_used_in(path, prefix):
    """AST-parse `path` and return every t("<prefix>...") key referenced."""
    with open(path, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "t" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if first.value.startswith(prefix):
                        keys.add(first.value)
    return keys


def _input_keys_used_in_ui_inputs():
    """Parse ui/ui_inputs.py and return every t("inputs.*") key referenced."""
    return _t_keys_used_in(UI_INPUTS_PATH, "inputs.")


def _recs_keys_used_in_ui_recommendations():
    """Parse ui/ui_recommendations.py and return every t("recs.*") key referenced."""
    return _t_keys_used_in(UI_RECOMMENDATIONS_PATH, "recs.")


def test_supported_languages_and_default():
    assert i18n.DEFAULT_LANGUAGE == "tr"
    assert set(i18n.SUPPORTED_LANGUAGES) == {"tr", "en"}
    assert set(i18n.LANGUAGE_LABELS.keys()) == {"tr", "en"}


def test_tr_dictionary_loads_from_json():
    i18n.clear_cache()
    tr = i18n._load("tr")
    assert isinstance(tr, dict)
    assert tr, "tr.json yüklenemedi"
    assert "app.step1_header" in tr


def test_en_dictionary_differs_from_tr():
    i18n.clear_cache()
    tr = i18n._load("tr")
    en = i18n._load("en")
    assert en, "en.json yüklenemedi"
    assert en.get("app.step1_header") != tr.get("app.step1_header")
    assert "Step 1" in en["app.step1_header"]


def test_unknown_key_falls_back_to_key():
    assert i18n.t("bu.anahtar.yok") == "bu.anahtar.yok"
    assert i18n.t("bu.anahtar.yok", default="Varsayılan") == "Varsayılan"


def test_format_placeholder():
    out = i18n.t("update.installed", version="3.8.0")
    assert "3.8.0" in out


def test_clear_cache_reloads():
    i18n.clear_cache()
    assert i18n._load("en")
    i18n.clear_cache()
    assert i18n._load("en")


def test_inputs_keys_present_in_both_locales():
    keys = _input_keys_used_in_ui_inputs()
    assert keys, "ui/ui_inputs.py içinde t(\"inputs.*\") anahtarı bulunamadı"

    tr = _load_locale("tr")
    en = _load_locale("en")
    missing_tr = sorted(k for k in keys if k not in tr)
    missing_en = sorted(k for k in keys if k not in en)
    assert not missing_tr, f"tr.json içinde eksik anahtarlar: {missing_tr}"
    assert not missing_en, f"en.json içinde eksik anahtarlar: {missing_en}"


def test_representative_input_keys_differ_between_locales():
    tr = _load_locale("tr")
    en = _load_locale("en")

    representative = [
        "inputs.material_standard",
        "inputs.wt_label",
        "inputs.manual_label",
        "inputs.hot_tap_subheader",
        "inputs.run_smys_mpa",
        "inputs.pipe_section_title",
        "inputs.pressure",
    ]
    for k in representative:
        assert k in tr, f"Key {k} missing in tr.json"
        assert k in en, f"Key {k} missing in en.json"
        assert tr[k] != en[k], f"Key {k} should have different TR/EN values"


def test_recs_keys_present_in_both_locales():
    keys = _recs_keys_used_in_ui_recommendations()
    assert keys, 'ui/ui_recommendations.py içinde t("recs.*") anahtarı bulunamadı'

    tr = _load_locale("tr")
    en = _load_locale("en")
    missing_tr = sorted(k for k in keys if k not in tr)
    missing_en = sorted(k for k in keys if k not in en)
    assert not missing_tr, f"tr.json içinde eksik recs anahtarları: {missing_tr}"
    assert not missing_en, f"en.json içinde eksik recs anahtarları: {missing_en}"


# Legitimately language-neutral recs.* keys (e.g. pure emoji/token strings)
# whose TR/EN values are allowed to match; the "must differ" check is skipped.
_RECS_IDENTICAL_OK = frozenset()


def test_representative_recs_keys_differ_between_locales():
    tr = _load_locale("tr")
    en = _load_locale("en")

    representative = [
        "recs.btn_step1",
        "recs.h_dm_analysis",
        "recs.warn_critical_combo",
    ]
    for k in representative:
        assert k in tr, f"Key {k} missing in tr.json"
        assert k in en, f"Key {k} missing in en.json"
        if k in _RECS_IDENTICAL_OK:
            continue
        assert tr[k] != en[k], f"Key {k} should have different TR/EN values"


def test_b7_b10_analysis_and_thickness_basis_keys_present_and_translated():
    tr = _load_locale("tr")
    en = _load_locale("en")
    assert set(tr.keys()) == set(en.keys())
    required = [
        "inputs.thickness_basis_help",
        "analysis.overall_fail",
        "analysis.conditional_angle",
        "analysis.status_overall_fail",
        "analysis.hot_tap_pressure_ratio",
        "analysis.split_tee_title",
        "analysis.split_tee_thickness_fail",
        "analysis.split_tee_hoop_fail",
    ]
    for k in required:
        assert k in tr and k in en
        assert tr[k] != en[k]
    assert "nominal" in en["inputs.thickness_basis_help"]
    assert "minimum" in en["inputs.thickness_basis_help"]
