"""
Döngü 3C-2b-2b QA — decision matrix i18n (dm.* key parity, bilingual dict
structural parity, EN quality guard).

Saf ve hızlı; Streamlit runtime yoktur. `ui/ui_decision_matrix.py` içindeki
`t("dm.*")` anahtarlarını AST ile çıkarır, her iki locale JSON'unda da var
olduğunu doğrular ve ASME_CLAUSE_REFERENCES / FITTING_CHARACTERISTICS TR-EN
sözlüklerinin yapısal eşliğini garanti eder. EN kalite kontrolü, EN metinlerin
Türkçe özel karakter içermediğini doğrular (ihlal bulunursa test başarısız olur;
düzeltme locale/prodüksiyon tarafında yapılır, burada raporlanır).
"""

import ast
import json
import os

from ui.ui_decision_matrix import (
    ASME_CLAUSE_REFERENCES,
    ASME_CLAUSE_REFERENCES_EN,
    FITTING_CHARACTERISTICS,
    FITTING_CHARACTERISTICS_EN,
    format_clause_reference,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DM_PATH = os.path.join(REPO_ROOT, "ui", "ui_decision_matrix.py")

_TR_CHARS = set("çğıöşüÇĞİÖŞÜ")


def _load_locale(lang):
    path = os.path.join(REPO_ROOT, "locales", f"{lang}.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _t_keys_used_in_dm():
    """AST-parse ui/ui_decision_matrix.py and return every t("dm.*") key referenced."""
    with open(UI_DM_PATH, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "t" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if first.value.startswith("dm."):
                        keys.add(first.value)
    return keys


def _iter_en_clause_texts():
    for clause_id, entry in ASME_CLAUSE_REFERENCES_EN.items():
        yield f"clause title {clause_id}", entry["title"]
        yield f"clause description {clause_id}", entry["description"]


def _iter_en_fitting_texts():
    for fitting, entry in FITTING_CHARACTERISTICS_EN.items():
        for i, adv in enumerate(entry["advantages"]):
            yield f"{fitting} advantage[{i}]", adv
        for i, dis in enumerate(entry["disadvantages"]):
            yield f"{fitting} disadvantage[{i}]", dis


# --- 1. dm.* key parity (AST vs. both locales) ---


def test_dm_keys_ast_parsed_non_empty():
    keys = _t_keys_used_in_dm()
    assert keys, 'ui/ui_decision_matrix.py içinde t("dm.*") anahtarı bulunamadı'


def test_dm_keys_present_in_both_locales():
    keys = _t_keys_used_in_dm()
    tr = _load_locale("tr")
    en = _load_locale("en")
    missing_tr = sorted(k for k in keys if k not in tr)
    missing_en = sorted(k for k in keys if k not in en)
    assert not missing_tr, f"tr.json içinde eksik dm anahtarları: {missing_tr}"
    assert not missing_en, f"en.json içinde eksik dm anahtarları: {missing_en}"


def test_dm_locale_key_sets_have_same_dm_prefixes():
    # Locale'deki dm.* anahtarları ile koddaki kullanım birebir aynı olmalı.
    code_keys = _t_keys_used_in_dm()
    tr = set(k for k in _load_locale("tr") if k.startswith("dm."))
    en = set(k for k in _load_locale("en") if k.startswith("dm."))
    assert code_keys == tr, f"Koddaki dm.* anahtarları tr.json ile eşleşmiyor: {code_keys ^ tr}"
    assert code_keys == en, f"Koddaki dm.* anahtarları en.json ile eşleşmiyor: {code_keys ^ en}"


# --- 2. Structural parity of bilingual dicts ---


def test_clause_reference_key_sets_match():
    assert set(ASME_CLAUSE_REFERENCES) == set(ASME_CLAUSE_REFERENCES_EN)


def test_clause_reference_en_structure_matches_tr():
    for clause_id, tr in ASME_CLAUSE_REFERENCES.items():
        en = ASME_CLAUSE_REFERENCES_EN[clause_id]
        assert en["title"], f"{clause_id} EN title boş"
        assert en["description"], f"{clause_id} EN description boş"
        assert en["requirements"], f"{clause_id} EN requirements boş"
        assert len(en["requirements"]) == len(tr["requirements"]), (
            f"{clause_id} TR/EN requirements uzunlukları farklı"
        )


def test_fitting_characteristics_key_sets_match():
    assert set(FITTING_CHARACTERISTICS) == set(FITTING_CHARACTERISTICS_EN)


def test_fitting_characteristics_en_structure_matches_tr():
    for fitting, tr in FITTING_CHARACTERISTICS.items():
        en = FITTING_CHARACTERISTICS_EN[fitting]
        assert en["advantages"], f"{fitting} EN advantages boş"
        assert en["disadvantages"], f"{fitting} EN disadvantages boş"
        assert len(en["advantages"]) == len(tr["advantages"]), (
            f"{fitting} TR/EN advantages uzunlukları farklı"
        )
        assert len(en["disadvantages"]) == len(tr["disadvantages"]), (
            f"{fitting} TR/EN disadvantages uzunlukları farklı"
        )
        for field in ("fabrication", "installation", "stress_suitable", "d_ratio_suitable"):
            assert en[field], f"{fitting} EN {field} boş"


# --- 3. EN quality guard (Turkish-specific characters) ---


def _turkish_chars(text):
    return [c for c in text if c in _TR_CHARS]


def test_en_clause_texts_have_no_turkish_chars():
    violations = [
        (label, text, _turkish_chars(text))
        for label, text in _iter_en_clause_texts()
        if _turkish_chars(text)
    ]
    assert not violations, f"EN kloz metinlerinde Türkçe karakter bulundu: {violations}"


def test_en_fitting_texts_have_no_turkish_chars():
    violations = [
        (label, text, _turkish_chars(text))
        for label, text in _iter_en_fitting_texts()
        if _turkish_chars(text)
    ]
    assert not violations, f"EN fitting metinlerinde Türkçe karakter bulundu: {violations}"


# --- 4. format_clause_reference default-language (TR) sanity ---


def test_format_clause_reference_returns_tr_by_default():
    ref = format_clause_reference("831.4.2(h)")
    assert isinstance(ref, dict)
    tr_entry = ASME_CLAUSE_REFERENCES["831.4.2(h)"]
    assert ref["title"] == tr_entry["title"]
    assert ref["description"] == tr_entry["description"]
    assert ref["requirements"] == tr_entry["requirements"]
