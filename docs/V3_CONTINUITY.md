Single-page alt bar + gercekci 2D/3D (2026-10-28):

1. Tek sayfa duzen: bolumler alt alta; ekranin altinda sabit bar (3 anchor + "Hesaplamayi sifirla"), IntersectionObserver ile aktif bolum.
2. 2D kesit Plotly yerine temiz SVG (`ui/ui_2d_section.py`): A1-A4 renkli bolgeler, olculer, legend.
3. 3D kesit Plotly yerine canvas cutaway (`ui/ui_3d_viewer.py`, WPS/Radiography referansli); secili fitting icin kompakt 3D onizleme.
4. Dogrulama: `python3 -m pytest tests/ -q` -> 676/676 PASSED.

Sticky adim bari + Shell hot-tap + gorsel iyilestirme (2026-10-28):

1. Sticky/clickable 3 adim bari (`?step=N#step-N`), aktif/tamamlanan durum, deep-link fallback guard'lari.
2. Shell DEP 31.38.60.10 / ASME B31.3 hot-tap P_safe: `P = 2*S*E*t/(D-2*Y*t)`, Y=0.4, 7.0 MPa cap; E tek kez. Hot-tap uyarisi bilgi kartina cevrildi.
3. Secili fitting icin teknik temsil gorseli; oneri karti caption'i fitting adiyla.
4. 2D kesit sadeleştirildi (A1-A4 renk/legend/annotations); 3D modele kesit duzlemi eklendi.
5. Dogrulama: 658/658 PASSED.

E2E ve calistirma (2026-10-28):

1. `tests/test_e2e_flow.py`: TR tam akis (Adim 1→2→sonuc + yonetici ozeti), EN tam akis ve saved-inputs→tam akis AppTest testleri.
2. `d_hole` radio'sindaki `format_func` kaldirildi; ID/OD aciklamasi caption'a tasindi (AppTest uyumu, ayni bilgi).
3. Dogrulama: `python3 -m pytest tests/ -q` -> 644/644 PASSED.

Motor i18n tamamlandi (2026-10-26):

1. `InputValidator`, hot-tap welding/flow, cutter, safe pressure, pressurized sleeve, sour service ve `compare_scenarios` metinleri TR/EN.
2. UI `analyze`/DM/validator/sour cagrilarina `lang=get_language()` gecirildi.
3. Diagramlara "olculer sematik ve mm cinsindendir" notu eklendi (tam imperial CAD olcekleme ayri refactor).
4. Dogrulama: 641/641 PASSED.

Kalanlarin kapatilmasi (2026-10-26):

1. Extruded outlet SIF: Table E-1 (s.153) `h=(1+r0/r2)*(T/r2)` eklendi. Split-tee `3.8*T/r2`'nin standartta olmadigi PDF ile dogrulandi (heuristic olarak isaretli).
2. Tam yukleme senkronu: teknik widget key'leri + `_preapply_saved_inputs`; basinc/faktor/tolerans ve boru secimleri kalici olarak geri yukleniyor.
3. Sleeve basinc radio geri yukleme; birim degisiminde `tech_design_temp`/`tech_ca` key'leri unit-suffixed.
4. Gercek PyInstaller onefile build PASS: `dist/ASME_Branch_Connection_V3` (133 MB). `pyinstaller` requirements-dev'e eklendi.
5. Dogrulama: `python3 -m pytest tests/ -q` -> 641/641 PASSED.

# V3 Continuity Log

Bu dosya, programi gelistirirken oturumlar arasi devamlılık saglamak icin tutulur.
Yeni bir session basladiginda ilk olarak bu dosya, sonra ilgili kod dosyalari okunmalidir.

## Nasil Kullanilacak

Her anlamli gelistirme sonrasinda bu dosyada su alanlar guncellenmeli:

- `Current Status`
- `Last Completed Work`
- `Open Items`
- `Next Recommended Step`
- `Session Log`

Amaç:

- nerede kaldigimizi kaybetmemek
- ayni isi tekrar tekrar analiz etmemek
- sonraki oturumda hizli devam edebilmek
- kararlarin neden alindigini unutmayi onlemek

## Read First

Yeni bir sessionda asagidaki sirayla ilerle:

1. `docs/V3_CONTINUITY.md`
2. `docs/V3_BACKLOG.md`
3. `skills/b31-8-branch-tool-builder/SKILL.md`
4. `skills/b31-8-branch-tool-builder/references/repo-map.md`
5. Gerekirse `skills/b31-8-branch-tool-builder/references/standards-map.md`
6. Sonra ilgili kod dosyasi: `app.py`, `engine.py`, `fitting_database.py`

## Current Status

Tarih: 2026-10-23

Aktif surum: **V3.8.0** (614 otomatik test). Iki asamali akis korunuyor:

- Asama 1: Decision matrix / recommendation
- Asama 2: Area replacement / reinforcement analysis + sonuc gosterimi
- HTML rapor indirme UI'a eklendi

V3 tarafinda su gelistirme aktif durumda:

- Analiz sonuclari goruntuleme eklendi (A_req, A_avail, A1-A4, Need_Reinf, is_exempt)
- HTML rapor indirme butonu aktif
- Fitting secimi vs karar matrisi karsilastirmasi gosteriliyor
- Progress indicator (3 adim) eklendi
- Sidebar logbook bolumu sadelestirildi
- Recommendation kartlarinda oncelik rozetleri eklendi

## Last Completed Work

Ek UX duzeltmesi (2026-10-26, devam 10):

1. Logbook/JSON yuklemesinde boru secim kutulari (standard/grade/NPS/WT/seam) yuklenen veriyle senkronlanir; geometri forma yansir.
2. Dogrulama: 629/629 PASSED.

Ek UX donguleri (2026-10-26, devam 9):

1. Karar matrisine "nasil okunur?" rehberi eklendi (eksenler, bolgeler, ★, en kisitlayici bolge) (`ux13.*`).
2. Yukleme sonrasi `saved_inputs` temizleniyor; "uygulandi" mesaji kalici olarak tekrarlanmiyor.
3. Dogrulama: 629/629 PASSED; locale 401 anahtar TR/EN parite.

Ek i18n dongusu (2026-10-26, devam 8):

1. EN modda oneri kartlarindaki `Desc` ve `Assumptions` cevirisi (12 kayit) `ui_utils.RECOMMENDATION_I18N` ile eklendi; kapsam/tutarlilik testleri.
2. Dogrulama: 629/629 PASSED.

Ek UX donguleri (2026-10-26, devam 7):

1. What-If bolumune aciklama, oturum-notu ve TR/EN etiketler eklendi (`ux12.*`).
2. Dogrulama: 625/625 PASSED; locale 399 anahtar TR/EN parite.

Ek UX donguleri (2026-10-26, devam 6):

1. JSON/logbook yuklemede "sayfayi yenileyin" adimi kaldirildi; girdiler otomatik uygulanip Step 1'e donuluyor (st.rerun).
2. SMYS katalogdan farkliysa "ozel/derated" gostergesi eklendi.
3. Dogrulama: 625/625 PASSED; locale 391 anahtar TR/EN parite.

Ek i18n/netlik donguleri (2026-10-26, devam 5):

1. Sonuc sekmeleri icin "ne gosterir" ipucu; rapor/PDF indirme butonlari ve basliklari, yeni analiz ve duzenleme etiketleri `ux10.*` ile i18n'lendi.
2. Dogrulama: 625/625 PASSED; locale 389 anahtar TR/EN parite.

Ek UX/QA donguleri (2026-10-26, devam 4):

1. Sonuc ekranina uyari/hata sayisi ozeti, standart+surum+tarih damgasi ve "secilen fitting vs onerilen" rozeti eklendi.
2. Dogrulama: 625/625 PASSED; locale 379 anahtar TR/EN parite.

Ek UX/QA donguleri (2026-10-26, devam 3):

1. Sonuc ekranina "Sonuclari kontrol etme sirasi" checklist'i eklendi.
2. HTML/PDF indirme butonlarinin altina ne icerdigini aciklayan caption'lar eklendi.
3. `tests/test_app_smoke.py`: EN moda gecis smoke testi (0 exception, STEP 1 etiketi).
4. Dogrulama: 625/625 PASSED; locale 375 anahtar TR/EN parite.

Ek UX/QA donguleri (2026-10-26, devam 2):

1. Yonetici ozetine "Onerilen fitting + stres orani + d/D" satiri eklendi (`ux7.exec_ratios`).
2. Dogrulama: 624/624 PASSED.

Ek UX/QA donguleri (2026-10-26, devam):

1. Fitting secim kutusunda karar matrisi onerileri ⭐ ile isaretlenir; secim uyum rozeti.
2. `tests/test_app_smoke.py`: Step 1 → Step 2 → sonuc render smoke testi.
3. Dogrulama: `python3 -m pytest tests/ -q` → 624/624 PASSED.

Ek UX/QA donguleri (2026-10-26):

1. Step 3 yonetici ozeti altina "Analiz girdileri" ozeti (`ux6.result_inputs`).
2. Fitting secimi ile karar matrisi uyum rozeti (uyumlu/uyumsuz + muhendislik gerekcesi notu) (`ux6.fitting_*`).
3. `tests/test_ux_helpers.py`: `_match_rule`, `get_clause_note`, karsilastirma tablosu Oncelik kolonu regression testleri.
4. Dogrulama: `python3 -m pytest tests/ -q` → 623/623 PASSED.

Ek saglamlastirma donguleri (2026-10-26):

1. `tests/test_app_smoke.py`: Streamlit `AppTest` ile uygulama acilisi + Step 1 gecisi (0 exception).
2. `use_container_width` → `width="stretch"` (21 kullanim; Streamlit 1.57 deprecation temizlendi).
3. `reporting/html.py`: rapora "Yönetici Özeti" (sonuc, A_req/A_avail, marj, sonraki adim).
4. Kalan "AŞAMA 2" butonu → `t("recs.btn_step2", "Adım 2: ...")`; Step 2 ustune girdi ozeti (`ux6.input_summary`).
5. Dogrulama: `python3 -m pytest tests/ -q` → 618/618 PASSED.

20 UX iyilestirme dongusu (2026-10-23) — yeni ozellik yok, sadece anlasilirlik:

1. C1-C4: kritik girdi "neyi etkiler" help/caption'lari; F/T/CA/beta/d-D aralik ipuclari; adim baslik/aciklamalari; "Adim" terminolojisi.
2. C5-C8: karar matrisi mevcut nokta etiketi + lejant; "bu ne anlama geliyor" ozeti; kloz "neden gecerli" baglami; oneri karti "neden bu oneri" + boyut.
3. C9-C12: karsilastirma tablosuna Oncelik kolonu + trade-off caption; yonetici ozeti (PASS/FAIL, fitting, DM, marj, aksiyon); alan telafisi sade dil yorumu; "standart maddesi vs repo varsayimi" iz ayrimi.
4. C13-C16: dogrulama hatalarina aksiyon caption'i; bos/hata durumunda sonraki adim; logbook durum etiketleri (Uygun/Uyarili/Uygun Degil) + yukleme aciklamasi; 2D/3D diyagram "ne gosteriyor" caption'lari.
5. C17-C20: kritik metrik help'leri + metin tabanli durum; `us.fmt_*` ile tutarli format; "3 adimda kullanim ve terimler" onboarding/sozluk expander'i.
6. i18n: 45 yeni `ux1..ux5` anahtari; locale 362 anahtar TR/EN parite.
7. Dogrulama: `python3 -m pytest tests/ -q` → 614/614 PASSED.

Not: C5-C12 kod degisiklikleri subagent ag hatasi nedeniyle dogrudan uygulandi; C9-C12 icin locale anahtarlari onceden eklenmisti.

10 Donguluk parti (2026-10-23):

1. Diagram i18n (`ui_diagram*`, 101 anahtar) + parity testi.
2. `_cached_fitting_dimensions` (propose cache) + parity testi.
3. Guvenlik: `_https_or_none`, generic update hatasi, logbook escaping + testler.
4. Custom-F ust sinir uyarisi (fabricated/crossing 0.60) + testler.
5. Hot-tap cutter no-op cagrisi kaldirildi + guidance testi.
6. NaN/sifir guard'lari (`calc_t_req`, `evaluate_decision_matrix`/`analyze` FAIL) + testler.
7. JSON yukleme `validate_saved_inputs` (49 test) + app entegrasyonu.
8. PDF spinner + generic hata + rapor cache spinner.
9. README/backlog/requirements-dev/continuity guncellendi.
10. Paketleme dry-run: `datas`/`hiddenimports`/locale/assets tam; blocker yok.

Dogrulama: `python3 -m pytest tests/ -q` → 614/614 PASSED. Locale: 292 anahtar, TR/EN setleri esit.

Dongu 3C-2b-2b (i18n — karar matrisi):

1. `ui/ui_decision_matrix.py`: `ASME_CLAUSE_REFERENCES_EN` (12 kloz) ve `FITTING_CHARACTERISTICS_EN` (5 fitting) eklendi; `get_language()` ile secim yapan `_clause_references()` / `_fitting_characteristics()` yardimcilari.
2. Tablo basliklari, plot basligi/eksen/hover/annotation etiketleri `t("dm.*")` ile sarildi (22 anahtar).
3. `tests/test_dm_i18n.py` eklendi (anahtar parite, EN yapi, Turkce karakter guard).
4. Dogrulama: `python3 -m pytest tests/ -q` → 522/522 PASSED.

Dongu 3C-2b-2a (i18n — oneri karti):

1. `ui/ui_utils.py`: oncelik rozetleri, "Teknik temsil", standart/boyut/varsayim basliklari, malzeme karsilastirma basligi `t("card.*")` ile sarildi; 14 anahtar eklendi.
2. `render_trace_block` varsayilan basligi cagri aninda `t()` ile cozuluyor.
3. Dogrulama: `python3 -m pytest tests/ -q` → 512/512 PASSED.

Dongu 3C-2b-1 (i18n — oneri paneli):

1. `ui/ui_recommendations.py`: statik Turkce metinler `t("recs.*")` ile sarildi; 29 anahtar `locales/tr.json` + `en.json`'a eklendi.
2. Motor/kloz dinamik metinleri (`rec.Desc`, `format_clause_reference`) kapsam disi birakildi.
3. Dogrulama: `python3 -m pytest tests/ -q` → 512/512 PASSED (recs anahtar-parite testi eklendi).

Dongu 3C-2a (i18n — girdi ekrani):

1. `ui/ui_inputs.py`: tum kullanici-gorunur Turkce metinler `t("inputs.*", "<TR>")` ile sarildi; 55 yeni anahtar `locales/tr.json` + `locales/en.json`'a eklendi.
2. SMYS AST testi `t(...)` cagrilarini cozecek sekilde guncellendi; i18n anahtar-parite testi eklendi.
3. Dogrulama: `python3 -m pytest tests/ -q` → 510/510 PASSED.

Dongu 3C-3 (fitting formu birim tutarliligi, hesap sonucu degismedi):

1. `_render_fitting_form`: kaynak bacagi, pad/mans on kalinligi ve capi, fitting SMYS girisleri mm/in ve MPa/psi olarak unit-aware; imperial girisler motora mm/MPa cevrilerek gidiyor.
2. Dogrulama: `python3 -m pytest tests/ -q` → 508/508 PASSED.

Dongu 3C-1 (birim tutarliligi, hesap sonucu degismedi):

1. `ui/ui_inputs.py`: SMYS girisleri MPa/psi (imperial'da psi girilip MPa'ya cevrilir; key `us.system` icerir); manuel OD/WT girisleri mm/in; OD/WT/SMYS caption'lari `us.fmt_*`.
2. `ui/ui_analysis.py`: Hot Tap on isitma (°C/°F), isi girdisi (kJ/mm / kJ/in), akis (m/s / ft/s) unit-aware; fitting oneri caption'lari `us.fmt_length/fmt_area`.
3. Dogrulama: `python3 -m pytest tests/ -q` → 508/508 PASSED.

Dongu 4 (test sertlestirme):

1. `tests/test_dm_contracts.py` (yeni): her oneri icin Type/Priority/Desc/Std/Img/Dims/DetailedData/ClauseTrace/Assumptions sozlesmesi; Priority (Mandatory/Recommended/Primary+Alternative); d/D=0.50, stress=0.20/0.50/1.00 ve >1.0 sinirlari.
2. Golden alan sayilari (unreinforced + pad 24x8) ve bilinmeyen malzeme CE=0.38 fallback.
3. Hidrotest Class 1-4 uctan uca.
4. Dogrulama: `python3 -m pytest tests/ -q` → 508/508 PASSED.

Dongu 3B (UI performans, hesap sonucu degismedi):

1. `ui/ui_analysis.py`: 2D/3D figürleri `@st.cache_data` ile cache'lendi; HTML rapor tum girdileri anahtar alan cache'li wrapper'a tasindi; `eng.analyze` etrafina `st.spinner` eklendi.

Dongu 2 (normatif, lisansli PDF ile dogrulandi — hesap/oneri sonucu degisti):

1. `engine.py` `_HYDROTEST_FACTORS`: Table 841.3.2-1 (s.54) → Class1=1.25, Class2=1.25, Class3=1.50, Class4=1.50 (onceki 1.10/1.25/1.40/1.40).
2. `engine_math.py` `compute_branch_sif`: standarda aykiri `0.5*(1+d/D)` carpani kaldirildi; MSS SP-97 olet icin `ii=io`. Split-tee `3.8*T/r2` degeri Table E-1'de yok; `shortcut:` ile isaretlendi (degistirilmedi).
3. `engine.py` `DECISION_MATRIX_RULES`: Table 831.4.2-1 (s.30) kloz zincirleri; ≤%20 uc d/D alt bandina ayrildi (11 kural); tum hucrelere (j),(k), >%50/>%50'ye (f) eklendi; 20-50%/25-50'deki hatali (e) kaldirildi.
4. `select_smart_fitting`: kural disi ikinci kloz izi zenginlestirmesi kaldirildi (tek kaynak).

Dongu 3A (UI state machine, hesap sonucu degismedi):

1. `app.py`: pipe formu yalnizca Step 1'de render edilir; Step 2/3 session_state geometrisini kullanir (logbook fallback korunur).
2. `ui/ui_recommendations.py`: Step 2 `dm_results`'i yalnizca teknik girdiler/geometri degismediyse tekrar kullanir (`_dm_inputs_stale`); degisirse yeniden hesaplar.
3. `ui/ui_analysis.py`: `analyze` oncesi run/branch session_state'e yazilir (Step 3 bayat geometri onlendi).
4. `reporting/html.py`: NPS / seam_type / thickness_basis alanlari da escape edildi.

Dogrulama:
- `python3 -m pytest tests/ -q`: 468/468 PASSED
- Yeni testler: normatif (hidrotest, SIF golden, 9-hucre kloz dongusu), stale-DM helper, rapor escaping

Dongu 1 (guvenlik + crash + sozlesme, hesap sonucu degismedi):

1. `ui/ui_analysis.py`: eksik `length_mm_to_in` importu (Step 3 metrik ekranindaki NameError) duzeltildi; `_safe_filename` ile PDF/HTML dosya adlarinda path traversal engellendi.
2. `reporting/html.py`: rapor metadata alanlari `html.escape` ile kacirildi (stored XSS kapatildi).
3. `engine_contracts.py`: `PipeSpecification.to_dict()` geriye uyumlu olarak buyuk harf motor anahtarlarini da uretiyor; `pipe_spec_from_dict` round-trip calisiyor.
4. `engine.py`: `InputValidator.validate()` NaN/sonsuz/sayisal olmayan girdileri reddediyor (formul degismedi).

Dogrulama:
- `python -m py_compile` tum degisen modullerde basarili
- `python3 -m pytest tests/ -q`: 424/424 PASSED (`tests/test_security_regressions.py` eklendi)

## Acik Kalanlar

- Diagram etiketleri `mm` gosteriyor (imperial modda da); birim farkindaligi ayri bir dongu.
- `engine.py` `DECISION_MATRIX_RULES` Desc/Assumptions Turkce kaliyor (motor-seviyesi i18n tasarimi gerekir).
- `ui_decision_matrix.py` modul seviyesinde iki assert var (TR/EN anahtar paritesi); test de ayni seyi dogruluyor — ileride kaldirilabilir.
- `ui/ui_recommendations.py` icinde `render_trace_block("Decision Matrix Clause Trace")` basligi sabit Ingilizce.
- `locales/tr.json`/`en.json` icinde `inputs.section_title` anahtari kullanilmiyor (temizlenebilir).
- Dongu 3C-4 (birim): imperial'da weld-leg/pad girisleri in'e yuvarlanir; kullanicinin alani elle onaylamasi ~0.25 mm'ye kadar sapma yaratabilir (metrik etkilenmez).
- `recommendations` `Dims` alanı yalnızca TEE/OLET/SLEEVE iceren Type'larda doluyor; yeni bir Type eklenirse sessizce bos kalabilir.
- SIF golden testleri motorun kendi formulleriyle tutarliligi kilitliyor; lisansli metne karsi bagimsiz dogrulama degil.
- Split-tee `h=3.8*T/r2` heuristic'i Table E-1'de yok — lisansli kaynakla değiştirilmeli.
- Extruded outlet `h` formülü PDF OCR nedeniyle dogrulanamadi.
- `engine.py` override katmani temizlenebilir (ayri bir refactor sprinti)
- PDF/DOCX rapor ciktilari eklenebilir
- EXE build yeniden yapilmali (build-deploy agent)

## Bir Sonraki Adim

- Diagram birim farkindaligi (imperial) ve motor-seviyesi i18n tasarimi
- Split-tee `3.8*T/r2` / extruded outlet `h` icin lisansli kaynak dogrulamasi
- `python build_exe.py` ile gercek EXE/DMG build ve smoke test

## Important Implementation Note

`engine.py` icinde eski encoding izleri ve mevcut yapiyi bozmama ihtiyaci nedeniyle V3 davranisinin bir kismi dosya sonuna eklenen override katmani ile genisletildi.

Bu su an icin bilincli bir tercih:

- mevcut davranisi kirmadan ilerlemeyi saglar
- riskli buyuk refactor yapmadan V3 ozelliklerini eklemeye izin verir

Ama ileride temizlenmesi iyi olur:

- uygun bir refactor sprintinde `engine.py` icindeki override katmani ana class govdesine geri alinabilir

## Active Constraints

Projede su mimari korunmali:

- `engine.py`: hesap ve muhendislik mantigi
- `fitting_database.py`: veri tabani / boyut / malzeme tabloları
- `app.py`: sadece input, gosterim ve rapor baglama

Korunmasi gereken veri kontratlari:

- `run_data`
- `branch_data`
- `st.session_state.step`
- `st.session_state.dm_results`
- `st.session_state.eng_kwargs`

Muhendislik davranis kurallari:

- UI tarafinda yeni muhendislik karari uretilmemeli
- Standard clause ile repo heuristic acikca ayrilmali
- Belirsiz durumda zorla uygunluk karari verilmemeli

## Files Touched Recently

Son oturumlarda anlamli degisiklik goren dosyalar:

- `app.py`
- `engine.py`
- `docs/V3_CONTINUITY.md`

Destekleyici ama henuz degistirilmeyen ana dosyalar:

- `fitting_database.py`
- `build_exe.py`
- `ASME_Branch_Connection_V3.spec`

## Verified Commands

Son gecerli dogrulamalar:

```powershell
python -m py_compile app.py engine.py fitting_database.py launcher.py build_exe.py
```

Ornek smoke test mantigi:

- `PipelineExpertEngine.evaluate_decision_matrix(...)`
- `PipelineExpertEngine.analyze(...)`
- ciktilarda `ClauseTrace`, `Assumptions`, `Final_Action` alanlarini kontrol et

## Open Items

Su anda mantikli sonraki gelistirme alanlari:

1. `app.py` icindeki buyuk step-2 blogunu fonksiyonlara ayir
2. Recommendation kartlari icindeki tekrarli UI kodunu daha temiz hale getir
3. `engine.py` override katmanini ileride daha temiz bir refactor ile ana class icine tasimayi degerlendir
4. Motor seviyesi regression testleri ekle
5. Rapor ve trace alanlarini test edilebilir hale getir

## Next Recommended Step

En mantikli bir sonraki adim:

`app.py` dosyasini modulerlestirmek.

Ozellikle su bolumler ayrilmaya uygun:

- decision matrix render
- recommendation card render
- fitting input section
- final analysis render

Bu, backlogdaki `UI kodunu modulerlestir` maddesiyle de direkt uyumlu.

## Known Risks / Watchouts

- `engine.py` icindeki eski encoding izleri yama uygularken bazen satir eslesmesini zorlastiriyor.
- Geniş capli refactor yaparken mevcut iki asamali akis bozulmamali.
- `is_exempt` davranisi repo yorumu iceriyor; standart zorunlulugu gibi sunulmamalı.
- Hot tap icin `A1 = 0.0` mantigi repo muhafazakar kabulu olarak anlatilmali.

## Session Log

### 2026-10-23 - 20 UX anlasilirlik dongusu

Yapilanlar:
- Girdi/adim netligi, karar matrisi ve oneri gerekceleri, sonuc yorumu, hata yonlendirmesi, logbook, diyagram aciklamalari, onboarding/sozluk
- Yeni ozellik yok; 45 yeni i18n anahtari (locale 362, TR/EN parite)
- QA: 614/614 PASSED
- Not: subagent ag hatasi nedeniyle C9-C20 dogrudan uygulandi; canli Streamlit smoke testi yapilmadi

### 2026-10-23 - 10 Donguluk otonom parti

Yapilanlar:
- D1 diagram i18n, D2 propose cache, D3 guvenlik, D4 custom-F, D5 cutter, D6 NaN guard, D7 JSON validation, D8 UI polish, D9 docs, D10 packaging dry-run
- 614/614 test PASSED; locale 292 anahtar TR/EN esit
- Yeni test dosyalari: test_diagram_i18n, test_engine_guards, test_ui_utils (+ guncellenenler)
- Acik: diagram imperial birimleri, motor dinamik i18n, split-tee/extruded SIF, gercek EXE build

### 2026-10-23 - Dongu 3C-2b-2b (i18n karar matrisi)

Yapilanlar:
- Kloz referanslari ve fitting karakteristikleri TR/EN paralel sozluk + dil secici
- Tablo/plot etiketleri `t("dm.*")` (22 anahtar)
- `tests/test_dm_i18n.py` (10 test: parite, yapi, Turkce karakter guard)
- QA: 522/522 PASSED
- Acik: diagram i18n (3C-2b-3), motor dinamik metinleri

### 2026-10-23 - Dongu 3C-2b-2a (i18n oneri karti)

Yapilanlar:
- `ui_utils.py` oncelik rozetleri ve statik basliklar `t("card.*")` (14 anahtar)
- `render_trace_block` basligi cagri aninda cevriliyor
- QA: 512/512 PASSED
- Acik: decision matrix + diagram i18n; motor dinamik metinleri

### 2026-10-23 - Dongu 3C-2b-1 (i18n oneri paneli)

Yapilanlar:
- `ui_recommendations.py` statik metinleri `t("recs.*")` (29 anahtar, TR/EN)
- recs anahtar-parite testi eklendi
- QA: 512/512 PASSED
- Acik: decision matrix + ui_utils + diagram i18n; motor/kloz dinamik metinleri

### 2026-10-23 - Dongu 3C-2a (i18n girdi ekrani)

Yapilanlar:
- `ui_inputs.py` kullanici metinleri `t("inputs.*")` ile sarildi (55 anahtar, TR/EN)
- SMYS AST testi `t()` cagrilarini cozecek sekilde guncellendi; anahtar-parite testi eklendi
- QA: 510/510 PASSED
- Acik: `ui_recommendations.py`, `ui_decision_matrix.py`, diagram i18n (3C-2b)

### 2026-10-23 - Dongu 3C-3 (fitting formu birimleri)

Yapilanlar:
- Kaynak bacagi / pad-mans on / fitting SMYS girisleri unit-aware
- Imperial girisler motora mm/MPa cevrilerek gidiyor; metrik davranis ayni
- QA: 508/508 PASSED
- Acik: i18n (3C-2)

### 2026-10-23 - Dongu 3C-1 (birim tutarliligi)

Yapilanlar:
- Input ve sonuc ekranlarinda mm/MPa/°C etiketleri unit-aware hale getirildi
- Metric davranis byte-identical; imperial SMYS psi girisli, motor MPa aliyor
- QA: 508/508 PASSED
- Acik: i18n (3C-2), weld-leg/pad input birimleri (3C-3)

### 2026-10-23 - Dongu 3B + 4 (performans + test)

Yapilanlar:
- Dongu 3B: 2D/3D figür ve HTML rapor cache (`@st.cache_data`), `analyze` spinner
- Dongu 4: DM kontrat/Priority, sinir degerleri, golden alan sayilari, CE fallback, hidrotest uctan uca
- QA: 508/508 PASSED
- Not: 3C (birim/i18n) ve split-tee/extruded SIF dogrulamasi acik

### 2026-10-23 - Dongu 2 + 3A (normatif + UI state)

Yapilanlar:
- Dongu 2: ASME B31.8-2025 PDF'den (Table 841.3.2-1 s.54, Table E-1 s.153-154, Table 831.4.2-1 s.30) hidrotest carpanlari, SIF ve DM kloz zincirleri duzeltildi
- Dongu 3A: Step 1/2/3 state siniri, `dm_results` stale korumasi (`_dm_inputs_stale`), run/branch persist
- QA: 468/468 PASSED; code-reviewer bulgusu (bayat DM) kapatildi
- Not: hesap sonucu degisti (hidrotest P_test ve olet SIF); geri almak icin bu commit oncesi HEAD'e donulebilir

### 2026-10-23 - Dongu 1 (guvenlik + crash + sozlesme)

Yapilanlar:
- `orchestrator` ajani eklendi (primary, onay kapili delegasyon)
- 4 paralel salt-okunur denetim (engine/DM, UI/UX, guvenlik, test bosluklari)
- Dongu 1 uygulandi: `length_mm_to_in` crash, HTML XSS, PDF path traversal, contract round-trip, NaN guard
- 15 yeni regresyon testi (`tests/test_security_regressions.py`)
- `python3 -m pytest tests/ -q`: 424/424 PASSED

Not: Dongu 2'deki hidrotest carpanlari celiskisi bilerek ertelendi; hesap sonucunu degistirdigi icin once standart PDF'den teyit gerekiyor.

### 2026-03-14

Yapilanlar:

- proje yapisi ve backlog tekrar incelendi
- repo icin skill rehberi kullanildi
- decision matrix ve final analysis ciktilarina trace/assumption alanlari eklendi
- UI tarafinda trace gosterimi eklendi
- HTML rapor zenginlestirildi
- continuity dosyasi olusturuldu
- Asama 2 icin secilen fitting ile karar matrisi onerileri karsilastirilmaya baslandi
- Secim karar matrisine uymasa bile hesap devam ediyor; sonuc, mesaj ve rapor tarafinda muhendislik uyarisi veriliyor
- Pipe-grade ve fitting/material-grade tablolari ayrildi
- Stainless ve duplex dahil daha zengin mekanik/kimyasal malzeme katalogu eklendi
- Manuel geometri icin nominal-equivalent NPS esleme mantigi eklendi

Not:

- gelecekte yeni bir oturum baslarken bu dosya okunup buradaki `Next Recommended Step` uzerinden devam edilebilir

### 2026-03-14 - UI Gorsel ve Dil Duzenlemesi

Yapilanlar:
- `app.py` dosyasi temiz UTF-8 metinlerle yeniden duzenlendi ve kullaniciya gorunen ana etiketlerdeki Turkce karakter sorunlari giderildi
- Recommendation kartlari daha temiz bir gorunum ve ortak render yardimcilari ile toparlandi
- `assets/` altina her fitting icin yeni SVG tabanli, golgeli ve yari-izometrik 3B hissi veren teknik gorseller eklendi:
  - `tee.svg`
  - `split_tee.svg`
  - `sleeve.svg`
  - `repad.svg`
  - `weldolet.svg`
  - `sockolet.svg`
- `engine.py` icindeki recommendation gorsel eslemeleri PNG yerine yeni SVG gorsellere yonlendirildi
- Sidebar logosu da yeni `tee.svg` gorseline tasindi

Dogrulama:
- `python -m py_compile app.py engine.py fitting_database.py launcher.py build_exe.py`

Acik kalanlar:
- HTML rapor metninin tam Turkce yerellesmesi istenirse `engine.py` altindaki override rapor katmani ayrica temizlenmeli
- `launcher.py` ve bazi yorum satirlarinda kalan mojibake kalintilari sadece gelistirici tarafinda; kullanici akisina etkisi yok

Bir sonraki adim:
- Yeni SVG fitting gorselleri icin kart ustune kisa aciklama rozetleri eklenebilir
- HTML rapor dili tamamen Turkcelestirilebilir

### 2026-09-22 - V3.6.0 tutarlilik ve kritik TypeError duzeltmesi

Yapilanlar:
- KRITIK: `ui/ui_recommendations.py::render_step2_recommendations` imzasina `hot_tap_flow_ms`, `hot_tap_fluid`, `hot_tap_d_pen_mm`, `split_tee_type` parametreleri eklendi (app.py step-2 cagrisindaki `TypeError` giderildi); bu alanlar `st.session_state.eng_kwargs`'a da yaziliyor.
- `ui/ui_analysis.py`: hidrotest metnindeki sabit "1.25x MAOP" yerine konum sinifina gore dinamik `test_factor`; metalurji sekmesinde sabit kimya yerine `PIPE_MATERIALS_PROPS`'tan gercek boru kimyasi/mekanik degerleri kullaniliyor.
- Surum etiketi kaymasi giderildi (`build_exe.py`, `launcher.py` -> V3.6.0); bayat `ASME_Branch_Connection_V3.spec` guncellendi.
- Dokuman/test sayisi tutarliligi: README (319 test + surum gecmisi), `data/README.md`, `requirements-dev.txt`, `release.yml`, `V3_BACKLOG.md`.
- `.continue/mcpServers/new-mcp-server.yaml` repo takibinden cikarildi.

Dogrulama:
- `python -m pytest tests/ -v --tb=short` (yeni UI imza kontrat testi dahil)

Acik kalanlar:
- Duzeltme sonrasi Windows/macOS EXE yeniden derlenmeli (build-deploy).

Bir sonraki adim:
- `build_exe.py` ile yeni EXE paketi olustur ve step1->step2 smoke test yap.

### 2026-09-22 - Basinc dayanimi yetersizliginde uyari + devam (status WARNING)

Yapilanlar:
- `engine.py::evaluate_decision_matrix`: Basinc dayanimi yetersizligi (`wt_net < t_req`) artik `errors` degil `warning`; `status` `"OK"` yerine `"WARNING"` doner ve hesap DEVAM eder. Net cidar <= 0 ve tasarim sicakligi > 232 C hala `"FAIL"` (durur).
- Yeni cikti alanlari: `Pressure_Adequate`, `pressure_adequate_h`, `pressure_adequate_b`.
- `stress_ratio > 1.0` durumunda DM bucket eslesmesi icin `min(stress_ratio, 1.0)` kullanilir; `Stress_Ratio` ciktisi gercek kalir, ayrica kritik asiri gerilme mesaji uretilir. Saf `_match_decision_matrix_rule` davranisi degismedi.
- `analyze()`: WARNING'de devam eder, `status` ve `Pressure_Adequate` alanlarini tasir; bilgilendirme mesaji ekler.
- UI: `ui_recommendations.py` step-2 WARNING banner'i; `ui_analysis.py` guard'lari `("OK","WARNING")` kabul eder ve basinc yetersizligi icin kirmizi banner gosterir.
- Rapor: HTML `status_text` ve danger-box; PDF dossier'e `Basinc Dayanimi Yeterli` satiri.

Dogrulama:
- `python -m pytest tests/ -q`: 334/334 PASSED (3 test WARNING davranisina guncellendi, 5 yeni regresyon testi eklendi).

Acik kalanlar:
- Duzeltme sonrasi Windows/macOS EXE yeniden derlenmeli (build-deploy).

Bir sonraki adim:
- `build_exe.py` ile yeni EXE paketi olustur ve basinc-yetersiz senaryosunu UI'da smoke test et.

### 2026-09-22 - ASME B31.8-2025'e hizalama, PCC-2 kaldirildi, split tee alan yontemi

Yapilanlar:
- Referanslar ASME B31.8-2020'den **B31.8-2025**'e hizalandi (README, app, release.yml, SKILL, standards-map).
- **ASME PCC-2 tamamen kaldirildi**; yalnizca ASME B31.8-2025 kullanilir. ASME B31.3 bransman hesabi ileriki faza birakildi.
- **Split tee / full encirclement muafiyeti kaldirildi**: `is_exempt` listesinden cikarildi; `evaluate_complete_encirclement_reinforcement()` (Appendix F, Fig. F-2.1.5-1) alan yontemi eklendi (New Construction + Hot Tap).
- **Basincli hot tap tee mansoni** icin `evaluate_pressurized_hot_tap_sleeve()` (Para 831.4.2(j), Fig. I-1.1-4): 1.0t+gap…1.4t+gap uc kaynak bacagi, 0.7t…1.0t bogaz, uc yuz <=1.4x hoop, pah >=45.
- Muafiyet yalnizca B16.9 tee ve MSS SP-97 olet/sockolet icin kaldi; olet icin Para 831.4.2(k) kosu/2 uyarisi eklendi; Para 831.4.2(d) <=NPS2 bilgisi eklendi.
- Kaynak boyutu Fig. I-1.1-1 (W1 = 3B/8, min 6.35 mm) / I-1.1-2 / I-1.1-4'e gore yeniden yazildi; `Fig. I-4` ve yanlis `831.4.2(h)` atiflari duzeltildi.
- B31.8-native secim: `split_tee_type` (Type A/B) -> `sleeve_pressure_containing` (bool). `d_hole_type` varsayilani ID.
- HTML/PDF rapor: Barlow Durum sutunu gercek basinc uygunluguna gore; split tee bolumu Appendix F alani + (j) kontrolleri; muafiyette Missing=0.

Dogrulama:
- `python -m pytest tests/`: 334/334 PASSED (yeni `tests/test_b31_8_branch.py` + guncellenen split tee/weld testleri).
- AppTest smoke: Hot Tap + SPLIT TEE (basincli) -> analysis OK, is_exempt False, alan ve (j) kontrolleri uretiliyor, exception yok.

Acik kalanlar:
- Duzeltme sonrasi Windows/macOS EXE yeniden derlenmeli (build-deploy).

Bir sonraki adim:
- `build_exe.py` ile yeni EXE paketi olustur; split tee alan ve (j) raporunu UI'da dogrula.

### 2026-09-22 (2) - d_hole Aşama 1'e tasinmasi, propose_fitting_dimensions, dinamik Aşama 2 formu, 2D/3D ust kapsam

Yapilanlar:
- **engine**: `_compute_d_hole()`, `_base_area_terms()`, `propose_fitting_dimensions()` eklendi; `analyze()` bu ortak fonksiyonlara refactor edildi (form/analiz parite garantisi). Return'e `d_hole_basis` eklendi. `engine_contracts` default `d_hole_type="ID"`.
- **UI (Aşama 1)**: `d_hole` radio (ID/OD) boru girdi formuna tasinir; `render_pipe_inputs()` uc deger dondurur; step1/step2/fitting imzalari + eng_kwargs + JSON kaydet/yukle guncellendi.
- **UI (Aşama 2)**: eski d_hole radio silindi; `FITTING_FORM_SPEC` ile fitting'e gore dinamik form (weld/pad/sleeve_radio); `propose_fitting_dimensions` onerileri number_input varsayilani + "Otomatik hesaplanan" caption. **SADDLE kaynak formu bug'i duzeltildi**; fabrika tee kaynak formu bilincli yok. Manşon basinç radio session_state uzerinden sidebar/form senkron.
- **2D (ui_diagram)**: `fitting_type`/`d_hole_type`/`op_type`/explicit `branch_angle_deg`; fitting-aware A4 etiketi (Ped vs Manşon), **weep hole yalniz REINFORCING PAD**; Appendix F 2d manşon seridi; baslik Appendix F / Fig. I-1.1-1 (eski "Fig. F-1 / I-4" silindi); `d (ID/OD)` etiketi; ucgen fillet; muaf/(j) baslik notu.
- **3D (ui_diagram_3d)**: gercek `sleeve_length_mm`/`T_sleeve_mm` (tahmin `*0.6` ve `l_sleeve=max(d_pad,...)` kaldirildi); `is_type_b` -> `pressure_containing`; `op_type` ile (j) hover; kaynak halka yaricapi fitting'e gore + min W1; `l_header >= L_sleeve+pay`; `d_hole` dash halkasi.

Dogrulama:
- `python -m pytest tests/ -q`: **348/348 PASSED** (+14 yeni: test_propose_dimensions 6, test_fitting_form_spec 4, ui_contracts +1, phase3 diagram +3).
- `py_compile` tum degisen modullerde OK.

Acik kalanlar:
- Duzeltme sonrasi Windows/macOS EXE yeniden derlenmeli (build-deploy); yeni modul yok (`propose` engine icinde), spec degismez.

Bir sonraki adim:
- `build_exe.py` ile yeni EXE paketi olustur; Aşama 1 d_hole + Aşama 2 oneri caption'larini UI'da smoke test et.

### 2026-09-22 (3) - L_eff = min(L1,L2), alan hesap detaylari (UI + HTML + PDF), PDF Turkce font

Yapilanlar:
- **engine (`_base_area_terms`)**: `L_eff = min(L₁, L₂)` tanimi eklendi; **A2 artik bu etkin zon yuksekligini kullanir** (once yalniz L₂). `analyze()` return'ine `L_eff` ve **`area_details`** eklendi. Bu, onceki oturumda kaldirilan `min(L1,L2)` karisiminin bilincli geri alinmasidir; pad yolu artik sleeve yolundaki Appendix F `L_zone = min(2.5·T_h, 2.5·T_b + t_sleeve)` ile kavramsal olarak hizalidir (pad: net kalinlik bazli, sleeve: nominal bazli — raporda fitting tipine gore gercek deger gosterilir).
- **`area_details`** (UI + HTML + PDF ortak kaynak): her biri `formula` (sayisal ikame) iceren `zone` (L₁, L₂, L_eff; sleeve ise L_zone) ve `components` (A1/A2/A3/A4) listeleri + `is_exempt`, `A_req`, `A_avail`, `basis`.
- **HTML rapor**: alan tablosu `area_details` ile sayisal ikameye cevrildi; A1=0 gerekcesi (Hot Tap / yetersiz net kalinlik), A2 `L_eff`, A4 pad/sleeve dalina gore ayrisir; yeni **"Takviye Bolge Limitleri"** tablosu; muafiyette `info-box`.
- **UI (`ui_analysis`)**: L₁/L₂ etiketleri **net kalinlik** (`wt_h_net`/`wt_b_net`) olarak netlestirildi; stale "min(L₁,L₂)=36.70" celiskisi giderildi (artik gercek min); yeni **"Alan Telafisi Hesap Detaylari (sayisal ikame)"** expander; metrik basligi "Etkin Takviye Zonu (L_eff)".
- **PDF (`report_pdf`)**: **"Alan Telafisi Detayi"** ve takviye bolge limitleri tablolari eklendi; **Turkce karakter icin Unicode TTF font kaydi** (macOS Arial → Windows Arial/Segoe → Linux DejaVu/Liberation → `assets/`), Helvetica mojibake'i giderildi; HTML indirme acik `utf-8` byte + `charset` mime.
- **release.yml** notu guncellendi (min karisimi ifadesi duzeltildi).

Dogrulama:
- `python -m pytest tests/ -q`: **356/356 PASSED** (+8 yeni/guncel: L_eff min + A2 regresyonu, area_details pad/sleeve/exempt, HTML sayisal detay, PDF detay tablosu, PDF Turkce font).
- `py_compile` tum degisen modullerde OK; HTML/PDF ornek cikti uretildi (Turkce karakterlerle).

Acik kalanlar / not:
- `L_eff` ve dolayisiyla **A2/A_avail/Missing** degistigi icin L1<L2 olan tasarimlarda PASS/FAIL sonucu degisebilir (muhafazakar yon).
- EXE yeniden derlenmeli (build-deploy); yeni modul yok, spec degismez.

Bir sonraki adim:
- `build_exe.py` ile paketle; UI expander + HTML/PDF sayisal detaylari son kullanici smoke testi.

### 2026-09-22 (4) - Surum tek kaynagi (version.py) + guncelleme kontrolu + v3.6.1

Yapilanlar:
- **`version.py`** (yeni, tek kaynak): `__version__="3.6.1"`, `__version_label__`, `APP_NAME`, `REPO_SLUG`, `RELEASES_PAGE`. Sabit "V3.6.0" stringleri baglandi (`app.py`, `launcher.py`, `engine.py` rapor, `ui/*` docstring/versiyon).
- **`update_checker.py`** (yeni, Streamlit bagimsiz): `_parse_semver`/`compare_versions`, `fetch_latest_release` (stdlib `urllib` + **certifi** CA; macOS framework Python SSL sorunu giderildi), `select_platform_asset` (Windows/macOS ARM64/macOS Intel), `check_for_update` (offline/rate-limit/parse hatasinda sessiz `status="error"`), TTL onbellek (`clear_cache`).
- **`ui/ui_update.py`** (yeni): sidebar "🔄 Güncelleme" bolumu — kurulu surum, **opt-out** "Açılışta güncelleme kontrolü" (varsayilan acik), "Güncellemeleri kontrol et" butonu, yeni surumde banner + release notlari / platforma uygun asset indirme linki. `app.py` sidebar'inda cagrilir.
- **Paketleme**: `build_exe.py` + `*.spec`'e `version.py`, `update_checker.py`, `certifi`, `ui.ui_update` eklendi; `file_version_info.txt` 3.6.1.0; `requirements.txt` → `certifi`.
- **Testler**: `tests/test_update_checker.py` (13 test: semver parse/compare, platform asset, update_available/up_to_date/offline, TTL onbellek) + `version.py` format testi.

Dogrulama:
- `python -m pytest tests/ -q`: **369/369 PASSED**.
- Canli guncelleme kontrolu: `status="up_to_date"` (kurulu 3.6.1 vs release 3.6.0), macOS ARM64 asset dogru eslesti.
- AppTest smoke: sidebar guncelleme bolumu + manuel buton, exception yok.

Acik kalanlar:
- EXE/paket yeniden derlenmeli (build-deploy) ve `v3.6.1` tag ile GitHub release tetiklenmeli.

Bir sonraki adim:
- `git tag v3.6.1` + push → `release.yml` Windows + macOS paketlerini uretip release yayinlar.

### 2026-09-22 (5) - v3.7.0: tema, normatif duzeltmeler, UI butunlugu, 2D CAD/rapor gorselleri

Yapilanlar (Faz A-D):
- **A - Tema:** `ui/theme.py` (Açık/Koyu/Sistem + vurgu rengi, merkezî CSS), `.streamlit/config.toml`; `launcher.py` sabit tema argumanlari kaldirildi; eksik `rec-card`/`highlight-box` CSS siniflari tanimlandi.
- **B - Normatif/hesap:**
  - Fig. I-1.1-3 Note (1): tam kuşatma altinda boru metali takviye sayilmaz → `evaluate_complete_encirclement_reinforcement(count_pipe_metal=False)` ile **A1 = 0** (analyze/propose parite).
  - Manşon efektif uzunlugu: fiziksel acikli `opening = max(d, branşman OD)`.
  - Kloz referanslari: `ASME_CLAUSE_REFERENCES` + `DECISION_MATRIX_RULES` gercek 831.4.2 lettering'ine gore duzeltildi (uydurma basliklar kaldirildi).
  - Para 831.4.1(l): β < 85° icin "bireysel muhendislik calismasi + yeterli takviye" uyarisi; β < 45° FEA (repo yorumu) etiketi; ClauseTrace/Final_Action guncellendi.
  - MSS SP-97 d/D > 0.5: muafiyet otomatik onaylanmaz → `is_exempt=False`, "ek muhendislik degerlendirmesi gerekli".
  - `_AREA_METHOD_NOTES` guncellendi (A1=0 gerekcesi, OD bazli efektif uzunluk).
- **C - UI butunlugu:**
  - C1: analiz sonrasi `step=3`; step-3 temiz sonuc/rapor ekrani (girdi formu gizli) + "Yapilandirmayi Duzenle".
  - C2: HTML+PDF icin **tek raporlama metadata karti** (proje/dokuman/rev/hazirlayan/kontrol/onay).
  - C3: manuel guncelleme kontrolunde `st.toast` (yeni surum / guncel / hata).
  - C4: gercek birim sistemi: imperial'de basinc (psi), sicaklik (°F), korozyon payi (in) cevrilir; sonuc metrikleri in/in² gosterilir; `units.py` alan donusumleri eklendi.
  - C5: teknik girdiler ana ekrana ("Proje Parametreleri" expander) tasindi; sidebar = proje ayarlari + veri/logbook + tema + guncelleme.
- **D - CAD/rapor:**
  - D1: 2D kesite weldolet/sockolet/welding tee profilleri + `WT_h`/`WT_b`/`T_p` olcu oklari.
  - D2: `cad_svg.py` (harici bagimliliksiz sematik geometri) → HTML raporuna inline **SVG**, PDF'e ReportLab **vektor** cizim; kaleido kullanilmadi (EXE boyutu).
  - `analyze()` ciktisina `selected_fitting_type` eklendi.

Dogrulama:
- `python -m pytest tests/ -q`: **382/382 PASSED** (+4 cad_svg, +1 PDF sema, +B regresyonlari).
- AppTest smoke: tema (dark), imperial, tam akis (step 1→2→3), rapor uretimi, exception yok.
- HTML'de `<svg>` gomulu; PDF sema uretimi hatasiz.

Acik kalanlar:
- EXE/paket yeniden derlenmeli ve `v3.7.0` tag ile release tetiklenmeli.

Bir sonraki adim:
- Faz E (mimari): HTML raporunu motordan ayirma + i18n (v3.8.0).

### 2026-09-22 (6) - v3.8.0: raporlama katmani ayrildi + i18n

Yapilanlar (Faz E):
- **E1 - Raporlama katmani:** `generate_html_report` govdesi (309 satir) `engine.py`'den cikarildi → **`reporting/html.py`** (`build_html_report(ctx, run, branch, res, ...)`, engine duck-typing ile ctx olarak gecirilir). `report_pdf.py` → **`reporting/pdf.py`**; kok `report_pdf.py` geriye uyumlu shim (public API re-export). `ui/ui_analysis.py` yeni modulu kullaniyor. `engine.generate_html_report` ince sarmalayici (geriye uyumluluk).
- **E2 - i18n:** **`i18n.py`** (`t()`, `get_language()`, `set_language()`, JSON yukleme, TR'ye geri dusus, `sys._MEIPASS` uyumlu); **`locales/tr.json`** + **`locales/en.json`** (app/inputs/sidebar/theme/update/report anahtarlari); sidebar'a **Dil / Language** secici. app.py, ui_inputs, ui_update, ui/theme ana metinleri `t()` uzerinden.
- **Paketleme:** `build_exe.py` + `*.spec`'e `reporting/`, `i18n.py`, `locales/` eklendi.

Dogrulama:
- `python -m pytest tests/ -q`: **388/388 PASSED** (+6 i18n testi).
- AppTest smoke: EN + dark + imperial + tam akis (step 1→2→3) → header'lar Ingilizce, sonuc uretiliyor, exception yok.
- Rapor: `reporting.html.build_html_report` dogrudan cagri + `engine` wrapper esdeger; HTML'de gomulu SVG.

Acik kalanlar:
- i18n ilk faz: app/inputs/sidebar/theme/update/report anahtarlari cevrildi; motor mesajlari ve derin teknik metinler Turkce (sozluk genisletilerek tamamlanacak).
- EXE/paket yeniden derlenmeli ve `v3.8.0` tag ile release tetiklenmeli.

Bir sonraki adim:
- i18n sozluklerini genisletmek (engine mesajlari + rapor govdesi) ve kalan UI metinlerini tasimak.

### 2026-09-23 (7) - Paketleme: surumlu .exe + onedir Portable.zip + macOS .dmg

Yapilanlar:
- **`build_exe.py`**: `--mode=onefile|onedir` argumani (varsayilan onefile); onedir icin ayri isim (`ASME_Branch_Connection_V3_onedir`). Windows `file_version_info.txt` artik **`version.py`'den otomatik uretilir** (elle senkron kaldirildi). Windows'ta **uygulama manifesti** (`assets/app.manifest`: `asInvoker`, Win7-11 uyumluluk, `longPathAware`, `dpiAware`) eklenir. UPX kapali + `--clean` korunur (AV azaltma).
- **`assets/app.manifest`** eklendi.
- **`release.yml`**:
  - Windows: onefile + onedir derlenir → `ASME_Branch_Connection_v<surum>_Windows_x64.exe` ve `..._Windows_x64_Portable.zip` (+ .sha256).
  - macOS: `.app` surumlu isme kopyalanir, ad-hoc imzalanir, staging (`.app` + `Applications` symlink + `README.txt` + `First launch (macOS).command`) ile **`hdiutil` DMG** uretilir → `ASME_Branch_Connection_v<surum>_macOS_AppleSilicon_ARM64.dmg` (+ .sha256).
  - publish: asset desenleri `*.zip*`/`*.exe*`/`*.dmg*`; ayni tag uzerine yazarken **eski `.zip` asset'leri silinir**; release notlari `__TAG__` yer tutucusu ile surumlenir; imzalama/AV notu eklendi.
- **`update_checker.py`**: `select_platform_asset` tercih sirasi **`.dmg` → `.exe` → `.zip`** (tek dosya kurulum oncelikli). 3 yeni test.
- **`.gitignore`**: `*.dmg`, `*.zip`; **README** paketleme bolumu guncellendi.

Dogrulama:
- `python -m pytest tests/ -q`: **391/391 PASSED** (+3 asset tercih testi).
- Yerel macOS: `build_exe.py` → binary + `.app`; `hdiutil` ile DMG uretildi (127 MB), mount edildi; DMG icindeki `.app` calistirildi → `health ok`, `HTTP 200`, 0 hata; DMG detach edildi.
- Workflow YAML sozdizimi dogrulandi (4 job).

Acik kalanlar:
- Kod imzalama sertifikasi yok: Windows SmartScreen/AV ve macOS Gatekeeper ilk acilista uyari verebilir. Onedir `Portable.zip` AV hassas ortamlar icin onerilir; Apple/Windows sertifikasi ileride secrets ile eklenebilir.

Bir sonraki adim:
- `v3.8.0` tag'i icin workflow yeniden tetiklenip yeni formatlar yayinlanir; asset boyut/SHA256 dogrulanir.

## Update Template

Yeni oturum sonunda asagidaki format kullanilabilir:

```text
### YYYY-MM-DD

Yapilanlar:
- ...
- ...

Dogrulama:
- ...

Acik kalanlar:
- ...

Bir sonraki adim:
- ...
```
