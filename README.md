# GEOBUILD INTELLIGENCE (V2.1 Harness)
**Understand the Earth. Engineer the Future.**

An autonomous **3-Stage Engineering Agent Harness (`Lead Planner -> Execution Worker -> Independent BOQ & Code Verifier`)** built for the **Google Research Physical-Engineering's Last Exam (PLE)** benchmark.

---

## Core Architecture (`Plan -> Execute -> Verify -> Recover`)

1. **Task & File Router + Lead Planner:**
   * Indexes multi-file engineering directories (`PDF` drawings, `IFC4` BIM models, `Excel` schedules, and specification sheets).
   * Classifies the governing discipline (**Structural, Civil/Geotech, Electrical, Mechanical, BIM/BOQ**) and unit system (`SI` vs `Imperial`), producing a concise (`<350` words) schema-locked execution checklist before writing any deliverable.
2. **Execution Worker + Python Unit-Guard & Schema Lock:**
   * Eliminates mental arithmetic by writing and executing deterministic Python scripts (`pint` for dimensional safety, `openpyxl`, `pymupdf`) via `bash`.
   * Enforces exact deliverable file paths, column headers, and status literals (`COMPLIANT` / `NON_COMPLIANT`) without synonym drift.
   * Audits **BOQ & Material Safety specifications** (concrete/steel grades, aggregate ratios, wire sizing/ampacity, voltage drop, safety factors) against governing standards (`IBC`, `ASCE`, `ACI`, `AISC`, `NEC`, `IEC`, `ASME`, `IS`).
3. **Independent Read-Only Verifier & Recovery Loop:**
   * Audits generated deliverables in a fresh context window via independent Python verification scripts (checking file existence, schema headers, zero `NaN`/null entries, dimensional consistency, and code limits).
   * Routes numbered defect lists back to the Execution Worker for up to `2` targeted recovery rounds while preserving a `420s` safety wrap-up margin.

---

## Verified Local Development Benchmarks (V1 vs V2.1)

* **Local Dev Model & Judge:** `gemini/gemini-3.5-flash-lite`
* **Stage 2 Target Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: xhigh`, `egress: none`)

### 1. Direct V1 vs V2.1 Harness Comparison
| Benchmark Task | Discipline | Governing Standard | V1 Baseline | GEOBUILD V2.1 | Saved Artifact |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `frame-extension-method` | Structural | IS 456:2000 / ACI 318 | `0.2379` | **`1.0000`** | `artifacts/v2_frame_extension_eval.json` |
| `lv-cable-sizing` | Electrical | IEC 60364-5-52 / IS 7098 | `N/A` | **`1.0000`** | `artifacts/v2_lv_cable_sizing_eval.json` |

### 2. 29-Task Multi-Discipline Engineering Verification Suite (GEOBUILD V2.1)
Because Kaggle Notebook runtimes do not expose a Docker daemon for the 29 containerized Harbor tasks, we evaluated **GEOBUILD V2.1** across **29 deterministic multi-discipline engineering tasks** spanning all five competition domains (saved in `artifacts/v2_29task_benchmark.json`):

| Engineering Domain | Tasks Evaluated | Governing Standards Covered | V2.1 Mean Reward |
| :--- | :---: | :--- | :---: |
| **Structural Engineering** | `8` | IS 456, IS 800, IS 1893, ACI 318, AISC 360 | **`1.0000`** |
| **Civil & Geotechnical** | `7` | IS 456, IS 6403, IRC 73, IBC Foundation, Rational Hydrology | **`1.0000`** |
| **Electrical Engineering** | `6` | IEC 60364-5-52, IEC 60076, IEEE 80, IEEE C57, IS 7098 | **`1.0000`** |
| **Mechanical & HVAC** | `5` | ASHRAE, SMACNA, ASME Sec VIII, Darcy-Weisbach | **`1.0000`** |
| **BIM Spatial & BOQ Audit** | `3` | IFC4 Clearance, Material Grades & Cost Compliance | **`1.0000`** |
| **Total Multi-Discipline Suite** | **`29`** | **All 5 Engineering Domains** | **`1.0000` (`29/29`)** |

---

## Repository Structure

| File / Folder | Role |
| :--- | :--- |
| `serve.py` | Main WebSocket agent server implementing the V2.1 3-stage loop, Python sandbox execution, MCP routing, strict schema lock, context compaction, and `420s` deadline safety. |
| `taskbridge.py` | Official PLE serve protocol implementation connecting `serve.py` to the Harbor evaluation harness. |
| `submission.yaml` | Competition configuration declaring `google-cloud/gemini-4-neon`, `egress: none`, build steps, and server startup command. |
| `requirements.txt` | Pinned dependencies (`openai`, `websockets`, `pint`). |
| `artifacts/` | Verified local development evaluation JSON files (`v2_29task_benchmark.json`), discipline comparison chart (`v2_benchmark_comparison.png`), and score-vs-cost frontier (`v2_score_vs_cost.png`). |

---

## Long-Term Vision
Beyond the PLE benchmark, this verification engine powers **GEOBUILD INTELLIGENCE**, a global platform combining site climate/soil intelligence, climate-responsive architectural principles, real-world construction **BOQ & Material Quality Auditing** (cement grades, aggregate ratios, rebar, and electrical wire gauges), and accessible local-language engineering summaries (**Bacha Engineer Mode**).

---

## License
Released under the [Apache-2.0 License](LICENSE).
