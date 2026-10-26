# Capability Map: ASME B31.8 Branch Connection Design Tool

Bu harita, `asme_b31_8_comprehensive_audit_and_improvement_report.md` denetim raporunda tespit edilen teknik ve mimari eksikliklerin çözümü için bağımsız olarak test edilebilir ve teslim edilebilir yetenek modüllerini tanımlar.

| Modül ID | Sorumluluk Alanı | Lider Ajanlar | Bağımlılık |
|---|---|---|---|
| `normative-engine` | ASME B31.8-2025 Tablo 831.4.2-1 klozları, Appendix E analitik SIF formülleri, Tablo 841.3.2-1 hidrotest çarpanları, Para 831.4.1(l) $\beta < 85^\circ$ uyarısı, Appendix F sleeve efektif delik boyutu | `b31-engineer`, `b31-qa` | — |
| `ui-ergonomics` | Durum makinesi düzeltmesi (Step 2 form ve Step 3 analiz ayrımı), çift yönlü dinamik Metric/Imperial birim tutarlılığı, malzeme seçimi ile SMYS otomasyonu, i18n TR/EN sözlük genişletmesi | `b31-ui`, `web-performance-auditor` | `normative-engine` |
| `cad-visualization` | 2D boyuna kesit boru cidarı geometrisi, takviye pedi branşman deliği boşaltması ve CAD ölçülendirme çizgileri; 3D modelde gerçek balık ağzı (saddle) arakesit eğrisi ve ana boru delik cutout | `b31-ui`, `code-reviewer` | `normative-engine` |
| `reporting-dossier` | PDF hesap föyü zenginleştirmesi (boru & malzeme tablosu, hidrotest tablosu, NACE değerlendirmesi, ölçülendirilmiş teknik çizim entegrasyonu ve onay bloğu) | `b31-engineer`, `b31-ui` | `normative-engine`, `cad-visualization` |

## İnşa Sırası (Build Order)
`normative-engine` (Temel Hesaplama & Kloz Doğruluğu)  
└──> `ui-ergonomics` (Arayüz & Ergonomi) & `cad-visualization` (CAD 2D/3D Çizimler)  
    └──> `reporting-dossier` (Resmi Tasarım Raporu & Onay Dosyası)

---

## Modül Belirtimleri İndeksi
1. **Modül 1 (Aktif):** [`SPEC-normative-engine.md`](./SPEC-normative-engine.md)
2. **Modül 2 (Sırada):** `SPEC-ui-ergonomics.md`
3. **Modül 3 (Sırada):** `SPEC-cad-visualization.md`
4. **Modül 4 (Sırada):** `SPEC-reporting-dossier.md`
