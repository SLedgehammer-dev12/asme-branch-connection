# ASME B31.8 Pipeline Designer V3.8.1

ASME B31.8-2025 standardına göre branch connection tasarımı, alan telafisi (Area Replacement) ve fitting seçimi için expert-assist aracı.

## Özellikler

- **İki aşamalı akış**: Karar matrisi (Table 831.4.2-1) → Alan telafisi hesabı
- **Akıllı fitting seçimi**: Stres oranı ve çap oranına göre öneriler
- **Dinamik Aşama 2 formu**: Fitting'e göre kaynak/pad/manşon alanları + motor boyut önerileri (`propose_fitting_dimensions`)
- **d_hole kabulü (Aşama 1)**: ID (B31.8 varsayılanı, Set-On) / OD (Set-In, muhafazakâr)
- **Alan telafisi**: A_req, A_avail, A1-A4, eksik alan, muafiyet durumu
- **2D/3D görselleştirme**: Fitting-aware kesit (Appendix F / Fig. I-1.1-1) + gerçek manşon boyutlu 3D CAD
- **HTML rapor**: Clause trace, varsayımlar, Final Action ile indirilebilir rapor
- **Malzeme uyumluluğu**: API 5L, ASTM A106/A333/A312/A790 ve fitting karşılıkları
- **Hot Tap desteği**: Canlı hat bağlantıları için özel kurallar
- **Güncelleme kontrolü**: Açılışta sessiz GitHub Releases sorgusu (opt-out) + yeni sürüm bildirimi ve platforma uygun indirme linki
- **Logbook**: Çalışma geçmişi kaydetme/yükleme
- **Progress göstergesi**: 3 adımlı ilerleme takibi
- **TR/EN arayüz**: Girdiler, öneriler, karar matrisi ve diyagram etiketleri iki dilli (`locales/*.json`)
- **Birim tutarlılığı**: Imperial modda giriş ve sonuçlar in/psi/°F; motor daima mm/MPa ile hesaplar
- **Performans**: 2D/3D figürler, HTML rapor ve fitting boyut önerisi cache'li; analiz sırasında spinner
- **Güvenlik**: HTML rapor escaping, dosya adı sanitizasyonu, HTTPS link allowlist, JSON girdi doğrulaması
- **Normatif uyum**: ASME B31.8-2025 Table 841.3.2-1 hidrotest, Table E-1 SIF, Table 831.4.2-1 kloz zincirleri

## Kurulum

```bash
git clone https://github.com/SLedgehammer-dev12/asme-branch-connection.git
cd asme-branch-connection
pip install -r requirements.txt
streamlit run app.py
```

## Test

```bash
pytest tests/ -v --tb=short
```

## EXE Build

```bash
python build_exe.py                # onefile: dist/ASME_Branch_Connection_V3(.exe)
python build_exe.py --mode=onedir  # AV dostu klasor cikti
```

Yayın paketleri (GitHub Actions, sürüm numaralı):
- `ASME_Branch_Connection_v<surum>_Windows_x64.exe` (tek dosya)
- `ASME_Branch_Connection_v<surum>_Windows_x64_Portable.zip` (AV dostu onedir)
- `ASME_Branch_Connection_v<surum>_macOS_AppleSilicon_ARM64.dmg`

## Proje Yapısı

```
app.py                 → Streamlit ana giriş
engine.py              → Hesaplama motoru (Barlow, DM, area replacement, rapor)
engine_math.py         → Saf hesap fonksiyonları (SIF, hot tap P_safe, split tee)
engine_contracts.py    → Tip güvenli dataclass kontratları
units.py               → Metric/Imperial birim dönüşümleri
report_pdf.py          → PDF hesap föyü üreticisi (ReportLab)
fitting_database.py    → NPS/OD, schedule, malzeme, fitting boyut verileri
ui/                    → Streamlit UI bileşenleri
data/                  → JSON veri dosyaları (NPS, schedule, malzeme katalogları)
tests/                 → Pytest testleri (755 test)
reporting/             → Raporlama katmanı (HTML + PDF üreticileri)
i18n.py                → Türkçe/İngilizce dil desteği (locales/*.json)
cad_svg.py             → Bağımlılıksız 2D kesit şeması (SVG + PDF vektör)
assets/                → Fitting görselleri (SVG)
logs/                  → Logbook yönetimi
docs/                  → Geliştirme dökümanları
```

## Sürüm Geçmişi

- **v3.11.0** (2026-12-22): Kapsamlı ASME B31.8-2025 & çoklu mod UI denetimi — basınçsız `FULL ENCIRCLEMENT SLEEVE` için `A1 = (H−t)·d` (Appendix F Ex. 2M), `d/D` nominal NPS oranı (`actual_od` fallback), korozyonlu `d_hole` & manşon `L_zone`, `w_outer` zon kırpması (`831.4.1(d)(3)`), `T_s ≤ L` tavanı (`831.4.1(e)`), açılı branş pad projeksiyonu (`β < 90°`), `Fig. I-1.1-2` dış kaynak min. bacakları, `831.4.2(a)/(h)` sert FAIL, `831.4.2(j)` uç kaynak & `841.1.1` New Construction basınçlı manşon hoop kontrolü, `831.4.2(k)(2)` zayıf Olet, `831.4.2(d)/(g)` Seçenek A muafiyeti, `DM FAIL`/birim/popover/state düzeltmeleri ve Appendix F Ex. 1M & 2M regresyon testleri.
- **v3.8.1** (2026-12-21): Motor & standart düzeltmeleri (kesirli NPS `2 1/2`/`3 1/2`, açılı Split Tee `d_opening`, Hot Tap `E_h` & `P_safe`, NACE sertlik kontrolü, `overall_pass`, RMS hidrotest & akış uyarıları), **2D/3D Hesap HUD'u ve gerçekçi 3D CAD** (Blinn-Phong aydınlatma, boru ucu pahı, ASME B16.5 flanş, 3D kaynak yakaları, açılı `β` geometri düzeltmeleri ve çakışmasız 3D etiketler), **ayarlardan seçilebilir arayüz modları** (Klasik / Kılavuzlu Sihirbaz / Canlı CAD Stüdyosu / Saha-Tablet Modu), UI/Imperial birim ve Step 3 veri akışı düzeltmeleri, atomik logbook & PyInstaller paketleme sertleştirmesi, Python 3.11 CI uyumluluk düzeltmesi ve 700 testlik genişletilmiş E2E paketi
- **Geliştirme dalı** (2026-10-23): Normatif düzeltmeler (hidrotest 1.25/1.50, SIF d/D çarpanı kaldırıldı, DM kloz zincirleri), Step 1/2/3 state sınırı, figür/rapor cache, TR/EN i18n, imperial girişler, güvenlik sertleştirmesi, NaN/zero guard'ları, test sertleştirmesi (691 test)
- **v3.8.0** (2026-09-22): Mimari — HTML/PDF raporlama katmanı `reporting/` paketine taşındı (engine bağımsız), Türkçe/İngilizce i18n (`locales/*.json` + sidebar dil seçici)
- **v3.7.0** (2026-09-22): Tema seçici (Açık/Koyu/Sistem + vurgu rengi), Fig. I-1.1-3 Note 1 uyarınca tam kuşatma A1=0, Para 831.4.1(l) 85° kuralı, MSS SP-97 d/D>0.5 muafiyet düşürme, gerçek birim sistemi (imperial) entegrasyonu, step-3 sonuç ekranı, tekil rapor metadata kartı, 2D fitting profili + ölçü okları, raporlara SVG/vektör kesit gömme
- **v3.6.1** (2026-09-22): Güncelleme kontrolü (GitHub Releases, sürüm tek kaynağı `version.py`, opt-out), `L_eff = min(L₁,L₂)` alan zonu düzeltmesi, A1/A2/A3/A4 sayısal hesap detayları (UI + HTML + PDF), PDF Türkçe font desteği
- **v3.6.0** (2026-08-24): Duplex A815 desteği, malzeme karşılaştırma düzeltmesi, zone/muafiyet tutarlılığı, hot-tap gerçek CE, hidrotest & raporlama
- **v3.5.0** (2026-08-24): Hot tap P_safe derating, heat-sink termal analiz, Split Tee uç/alan doğrulaması, EN/API/A516 malzeme kataloğu, fitting'e özel 3D CAD
- **v3.4.0** (2026-08-20): Modüler motor (engine_math), tip güvenli kontratlar, H₂S sour otomasyonu, SIF & birleşik gerilme, what-if, PDF föy
- **v3.3.0** (2026-08-18): ASME B31.8 standart faktörleri (T/E/F), 2D kesit diyagramı, sour metalurji, multiplatform release
- **v3.2.0** (2026-06-30): Analiz sonuçları gösterimi, HTML rapor indirme, UI iyileştirmeleri
