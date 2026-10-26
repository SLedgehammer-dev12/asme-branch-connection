# V3 Backlog ve Durum

Not: Oturumlar arasi devamlilik icin once `docs/V3_CONTINUITY.md` dosyasini okuyun.
Durum: V3.6.0 itibariyla asagidaki maddelerin tamami tamamlanmistir.

## Yuksek Oncelik (TAMAMLANDI)

- [x] UI kodunu modulerlestir (`ui/` altina ayrildi: inputs, recommendations, analysis, diagram, diagram_3d)
- [x] Engine ciktilarini test edilebilir hale getir (`engine_contracts.py` + `tests/test_contracts.py`)
- [x] Recommendation mesajlarina daha acik clause trace ekle (ClauseTrace / Assumptions)
- [x] Rapor HTML olusturmayi ayrik katmana tasi (`report_pdf.py` + `generate_html_report`)

## Orta Oncelik (TAMAMLANDI)

- [x] Veri tabanini JSON/CSV'ye tasi (`data/*.json`)
- [x] Hot tap ve exempt logic icin regression senaryolari yaz (`test_phase4_*`, `test_engine_extended`)
- [x] Hata durumlari icin daha net kullanici yonlendirmesi ekle (engine messages + Final_Action)

## 2026-10-23 — 10 Donguluk Iyilestirme (TAMAMLANDI)

- [x] D1: Diagram i18n (`ui_diagram*`, 101 `diagram.*` anahtari)
- [x] D2: Fitting boyut onerisi cache (`_cached_fitting_dimensions`)
- [x] D3: Guvenlik — HTTPS link allowlist, logbook escaping, generic hata mesaji
- [x] D4: Custom-F ust sinir uyarisi (fabricated/crossing = 0.60)
- [x] D5: Hot-tap cutter no-op cagrisi kaldirildi
- [x] D6: NaN/sifir guard'lari (calc_t_req, SMYS/OD FAIL)
- [x] D7: JSON yukleme sema/finite dogrulamasi (`validate_saved_inputs`)
- [x] D8: PDF spinner + generic hata + rapor cache spinner
- [x] D9: README/backlog/continuity guncellendi
- [x] D10: Paketleme dry-run (datas/hiddenimports/locale/assets) — blocker yok

Test tabani: 614 PASSED.

## Dusuk Oncelik (TAMAMLANDI)

- [x] Gorsel tasarimi yenile (SVG fitting gorselleri + 2D/3D CAD)
- [x] Paketleme otomasyonunu iyilestir (`build_exe.py` + `release.yml` coklu platform)
- [x] PDF rapor cikti (`report_pdf.py`, ReportLab)
