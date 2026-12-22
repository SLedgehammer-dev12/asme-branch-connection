"""
engine_math: Saf (pure) hesaplama fonksiyonlari - ASME B31.8 Pipeline Designer.

Mimari Faz 2 modulerlestirme: engine.py icindeki cekirdek hesap fonksiyonlari
bu module tasinmistir. engine.py bu fonksiyonlari iceri aktarip yeniden ihrac
eder; boylece `from engine import X` kullanimlari geriye uyumlu kalir.
"""

import math
import re
from typing import Any, Dict, Optional


def _vmsg(lang: str, tr: str, en: str) -> str:
    """`lang == "en"` ise İngilizce, aksi halde Türkçe metni döndürür."""
    return en if lang == "en" else tr


def calculate_carbon_equivalent(chem: Dict[str, Any]) -> Dict[str, Any]:
    """
    Kimyasal bileşimden Karbon Eşdeğeri (CE_IIW) ve Ito-Bessyo (P_cm) hesaplar.
    
    Formüller:
    CE_IIW = C + Mn/6 + (Cr + Mo + V)/5 + (Ni + Cu)/15
    P_cm = C + Si/30 + (Mn + Cu + Cr)/20 + Ni/60 + Mo/15 + V/10 + 5*B
    """
    def _parse_val(val_any):
        if val_any is None:
            return 0.0
        s = str(val_any).replace("max", "").replace("min", "").strip()
        # Only treat "-" as a range separator (e.g. "0.10-0.18"), not scientific notation ("1e-3") or negative sign
        if "-" in s and not s.startswith("-"):
            parts = s.split("-")
            if len(parts) == 2 and not parts[0].endswith(("e", "E")):
                try:
                    return (float(parts[0]) + float(parts[1])) / 2.0
                except ValueError:
                    return 0.0
        try:
            return float(s)
        except ValueError:
            return 0.0

    c = _parse_val(chem.get("C", 0.15))
    mn = _parse_val(chem.get("Mn", 1.20))
    p = _parse_val(chem.get("P", 0.015))
    s = _parse_val(chem.get("S", 0.005))
    si = _parse_val(chem.get("Si", 0.30))
    cr = _parse_val(chem.get("Cr", 0.0))
    mo = _parse_val(chem.get("Mo", 0.0))
    v = _parse_val(chem.get("V", 0.0))
    ni = _parse_val(chem.get("Ni", 0.0))
    cu = _parse_val(chem.get("Cu", 0.0))
    b = _parse_val(chem.get("B", 0.0))

    ce_iiw = c + (mn / 6.0) + ((cr + mo + v) / 5.0) + ((ni + cu) / 15.0)
    p_cm = c + (si / 30.0) + ((mn + cu + cr) / 20.0) + (ni / 60.0) + (mo / 15.0) + (v / 10.0) + (5.0 * b)

    preheat_needed = ce_iiw > 0.43 or p_cm > 0.22

    return {
        "CE_IIW": round(ce_iiw, 3),
        "P_cm": round(p_cm, 3),
        "preheat_needed": preheat_needed,
        "C": c, "Mn": mn, "S": s, "P": p,
    }


def classify_sour_service(h2s_ppm: float, pressure_mpa: float, lang: str = "tr") -> Dict[str, Any]:
    """
    H2S konsantrasyonu (ppm) ve toplam tasarım basıncından H2S kısmi basıncını hesaplayıp
    ortamın sour (ekşi gaz) sınıfını belirler.

    p_H2S = P_total × (ppm × 10^-6)

    Eşik ve bölge sınırları ISO 15156 / NACE MR0175 yorumuna dayanır:
      - p_H2S < 0.35 kPa (0.05 psia)  -> Sour DEĞİL (Region 0)
      - 0.35 kPa <= p_H2S < 3.45 kPa   -> Sour, Region 1
      - 3.45 kPa <= p_H2S < 103 kPa    -> Sour, Region 2
      - p_H2S >= 103 kPa               -> Sour, Region 3

    NOT: Bölge sınırları repo yorumudur; kesin normatif onay için lisanslı standart
    kopyası ile doğrulanmalıdır.
    """
    ppm = max(0.0, h2s_ppm or 0.0)
    p_mpa = max(0.0, pressure_mpa or 0.0)
    p_h2s_mpa = p_mpa * ppm * 1e-6
    p_h2s_kpa = p_h2s_mpa * 1000.0
    p_h2s_psia = p_h2s_kpa / 6.89476

    is_sour = p_h2s_kpa >= 0.35
    if not is_sour:
        region = _vmsg(lang, "Region 0 (Sour Değil)", "Region 0 (Not Sour)")
    elif p_h2s_kpa < 3.45:
        region = "Region 1"
    elif p_h2s_kpa < 103.0:
        region = "Region 2"
    else:
        region = "Region 3"

    return {
        "h2s_ppm": ppm,
        "pressure_mpa": p_mpa,
        "p_h2s_mpa": p_h2s_mpa,
        "p_h2s_kpa": p_h2s_kpa,
        "p_h2s_psia": p_h2s_psia,
        "is_sour": is_sour,
        "region": region,
        "threshold_kpa": 0.35,
        "message": _vmsg(
            lang,
            f"p_H2S = {p_h2s_kpa:.2f} kPa ({p_h2s_psia:.2f} psia). "
            f"Ortam {'SOUR (Ekşi Gaz)' if is_sour else 'sour DEĞİL'} olarak sınıflandırıldı: {region}.",
            f"p_H2S = {p_h2s_kpa:.2f} kPa ({p_h2s_psia:.2f} psia). "
            f"Medium classified as {'SOUR (Sour Gas)' if is_sour else 'not sour'}: {region}.",
        ),
    }


def _check_nace_hardness(hardness_str: Any) -> Optional[bool]:
    """Parse catalog hardness text (e.g. '197 HB max', '22 HRC max') against NACE MR0175 limits.

    Limits: HRC <= 22, HV <= 248, HB/HBW <= 237, HRB <= 99 (approx. 237 HBW).
    Returns None when the string cannot be parsed.
    """
    text = str(hardness_str or "").strip().upper()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(HRC|HRB|HBW|HB|HV)\b", text)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    limits = {"HRC": 22.0, "HV": 248.0, "HB": 237.0, "HBW": 237.0, "HRB": 99.0}
    return val <= limits[unit]


def evaluate_sour_service_compliance(
    pipe_chem: Dict[str, Any],
    pipe_mech: Dict[str, Any],
    is_sour_service: bool = False,
    wt_mm: float = 0.0,
    h2s_ppm: Optional[float] = None,
    pressure_mpa: float = 0.0,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    NACE MR0175 / ISO 15156 Ekşi Gaz (H2S) ve ASME B31.8 Bölüm II Metalurji Analizi.

    h2s_ppm ve pressure_mpa verilirse p_H2S otomatik sınıflandırması yapılır ve
    ortam sour ise is_sour_service otomatik olarak aktifleştirilir.
    """
    sour_class = None
    if h2s_ppm is not None:
        sour_class = classify_sour_service(h2s_ppm, pressure_mpa, lang=lang)
        if sour_class["is_sour"]:
            is_sour_service = True

    ce_data = calculate_carbon_equivalent(pipe_chem)
    checks = []
    compliant = True

    # 1. Sertlik (Hardness) kontrolü (Maks 22 HRC / 248 HV / 237 HBW / ~99 HRB)
    hardness_str = pipe_mech.get("Hardness", "197 HB max")
    h_pass: Optional[bool]
    if not is_sour_service:
        h_pass = True
    else:
        h_pass = _check_nace_hardness(hardness_str)
        if h_pass is not True:
            compliant = False
    checks.append({
        "Parameter": _vmsg(lang, "Sertlik (Hardness)", "Hardness"),
        "Value": hardness_str,
        "Limit": _vmsg(
            lang,
            "Maks. 22 HRC / 248 HV / 237 HBW (NACE MR0175 Tablo A.1)",
            "Max. 22 HRC / 248 HV / 237 HBW (NACE MR0175 Table A.1)",
        ),
        "Pass": h_pass if h_pass is not None else False,
    })

    # 2. Kükürt (Sulfur) kontrolü (HIC dayanımı için S <= 0.002% veya 0.005%)
    s_val = ce_data["S"]
    s_pass = s_val <= 0.005 if is_sour_service else True
    checks.append({
        "Parameter": _vmsg(lang, "Kükürt İçeriği (S)", "Sulfur Content (S)"),
        "Value": f"%{s_val:.3f}",
        "Limit": _vmsg(
            lang,
            "Maks. %0.002 - %0.005 (HIC Direnci)",
            "Max. 0.002% - 0.005% (HIC Resistance)",
        ),
        "Pass": s_pass,
    })
    if not s_pass and is_sour_service:
        compliant = False

    # 3. Karbon Eşdeğeri (CE_IIW)
    ce_pass = ce_data["CE_IIW"] <= 0.43 if is_sour_service else True
    checks.append({
        "Parameter": _vmsg(lang, "Karbon Eşdeğeri (CE_IIW)", "Carbon Equivalent (CE_IIW)"),
        "Value": f"{ce_data['CE_IIW']:.3f}",
        "Limit": _vmsg(
            lang,
            "Maks. 0.43 (Ekşi Gaz & Kaynaklanabilirlik)",
            "Max. 0.43 (Sour Gas & Weldability)",
        ),
        "Pass": ce_pass,
    })
    if not ce_pass and is_sour_service:
        compliant = False

    # 4. PWHT (Gerilim Giderme Isıl İşlemi)
    pwht_required = wt_mm > 32.0 or (is_sour_service and ce_data["CE_IIW"] > 0.43)
    checks.append({
        "Parameter": _vmsg(lang, "PWHT Isıl İşlem", "PWHT Heat Treatment"),
        "Value": f"WT = {wt_mm:.1f} mm",
        "Limit": _vmsg(
            lang,
            "WT > 32 mm ise ASME B31.8 zorunlu",
            "ASME B31.8 mandatory if WT > 32 mm",
        ),
        "Pass": not pwht_required,
    })

    return {
        "is_sour_service": is_sour_service,
        "compliant": compliant,
        "ce_data": ce_data,
        "checks": checks,
        "pwht_required": pwht_required,
        "sour_class": sour_class,
    }



def check_hot_tap_cutter_clearance(cutter_od_mm: float, branch_id_mm: float, lang: str = "tr") -> Dict[str, Any]:
    """
    Hot tap operasyonunda kullanılacak cutter çapının, takılan branşman borusunun iç
    çapından (ID) geçebilirliğini kontrol eder.

    Geometrik çakışma: cutter OD >= branch ID ise cutter branşman içinden geçemez.
    """
    cutter = max(0.0, cutter_od_mm or 0.0)
    bid = max(0.0, branch_id_mm or 0.0)
    clearance = bid - cutter
    ok = bid > 0.0 and clearance > 0.0
    return {
        "cutter_od_mm": cutter,
        "branch_id_mm": bid,
        "clearance_mm": clearance,
        "pass": ok,
        "message": _vmsg(
            lang,
            f"Cutter çapı {cutter:.1f} mm, branşman iç çapı {bid:.1f} mm. "
            f"Boşluk = {clearance:.1f} mm. Cutter {'geçebilir (uygun)' if ok else 'geçemez (GEOMETRİK ÇAKIŞMA) - farklı cutter boyutu seçilmelidir'}.",
            f"Cutter OD {cutter:.1f} mm, branch ID {bid:.1f} mm. "
            f"Clearance = {clearance:.1f} mm. Cutter {'can pass (suitable)' if ok else 'cannot pass (GEOMETRIC CONFLICT) - a different cutter size must be selected'}.",
        ),
    }


def evaluate_hot_tap_welding(
    ce_iiw: float = 0.0,
    wt_mm: float = 0.0,
    flow_velocity_ms: Optional[float] = None,
    heat_input_kj_mm: Optional[float] = None,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    API 1104 Annex B / API RP 2201 kapsamındaki canlı hat (in-service) kaynağı için
    ön ısıtma (preheat) ve azami ısı girdisi önerisi üretir.

    NOT: Eşik değerler repo mühendislik yorumudur. Normatif onay için lisanslı
    API 1104 Annex B / AWS D10.8 kopyası ile doğrulanmalıdır.

    - Azami ısı girdisi ince etlerde burn-through riski nedeniyle sınırlanır.
    - Akış hızı (heat sink) yüksekse soğuma hızlıdır; düşükse burn-through riski artar.
    """
    wt = max(0.0, wt_mm or 0.0)
    ce = max(0.0, ce_iiw or 0.0)

    # Azami ısı girdisi (burn-through kontrolü) - heuristic
    if 0.0 < wt < 4.8:
        max_heat_input = 0.8
    elif 4.8 <= wt < 6.4:
        max_heat_input = 1.2
    else:
        max_heat_input = 1.5

    # Ön ısıtma (soğuk çatlama / HIC kontrolü) - CE bazlı heuristic
    if ce <= 0.30:
        preheat_min_c = 50.0
    elif ce <= 0.40:
        preheat_min_c = 100.0
    else:
        preheat_min_c = 150.0

    # Akış hızı (heat sink) etkisi
    velocity = max(0.0, flow_velocity_ms or 0.0)
    if velocity > 0.0:
        if velocity < 1.0:
            sink_note = _vmsg(lang, "Akış hızı düşük; soğuma yavaş, burn-through riski yüksek.", "Flow velocity is low; cooling is slow, burn-through risk is high.")
        elif velocity < 5.0:
            sink_note = _vmsg(lang, "Akış hızı orta; dengeli soğuma.", "Flow velocity is medium; balanced cooling.")
        else:
            sink_note = _vmsg(lang, "Akış hızı yüksek; hızlı soğuma, sertleşme/çatlama riski yeterli/yüksek ön ısıtmayla dengelenmelidir.", "Flow velocity is high; rapid cooling, hardening/cracking risk should be balanced with adequate/higher preheat.")
    else:
        sink_note = _vmsg(lang, "Akış hızı girilmedi; heat sink etkisi değerlendirilmedi.", "Flow velocity not entered; heat sink effect was not assessed.")

    heat_in = heat_input_kj_mm
    heat_warning = None
    if heat_in is not None and heat_in > max_heat_input:
        heat_warning = _vmsg(
            lang,
            f"Girilen ısı girdisi {heat_in:.2f} kJ/mm, bu et kalınlığı için önerilen azami "
            f"{max_heat_input:.2f} kJ/mm değerini aşıyor. Burn-through riski nedeniyle düşürülmelidir.",
            f"Entered heat input {heat_in:.2f} kJ/mm exceeds the recommended maximum "
            f"{max_heat_input:.2f} kJ/mm for this wall thickness. It must be reduced due to burn-through risk.",
        )

    return {
        "ce_iiw": ce,
        "wt_mm": wt,
        "max_heat_input_kj_mm": max_heat_input,
        "preheat_min_c": preheat_min_c,
        "flow_velocity_ms": velocity,
        "heat_sink_note": sink_note,
        "heat_input_kj_mm": heat_in,
        "heat_input_warning": heat_warning,
        "recommendation": _vmsg(
            lang,
            f"API 1104 Annex B yorumu: Önerilen minimum ön ısıtma ≥ {preheat_min_c:.0f} °C, "
            f"azami kaynak ısı girdisi ≤ {max_heat_input:.1f} kJ/mm. {sink_note}",
            f"API 1104 Annex B interpretation: Recommended minimum preheat ≥ {preheat_min_c:.0f} °C, "
            f"maximum welding heat input ≤ {max_heat_input:.1f} kJ/mm. {sink_note}",
        ),
    }


def compute_branch_sif(
    run_od_mm: float,
    run_wt_mm: float,
    branch_od_mm: float,
    branch_wt_mm: float,
    fitting_type: str = "FABRICATED BRANCH",
    pad_thickness_mm: float = 0.0,
) -> Dict[str, Any]:
    """
    Branşman bağlantısı için düzlem içi (ii) ve düzlem dışı (io) gerilme yoğunlaşma
    faktörlerini (SIF) ASME B31.8-2025 Mandatory Appendix E, Tablo E-1 formülleriyle hesaplar.

    Formüller (ASME B31.8-2025 Mandatory Appendix E, Table E-1, printed p.153):
    - T: Ana boru et kalınlığı, r2: Ana boru ortalama yarıçapı = (OD - WT)/2
    - Esneklik karakteristiği (h):
        * Unreinforced fabricated tee: h = T / r2
        * Pad / saddle reinforced tee: h = ((T + 0.5 * Te)**2.5) / ((T**1.5) * r2)
        * Extruded outlet: h = (1 + r0/r2) * (T/r2)   (r0 = branch/outlet outside radius)
        * Forged welding tee (B16.9): h = 4.4 * (T / r2)
        * Weldolet / integral fitting (MSS SP-97): h = 3.3 * (T / r2)
        * Full encirclement sleeve / split tee: h = 3.8 * (T / r2)
    - Gerilme yoğunlaşma katsayıları:
        * io = 0.9 / (h**(2/3))
        * ii = 0.75 * io + 0.25 (MSS SP-97 integral outlets hariç; orada ii = io)
        * Alt sınır: ii >= 1.0, io >= 1.0
    """
    T = max(1e-6, run_wt_mm)
    r2 = max(1e-6, (run_od_mm - run_wt_mm) / 2.0)
    r_ratio = min(1.0, max(0.05, branch_od_mm / max(1e-9, run_od_mm)))
    t_ratio = max(0.5, branch_wt_mm / max(1e-9, run_wt_mm))
    key = (fitting_type or "").upper().strip()
    is_olet = ("OLET" in key or "WELDOLET" in key or "SOCKOLET" in key)

    if "EXTRUDED" in key:
        r0 = max(1e-6, branch_od_mm / 2.0)
        h = (1.0 + r0 / r2) * (T / r2)
    elif "WELDING TEE" in key or "FACTORY" in key:
        h = 4.4 * (T / r2)
    elif ("PAD" in key or "SADDLE" in key) and pad_thickness_mm > 0.0:
        Te = pad_thickness_mm
        h = (4.0 * (T / r2)) if Te > 1.5 * T else (((T + 0.5 * Te) ** 2.5) / ((T ** 1.5) * r2))
    elif "PAD" in key or "SADDLE" in key:
        Te = T  # Nominal kabul
        h = (4.0 * (T / r2)) if Te > 1.5 * T else (((T + 0.5 * Te) ** 2.5) / ((T ** 1.5) * r2))
    elif is_olet:
        h = 3.3 * (T / r2)
    elif "SPLIT TEE" in key or "SLEEVE" in key or "ENCIRCLEMENT" in key:
        # shortcut: 3.8·T/r2 split-tee heuristic is not in Table E-1; replace with a
        # validated source before engineering sign-off.
        h = 3.8 * (T / r2)
    else:
        h = T / r2

    h = max(0.001, h)
    base_io = 0.9 / (h ** (2.0 / 3.0))
    # Table E-1 gives ii = io = 0.9/h^(2/3) for MSS SP-97 integral outlets.
    base_ii = base_io if is_olet else 0.75 * base_io + 0.25

    io = max(1.0, round(base_io, 3))
    ii = max(1.0, round(base_ii, 3))

    return {
        "ii": ii,
        "io": io,
        "h": round(h, 4),
        "flexibility_char": round(h, 4),
        "base_sif": round(base_io, 3),
        "r_ratio": round(r_ratio, 3),
        "t_ratio": round(t_ratio, 3),
        "fitting_type": fitting_type or "FABRICATED BRANCH",
        "normative_source": "ASME B31.8-2025 Table E-1",
    }


def evaluate_combined_stress(
    hoop_mpa: float,
    axial_mpa: float = 0.0,
    bending_mpa: float = 0.0,
    shear_mpa: float = 0.0,
    sif_ii: float = 1.0,
    sif_io: float = 1.0,
    allowable_mpa: float = 1.0,
) -> Dict[str, Any]:
    """
    Harici eksenel, eğilme ve kesme yükleri dahil eşdeğer birleşik gerilmeyi
    (Von Mises) hesaplar ve izin verilenle karşılaştırır.

    Düzlem içi ve dışı eğilme gerilmeleri sırasıyla ii ve io SIF ile büyütülür.
    """
    s_long_in = axial_mpa + sif_ii * bending_mpa
    s_long_out = axial_mpa + sif_io * bending_mpa
    s_long = max(abs(s_long_in), abs(s_long_out))
    vm = math.sqrt(max(0.0, hoop_mpa ** 2 - hoop_mpa * s_long + s_long ** 2 + 3.0 * shear_mpa ** 2))
    ratio = vm / allowable_mpa if allowable_mpa > 0.0 else float("inf")
    return {
        "hoop_mpa": hoop_mpa,
        "s_longitudinal_max_mpa": s_long,
        "shear_mpa": shear_mpa,
        "von_mises_mpa": vm,
        "allowable_mpa": allowable_mpa,
        "utilization": ratio,
        "pass": (allowable_mpa > 0.0 and ratio <= 1.0),
        "sif_ii": sif_ii,
        "sif_io": sif_io,
    }


def calculate_hot_tap_safe_pressure(
    smys_mpa: float,
    run_od_mm: float,
    wt_net_mm: float,
    d_pen_mm: float = 2.0,
    E: float = 1.0,
    F: float = 0.72,
    T: float = 1.0,
    operating_pressure_mpa: Optional[float] = None,
    allowable_mpa: Optional[float] = None,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    Canlı hat (in-service) kaynağı sırasında güvenli maksimum işletme basıncı
    (P_safe) hesabı. API RP 2201 / Battelle yorumu: kaynak bölgesinde etkili
    kalan kalınlık, elektrot penetrasyon derinliği (d_pen) düşüldükten sonra
    hesaplanır.

        t_eff = t_net - d_pen
        P_safe = 2 * S_allow * t_eff / D_run

    S_allow = SMYS x F x E x T (veya kullanıcı tarafından verilen allowable).

    Ayrıca Shell DEP 31.38.60.10-Gen / ASME B31.3 türevi hot-tap azami basıncı
    (HAZ kalınlık azalması Y=0.4 ile) hesaplanır ve 7.0 MPa(g) (7,000 kPa) Shell
    tavanı ile sınırlandırılır:

        P_max = (2 * S * E * t_eff) / (D - 2 * Y * t_eff)
        Y = 0.4 (HAZ thickness factor), E = 1.0 (dikişsiz / weld joint factor)
        S = SMYS x F x E x T (veya kullanıcı allowable)

    D - 2*Y*t_eff <= 0 ise Shell değeri 0.0 döner (sıfıra bölünme yok).

    NOT: d_pen ~ 1.5-2.5 mm tipik elektrot penetrasyonudur (repo yorumu);
    normatif onay için lisanslı API RP 2201 / Shell DEP kopyası ile doğrulanmalıdır.
    """
    D = max(1e-6, run_od_mm or 0.0)
    t_net = max(0.0, wt_net_mm or 0.0)
    d_pen = max(0.0, d_pen_mm or 0.0)
    t_eff = max(0.0, t_net - d_pen)

    if allowable_mpa is not None:
        S_allow = max(0.0, allowable_mpa)
        S_base_shell = S_allow
    else:
        S_allow = max(0.0, (smys_mpa or 0.0) * (F or 0.0) * (E or 0.0) * (T or 0.0))
        # E is already in S_allow; the Shell term applies E exactly once.
        S_base_shell = max(0.0, (smys_mpa or 0.0) * (F or 0.0) * (T or 0.0))

    p_safe = (2.0 * S_allow * t_eff / D) if D > 0.0 else 0.0

    # Shell DEP 31.38.60.10-Gen / ASME B31.3 hot-tap (Y=0.4)
    Y_haz = 0.4
    shell_cap_mpa = 7.0
    denom_shell = D - 2.0 * Y_haz * t_eff
    p_shell_raw = (2.0 * S_base_shell * (E or 0.0) * t_eff / denom_shell) if denom_shell > 0.0 else 0.0
    shell_capped = p_shell_raw > shell_cap_mpa
    p_safe_shell = min(p_shell_raw, shell_cap_mpa)

    op = max(0.0, operating_pressure_mpa or 0.0)
    if op > 0.0:
        derating_ratio = p_safe / op
    else:
        derating_ratio = None

    return {
        "P_safe_MPa": round(p_safe, 3),
        "P_safe_shell_MPa": round(p_safe_shell, 3),
        "Y_haz": Y_haz,
        "shell_cap_MPa": shell_cap_mpa,
        "shell_capped": shell_capped,
        "method": "Shell DEP 31.38.60.10 / ASME B31.3 hot-tap (Y=0.4)",
        "t_effective_mm": round(t_eff, 3),
        "d_penetration_mm": d_pen,
        "t_net_mm": round(t_net, 3),
        "S_allowable_MPa": round(S_allow, 3),
        "run_od_mm": D,
        "operating_pressure_MPa": op,
        "derating_ratio": (round(derating_ratio, 3) if derating_ratio is not None else None),
        "pass": p_safe >= op,
        "pass_shell": p_safe_shell >= op,
        "message": _vmsg(
            lang,
            f"t_eff = {t_net:.2f} - {d_pen:.1f} = {t_eff:.2f} mm; "
            f"P_safe = 2 × {S_allow:.0f} × {t_eff:.2f} / {D:.1f} = {p_safe:.2f} MPa. "
            f"Shell/ASME B31.3 (Y=0.4) P_max = {p_safe_shell:.2f} MPa"
            f"{' (7.0 MPa tavanına takıldı)' if shell_capped else ''}. "
            f"İşletme basıncı {op:.2f} MPa {'GÜVENLİ' if p_safe >= op else 'GÜVENLİ DEĞİL - basınç düşürülmelidir'}.",
            f"t_eff = {t_net:.2f} - {d_pen:.1f} = {t_eff:.2f} mm; "
            f"P_safe = 2 × {S_allow:.0f} × {t_eff:.2f} / {D:.1f} = {p_safe:.2f} MPa. "
            f"Shell/ASME B31.3 (Y=0.4) P_max = {p_safe_shell:.2f} MPa"
            f"{' (capped at 7.0 MPa)' if shell_capped else ''}. "
            f"Operating pressure {op:.2f} MPa is {'SAFE' if p_safe >= op else 'NOT SAFE - pressure must be reduced'}.",
        ),
    }


def evaluate_hot_tap_flow_and_cooling(
    fluid_type: str = "gas",
    flow_velocity_ms: Optional[float] = None,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    Hot tap canlı hat kaynağında akış hızının (heat sink) soğuma ve risk üzerindeki
    etkisini sınıflandırır.

    - Gaz için önerilen güvenli akış aralığı ~1.5 - 15 m/s
    - Sıvı için önerilen güvenli akış aralığı ~0.4 - 2.5 m/s

    Yüksek akış: hızlı soğuma -> yanma riski düşer, sertleşme/HIC riski artar.
    Düşük/sıfır akış: yavaş soğuma -> burn-through (yanma) riski artar.

    NOT: Aralıklar repo mühendislik yorumudur; normatif onay için lisanslı
    API RP 2201 / AWS D10.8 kopyası ile doğrulanmalıdır.
    """
    ftype = (fluid_type or "gas").strip().lower()
    is_liquid = any(k in ftype for k in ("liquid", "oil", "sivi", "petrol", "sıvı"))
    low, high = (0.4, 2.5) if is_liquid else (1.5, 15.0)

    vel = max(0.0, flow_velocity_ms or 0.0)
    if vel <= 0.0:
        cooling = _vmsg(lang, "Bilinmiyor", "Unknown")
        burn_through = _vmsg(lang, "Değerlendirilemedi", "Not assessed")
        hicc = _vmsg(lang, "Değerlendirilemedi", "Not assessed")
        note = _vmsg(lang, "Akış hızı girilmedi; heat sink etkisi sayısal olarak değerlendirilemedi.", "Flow velocity not entered; heat sink effect could not be assessed numerically.")
    elif vel < low:
        cooling = _vmsg(lang, "Yavaş (düşük heat sink)", "Slow (low heat sink)")
        burn_through = _vmsg(lang, "YÜKSEK", "HIGH")
        hicc = _vmsg(lang, "Düşük", "Low")
        note = _vmsg(
            lang,
            f"Akış hızı {vel:.2f} m/s, önerilen alt sınırın ({low:.1f} m/s) altında. "
            f"Soğuma yavaş; kaynak havuzu altında aşırı ısınma ve burn-through riski artar.",
            f"Flow velocity {vel:.2f} m/s is below the recommended lower limit ({low:.1f} m/s). "
            f"Cooling is slow; overheating under the weld pool and burn-through risk increases.",
        )
    elif vel <= high:
        cooling = _vmsg(lang, "Dengeli", "Balanced")
        burn_through = _vmsg(lang, "Düşük", "Low")
        hicc = _vmsg(lang, "Düşük", "Low")
        note = _vmsg(
            lang,
            f"Akış hızı {vel:.2f} m/s, önerilen güvenli aralıkta ({low:.1f}-{high:.1f} m/s). "
            f"Dengeli soğuma; yanma ve HIC riski kabul edilebilir.",
            f"Flow velocity {vel:.2f} m/s is within the recommended safe range ({low:.1f}-{high:.1f} m/s). "
            f"Balanced cooling; burn-through and HIC risk are acceptable.",
        )
    else:
        cooling = _vmsg(lang, "Hızlı (yüksek heat sink)", "Fast (high heat sink)")
        burn_through = _vmsg(lang, "Düşük", "Low")
        hicc = _vmsg(lang, "YÜKSEK", "HIGH")
        note = _vmsg(
            lang,
            f"Akış hızı {vel:.2f} m/s, önerilen üst sınırın ({high:.1f} m/s) üzerinde. "
            f"Hızlı soğuma; sertleşme ve hidrojen kaynaklı soğuk çatlama (HICC) riski artar, "
            f"ön ısıtma ile dengelenmelidir.",
            f"Flow velocity {vel:.2f} m/s is above the recommended upper limit ({high:.1f} m/s). "
            f"Rapid cooling; hardening and hydrogen-induced cold cracking (HICC) risk increases, "
            f"must be balanced with preheat.",
        )

    return {
        "fluid_type": ftype,
        "is_liquid": is_liquid,
        "flow_velocity_ms": vel,
        "recommended_range": f"{low:.1f}-{high:.1f} m/s",
        "cooling": cooling,
        "burn_through_risk": burn_through,
        "hicc_risk": hicc,
        "pass": low <= vel <= high if vel > 0.0 else None,
        "message": note,
    }


def evaluate_complete_encirclement_reinforcement(
    d_mm: float,
    t_h_mm: float,
    wt_h_net_mm: float,
    wt_b_net_mm: float,
    t_b_mm: float,
    header_nominal_wt_mm: float,
    branch_nominal_wt_mm: float,
    sleeve_wt_mm: float,
    sleeve_length_mm: float,
    f_branch: float = 1.0,
    f_sleeve: float = 1.0,
    weld_area_mm2: float = 0.0,
    count_pipe_metal: bool = False,
    opening_od_mm: float = 0.0,
) -> Dict[str, Any]:
    """
    ASME B31.8-2025 Para 831.4.1 + Mandatory Appendix F (Fig. F-2.1.5-1).

    Complete encirclement (tam kuşatma) takviye alanı yöntemi. Manşon takviye
    elemanı olarak değerlendirilir.

    **Fig. I-1.1-3 Note (1) vs Appendix F Example 2/2M:**
    - Basınçlı tee tipi tam kuşatmada boru metali takviye sayılmaz (basınç her iki
      taraftan etkir) → `count_pipe_metal=False` iken A1 = 0 alınır.
    - Basınç tutmayan takviye manşonunda (Sleeve Type, New Construction) ana boru
      basıncı taşır → `count_pipe_metal=True` iken A1 = (H - t) * d hesaplanır.
    - A2 (branşman cidarı fazlalığı) tek taraflı basınç altındadır ve korunur.

        A_R     = d * t
        A1      = 0 (count_pipe_metal=False) veya (H - t) * d
        A2      = 2 * (B - t_b) * L * f_branch
        A4      = min(t_sleeve, L) * (min(L_s, 2d) - açıklık) * f_sleeve
        A_avail = A1 + A2 + A3(kaynak) + A4

    d = açıklık uzunluğu (koşu eksenine paralel) ile branşman iç çapından büyük olanı.
    L = takviye bölgesi yüksekliği = min(2.5*T_header, 2.5*T_branch + t_sleeve).
    açıklık = max(d, opening_od_mm): fiziksel branşman açıklığı (muhafazakâr;
    `opening_od_mm=0` ise yalnız d kullanılır — geriye uyumlu).

    Normatif değerler lisanslı ASME B31.8-2025 kopyası ile doğrulanmalıdır.
    """
    d = max(0.0, d_mm or 0.0)
    t_h = max(0.0, t_h_mm or 0.0)
    H = max(0.0, wt_h_net_mm or 0.0)
    B = max(0.0, wt_b_net_mm or 0.0)
    t_b = max(0.0, t_b_mm or 0.0)
    T_h = max(0.0, header_nominal_wt_mm or 0.0)
    T_b = max(0.0, branch_nominal_wt_mm or 0.0)
    t_s = max(0.0, sleeve_wt_mm or 0.0)
    L_s = max(0.0, sleeve_length_mm or 0.0)

    A_R = d * t_h
    # Fig. I-1.1-3 Note (1) yalnız basınçlı tee tipinde A1=0 ister; basınçsız manşonda (App. F Ex. 2/2M) A1=(H-t)*d
    A1 = max(0.0, H - t_h) * d if count_pipe_metal else 0.0

    if T_h > 0.0 and T_b > 0.0:
        L_zone = min(2.5 * T_h, 2.5 * T_b + t_s)
    elif T_h > 0.0:
        L_zone = 2.5 * T_h
    else:
        L_zone = 2.5 * T_b + t_s
    A2 = 2.0 * max(0.0, B - t_b) * L_zone * max(0.0, f_branch)

    # Takviye bölgesi uzunluğu: merkez hattının her iki yanında d (toplam 2d)
    zone_length = 2.0 * d
    # Fiziksel açıklık: branşman OD'si verilmişse d'den büyük olanı kullan (muhafazakâr)
    opening = max(d, max(0.0, opening_od_mm or 0.0))
    member_eff_len = max(0.0, min(L_s, zone_length) - opening) if L_s > 0.0 else 0.0
    # Para 831.4.1(e): radyal takviye kalınlığı L_zone ile sınırlıdır
    t_s_eff = min(t_s, L_zone) if L_zone > 0.0 else t_s
    A4 = t_s_eff * member_eff_len * max(0.0, f_sleeve)

    A3 = max(0.0, weld_area_mm2 or 0.0)
    A_avail = A1 + A2 + A3 + A4
    Missing = max(0.0, A_R - A_avail)

    return {
        "method": "complete_encirclement_area",
        "d_mm": round(d, 3),
        "opening_mm": round(opening, 3),
        "count_pipe_metal": bool(count_pipe_metal),
        "A_R": round(A_R, 2),
        "A1": round(A1, 2),
        "A2": round(A2, 2),
        "A3": round(A3, 2),
        "A4": round(A4, 2),
        "A_avail": round(A_avail, 2),
        "Missing": round(Missing, 2),
        "L_zone_mm": round(L_zone, 3),
        "zone_length_mm": round(zone_length, 3),
        "member_length_effective_mm": round(member_eff_len, 3),
        "sleeve_wt_effective_mm": round(t_s_eff, 3),
        "pass": A_avail >= A_R,
        "clause": "ASME B31.8-2025 Para 831.4.1(b)-(g), Mandatory Appendix F (Fig. F-2.1.5-1) ve Appendix I Fig. I-1.1-3",
    }


def evaluate_pressurized_hot_tap_sleeve(
    P_mpa: float,
    sleeve_od_mm: float,
    pipe_wall_mm: float,
    sleeve_smys_mpa: float,
    F: float = 0.72,
    E: float = 0.80,
    T: float = 1.0,
    gap_mm: float = 0.0,
    end_face_mm: Optional[float] = None,
    chamfer_deg: float = 45.0,
    lang: str = "tr",
    sleeve_wt_mm: Optional[float] = None,
    end_fillet_leg_mm: Optional[float] = None,
    check_end_weld: bool = True,
    clause: Optional[str] = None,
) -> Dict[str, Any]:
    """
    ASME B31.8-2025 Para 831.4.2(j) + Mandatory Appendix I, Fig. I-1.1-4.

    Basınçlı hot tap tee takviye manşonu uç kaynak ve uç yüz tasarımı. Manşon
    basınç tutar ve hot tap/plugging ekipmanından ilave yük alır:
      - Uç fillet kaynak bacağı: 1.0t + gap ... 1.4t + gap (t = boru cidarı)
      - Etkin kaynak boğazı: 0.7t ... 1.0t
      - Uç yüz: <= 1.4 * manşonun hoop gerilmesi için gereken kalınlık
      - Pah/bevel/chamfer: yaklaşık >= 45 derece

    Manşon hoop kalınlığı manşon malzemesinin izin verilen gerilmesiyle
    hesaplanır (E = 0.80 repo varsayımı; %100 UT ile E = 1.0 olabilir).
    Normatif değerler lisanslı ASME B31.8-2025 kopyası ile doğrulanmalıdır.
    """
    P = max(0.0, P_mpa or 0.0)
    t = max(0.0, pipe_wall_mm or 0.0)
    D_s = max(1e-6, sleeve_od_mm or 0.0)
    gap = max(0.0, gap_mm or 0.0)
    S_s = max(0.0, sleeve_smys_mpa or 0.0)
    S_allow = S_s * max(0.0, F) * max(0.0, E) * max(0.0, T)
    t_hoop = (P * D_s) / (2.0 * S_allow) if S_allow > 0.0 else 0.0

    end_face_limit = 1.4 * t_hoop
    leg_min = 1.0 * t + gap
    leg_max = 1.4 * t + gap
    throat_min = 0.7 * t
    throat_max = 1.0 * t

    hoop_ok = True if sleeve_wt_mm is None else (max(0.0, float(sleeve_wt_mm)) >= t_hoop - 1e-9)
    face_ok = True if end_face_mm is None else (max(0.0, end_face_mm) <= end_face_limit + 1e-9)
    chamfer_ok = chamfer_deg >= 45.0 - 1e-9
    end_weld_ok = True
    if check_end_weld and end_fillet_leg_mm is not None:
        wf = float(end_fillet_leg_mm)
        end_weld_ok = (leg_min - 1e-9 <= wf <= leg_max + 1e-9)
    passed = (S_allow > 0.0) and hoop_ok and face_ok and chamfer_ok and end_weld_ok

    if not hoop_ok:
        sw = max(0.0, float(sleeve_wt_mm or 0.0))
        msg = _vmsg(
            lang,
            f"Manşon et kalınlığı ({sw:.2f} mm), gereken hoop kalınlığından "
            f"({t_hoop:.2f} mm) küçük; 831.4.2(j) / 841.1.1 sağlanmıyor.",
            f"Sleeve wall thickness ({sw:.2f} mm) is below required hoop thickness "
            f"({t_hoop:.2f} mm); 831.4.2(j) / 841.1.1 is not satisfied.",
        )
    elif not end_weld_ok:
        wf = float(end_fillet_leg_mm or 0.0)
        msg = _vmsg(
            lang,
            f"Uç fillet kaynak bacağı ({wf:.2f} mm), ASME B31.8-2025 Para 831.4.2(j) "
            f"aralığı ({leg_min:.2f}–{leg_max:.2f} mm = 1.0t+gap … 1.4t+gap) dışındadır.",
            f"End fillet weld leg ({wf:.2f} mm) is outside the ASME B31.8-2025 Para 831.4.2(j) "
            f"range ({leg_min:.2f}–{leg_max:.2f} mm = 1.0t+gap … 1.4t+gap).",
        )
    elif not face_ok:
        msg = _vmsg(
            lang,
            f"Uç yüz kalınlığı ({end_face_mm:.2f} mm), 1.4 × hoop kalınlığı sınırını "
            f"({end_face_limit:.2f} mm) aşıyor; pah/inceltme yapılmalıdır.",
            f"End face thickness ({end_face_mm:.2f} mm) exceeds the 1.4 × hoop thickness limit "
            f"({end_face_limit:.2f} mm); chamfer/thinning is required.",
        )
    elif not chamfer_ok:
        msg = _vmsg(
            lang,
            "Pah/bevel açısı yaklaşık 45 dereceden küçük; 831.4.2(j)(3) sağlanmıyor.",
            "Chamfer/bevel angle is less than about 45 degrees; 831.4.2(j)(3) is not satisfied.",
        )
    else:
        if check_end_weld:
            msg = _vmsg(
                lang,
                f"Uç fillet kaynak bacağı {leg_min:.2f}–{leg_max:.2f} mm, etkin boğaz "
                f"{throat_min:.2f}–{throat_max:.2f} mm; uç yüz ≤ {end_face_limit:.2f} mm. "
                "831.4.2(j) uç kaynak/uç yüz tasarımı sağlanıyor.",
                f"End fillet weld leg {leg_min:.2f}–{leg_max:.2f} mm, effective throat "
                f"{throat_min:.2f}–{throat_max:.2f} mm; end face ≤ {end_face_limit:.2f} mm. "
                "831.4.2(j) end weld/end face design is satisfied.",
            )
        else:
            msg = _vmsg(
                lang,
                f"Basınçlı manşon hoop et kalınlığı sağlanıyor (t_hoop = {t_hoop:.2f} mm, E = {E:.2f}).",
                f"Pressurized sleeve hoop wall thickness is satisfied (t_hoop = {t_hoop:.2f} mm, E = {E:.2f}).",
            )

    return {
        "method": "pressurized_hot_tap_sleeve" if check_end_weld else "pressurized_sleeve_hoop",
        "t_hoop_mm": round(t_hoop, 3),
        "S_allowable_MPa": round(S_allow, 3),
        "end_face_limit_mm": round(end_face_limit, 3),
        "end_face_mm": (round(end_face_mm, 3) if end_face_mm is not None else None),
        "end_fillet_leg_min_mm": round(leg_min, 3),
        "end_fillet_leg_max_mm": round(leg_max, 3),
        "end_fillet_leg_entered_mm": (round(float(end_fillet_leg_mm), 3) if end_fillet_leg_mm is not None else None),
        "effective_throat_min_mm": round(throat_min, 3),
        "effective_throat_max_mm": round(throat_max, 3),
        "chamfer_deg": chamfer_deg,
        "gap_mm": gap,
        "sleeve_od_mm": D_s,
        "E_factor": E,
        "hoop_ok": hoop_ok,
        "face_ok": face_ok,
        "chamfer_ok": chamfer_ok,
        "end_weld_ok": end_weld_ok,
        "check_end_weld": bool(check_end_weld),
        "pass": passed,
        "status": _vmsg(lang, "UYGUN", "COMPLIANT") if passed else _vmsg(lang, "YETERSİZ", "INSUFFICIENT"),
        "recommendation": msg,
        "clause": clause or "ASME B31.8-2025 Para 831.4.2(j)(1)-(3) ve Mandatory Appendix I, Fig. I-1.1-4",
    }


def compare_scenarios(results: list, lang: str = "tr") -> Dict[str, Any]:
    """
    Faz 3 What-If: Birden fazla analiz sonucunu yan yana karsilastiran saf fonksiyon.

    results: analyze() ciktilarinin listesi (en az 1). Ayni sonuc dikey satirlara,
    senaryolar yatay sutunlara dizilir.

    Karsilastirilan metrikler: status, A_req, A_avail, Missing, Need_Reinf,
    Stress_Ratio, d_ratio, wt_h_net, A1, A2, A3, A4, is_exempt.
    """
    results = [r for r in results if r]
    if not results:
        return {"rows": [], "count": 0}

    metrics = [
        ("status", _vmsg(lang, "Durum", "Status")),
        ("Stress_Ratio", _vmsg(lang, "Stres Oranı", "Stress Ratio")),
        ("d_ratio", _vmsg(lang, "d/D Oranı", "d/D Ratio")),
        ("A_req", _vmsg(lang, "Gerekli Alan (A_req, mm²)", "Required Area (A_req, mm²)")),
        ("A_avail", _vmsg(lang, "Mevcut Alan (A_avail, mm²)", "Available Area (A_avail, mm²)")),
        ("Missing", _vmsg(lang, "Eksik Alan (mm²)", "Missing Area (mm²)")),
        ("Need_Reinf", _vmsg(lang, "Takviye Gerekli", "Reinforcement Required")),
        ("is_exempt", _vmsg(lang, "Standart Muafiyet", "Standard Exemption")),
        ("wt_h_net", _vmsg(lang, "Ana Hat Net Kalınlık (mm)", "Header Net Wall Thickness (mm)")),
        ("A1", "A1 (mm²)"),
        ("A2", "A2 (mm²)"),
        ("A3", "A3 (mm²)"),
        ("A4", "A4 (mm²)"),
    ]

    rows = []
    for key, label in metrics:
        row = {"metrik": label}
        for i, res in enumerate(results):
            row[f"scenario_{i}"] = res.get(key)
        rows.append(row)

    return {
        "rows": rows,
        "count": len(results),
        "names": [_vmsg(lang, f"Senaryo {i + 1}", f"Scenario {i + 1}") for i in range(len(results))],
    }
