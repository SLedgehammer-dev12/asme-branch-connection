"""
Döngü 3/5 QA — diagram i18n (diagram.* key parity).

Saf ve hızlı; Streamlit runtime yoktur. `ui/ui_diagram.py` ve `ui/ui_diagram_3d.py`
içindeki `t("diagram.*")` anahtarlarını AST ile çıkarır ve her iki locale JSON'unda
(tr/en) da var olduğunu doğrular. Ayrıca koddaki anahtar kümesinin locale'deki
diagram.* kümesiyle birebir eşleşmesini garanti eder.
"""

import ast
import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIAGRAM_SOURCES = (
    os.path.join(REPO_ROOT, "ui", "ui_diagram.py"),
    os.path.join(REPO_ROOT, "ui", "ui_diagram_3d.py"),
)


def _load_locale(lang):
    path = os.path.join(REPO_ROOT, "locales", f"{lang}.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _t_keys_used(path):
    """AST-parse one diagram source and return every t("diagram.*") key referenced."""
    with open(path, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "t" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if first.value.startswith("diagram."):
                        keys.add(first.value)
    return keys


def _diagram_keys_used():
    keys = set()
    for path in DIAGRAM_SOURCES:
        keys |= _t_keys_used(path)
    return keys


# --- 1. diagram.* key parity (AST vs. both locales) ---


def test_diagram_keys_ast_parsed_non_empty():
    keys = _diagram_keys_used()
    assert keys, 'ui/ui_diagram.py + ui/ui_diagram_3d.py içinde t("diagram.*") anahtarı bulunamadı'


def test_diagram_keys_present_in_both_locales():
    keys = _diagram_keys_used()
    tr = _load_locale("tr")
    en = _load_locale("en")
    missing_tr = sorted(k for k in keys if k not in tr)
    missing_en = sorted(k for k in keys if k not in en)
    assert not missing_tr, f"tr.json içinde eksik diagram anahtarları: {missing_tr}"
    assert not missing_en, f"en.json içinde eksik diagram anahtarları: {missing_en}"


def test_diagram_locale_key_sets_match_code():
    # Koddaki diagram.* kullanımı ile locale'deki diagram.* anahtarları birebir aynı olmalı.
    code_keys = _diagram_keys_used()
    tr = set(k for k in _load_locale("tr") if k.startswith("diagram."))
    en = set(k for k in _load_locale("en") if k.startswith("diagram."))
    assert code_keys == tr, f"Koddaki diagram.* anahtarları tr.json ile eşleşmiyor: {code_keys ^ tr}"
    assert code_keys == en, f"Koddaki diagram.* anahtarları en.json ile eşleşmiyor: {code_keys ^ en}"


def test_both_diagram_sources_contribute_keys():
    k2d = _t_keys_used(DIAGRAM_SOURCES[0])
    k3d = _t_keys_used(DIAGRAM_SOURCES[1])
    assert k2d, "ui/ui_diagram.py hiç t(\"diagram.*\") anahtarı kullanmıyor"
    assert k3d, "ui/ui_diagram_3d.py hiç t(\"diagram.*\") anahtarı kullanmıyor"


# --- 2. Boş çeviri guard'ı (her iki dilde değer dolu olmalı) ---


def test_diagram_values_non_empty_in_both_locales():
    keys = _diagram_keys_used()
    tr = _load_locale("tr")
    en = _load_locale("en")
    empty_tr = [k for k in keys if not str(tr.get(k, "")).strip()]
    empty_en = [k for k in keys if not str(en.get(k, "")).strip()]
    assert not empty_tr, f"tr.json içinde boş diagram değerleri: {empty_tr}"
    assert not empty_en, f"en.json içinde boş diagram değerleri: {empty_en}"
