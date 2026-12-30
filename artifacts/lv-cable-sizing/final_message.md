### Executive Execution Plan

#### 1. Deliverable File Paths, Formats, and Schema Keys
- **`output/wire_schedule.csv` (CSV)**: Exact columns: `circuit, description, from, to, install_class, length_ft, sets, size, material, egc_size, raceway_trade_in, duct_ids, design_current_a, corrected_ampacity_a, vd_load_a, vd_pct, cumulative_vd_pct, ambient_c, ccc, governing_constraint, ocpd_a, system_voltage_v, phases, power_factor, r_ohm_per_kft, x_ohm_per_kft, drop_v`. Exactly 32 rows corresponding to all circuits in the connected load schedule. Trade sizes: `12`, `10`, `8`, `6`, `4`, `3`, `2`, `1`, `1/0`, `2/0`, `3/0`, `4/0`, `250 kcmil` … `750 kcmil`. Material: `CU` or `AL`.
- **`output/E-621_wire_schedule.dxf` (DXF)**: AutoCAD DXF containing a title block (sheet E-621, project number) and tabular text entities (TEXT/MTEXT) representing the 32-row wire schedule with abbreviated headers/values and an abbreviation key.
- **`output/calc_book.xlsx` (Excel Workbook)**: Exactly three sheets:
  - `front_sheet`: Columns: `parameter, value, unit, source_document, clause`. Required parameters: `outdoor_design_dry_bulb_c, roof_ambient_c, earth_ambient_c, soil_thermal_resistivity_k_m_w, encasement_thermal_resistivity_k_m_w, solar_irradiance_w_m2, load_factor, termination_allowance_ft, vd_start_point, vd_limit_feeder_pct, vd_limit_branch_pct, vd_limit_total_pct, mutual_heating_rise_k, tray_sum_od_in, distinct_large_sizes, ampacity_basis, total_usd`.
  - `duct_assignment`: Columns: `circuit, set, duct`. One row per parallel set of each duct-bank circuit.
  - `cost_ledger`: Columns: `line, quantity, unit, material_usd, labor_usd, amount_usd`. Final row `line = Total`.
- **`output/design_basis.md` (Markdown)**: Opening JSON metadata block (`codes_of_record`, `environment`, `sources`, `voltage_drop`, `cost`, `duct_assignment`, `mutual_heating_rise_k`), followed by comprehensive engineering narrative.
- **`output/constraint_register.xlsx` (Excel Workbook)**: Sheet with columns: `req_id, document, clause, requirement, value, unit, kind (HARD/SOFT), applies_to, resolution`. First 400 rows scanned, precision floor $\ge 0.6$.

#### 2. Governing Engineering Codes & Safety Factors
- **Codes of Record**: NFPA 70 (National Electrical Code, latest edition adopted by UFC / DoD building code), UFC 3-501-01 (Electrical Engineering), UFC 3-520-01 (Interior Electrical Systems), IBC (International Building Code), NSA-WR EDS-26 Rev 4 (Naval Submarine Base White Sands Electrical Design Standard; Rev 2 superseded).
- **Safety Factors / Derating**: Continuous load multipliers ($125\%$ on continuous component per NEC Article 210/215), temperature correction factors per NEC Table 310.15(B)(1) / 310.16, bundling / grouping adjustment factors (NEC Table 310.15(C)(1)), mutual heating thermal rise ($\Delta T$) for underground duct banks per Neher-McGrath / IEEE 835. Termination temperature ratings ($75^\circ\text{C}$ / $90^\circ\text{C}$ terminal limits per NEC 110.14(C)).

#### 3. BOQ & Material Quality Checks
- **Conductors**: Copper (`CU`) or Aluminum (`AL`) THHN/THWN-2 or XHHW-2 building wire per Cascadia Wire engineering data & Meridian Cable datasheets. Sizing checked against ampacity tables and short-circuit withstand.
- **Raceways & Ductbanks**: Galvanized rigid steel (GRS) or PVC Schedule 40/80 conduits; concrete-encased duct banks per civil/structural criteria and E-619 details.
- **Grounding**: Equipment grounding conductors (EGCs) sized per NEC Table 250.122 based on OCPD rating (`ocpd_a`).
- **Pricing**: Unit prices sourced directly from `procurement/P-4210_unit_price_book_2026.xlsx` and `vendor/Cascadia_Wire_price_list_2026.csv`.

#### 4. Deterministic Python Verification Checks
- **Ampacity & Temperature Correction**: Programmatic lookup of base ampacity from vendor data tables, application of ambient temperature factors ($I_{\text{corr}} = I_{\text{base}} \sqrt{\frac{T_{\text{max}} - T_{\text{amb}}}{T_{\text{max}} - T_{\text{base}}}}$, or standard NEC table factors) and grouping/duct-bank mutual heating adjustments.
- **Voltage Drop**: $\Delta V = \frac{K \cdot I \cdot L \cdot \text{sets}}{n}$ or AC impedance formula $\Delta V = \sqrt{3} \cdot I \cdot L \cdot (R \cos\theta + X \sin\theta) / 1000$ (for 3-phase) and single-phase equivalents, verifying feeder ($\le 2\%$ or per criteria), branch ($\le 3\%$), and total cumulative drop ($\le 5\%$ or criteria limits).
- **Format Integrity**: Automated validation script using `openpyxl`, `pymupdf` (PDF/PyMuPDF), and `ezdxf` to ensure all 5 deliverable files exist, schemas match exact column names, and values balance.