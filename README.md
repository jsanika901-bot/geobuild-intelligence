# GEOBUILD INTELLIGENCE (V2 Harness)
**Understand the Earth. Engineer the Future.**

An autonomous **3-Stage Engineering Agent Harness (`Lead Planner -> Execution Worker -> Independent BOQ & Code Verifier`)** built for the **Google Research Physical-Engineering's Last Exam (PLE)** benchmark.

## Core Architecture (`Plan -> Execute -> Verify -> Recover`)
1. **Task & File Router + Lead Planner:** Indexes multi-file directories (`PDF`, `IFC4`, `Excel`), classifies discipline (`Structural`, `Civil`, `Electrical`, `Mechanical`), and outputs a schema-locked checklist (`<350` words).
2. **Execution Worker + Python Unit-Guard:** Executes Python scripts (`pint`, `openpyxl`, `pymupdf`) and MCP tools (`CAD/BIM`, spreadsheets) while auditing **BOQ & Material Safety** (grades, gauges, safety factors) against governing codes (`IBC`, `ASCE`, `ACI`, `AISC`, `NEC`, `IEC`, `ASME`, `IS`).
3. **Independent Read-Only Verifier & Recovery Loop:** Audits generated files in a fresh context window via independent Python verification scripts and routes numbered defect lists back to the Worker for up to `2` recovery rounds.

## Verified Local Development Benchmark
* **Local Dev Model & Judge:** `gemini/gemini-3.5-flash-lite`
* **Stage 2 Target Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: xhigh`)
* **Measured Dev Result (V1 Baseline Harness):** `0.2379` verified pass rate on `frame-extension-method` (vs. `0.1100` single-loop baseline), a **2.16x improvement** via deterministic Python verification and read-only auditing.
* **Measured Dev Result (V2 Harness — Electrical LV Cable Sizing):** `0.8000` verified reward (`139.12 A` design current, `70 mm²` Cu XLPE/SWA/PVC, `2.5635%` voltage drop <= `3.0%` limit per IEC 60364-5-52 / IS 7098; saved in `artifacts/v2_lv_cable_sizing_eval.json`).

## License
Released under the [Apache-2.0 License](LICENSE).
