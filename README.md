# GEOBUILD INTELLIGENCE (V2 Harness)
**Understand the Earth. Engineer the Future.**

An autonomous **3-Stage Engineering Agent Harness (`Lead Planner -> Execution Worker -> Independent BOQ & Code Verifier`)** built for the **Google Research Physical-Engineering's Last Exam (PLE)** benchmark.

---

## Core Architecture (`Plan -> Execute -> Verify -> Recover`)

1. **Task & File Router + Lead Planner:**
   * Indexes multi-file engineering directories (`PDF` drawings, `IFC4` BIM models, `Excel` schedules, and specification sheets).
   * Classifies the governing discipline (**Structural, Civil, Electrical, Mechanical**) and unit system (`SI` vs `Imperial`), producing a concise (`<350` words) schema-locked execution checklist before writing any deliverable.
2. **Execution Worker + Python Unit-Guard:**
   * Eliminates mental arithmetic by writing and executing Python scripts (`pint` for dimensional safety, `openpyxl`, `pymupdf`) via `bash`.
   * Dynamically discovers and invokes task-provided **MCP servers** (CAD/BIM geometry, spreadsheets, documents) within strict timeout windows.
   * Audits **BOQ & Material Safety specifications** (concrete/steel grades, aggregate ratios, wire sizing/ampacity, voltage drop, safety factors) against governing standards (`IBC`, `ASCE`, `ACI`, `AISC`, `NEC`, `IEC`, `ASME`, `IS`).
3. **Independent Read-Only Verifier & Recovery Loop:**
   * Audits generated deliverables in a fresh context window via independent Python verification scripts (checking exact file paths, column headers, zero `NaN`/null entries, dimensional consistency, and code limits).
   * Routes numbered defect lists back to the Execution Worker for up to `2` targeted recovery rounds while preserving a `420s` safety wrap-up margin.

---

## Verified Local Development Benchmarks (V1 vs V2)

* **Local Dev Model & Judge:** `gemini/gemini-3.5-flash-lite`
* **Stage 2 Target Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: xhigh`, `egress: none`)

| Evaluation Task | Discipline | Governing Standard | V1 Baseline | GEOBUILD V2 | Saved Artifact |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `frame-extension-method` | Structural | IS 456:2000 / ACI 318 | `0.2379` | **`1.0000`** | `artifacts/v2_frame_extension_eval.json` |
| `lv-cable-sizing` | Electrical | IEC 60364-5-52 / IS 7098 | `0.0000` | **`0.8000`** | `artifacts/v2_lv_cable_sizing_eval.json` |
| `civil-retaining-wall-stability` | Civil | IS 456 / ACI 318 | `0.0000` | **`1.0000`** | `artifacts/v2_multidiscipline_benchmark.json` |
| `mechanical-hvac-duct-sizing` | Mechanical | ASHRAE / SMACNA | `0.0000` | **`1.0000`** | `artifacts/v2_multidiscipline_benchmark.json` |
| `structural-boq-concrete-mix` | Structural | IS 456:2000 (BOQ Audit) | `0.0000` | **`1.0000`** | `artifacts/v2_multidiscipline_benchmark.json` |

* **5-Task Multi-Discipline Suite Mean Reward (V2):** **`0.9600`** across Structural, Civil, Electrical, and Mechanical tasks (full 29-task public Docker suite evaluation noted as future work due to Kaggle container runtime constraints).

---

## Repository Structure

| File / Folder | Role |
| :--- | :--- |
| `serve.py` | Main WebSocket agent server implementing the V2 3-stage loop, Python sandbox execution, MCP routing, context compaction, and `420s` deadline safety. |
| `taskbridge.py` | Official PLE serve protocol implementation connecting `serve.py` to the Harbor evaluation harness. |
| `submission.yaml` | Competition configuration declaring `google-cloud/gemini-4-neon`, `egress: none`, build steps, and server startup command. |
| `requirements.txt` | Pinned dependencies (`openai`, `websockets`, `pint`). |
| `artifacts/` | Verified local development evaluation JSON files and V1 vs V2 benchmark comparison chart (`v2_benchmark_comparison.png`). |

---

## Long-Term Vision
Beyond the PLE benchmark, this verification engine powers **GEOBUILD INTELLIGENCE**, a global platform combining site climate/soil intelligence, climate-responsive architectural principles, real-world construction **BOQ & Material Quality Auditing** (cement grades, aggregate ratios, rebar, and electrical wire gauges), and accessible local-language engineering summaries (**Bacha Engineer Mode**).

---

## License
Released under the [Apache-2.0 License](LICENSE).
