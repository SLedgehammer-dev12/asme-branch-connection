"""
İnteraktif Karar Matrisi Görselleştirilmesi - ASME B31.8 Pipeline Designer V3.1
"""

import plotly.graph_objects as go
from engine import DECISION_MATRIX_RULES
from i18n import get_language, t


# ASME B31.8-2025 Para 831.4 kloz referansları (numara + kısa mühendislik yorumu).
# NOT: Standart metni kopyalanmaz; başlıklar kısa repo yorumudur ve lisanslı kopya ile doğrulanmalıdır.
ASME_CLAUSE_REFERENCES = {
    "831.4.1": {
        "title": "Kaynaklı Branş Bağlantılarının Takviyesi (Alan Telafisi)",
        "description": "Branş bağlantısı krep bölgesinde gerekli takviye alanı kuralı; alan telafisi yönteminin çekirdeği.",
        "requirements": [
            "(b) Gerekli takviye: mevcut metal alanı ≥ gerekli alan (Appendix F Fig. F-2.1.5-1 ile birlikte)",
            "(c) Gerekli alan A_R = d × t; d = bitmiş açıklığın koşu eksenine paralel uzunluğu ile branşman iç çapından büyük olanı",
            "(d) Mevcut alan = ana hat fazlalığı + branşman fazlalığı + ilave takviye metali (kaynak dahil)",
            "(e) Takviye bölgesi: uzunluk her iki yanda d; genişlik ana hat nominal cidarının 2.5 katı, en fazla branşman nominal cidarının 2.5 katı",
            "(l) β < 85°: bağlantı açı azaldıkça zayıflar; bireysel mühendislik çalışması ve yeterli ilave takviye gerekir",
        ],
    },
    "831.4.2(a)": {
        "title": "Dövme Çelik Tee / Tam Manşon Zorunlu (Lokal Ped Yasaktır)",
        "description": "Stres > %50 ve d/D > 0.50: Düzgün profilli dövme çelik tee tercih edilir; mevcut hatta veya tee uygulanamadığında tam kuşatma manşon zorunludur. Ped, kısmi eyer veya diğer lokal takviyeler KESİNLİKLE YASAKTIR.",
        "requirements": [
            "Düzgün profilli dövme çelik tee (ASME B16.9) tercih edilir",
            "Tee uygulanamıyorsa veya canlı hatta tam kuşatma manşon (complete encirclement) zorunludur",
            "Ped, eyer veya diğer lokal takviye elemanları KESİNLİKLE KULLANILAMAZ",
        ],
    },
    "831.4.2(b)": {
        "title": "Dövme Çelik Tee / Tam Kuşatma / Ped / Eyer (Stres > %50, d/D %25-%50)",
        "description": "Stres > %50 ve d/D %25-%50: Düzgün profilli dövme tee tercih edilir; alternatif olarak tam manşon, eyer veya ped kullanılabilir.",
        "requirements": [
            "Dövme çelik tee tercih edilir",
            "Alternatif olarak tam kuşatma, ped veya eyer kullanılabilir",
            "Ped/eyer sürekli kaynak ile ana hatta bağlanmalıdır",
        ],
    },
    "831.4.2(c)": {
        "title": "Tam Kuşatma / Ped / Eyer / Weldolet (Stres > %50, d/D <= %25)",
        "description": "Stres > %50 ve d/D <= %25: Takviye elemanı tam kuşatma, ped, eyer veya weldolet olabilir; kaynak bacak sınırları uygulanır.",
        "requirements": [
            "Tam kuşatma, ped, eyer veya weldolet kullanılabilir",
            "Takviye elemanı kalınlığı ana hat kalınlığının 1.5 katını aşmamalıdır",
            "Kaynak detayları Appendix I ile uyumlu olmalıdır",
        ],
    },
    "831.4.2(d)": {
        "title": "Küçük Çaplı Branşlar (Takviye Hesabı Gerekmez)",
        "description": "NPS 2 (DN 50) ve daha küçük branş açıklıklarında alan telafisi hesabı gerekmez.",
        "requirements": [
            "Vibrasyon ve diğer yükler için yine de uygun takviye sağlanmalıdır",
            "Bu muafiyet yalnızca boyut koşuluna bağlıdır",
        ],
    },
    "831.4.2(e)": {
        "title": "Kaynak Detayları (Ana Hat / Branşman / Takviye)",
        "description": "Ana hat, branşman ve takviye elemanını birleştiren tüm kaynakların detay gereksinimleri.",
        "requirements": [
            "Kaynak detayları Mandatory Appendix I figürlerine uygun olmalı",
            "Kaynak prosedürü (WPS/PQR) kalifiye olmalı",
        ],
    },
    "831.4.2(f)": {
        "title": "Bitmiş Açıklığın İç Kenarları",
        "description": "Bitmiş açıklığın iç kenarlarının pah/bitirme gereksinimleri.",
        "requirements": [
            "İç kenarlar uygun şekilde pahlanmalı/bitirilmelidir",
        ],
    },
    "831.4.2(g)": {
        "title": "Takviyenin Zorunlu Olmadığı Durumlar",
        "description": "Belirli koşullar sağlandığında açıklık takviyesi zorunlu değildir.",
        "requirements": [
            "Koşullar tasarım gereksinimleri ile birlikte değerlendirilmelidir",
        ],
    },
    "831.4.2(h)": {
        "title": "Takviye Yarım Çevreyi Aştığında (Tam Kuşatma / Tee Zorunlu)",
        "description": "Takviye elemanı gerekiyorsa ve ana boru çevresinin yarısından fazlasını sarıyorsa tam kuşatma veya dövme tee zorunludur.",
        "requirements": [
            "Takviye elemanı ana boru çevresinin yarısından fazlasını sarıyorsa tam kuşatma manşon zorunludur",
            "Alternatif olarak düzgün profilli dövme çelik tee kullanılabilir",
        ],
    },
    "831.4.2(i)": {
        "title": "Herhangi Bir Takviye Tipi (831.4.1'e Uygun)",
        "description": "831.4.1 tasarım gereksinimlerini karşılayan herhangi bir takviye tipi kullanılabilir.",
        "requirements": [
            "Alan telafisi ve kaynak detay koşulları sağlanmalı",
        ],
    },
    "831.4.2(j)": {
        "title": "Hot Tap / Plugging Tee Tipi Fittings",
        "description": "Hot tap veya plugging fittings için tee tipi konfigürasyon ve uç kaynak tasarımı özel gereksinimleri.",
        "requirements": [
            "Basınçlı hot tap tee manşonu uç fillet kaynağı Fig. I-1.1-4 ile boyutlandırılır",
            "Uç yüz kalınlığı ve pah koşulları sağlanmalı",
        ],
    },
    "831.4.2(k)": {
        "title": "MSS SP-97 Fittings — Koşu Borusunun Yarısına Kadar",
        "description": "MSS SP-97 integral takviyeli fittings, koşu borusunun yarısına kadar (d/D ≤ 0.5) kullanılabilir.",
        "requirements": [
            "d/D > 0.5 durumunda muafiyet otomatik uygulanmaz; ek mühendislik değerlendirmesi gerekir",
            "Üretici kalifikasyonu sağlanmalı",
        ],
    },
}

# English counterpart of ASME_CLAUSE_REFERENCES (same keys, same structure).
ASME_CLAUSE_REFERENCES_EN = {
    "831.4.1": {
        "title": "Reinforcement of Welded Branch Connections (Area Replacement)",
        "description": "Required reinforcement area rule at the branch connection crotch region; the core of the area replacement method.",
        "requirements": [
            "(b) Required reinforcement: available metal area ≥ required area (together with Appendix F Fig. F-2.1.5-1)",
            "(c) Required area A_R = d × t; d = the greater of the finished opening length parallel to the run axis and the branch inside diameter",
            "(d) Available area = run excess + branch excess + added reinforcement metal (including weld)",
            "(e) Reinforcement zone: length d on each side; width 2.5 times the run nominal wall, at most 2.5 times the branch nominal wall",
            "(l) β < 85°: the connection weakens as the angle decreases; individual engineering study and sufficient added reinforcement required",
        ],
    },
    "831.4.2(a)": {
        "title": "Forged Steel Tee / Full Sleeve Mandatory (Local Pad Prohibited)",
        "description": "Stress > 50% and d/D > 0.50: Smooth-profile forged steel tee preferred; when a tee cannot be applied to the existing line, a full encirclement sleeve is mandatory. Pad, partial saddle, or other local reinforcements are STRICTLY PROHIBITED.",
        "requirements": [
            "Smooth-profile forged steel tee (ASME B16.9) preferred",
            "If tee cannot be applied or on live line, full encirclement sleeve (complete encirclement) is mandatory",
            "Pad, saddle, or other local reinforcement elements MUST NOT be used",
        ],
    },
    "831.4.2(b)": {
        "title": "Forged Steel Tee / Full Encirclement / Pad / Saddle (Stress > 50%, d/D 25%-50%)",
        "description": "Stress > 50% and d/D 25%-50%: Smooth-profile forged tee preferred; alternatively full sleeve, saddle, or pad may be used.",
        "requirements": [
            "Forged steel tee preferred",
            "Alternatively full encirclement, pad, or saddle may be used",
            "Pad/saddle must be attached to the run with continuous weld",
        ],
    },
    "831.4.2(c)": {
        "title": "Full Encirclement / Pad / Saddle / Weldolet (Stress > 50%, d/D <= 25%)",
        "description": "Stress > 50% and d/D <= 25%: Reinforcement may be full encirclement, pad, saddle, or weldolet; weld leg limits apply.",
        "requirements": [
            "Full encirclement, pad, saddle, or weldolet may be used",
            "Reinforcement thickness must not exceed 1.5 times the run thickness",
            "Weld details must comply with Appendix I",
        ],
    },
    "831.4.2(d)": {
        "title": "Small-Diameter Branches (No Reinforcement Calculation Required)",
        "description": "Area replacement calculation is not required for branch openings NPS 2 (DN 50) and smaller.",
        "requirements": [
            "Adequate reinforcement must still be provided for vibration and other loads",
            "This exemption depends only on the size condition",
        ],
    },
    "831.4.2(e)": {
        "title": "Weld Details (Run / Branch / Reinforcement)",
        "description": "Detail requirements for all welds joining run, branch, and reinforcement.",
        "requirements": [
            "Weld details must conform to Mandatory Appendix I figures",
            "Weld procedure (WPS/PQR) must be qualified",
        ],
    },
    "831.4.2(f)": {
        "title": "Inner Edges of the Finished Opening",
        "description": "Chamfer/finish requirements for the inner edges of the finished opening.",
        "requirements": [
            "Inner edges must be suitably chamfered/finished",
        ],
    },
    "831.4.2(g)": {
        "title": "Conditions Where Reinforcement Is Not Required",
        "description": "Opening reinforcement is not required when certain conditions are met.",
        "requirements": [
            "Conditions must be evaluated together with design requirements",
        ],
    },
    "831.4.2(h)": {
        "title": "When Reinforcement Exceeds Half the Circumference (Full Encirclement / Tee Mandatory)",
        "description": "If reinforcement is required and wraps more than half the run circumference, full encirclement or forged tee is mandatory.",
        "requirements": [
            "If reinforcement wraps more than half the run circumference, full encirclement sleeve is mandatory",
            "Alternatively a smooth-profile forged steel tee may be used",
        ],
    },
    "831.4.2(i)": {
        "title": "Any Reinforcement Type (Compliant with 831.4.1)",
        "description": "Any reinforcement type meeting the 831.4.1 design requirements may be used.",
        "requirements": [
            "Area replacement and weld detail conditions must be met",
        ],
    },
    "831.4.2(j)": {
        "title": "Hot Tap / Plugging Tee-Type Fittings",
        "description": "Special requirements for tee-type configuration and end weld design for hot tap or plugging fittings.",
        "requirements": [
            "Pressure-containing hot tap tee sleeve end fillet weld is sized per Fig. I-1.1-4",
            "End face thickness and chamfer conditions must be met",
        ],
    },
    "831.4.2(k)": {
        "title": "MSS SP-97 Fittings — Up to Half the Run Pipe",
        "description": "MSS SP-97 integral reinforced fittings may be used up to half the run pipe (d/D ≤ 0.5).",
        "requirements": [
            "When d/D > 0.5 the exemption is not automatic; additional engineering evaluation required",
            "Manufacturer qualification must be provided",
        ],
    },
}

# Fitting tipi özellikleri
FITTING_CHARACTERISTICS = {
    "WELDOLET / PAD / SADDLE": {
        "cost": "$$",
        "fabrication": "Orta",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Düşük maliyet",
            "Kompakt tasarım",
            "Küçük ve orta branşmanlar için uygun",
        ],
        "disadvantages": [
            "Yüksek stres + büyük branşman için uygun değil",
            "Kaynak kalitesi önemli",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ 50%",
    },
    "WELDING TEE / PAD / SADDLE / WELDOLET": {
        "cost": "$$$",
        "fabrication": "Orta",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Yüksek stres'te güvenilir",
            "Esnek seçenek",
            "Malzeme uyumluluğu iyi",
        ],
        "disadvantages": [
            "Orta maliyet",
            "Büyük branşman için uygun olmayabilir",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ 50%",
    },
    "FACTORY WELDING TEE (B16.9)": {
        "cost": "$$$$",
        "fabrication": "Fabrika ürünü",
        "installation": "Kaynak gerekli",
        "advantages": [
            "En yüksek kalite güvencesi",
            "Büyük branşmanlar için ideal",
            "Yüksek stres'te zorunlu",
        ],
        "disadvantages": [
            "En yüksek maliyet",
            "Tedarik süresi uzun",
            "Sınırlı boyut seçeneği",
        ],
        "stress_suitable": "> 50%",
        "d_ratio_suitable": "> 50%",
    },
    "FULL ENCIRCLEMENT SLEEVE/TEE": {
        "cost": "$$$",
        "fabrication": "Kaynak edilmiş",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Maksimum dayanım",
            "Her koşulda güvenli",
            "Hot Tap için ideal",
        ],
        "disadvantages": [
            "Yüksek maliyet",
            "Karmaşık tasarım",
            "İnstallasyon özel dikkat gerektirir",
        ],
        "stress_suitable": "Tüm aralık",
        "d_ratio_suitable": "Tüm aralık",
    },
    "FABRICATED BRANCH / OLET / TEE": {
        "cost": "$",
        "fabrication": "Düşük / Orta",
        "installation": "Kaynak minimal",
        "advantages": [
            "En düşük maliyet",
            "Basit tasarım",
            "Düşük stres'te uygundur",
        ],
        "disadvantages": [
            "Yüksek stres'te uygun değil",
            "Dayanım sınırlı",
        ],
        "stress_suitable": "≤ 20%",
        "d_ratio_suitable": "Tüm aralık",
    },
    "FULL ENCIRCLEMENT SPLIT TEE": {
        "cost": "$$$$",
        "fabrication": "Fabrika / Kaynak",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Tam çevresel takviye ile maksimum dayanım",
            "Canlı hat (Hot Tap) operasyonlarına uygun",
            "Yüksek stres ve büyük branşmanlarda güvenli",
        ],
        "disadvantages": [
            "Yüksek malzeme ve işçilik maliyeti",
            "Çevresel ve boyuna kaynak NDT kontrolü gerektirir",
        ],
        "stress_suitable": "> 50%",
        "d_ratio_suitable": "> 50%",
    },
    "WELDOLET / PAD / FABRICATED BRANCH": {
        "cost": "$$",
        "fabrication": "Düşük / Orta",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Ekonomik ve esnek seçenek",
            "Küçük çaplı branşmanlarda hızlı uygulama",
            "Orta stres seviyesinde yeterli dayanım",
        ],
        "disadvantages": [
            "Yüksek stres + büyük çapta yetersiz kalabilir",
            "Kaynak ve NDT kalitesi kritiktir",
        ],
        "stress_suitable": "20–50%",
        "d_ratio_suitable": "≤ 25%",
    },
    "WELDING TEE / PAD / WELDOLET": {
        "cost": "$$$",
        "fabrication": "Orta",
        "installation": "Kaynak gerekli",
        "advantages": [
            "Orta stres ve orta çapta dengeli performans",
            "Farklı tedarik alternatifleri sunar",
            "ASME B31.8 Table 831.4.2-1 ile uyumlu",
        ],
        "disadvantages": [
            "d/D > %50 olduğunda ilave değerlendirme gerekir",
            "Pad uygulamasında çift kaynak kontrolü gerekir",
        ],
        "stress_suitable": "20–50%",
        "d_ratio_suitable": "25–50%",
    },
    "SOCKOLET (MSS SP-97, ≤ NPS 2)": {
        "cost": "$$",
        "fabrication": "Fabrika ürünü",
        "installation": "Soket kaynak",
        "advantages": [
            "Entegre takviyeli MSS SP-97 gövde",
            "Küçük çaplarda (≤ NPS 2) kompakt ve güvenilir",
            "Hızlı hizalama ve montaj",
        ],
        "disadvantages": [
            "Yalnızca ≤ NPS 2 çap aralığıyla sınırlı",
            "Titresim ve yorulma altında soket kökü hassastır",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ NPS 2",
    },
}

# English counterpart of FITTING_CHARACTERISTICS (same keys, translated values).
# cost and numeric threshold tokens (≤ 50%, > 50%, ≤ 20%) are kept unchanged.
FITTING_CHARACTERISTICS_EN = {
    "WELDOLET / PAD / SADDLE": {
        "cost": "$$",
        "fabrication": "Medium",
        "installation": "Welding required",
        "advantages": [
            "Low cost",
            "Compact design",
            "Suitable for small and medium branches",
        ],
        "disadvantages": [
            "Not suitable for high stress + large branch",
            "Weld quality important",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ 50%",
    },
    "WELDING TEE / PAD / SADDLE / WELDOLET": {
        "cost": "$$$",
        "fabrication": "Medium",
        "installation": "Welding required",
        "advantages": [
            "Reliable at high stress",
            "Flexible option",
            "Good material compatibility",
        ],
        "disadvantages": [
            "Medium cost",
            "May not be suitable for large branch",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ 50%",
    },
    "FACTORY WELDING TEE (B16.9)": {
        "cost": "$$$$",
        "fabrication": "Factory product",
        "installation": "Welding required",
        "advantages": [
            "Highest quality assurance",
            "Ideal for large branches",
            "Mandatory at high stress",
        ],
        "disadvantages": [
            "Highest cost",
            "Long lead time",
            "Limited size options",
        ],
        "stress_suitable": "> 50%",
        "d_ratio_suitable": "> 50%",
    },
    "FULL ENCIRCLEMENT SLEEVE/TEE": {
        "cost": "$$$",
        "fabrication": "Welded",
        "installation": "Welding required",
        "advantages": [
            "Maximum strength",
            "Safe under all conditions",
            "Ideal for Hot Tap",
        ],
        "disadvantages": [
            "High cost",
            "Complex design",
            "Installation requires special care",
        ],
        "stress_suitable": "All range",
        "d_ratio_suitable": "All range",
    },
    "FABRICATED BRANCH / OLET / TEE": {
        "cost": "$",
        "fabrication": "Low / Medium",
        "installation": "Minimal welding",
        "advantages": [
            "Lowest cost",
            "Simple design",
            "Suitable at low stress",
        ],
        "disadvantages": [
            "Not suitable at high stress",
            "Limited strength",
        ],
        "stress_suitable": "≤ 20%",
        "d_ratio_suitable": "All range",
    },
    "FULL ENCIRCLEMENT SPLIT TEE": {
        "cost": "$$$$",
        "fabrication": "Factory / Welded",
        "installation": "Welding required",
        "advantages": [
            "Maximum strength with full encirclement",
            "Suitable for live Hot Tap operations",
            "Safe for high stress and large branches",
        ],
        "disadvantages": [
            "High material and labor cost",
            "Requires circumferential and longitudinal weld NDT",
        ],
        "stress_suitable": "> 50%",
        "d_ratio_suitable": "> 50%",
    },
    "WELDOLET / PAD / FABRICATED BRANCH": {
        "cost": "$$",
        "fabrication": "Low / Medium",
        "installation": "Welding required",
        "advantages": [
            "Cost-effective and flexible option",
            "Fast installation for small branches",
            "Adequate strength at moderate stress",
        ],
        "disadvantages": [
            "Not suitable for high stress + large branch",
            "Weld and NDT quality are critical",
        ],
        "stress_suitable": "20–50%",
        "d_ratio_suitable": "≤ 25%",
    },
    "WELDING TEE / PAD / WELDOLET": {
        "cost": "$$$",
        "fabrication": "Medium",
        "installation": "Welding required",
        "advantages": [
            "Balanced performance at moderate stress and size",
            "Multiple procurement options",
            "Compliant with ASME B31.8 Table 831.4.2-1",
        ],
        "disadvantages": [
            "Additional evaluation required when d/D > 50%",
            "Dual-weld inspection required for pads",
        ],
        "stress_suitable": "20–50%",
        "d_ratio_suitable": "25–50%",
    },
    "SOCKOLET (MSS SP-97, ≤ NPS 2)": {
        "cost": "$$",
        "fabrication": "Factory product",
        "installation": "Socket weld",
        "advantages": [
            "Integrally reinforced MSS SP-97 body",
            "Compact and reliable for small bores (≤ NPS 2)",
            "Fast fit-up and alignment",
        ],
        "disadvantages": [
            "Limited to ≤ NPS 2 branch sizes",
            "Socket weld root is sensitive to vibration/fatigue",
        ],
        "stress_suitable": "≤ 50%",
        "d_ratio_suitable": "≤ NPS 2",
    },
}

# Parallel dict self-check: TR/EN key sets must stay in sync.
assert set(ASME_CLAUSE_REFERENCES) == set(ASME_CLAUSE_REFERENCES_EN), (
    "ASME_CLAUSE_REFERENCES TR/EN key mismatch"
)
assert set(FITTING_CHARACTERISTICS) == set(FITTING_CHARACTERISTICS_EN), (
    "FITTING_CHARACTERISTICS TR/EN key mismatch"
)


def _clause_references():
    """Aktif dile göre kloz referans sözlüğünü döndür."""
    if get_language() == "en":
        return ASME_CLAUSE_REFERENCES_EN
    return ASME_CLAUSE_REFERENCES


def _fitting_characteristics():
    """Aktif dile göre fitting özellik sözlüğünü döndür."""
    if get_language() == "en":
        return FITTING_CHARACTERISTICS_EN
    return FITTING_CHARACTERISTICS


def get_rule_color(rule_index):
    """Kural indexine göre renk ata."""
    colors = [
        "#FF6B6B",  # 0: High stress, small branch (red)
        "#FFA07A",  # 1: High stress, mid branch (light coral)
        "#FFD700",  # 2: High stress, large branch, Hot Tap (gold)
        "#FF8C00",  # 3: High stress, large branch, Normal (orange)
        "#90EE90",  # 4: Moderate stress, small branch (light green)
        "#FFB6C1",  # 5: Moderate stress, mid branch (light pink)
        "#87CEEB",  # 6: Moderate stress, large branch, Hot Tap (sky blue)
        "#98FB98",  # 7: Moderate stress, large branch, Normal (pale green)
        "#DDA0DD",  # 8: Low stress, any branch (plum)
    ]
    return colors[min(rule_index, len(colors) - 1)]


def _match_rule(stress_ratio, d_ratio, op_type):
    """Eşleşen karar matrisi kuralını yerel olarak bul (engine fonksiyonu çağrılmaz)."""
    for rule in DECISION_MATRIX_RULES:
        if rule.get("stress_min_inclusive", True):
            if stress_ratio < rule["stress_min"]:
                continue
        else:
            if stress_ratio <= rule["stress_min"]:
                continue
        if rule.get("stress_max_inclusive", True):
            if stress_ratio > rule["stress_max"]:
                continue
        else:
            if stress_ratio >= rule["stress_max"]:
                continue
        if rule.get("d_ratio_min_inclusive", True):
            if d_ratio < rule["d_ratio_min"]:
                continue
        else:
            if d_ratio <= rule["d_ratio_min"]:
                continue
        if rule.get("d_ratio_max_inclusive", True):
            if d_ratio > rule["d_ratio_max"]:
                continue
        else:
            if d_ratio >= rule["d_ratio_max"]:
                continue
        if "op_type" in rule and rule["op_type"] != op_type:
            continue
        return rule
    return None


def create_decision_matrix_figure(current_stress_ratio=None, current_d_ratio=None, op_type="New Construction"):
    """
    ASME B31.8 karar matrisinin interaktif 2D haritasını oluştur.
    
    Args:
        current_stress_ratio: Mevcut stres oranı (0-1), None ise gösterilmez
        current_d_ratio: Mevcut d/D oranı (0-1), None ise gösterilmez
        op_type: "New Construction" veya "Hot Tap"
    
    Returns:
        plotly Figure object
    """
    fig = go.Figure()
    
    # Her kural için dikdörtgen bölge çiz
    for idx, rule in enumerate(DECISION_MATRIX_RULES):
        # Sınırları al
        stress_min = rule["stress_min"]
        stress_max = rule["stress_max"]
        d_ratio_min = rule["d_ratio_min"]
        d_ratio_max = rule["d_ratio_max"]
        
        # Hot Tap filtresi
        rule_op_type = rule.get("op_type")
        if rule_op_type and rule_op_type != op_type:
            continue
        
        # Renk ve başlık
        color = get_rule_color(idx)
        rec_types = [r["Type"] for r in rule.get("recommendations", [])]
        rec_title = " / ".join(rec_types[:1])  # İlk tavsiyeyi göster
        
        # Dikdörtgen bölgeyi Scatter trace olarak ekle (interaktif hover ve lejant desteği)
        hover_stress = t("dm.hover_stress_ratio", "Stres Oranı")
        hover_d_ratio = t("dm.hover_d_ratio", "Çap Oranı (d/D)")
        fig.add_trace(go.Scatter(
            x=[d_ratio_min, d_ratio_max, d_ratio_max, d_ratio_min, d_ratio_min],
            y=[stress_min, stress_min, stress_max, stress_max, stress_min],
            mode="lines",
            fill="toself",
            fillcolor=color,
            opacity=0.4,
            line=dict(color=color, width=1.5),
            name=rec_title,
            hovertext=f"<b>{rec_title}</b><br>{hover_stress}: {stress_min:.0%} - {stress_max:.0%}<br>{hover_d_ratio}: {d_ratio_min:.0%} - {d_ratio_max:.0%}",
            hoverinfo="text",
        ))
    
    # Başlık ve eksen etiketleri
    fig.update_layout(
        title=t("dm.plot_title", "ASME B31.8 Table 831.4.2-1 Karar Matrisi ({op_type})", op_type=op_type),
        legend_title=dict(text=t("ux2.legend_title", "Karar Bölgeleri")),
        xaxis=dict(
            title=t("dm.x_axis", "Çap Oranı (d/D)"),
            range=[0, 1],
            tickformat=".0%",
        ),
        yaxis=dict(
            title="Hoop Stress Ratio",
            range=[0, 1],
            tickformat=".0%",
        ),
        hovermode="closest",
        height=600,
    )
    
    # Mevcut konumu işaretle
    if current_stress_ratio is not None and current_d_ratio is not None:
        current_label = t("dm.current_marker", "Mevcut Durumu")
        fig.add_trace(go.Scatter(
            x=[current_d_ratio],
            y=[current_stress_ratio],
            mode="markers",
            marker=dict(size=15, color="#F59E0B", line=dict(color="#0F172A", width=1.5), symbol="star"),
            name=current_label,
            hovertext=f"<b>{current_label}</b><br>{t('dm.hover_stress', 'Stres')}: {current_stress_ratio:.1%}<br>{t('dm.hover_d_over_d', 'd/D')}: {current_d_ratio:.1%}",
            hoverinfo="text",
        ))

        # Eşleşen bölgeyi yerel olarak bul ve işaretin yanına okunur bir açıklama ekle
        matched_rule = _match_rule(min(current_stress_ratio, 1.0), current_d_ratio, op_type)
        if matched_rule and matched_rule.get("recommendations"):
            matched_type = matched_rule["recommendations"][0]["Type"]
            ann_text = t(
                "ux2.marker_annotation",
                "Mevcut: stres {stress:.0%} · d/D {d_ratio:.0%} → {type}",
                stress=current_stress_ratio, d_ratio=current_d_ratio, type=matched_type,
            )
        else:
            ann_text = t(
                "ux2.marker_annotation_no_type",
                "Mevcut: stres {stress:.0%} · d/D {d_ratio:.0%}",
                stress=current_stress_ratio, d_ratio=current_d_ratio,
            )
        fig.add_annotation(
            x=current_d_ratio,
            y=current_stress_ratio,
            text=ann_text,
            showarrow=True,
            arrowhead=2,
            arrowcolor="black",
            xshift=15,
            yshift=30,
            bgcolor="white",
            bordercolor="black",
            borderwidth=1,
            font=dict(size=11, color="#0F172A"),
        )
    
    # Grid çizgileri
    fig.add_hline(y=0.20, line_dash="dash", line_color="gray", opacity=0.5, annotation_text=t("dm.ann_low_mid_stress", "Düşük / Orta stres sınırı"))
    fig.add_hline(y=0.50, line_dash="dash", line_color="gray", opacity=0.5, annotation_text=t("dm.ann_mid_high_stress", "Orta / Yüksek stres sınırı"))
    fig.add_vline(x=0.25, line_dash="dash", line_color="gray", opacity=0.5)
    fig.add_vline(x=0.50, line_dash="dash", line_color="gray", opacity=0.5, annotation_text=t("dm.ann_small_large_branch", "Küçük / Büyük branş sınırı"))
    
    return fig


def create_rule_explanation_table():
    """Karar matrisi kurallarının özetini bir tablo olarak dön."""
    table_data = []
    
    for idx, rule in enumerate(DECISION_MATRIX_RULES):
        stress_min = rule["stress_min"]
        stress_max = rule["stress_max"]
        d_ratio_min = rule["d_ratio_min"]
        d_ratio_max = rule["d_ratio_max"]
        op_type = rule.get("op_type", "All")
        
        rec_types = [r["Type"] for r in rule.get("recommendations", [])]
        rec_text = " / ".join(rec_types)
        
        table_data.append({
            t("dm.col_rule", "Kural #"): idx + 1,
            t("dm.col_stress_range", "Stres Aralığı"): f"{stress_min:.0%} - {stress_max:.0%}",
            t("dm.col_d_ratio_range", "d/D Aralığı"): f"{d_ratio_min:.0%} - {d_ratio_max:.0%}",
            t("dm.col_op_type", "Op. Tipi"): op_type,
            t("dm.col_recommended_fitting", "Önerilen Fitting"): rec_text,
        })
    
    return table_data


def create_fitting_comparison_table(recommendations):
    """Uygun fitting türlerinin karşılaştırma tablosunu oluştur."""
    fitting_types = set()
    for rec in recommendations:
        fitting_types.add(rec.get("Type", ""))
    
    priority_rank = {"Mandatory": 4, "Primary": 3, "Recommended": 2, "Alternative": 1}
    priority_by_type = {}
    for rec in recommendations:
        rec_type = rec.get("Type", "")
        rec_prio = rec.get("Priority", "")
        if priority_rank.get(rec_prio, 0) >= priority_rank.get(priority_by_type.get(rec_type, ""), 0):
            priority_by_type[rec_type] = rec_prio
    prio_labels = {
        "Mandatory": t("ux3.priority_mandatory", "Zorunlu"),
        "Primary": t("ux3.priority_primary", "Birincil"),
        "Recommended": t("ux3.priority_recommended", "Önerilen"),
        "Alternative": t("ux3.priority_alternative", "Alternatif"),
    }

    table_data = []
    chars_map = _fitting_characteristics()
    default_chars = {
        "cost": "-",
        "fabrication": "-",
        "installation": t("dm.fallback_install", "Kaynak / Üretici talimatı"),
        "stress_suitable": "-",
        "d_ratio_suitable": "-",
    }

    for fitting_type in sorted(fitting_types):
        if not fitting_type:
            continue

        chars = chars_map.get(fitting_type, default_chars)
        table_data.append({
            t("dm.col_fitting_type", "Fitting Tipi"): fitting_type,
            t("ux3.col_priority", "Öncelik"): prio_labels.get(priority_by_type.get(fitting_type, ""), "-"),
            t("dm.col_cost", "Maliyet"): chars["cost"],
            t("dm.col_fabrication", "Fabrikasyon"): chars["fabrication"],
            t("dm.col_installation", "İnstallasyon"): chars["installation"],
            t("dm.col_stress_range", "Stres Aralığı"): chars["stress_suitable"],
            t("dm.col_d_ratio_range", "d/D Aralığı"): chars["d_ratio_suitable"],
        })

    return table_data


def get_fitting_details(fitting_type):
    """Fitting türünün detaylı bilgisini döndür."""
    return _fitting_characteristics().get(fitting_type, {})


def get_clause_details(clause_id):
    """ASME kloz numarasından detaylı bilgi döndür."""
    if not clause_id:
        return {}
    refs = _clause_references()
    if clause_id in refs:
        return refs[clause_id]
    
    # Kısmi eşleşme kontrolü (örn. Para 831.4.2(h) -> 831.4.2(b))
    for k, v in refs.items():
        if k in clause_id or clause_id in k:
            return v
    return {}


def extract_clause_ids(clause_trace):
    """Clause trace'ten kloz ID'lerini çıkar (831.4.2(a), Table 831.4.2-1 gibi)."""
    if not clause_trace:
        return []
    
    clause_ids = []
    for item in clause_trace:
        if isinstance(item, dict):
            raw_text = item.get("ref") or item.get("clause") or item.get("note", "")
        elif isinstance(item, str):
            raw_text = item
        else:
            continue
        
        if not raw_text:
            continue

        # "831.4.1 - Title" veya "Para 831.4.2(h)" formatından ID'yi ayıkla
        if " - " in raw_text:
            candidate = raw_text.split(" - ")[0].strip()
        else:
            candidate = str(raw_text).strip()

        clean_id = candidate.replace("Para", "").replace("Section", "").replace("Clause", "").strip()
        if clean_id:
            clause_ids.append(clean_id)
    
    return list(dict.fromkeys(clause_ids))  # Benzersiz ve sıralı


def get_clause_note(clause_trace, clause_id):
    """Clause trace'teki bir kloz ID'sine ait ilk boş olmayan açıklama notunu döndür."""
    for item in clause_trace or []:
        if not isinstance(item, dict):
            continue
        raw_text = item.get("ref") or item.get("clause") or ""
        if not raw_text:
            continue
        if " - " in raw_text:
            candidate = raw_text.split(" - ")[0].strip()
        else:
            candidate = str(raw_text).strip()
        clean_id = candidate.replace("Para", "").replace("Section", "").replace("Clause", "").strip()
        if clean_id == clause_id:
            note = item.get("note", "")
            if note:
                return note
    return ""


def format_clause_reference(clause_id):
    """Kloz referansını formatlanmış dictionary olarak döndür."""
    details = get_clause_details(clause_id)
    if not details:
        return {
            "id": clause_id,
            "title": t("dm.fallback_title", "ASME B31.8 Standart Referansı ({clause_id})", clause_id=clause_id),
            "description": t("dm.fallback_description", "ASME B31.8 standardı {clause_id} bölümü tasarım kuralları ve güvenlik gereklilikleri.", clause_id=clause_id),
            "requirements": [t("dm.fallback_requirements", "ASME B31.8 kloz şartlarına ve mühendislik şartnamesine uyulmalıdır.")],
        }
    
    return {
        "id": clause_id,
        "title": details.get("title", f"ASME B31.8 {clause_id}"),
        "description": details.get("description", ""),
        "requirements": details.get("requirements", []),
    }

