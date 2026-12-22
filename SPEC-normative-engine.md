# Spec: Normative & Mathematical Precision (`normative-engine`)

## 1. Objective
ASME B31.8-2025 (*Gas Transmission and Distribution Piping Systems*) standardına tam normatif uyum sağlamak üzere hesaplama motorundaki (`engine.py`, `engine_math.py`) ve karar matrisi arayüzündeki (`ui/ui_decision_matrix.py`) normatif uyumsuzlukları, formül sapmalarını ve kloz hatalarını gidermek.

### Kullanıcı ve Sistem Değeri
- Boru hattı mühendisleri, denetim kuruluşları (BOTAŞ, EPDK, TÜV, DNV) ve lisanslı tasarımcılar için resmi raporda üretilen her bir kloz atfının ve mukavemet değerinin ASME B31.8-2025 ile harfiyen örtüşmesini sağlamak.
- Güvenlik ve yorulma analizlerinde risk oluşturan ampirik SIF (Gerilme Yoğunlaşma Faktörü) ve eksik hidrotest çarpanlarını standart formülleriyle düzeltmek.

---

## 2. Tech Stack & Commands
- **Dil & Çalışma Zamanı:** Python 3.10+ (Standart Kütüphane: `math`, `typing`, `logging`, `dataclasses`)
- **Test Çerçevesi:** `pytest` (Mevcut taban: 391 test)
- **Komutlar:**
  - Tam Test Koşumu: `python3 -m pytest tests/`
  - Bu Modüle Özel Testler: `python3 -m pytest tests/test_normative_engine.py -v`
  - Uygulama Başlatma: `streamlit run app.py`

---

## 3. Project Structure & Dosya Sorumlulukları
```
engine.py                  → Karar matrisi kuralları, Tablo 831.4.2-1 klozları, hidrotest çarpanları, sleeve A4 delik boyutu
engine_math.py             → ASME B31.8 Mandatory Appendix E Tablo E-1 analitik SIF formülleri (compute_branch_sif)
ui/ui_decision_matrix.py   → Karar matrisi kloz açıklamaları ve Tablo 831.4.2-1 görsel tablosu (engine ile senkron)
tests/test_normative_engine.py → Bu spesifikasyon için yazılacak yeni ve bağımsız doğrulama testleri
```

---

## 4. Code Style & Uygulama Detayları

### 4.1. Appendix E SIF Formülleri (ASME B31.8-2025 Tablo E-1)
Ampirik çarpanlar kaldırılacak; standartın kapalı formülleri uygulanacaktır:
```python
def compute_branch_sif(
    header_od: float,
    header_wt: float,
    branch_od: float,
    branch_wt: float,
    fitting_type: str = "fabricated",
    pad_thickness: float = 0.0,
) -> dict[str, float]:
    """ASME B31.8-2025 Mandatory Appendix E, Table E-1 SIF calculation.
    
    Returns:
        dict: {"i_i": in_plane_sif, "i_o": out_plane_sif, "flexibility_char": h}
    """
    T = header_wt
    r2 = (header_od - header_wt) / 2.0  # mean radius of header
    
    if fitting_type in ("welding_tee", "extruded_header"):
        # ASME B16.9 welded tee or extruded outlet header
        h = 4.4 * (T / r2)
    elif fitting_type in ("reinforcing_pad", "saddle") and pad_thickness > 0:
        # Pad or saddle reinforced fabricated tee
        Te = pad_thickness
        h = ((T + 0.5 * Te) ** 2.5) / ((T ** 1.5) * r2)
    elif fitting_type in ("weldolet", "sockolet", "threadolet", "o-let"):
        # Integrally reinforced fitting (MSS SP-97 / B31.8)
        h = 3.3 * (T / r2)
    else:
        # Unreinforced fabricated tee
        h = T / r2
        
    h = max(0.001, h)
    i_o = max(1.0, 0.9 / (h ** (2.0 / 3.0)))
    i_i = max(1.0, 0.75 * i_o + 0.25)
    return {"i_i": round(i_i, 3), "i_o": round(i_o, 3), "flexibility_char": round(h, 4)}
```

### 4.2. Tablo 841.3.2-1 Hidrostatik Saha Testi Çarpanları
```python
_HYDROTEST_FACTORS = {
    "Class 1": 1.25,  # Div 1 & Div 2 su testi (hava testi hariç)
    "Class 2": 1.25,
    "Class 3": 1.50,  # ASME B31.8 Tablo 841.3.2-1 (eski 1.40 düzeltildi)
    "Class 4": 1.50,  # ASME B31.8 Tablo 841.3.2-1 (eski 1.40 düzeltildi)
}
```

### 4.3. Tablo 831.4.2-1 Kloz Atıfları Revizyonu (2026-12-22 Denetim Güncellemesi)
- `d/D` oranı nominal NPS çaplarıyla hesaplanır (özel OD'de gerçek OD oranına düşülür; `d_ratio_basis`).
- **Gerilme $> 50\%$, $d/D > 0.50$:** Ped ve eyer kesinlikle yasaktır (`831.4.2(a)` → `overall_pass = False`). Hot Tap'te fabrika Welding Tee de yasaktır.
- **Gerilme $> 50\%$, $0.25 < d/D \le 0.50$:** Kloz zinciri: `["831.4.2(b)", "831.4.2(e)", "831.4.2(j)", "831.4.2(k)"]`.
- **Gerilme $> 50\%$, $d/D \le 0.25$:** Kloz zinciri: `["831.4.2(c)", "831.4.2(d)", "831.4.2(e)", "831.4.2(j)", "831.4.2(k)"]`.
- **Gerilme $20\% - 50\%$, $0.25 < d/D \le 0.50$:** `["831.4.2(i)", "831.4.2(j)", "831.4.2(k)"]`.
- **Gerilme $\le 20\%$, $d/D > 0.50$:** Dairesel `REINFORCING PAD` çevrenin yarısını aşıyorsa (`D_pad > π·D/2`) tam manşon zorunludur (`831.4.2(h)` → `overall_pass = False`). `SADDLE` için `D_pad` eksenel uzunluktur.
- **Para 831.4.2(d) & (g) (Seçenek A):** `NPS ≤ 2, d/D ≤ 0.25` (Hot Tap dışı) → `reinf_waiver_clause="831.4.2(d)"`. `SR ≤ 0.20, d/D ≤ 0.50` (Hot Tap dışı) → `P ≤ 690 kPa` ise `reinf_waiver_clause="831.4.2(g)"`, `P > 690 kPa` ise muhafazakâr alan hesabı uygulanır (`A1..A4` korunur).
- **Tam Kuşatma `A1`:** Fig. I-1.1-3 Note (1) yalnız basınçlı tee tipinde `A1 = 0` ister; basınç tutmayan `FULL ENCIRCLEMENT SLEEVE` (New Construction) için ASME Appendix F Example 2/2M gereği `A1 = (H − t) × d` sayılır; Hot Tap'te muhafazakâr repo kabulu ile `A1 = 0` kalır.
- **Para 831.4.1(c)/(d)(3)/(e):** `d_hole` (ID) ve manşon `L_zone` korozyon sonrası net cidarla hesaplanır; `A3` dış kaynağı yalnızca `±d_opening` içinde kalan kısmıyla sayılır; `A4` radyal kalınlığı `L` ile sınırlanır.
- **Para 831.4.2(j) & 841.1.1:** Basınçlı manşon hoop kontrolü hem Hot Tap hem New Construction'da çalışır; Hot Tap'te uç kaynak bacağı `[1.0t+gap, 1.4t+gap]` aralığında doğrulanır.
- **Para 831.4.2(k)(2):** Olet `fitting_smys < run_smys` ise muafiyet düşürülür.

### 4.4. Branşman Açısı ($\beta < 85^\circ$) Para 831.4.1(l) Uyarısı
`engine.py` içinde $\beta < 85^\circ$ olduğunda sonuç nesnesine ve `messages` listesine şu standart uyarısı eklenecektir:
`"ASME B31.8 Para 831.4.1(l): Branşman açısı 85°'nin altındadır (β = {beta}°). Standart gereği bireysel inceleme ve FEA analizi ile takviye yeterliliği doğrulanmalıdır."`

### 4.5. Appendix F Sleeve $A_4$ Alanında Delik Boyutu
Manşon efektif boyu hesabında delik boyutu:
`cutout_width = max(d_hole, branch_od)` olarak hesaplanacaktır.

---

## 5. Testing Strategy
1. **Prove-It Testleri (`tests/test_normative_engine.py`):**
   - Test 1: Tablo E-1 SIF formüllerinin standart test durumlarında ($T=10mm, r_2=250mm$) doğru $h, i_i, i_o$ vermesi ve $\ge 1.0$ sınırını koruması.
   - Test 2: Class 3 ve Class 4 hidrotest basıncının $1.50 \times MOP$ hesaplanması.
   - Test 3: Tablo 831.4.2-1 tüm stres/çap hücrelerinde kloz zincirlerinin doğrulanması (özellikle $S > 50\%, d/D > 0.5$ için `831.4.2(a)` varlığı ve ped yasağı).
   - Test 4: $\beta = 60^\circ$ verildiğinde `Para 831.4.1(l)` uyarısının mesajlarda yer alması.
   - Test 5: Sleeve $A_4$ hesabında `cutout_width = branch_od` doğrulaması.
2. **Regresyon Koruması:**
   - Mevcut 391 testin tamamı çalıştırılacak; kloz zinciri veya hidrotest faktörü değişikliğinden etkilenen testler standart değerlerine güncellenecek, hiçbir test atlanmayacak veya silinmeyecektir.

---

## 6. Boundaries (Sınırlar)
- **Always (Daima Yap):**
  - Tüm değişiklikleri `engine.py` ve `engine_math.py` seviyesinde yap.
  - UI ile motor arasındaki veri sözleşmesini (`Output Contracts`) eksiksiz koru.
  - Her değişiklik sonrası `python3 -m pytest tests/` çalıştır.
- **Ask First (Önce Sor):**
  - `evaluate_decision_matrix` veya `analyze` fonksiyonlarının dönüş tipi yapısını değiştirmek gerekirse sor.
- **Never (Asla Yapma):**
  - Standart formüllerini basitleştirmek veya ampirik kestirmeler kullanmak.
  - `engine.py` içerisine Streamlit (`st.*`) importu eklemek.
  - Test toleranslarını gevşetmek.

---

## 7. Success Criteria (Kabul Kriterleri)
- [ ] `engine_math.py` içindeki SIF fonksiyonu ASME B31.8 Tablo E-1 formülleriyle çalışıyor.
- [ ] `_HYDROTEST_FACTORS` Class 3 ve 4 için kesinlikle 1.50.
- [ ] Tablo 831.4.2-1 klozları standart metniyle birebir örtüşüyor (`831.4.2(a)`, `(b)`, `(c)`, `(h)`, `(i)`).
- [ ] $\beta < 85^\circ$ için Para 831.4.1(l) uyarısı üretiliyor.
- [ ] Sleeve efektif boy hesabında branşman dış çapı kullanılıyor.
- [ ] 391 mevcut test + yeni normatif testler (%100 başarıyla) geçiyor.

---

## 8. Assumptions & Open Questions

### Assumptions (Kabuller):
1. Hidrostatik test ortamı sahada standart olarak **su** kabul edilmektedir (büyük çaplı iletim hatlarında gaz/hava mukavemet testi özel izin gerektirir).
2. MSS SP-97 fitting'ler (Weldolet vb.) için takviye karakteristiği çarpanı $h = 3.3 (T/r_2)$ kabulü endüstri standardı integral takviye yaklaşımıdır.
3. Bu modüldeki düzeltmeler Streamlit arayüz kodunu bozmaz, yalnızca veri sözleşmesindeki kloz ve sayısal sonuçları zenginleştirir.

### Open Questions (Sorular):
1. Hidrostatik testte Class 1 Div 1 için hava testi opsiyonu ($1.10 \times MOP$) ek bir seçenek olarak UI'da sunulsun mu, yoksa standart su testi ($1.25$) varsayılan olarak kalsın mı? (Öneri: Su testi 1.25 varsayılan olsun, hava testi istisnası not olarak düşülsün).
