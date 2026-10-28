"""
ux15.* i18n parity (hot-tap Shell extension + fitting technical-representation keys).

Saf ve hızlı; Streamlit runtime yoktur. `ui/ui_analysis.py` ve `ui/ui_utils.py`
içindeki `t("ux15.*")` anahtarlarını AST ile çıkarır ve her iki locale JSON'unda
(tr/en) var olduğunu doğrular. Ayrıca koddaki anahtar kümesinin locale'deki ux15.*
kümesiyle birebir eşleşmesini ve değerlerin boş olmadığını garanti eder.
"""

import ast
import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UX15_SOURCES = (
    os.path.join(REPO_ROOT, "ui", "ui_analysis.py"),
    os.path.join(REPO_ROOT, "ui", "ui_utils.py"),
)


def _load_locale(lang):
    path = os.path.join(REPO_ROOT, "locales", f"{lang}.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _t_keys_used(path):
    """AST-parse one source and return every t("ux15.*") key referenced."""
    with open(path, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "t" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if first.value.startswith("ux15."):
                        keys.add(first.value)
    return keys


def _ux15_keys_used():
    keys = set()
    for path in UX15_SOURCES:
        keys |= _t_keys_used(path)
    return keys


def test_ux15_keys_ast_parsed_non_empty():
    keys = _ux15_keys_used()
    assert keys, 'ui/ui_analysis.py + ui/ui_utils.py içinde t("ux15.*") anahtarı bulunamadı'


def test_ux15_keys_present_in_both_locales():
    keys = _ux15_keys_used()
    tr = _load_locale("tr")
    en = _load_locale("en")
    missing_tr = sorted(k for k in keys if k not in tr)
    missing_en = sorted(k for k in keys if k not in en)
    assert not missing_tr, f"tr.json içinde eksik ux15 anahtarları: {missing_tr}"
    assert not missing_en, f"en.json içinde eksik ux15 anahtarları: {missing_en}"


def test_ux15_locale_key_sets_match_code():
    # Koddaki ux15.* kullanımı ile locale'deki ux15.* anahtarları birebir aynı olmalı.
    code_keys = _ux15_keys_used()
    tr = set(k for k in _load_locale("tr") if k.startswith("ux15."))
    en = set(k for k in _load_locale("en") if k.startswith("ux15."))
    assert code_keys == tr, f"Koddaki ux15.* anahtarları tr.json ile eşleşmiyor: {code_keys ^ tr}"
    assert code_keys == en, f"Koddaki ux15.* anahtarları en.json ile eşleşmiyor: {code_keys ^ en}"


def test_both_ux15_sources_contribute_keys():
    k_analysis = _t_keys_used(UX15_SOURCES[0])
    k_utils = _t_keys_used(UX15_SOURCES[1])
    assert k_analysis, 'ui/ui_analysis.py hiç t("ux15.*") anahtarı kullanmıyor'
    assert k_utils, 'ui/ui_utils.py hiç t("ux15.*") anahtarı kullanmıyor'


def test_ux15_values_non_empty_in_both_locales():
    keys = _ux15_keys_used()
    tr = _load_locale("tr")
    en = _load_locale("en")
    empty_tr = [k for k in keys if not str(tr.get(k, "")).strip()]
    empty_en = [k for k in keys if not str(en.get(k, "")).strip()]
    assert not empty_tr, f"tr.json içinde boş ux15 değerleri: {empty_tr}"
    assert not empty_en, f"en.json içinde boş ux15 değerleri: {empty_en}"
