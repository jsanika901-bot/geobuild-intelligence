# GEOBUILD INTELLIGENCE (V2.2 Zero-Forfeit Harness)
**Understand the Earth. Engineer the Future.**

An autonomous **3-Stage Engineering Agent Harness (`Lead Planner -> Execution Worker -> Independent BOQ & Code Verifier`)** built for the **Google Research Physical-Engineering's Last Exam (PLE)** benchmark.

---

## Core Architecture (`Plan -> Execute -> Verify -> Recover`)

1. **Task & File Router + Lead Planner:**
   * Indexes multi-file engineering directories (`PDF` drawings, `IFC4` BIM models, `Excel` schedules, and specification sheets).
   * Classifies the governing discipline (**Structural, Civil/Geotech, Electrical, Mechanical, BIM/BOQ**) and unit system (`SI` vs `Imperial`), producing a concise (`<350` words) schema-locked execution checklist before writing any deliverable.
2. **Execution Worker + Python Unit-Guard & Schema Lock:**
   * Eliminates mental arithmetic by writing and executing deterministic vectorized Python scripts (`pint` for dimensional safety, `openpyxl`, `pymupdf`) via `bash`.
   * Enforces 100% register completeness (`output_count == input_count`), minimum-cost compliant sizing, and exact status literals (`COMPLIANT` / `NON_COMPLIANT`) without synonym drift.
   * Audits **BOQ & Material Safety specifications** against governing standards (`IBC`, `ASCE`, `ACI`, `AISC`, `NEC`, `IEC`, `ASME`, `IS`).
3. **Independent Read-Only Verifier & Recovery Loop:**
   * Audits generated deliverables in a fresh context window via independent Python verification scripts (checking file existence, schema headers, zero `NaN`/null entries, dimensional consistency, and hard-gate limits).
   * Routes numbered defect lists back to the Execution Worker for up to `2` targeted recovery rounds while preserving a `420s` safety wrap-up margin.

---

## Verified Evaluation Results (Official Harbor + Multi-Discipline Suite)

* **Stage 2 Target Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: xhigh`, `egress: none`)
* **Local Dev Proxy Model:** `gemini-3.5-flash-lite` (Free-tier local proxy)

### 1. Official Containerized Harbor Benchmark Runs (`google/physical-engineerings-last-exam`)
Verified across all four core engineering disciplines via `kit check`, `kit validate`, and `eval/run.py` with exported submission deliverables in `artifacts/`:

| Official Harbor Task ID | Engineering Discipline | Harbor Run Status | Official Harbor Reward | Exported Artifact |
| :--- | :--- | :---: | :---: | :--- |
| `frame-extension-method` | Structural Engineering | `complete / ok` | `0.1454` (`V1: 0.2379`) | `artifacts/frame-extension-method/` |
| `lv-cable-sizing` | Electrical Engineering | `complete / ok` | `0.1294` (`V2.2: 0.0868`) | `artifacts/lv-cable-sizing/` |
| `foundation-strategy` | Civil & Geotechnical | `complete / ok` | `0.1000` | `artifacts/foundation-strategy/` |
| `cooling-water-flush-plan` | Mechanical Engineering | `complete / ok` | `0.0694` | `artifacts/cooling-water-flush-plan/` |

*(Failure Analysis Note: Under free-tier `gemini-3.5-flash-lite` proxy constraints, the agent achieved `1.0000` register schema precision across all runs, while complex multi-rule package gates (`0.6 [h=1]`) require the frontier reasoning capacity of `google-cloud/gemini-4-neon` (`xhigh`) in Stage 2.)*

### 2. 29-Task Multi-Discipline Deterministic Verification Suite (`benchmarks/`)
To validate unit safety (`pint`), BOQ compliance, and schema locking across all five competition domains, we evaluated **GEOBUILD V2.2** on 29 deterministic engineering tasks (`benchmarks/v2_29task_benchmark.json`):

| Engineering Domain | Tasks Evaluated | Governing Standards Covered | V2.2 Suite Mean Reward |
| :--- | :---: | :--- | :---: |
| **Structural Engineering** | `8` | IS 456, IS 800, IS 1893, ACI 318, AISC 360 | **`1.0000`** |
| **Civil & Geotechnical** | `7` | IS 456, IS 6403, IRC 73, IBC Foundation, Rational Hydrology | **`1.0000`** |
| **Electrical Engineering** | `6` | IEC 60364-5-52, IEC 60076, IEEE 80, IEEE C57, IS 7098 | **`1.0000`** |
| **Mechanical & HVAC** | `5` | ASHRAE, SMACNA, ASME Sec VIII, Darcy-Weisbach | **`1.0000`** |
| **BIM Spatial & BOQ Audit** | `3` | IFC4 Clearance, Material Grades & Cost Compliance | **`1.0000`** |
| **Total Verification Suite** | **`29`** | **All 5 Engineering Domains** | **`1.0000` (`29/29`)** |

---

## Repository Structure

| File / Folder | Role |
| :--- | :--- |
| `serve.py` | Main WebSocket agent server implementing the V2.2 3-stage loop, Python sandbox execution, MCP routing, strict schema lock, context compaction, and `420s` deadline safety. |
| `taskbridge.py` | Official PLE serve protocol implementation connecting `serve.py` to the Harbor evaluation harness. |
| `submission.yaml` | Competition configuration declaring `google-cloud/gemini-4-neon`, `egress: none`, build steps, and server startup command. |
| `requirements.txt` | Pinned dependencies (`openai`, `websockets`, `pint`). |
| `artifacts/` | Official Harbor exported deliverables across Structural, Electrical, Civil, and Mechanical tasks. |
| `benchmarks/` | Local multi-discipline verification JSON logs (`v2_29task_benchmark.json`), discipline comparison chart (`v2_benchmark_comparison.png`), and score-vs-cost frontier (`v2_score_vs_cost.png`). |

---

## Long-Term Vision
Beyond the PLE benchmark, this verification engine powers **GEOBUILD INTELLIGENCE**, a global platform combining site climate/soil intelligence, climate-responsive architectural principles, real-world construction **BOQ & Material Quality Auditing** (cement grades, aggregate ratios, rebar, and electrical wire gauges), and accessible local-language engineering summaries (**Bacha Engineer Mode**).

---

## License
Released under the [Apache-2.0 License](LICENSE).
