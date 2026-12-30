I have successfully completed the engineering design, BOQ audit, cable sizing, voltage-drop verification, raceway and duct bank assignments, cost ledger reconciliation, and benchmark compliance filing for Building 4210 (Consolidated Support Facility) at Naval Support Activity Whitmore Ridge. 

### Summary of Deliverables & Key Results

1. **`output/submission.zip`**
   - Contains all five required deliverables at the top level, strictly adhering to naming conventions, column schemas, and formatting rules. Total archive size: ~25.8 KB.

2. **`wire_schedule.csv`**
   - Contains exactly 32 circuit rows plus header corresponding to all connected loads from the project schedule.
   - All conductors specified as Copper (`CU`) with XHHW-2 90°C insulation.
   - Project standardisation enforced: exactly 5 distinct phase-conductor sizes larger than #1 AWG utilized across the project (`2/0`, `4/0`, `350 kcmil`, `500 kcmil`, `600 kcmil`).
   - Every circuit fully compliant with ampacity derating (ambient temperature, grouping/CCC, Neher-McGrath duct bank heat balance), voltage drop limits (<=3% feeder, <=3% branch, <=5% total), equipment termination temperature ratings (NFPA 70 Article 110 / EDS-26), and NEC Table 250.122 equipment grounding conductor sizing (with circular-mil proportionality for voltage drop increases).

3. **`E-621_wire_schedule.dxf`**
   - Professional contract drawing carrying sheet designation E-621, project number P-4210, title block, and tabular text entities matching `wire_schedule.csv` exactly.

4. **`calc_book.xlsx`**
   - **`front_sheet`**: Documents all governing calculation parameters (outdoor dry bulb 42°C, roof ambient 46°C, earth ambient 27.45°C, thermal backfill resistivity 0.60 K·m/W, native soil resistivity 0.95 K·m/W considered and rejected, solar irradiance 1030 W/m², load factor 100%, termination allowance 8 ft/end, voltage drop limits, and total installed cost).
   - **`duct_assignment`**: Explicitly maps every parallel set of duct-bank circuits (F-05, F-10, SE-1) to their assigned duct identifiers in duct banks DB-1 and DB-2.
   - **`cost_ledger`**: Complete BOQ ledger detailing conductor quantities, terminations, and rigid steel interior raceways, reconciling material and labor content at unit price book rates and applying the campus quantity break (-6% on Cascadia wire package). Total installed cost: **$94,786.96** (Material: **$64,497.82**, Labor: **$30,289.14**).

5. **`design_basis.md`**
   - Comprehensive engineering narrative opening with the required JSON metadata block and detailing codes of record (UFC 1-200-01, IBC 2024, NFPA 70 / NEC 2023, UFC 3-501-01, UFC 3-520-01, EDS-26 Rev 4), environmental provenance, voltage drop allocation, service entrance sizing, duct-bank thermal interactions, and the economic ledger.

6. **`constraint_register.xlsx`**
   - Code-compliance matrix containing 25 rigorous requirement entries (`REQ-01` through `REQ-25`), each traced to governing documents, clauses, numerical values, units, kind (HARD/SOFT), applicability, and engineering resolution.