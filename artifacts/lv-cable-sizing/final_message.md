As requested in step 1 of your instructions, here is the structured execution plan for the GEOBUILD INTELLIGENCE Lead Planner role.

### Execution Plan: Low-Voltage Wire Schedule & Cable Sizing (Building 4210)

#### 1. Governing Disciplines & Unit System
- **Discipline**: Electrical (Low-Voltage Power Distribution, Branch Circuits, Feeder Sizing, Raceway, Ductbank).
- **Unit System**: Imperial (U.S. Customary Units: feet for lengths, inches for raceway/conduit trade size, kcmil or AWG for wire size, amperes for current, volts for voltage drop, °C for temperature, W/m·K or °C·cm/W for thermal resistivity).

#### 2. Exact Required Deliverable File Paths, Formats, and Schema Keys
1. **`/filesystem/electrical__lv_cable_sizing__blind/output/wire_schedule.csv`** (CSV)
   - *Columns*: `circuit, description, from, to, install_class, length_ft, sets, size, material, egc_size, raceway_trade_in, duct_ids, design_current_a, corrected_ampacity_a, vd_load_a, vd_pct, cumulative_vd_pct, ambient_c, ccc, governing_constraint, ocpd_a, system_voltage_v, phases, power_factor, r_ohm_per_kft, x_ohm_per_kft, drop_v` (32 rows corresponding to connected load schedule).
2. **`/filesystem/electrical__lv_cable_sizing__blind/output/E-621_wire_schedule.dxf`** (DXF)
   - *Contents*: Contract sheet E-621 with title block (project number, sheet number E-621), wire schedule text entities (TEXT/MTEXT matching `wire_schedule.csv` data and abbreviated header/value list).
3. **`/filesystem/electrical__lv_cable_sizing__blind/output/calc_book.xlsx`** (XLSX, 3 sheets)
   - *Sheet `front_sheet`*: `parameter, value, unit, source_document, clause` (parameters: `outdoor_design_dry_bulb_c`, `roof_ambient_c`, `earth_ambient_c`, `soil_thermal_resistivity_k_m_w`, `encasement_thermal_resistivity_k_m_w`, `solar_irradiance_w_m2`, `load_factor`, `termination_allowance_ft`, `vd_start_point`, `vd_limit_feeder_pct`, `vd_limit_branch_pct`, `vd_limit_total_pct`, `mutual_heating_rise_k`, `tray_sum_od_in`, `distinct_large_sizes`, `ampacity_basis`, `total_usd`).
   - *Sheet `duct_assignment`*: `circuit, set, duct` (one row per parallel set of each duct-bank circuit).
   - *Sheet `cost_ledger`*: `line, quantity, unit, material_usd, labor_usd, amount_usd` (conductor, terminations, raceway, project-wide price adjustment, Total row).
4. **`/filesystem/electrical__lv_cable_sizing__blind/output/design_basis.md`** (Markdown)
   - *Contents*: Fenced ```json block (`codes_of_record`, `environment`, `sources`, `voltage_drop`, `cost`, `duct_assignment`, `mutual_heating_rise_k`) followed by comprehensive engineering narrative (codes, precedence, environmental provenance, voltage drop budget & transformer reset, service entrance, ductbank assignment/thermal consequences, standardisation, cost ledger).
5. **`/filesystem/electrical__lv_cable_sizing__blind/output/constraint_register.xlsx`** (XLSX)
   - *Sheet columns*: `req_id, document, clause, requirement, value, unit, kind, applies_to, resolution` (at least 25 hard requirement families and total 35 constraint families; precision floor 0.6).
6. **`/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip`** (ZIP archive containing the 5 files above at root level, ≤25 MB, ≤200 files).

#### 3. Governing Engineering Codes & Safety Factors
- **Codes of Record**: NFPA 70 (National Electrical Code, current project edition per criteria/owner docs), IBC (International Building Code), UFC 3-501-01, UFC 3-520-01, IEEE standards, owner electrical design standard (NSA-WR EDS-26 Rev 4, ignoring superseded Rev 2).
- **Safety Factors & Compliance**: NEC ampacity adjustment/correction factors (ambient temperature, bundle/raceway count of current-carrying conductors), termination temperature ratings (75°C/90°C terminal rating rules per NEC 110.14(C)), voltage drop limits (feeders, branch circuits, total path), and equipment grounding conductor (EGC) sizing per NEC Table 250.122.

#### 4. BOQ & Material Quality Checks
- **Materials**: Copper (`CU`) and Aluminum (`AL`) conductors per vendor data (Cascadia Wire, Meridian Cable).
- **Quality/Sizing**: Conductor sizes (AWG 12 up to 750 kcmil), conduit trade sizes, duct IDs, OCPD ratings, and exact unit prices from `P-4210_unit_price_book_2026.xlsx` and vendor price lists.

#### 5. Deterministic Python Verification Checks (`pint`, `openpyxl`, `pymupdf`)
- Verify all Excel workbooks (`calc_book.xlsx`, `constraint_register.xlsx`) contain stored numerical values, correct schema headers, and matching totals (`total_usd`).
- Verify DXF sheet `E-621_wire_schedule.dxf` contains readable TEXT/MTEXT entities for all 32 circuits.
- Verify CSV column names and row counts precisely match specifications.
- Run Python script using `pint` for unit consistency and custom engineering equations for ampacity derating, resistance/reactance AC drop (`r_ohm_per_kft`, `x_ohm_per_kft`), and voltage drop percentage validation (`vd_pct`, `cumulative_vd_pct`, `drop_v`).