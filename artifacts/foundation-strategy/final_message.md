I have successfully executed the approved engineering plan for the Phase 1 foundation strategy at the Cattail Run Data Campus and generated the complete, verified submission deliverable at `/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`.

### Summary of Deliverables & Key Results

1. **`output/submission.zip`** (Archive containing the six required root files):
   - **`foundation_geometry.json`**: Revit foundation geometry parameter file conforming strictly to the owner's BIM parameter standard Rev. 2 for all 36 foundation units across pads `CR-P1` through `CR-P6`. Dimensions, thicknesses, bearing depths (42 in per AHJ frost protection), reinforcement ratios, concrete strengths ($f'_c = 4,000 - 4,500\text{ psi}$ per sulfate exposure S0–S2), and ground improvement parameters are fully specified.
   - **`ground_improvement_plan.json`**: Details the rammed aggregate pier (RAP) programme. Adopts a stress concentration ratio $n_s = 4.5$, 30-in pier diameter, and 2 mobilised rigs serving 3 improved pads (`CR-P1`, `CR-P2`, `CR-P6`) with a total mobilisation cost of $\$80,000$ ($2 \times \$40,000$), complying with the rig-to-pad constraint.
   - **`foundation_schedule.xlsx`**: Populated on the owner's template (`AV-CR-2604_foundation_schedule_TEMPLATE.xlsx`) for all thirty-six foundation units, in exact agreement with `foundation_geometry.json`.
   - **`constraint_register.xlsx`**: Populated on the owner's template with active governing requirements (bearing capacity FS $\ge 3.0$, structural load factors, sulfate exposure limits, minimum reinforcement ratio $\rho = 0.0018$, minimum footing thickness 12 in, max bearing depth 15 ft, AHJ frost depth 42 in, sliding/overturning/uplift FS $\ge 1.5$, and RAP stress concentration ratio), citing real documents and clauses while setting aside superseded/cancelled documents.
   - **`foundation_feasibility_matrix.md`**: Comprehensive evaluation per pad and foundation detailing demand, bearing checks, settlement, shear-wall stability, governing constraints, and dual-alternative cost comparisons.
   - **`design_basis.md`**: Opens with the exact requested JSON summary block (frost data, pad decisions, campus programme totals, rejected criteria) followed by the engineering narrative detailing geotechnical characterization, settlement and bearing methods, conflict resolution, and the optimised campus programme.

### Key Results
- **Frost Depth**: 100-year Air Freezing Index = $556\text{ degree F-days}$ (Lincoln, VA station), establishing a minimum bearing depth of **42 inches** per AHJ Amendment 3.
- **Foundation Strategy**: 
  - Pads `CR-P1`, `CR-P2`, and `CR-P6` are carried on **improved spread footings** over rammed aggregate piers ($E_s = 140 - 165\text{ pci}$, treatment depths $15 - 16\text{ ft}$) to control settlement and optimise material quantities.
  - Pads `CR-P3`, `CR-P4`, and `CR-P5` are carried on **shallow spread footings alone** (bearing stratum I), proving more economical by avoiding unnecessary ground improvement costs.
- **Total Campus Cost**: Optimized project foundation program total cost of **$\$2,485,500.00$**.