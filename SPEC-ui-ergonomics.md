# Specification: UI Ergonomics & State Machine (`ui-ergonomics`)

## 1. Problem Statement & Background
In the comprehensive technical audit (`asme_b31_8_comprehensive_audit_and_improvement_report.md` Section 4), several UI and ergonomic shortcomings were identified:
1. **Broken State Machine (Step 2 vs Step 3):** `app.py` line 322 renders `render_analysis_results()` inside Step 2 whenever `analysis_results` is present. When a user in Step 3 clicks "Parametreleri Düzenle" to alter fitting parameters, the extensive analysis results and diagrams are rendered *above* the input form in Step 2, forcing the user to scroll through pages of results to find input widgets.
2. **Incomplete Metric/Imperial Unit Consistency:** Although `units.py` defines `UnitSystem`, `ui/ui_analysis.py` contains hardcoded `mm`, `mm²`, `MPa`, and `bar` strings across tabs (Calculations, Sizing & Safety, Split Tee). Users selecting Imperial units receive mixed or non-converted units in engineering result tabs.
3. **Pipe SMYS Automation & Override:** Selecting material standard/grade auto-assigns SMYS, but users cannot inspect or manually override SMYS for derated pipes, old lines, or mill test cert values without editing code.
4. **i18n Coverage:** Analysis tabs and status summaries have hardcoded Turkish text, causing English mode to remain mostly Turkish.

## 2. Scope & Goals
- **G-1 (State Machine Clean Boundary):** Step 2 contains exclusively the Fitting Configuration form and recommendations. Step 3 contains exclusively the analysis results, 2D/3D visualizations, tabs, and reporting. Step 2 never displays `render_analysis_results()`.
- **G-2 (Dual Unit System Consistency):** In `ui/ui_analysis.py`, all dimension, area, pressure, and stress displays adhere to the active `UnitSystem` (`is_metric` vs `is_imperial`), formatting values appropriately (`mm` vs `in`, `mm²` vs `in²`, `MPa/bar` vs `psi`).
- **G-3 (SMYS Automation & Override):** In `ui/ui_inputs.py`, the SMYS value is automatically pulled from `PIPE_MATERIALS_DB` upon standard/grade change, and an explicit numeric input allows engineer override for non-standard or derated yield strengths.
- **G-4 (i18n Expansion):** Expand `locales/tr.json` and `locales/en.json` to cover analysis headers, tabs, weld safety, and inspection banners.

## 3. Non-Goals
- Altering core calculation formulas in `engine.py` or `engine_math.py` (owned by `normative-engine`).
- Modifying 3D saddle curve mesh generation (owned by `cad-visualization`).
- Redesigning the PDF calculation dossier (owned by `reporting-dossier`).

## 4. Architecture & Interface Design
- **State Machine Flow (`app.py`):**
  - `step == 1`: Pipe & Technical Inputs (`render_pipe_inputs`, `render_technical_inputs`, `render_step1_recommendations`).
  - `step == 2`: Fitting Selection & Geometry Inputs (`render_step2_recommendations`, `render_fitting_analysis`).
  - `step == 3`: Engineering Results & Dossier (`render_analysis_results`, edit/reset buttons).
- **UnitSystem Helpers (`units.py` / `ui/ui_analysis.py`):**
  - Add helper formatters for length, area, pressure, and stress to guarantee consistent precision and unit labels across all tabs.
- **Inputs Interface (`ui/ui_inputs.py`):**
  - Add `SMYS_MPa` override input per pipe (Header & Branch) pre-populated from material lookup.

## 5. Acceptance Criteria
- [ ] AC-1: When navigating from Step 3 back to Step 2, Step 2 renders only the fitting selection and configuration form; no analysis results or diagram tabs appear above or inside Step 2.
- [ ] AC-2: When Imperial unit system is active, `ui/ui_analysis.py` displays lengths in inches (`in`), areas in square inches (`in²`), and test pressures in `psi`.
- [ ] AC-3: Custom SMYS values entered in `render_pipe_inputs()` are correctly preserved in `run_data["SMYS_MPa"]` and `branch_data["SMYS_MPa"]` and utilized by the calculation engine.
- [ ] AC-4: `locales/en.json` contains English translations for tabs, analysis headers, and status cards.
- [ ] AC-5: 100% of existing tests (401 tests) plus new ergonomics tests pass without regressions.
