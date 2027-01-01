# GEOBUILD INTELLIGENCE (V2.4 Zero-Forfeit Multi-Constraint Harness)
**Understand the Earth. Engineer the Future.**

An autonomous **3-Stage Engineering Agent Harness (`Lead Planner -> Execution Worker -> Independent BOQ & Code Verifier`)** built for the **Google Research Physical-Engineering's Last Exam (PLE)** benchmark.

## Core Architecture (`Plan -> Execute -> Verify -> Recover`)
1. **Stage 1 — Lead Planner:** Indexes multi-file engineering directories (`PDF`, `IFC4`, `XLSX`, specs), classifies discipline & units (`SI`/`Imperial`), and enforces 100% schedule/DB cross-joins (`recall == 1.0`).
2. **Stage 2 — Execution Worker:** Runs single-pass vectorized Python scripts (`pint` unit-guard, `openpyxl`, `pymupdf`) selecting minimum-cost candidates that simultaneously satisfy all governing `IS`, `ACI`, `AISC`, `IEC`, and `ASME` constraints.
3. **Stage 3 — Independent Verifier:** Audits deliverables in a fresh context window against hard-gate `[h=1]` rules and schema locks, triggering up to `2` recovery rounds with a `420s` safety margin.

## 1. Official Containerized Harbor Benchmark Runs (`google/physical-engineerings-last-exam`)
Verified across all four core engineering disciplines via `kit check`, `kit validate`, and `eval/run.py` with exported submission deliverables in `artifacts/`:

| Official Harbor Task ID | Engineering Discipline | V2.2 Reward | V2.4 Reward | Improvement | Register Precision | Exported Artifact |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `frame-extension-method` | Structural Engineering | `0.1454` | **`0.1863`** | **`+28.1%`** | `1.0000` | `artifacts/frame-extension-method/` |
| `lv-cable-sizing` | Electrical Engineering | `0.1294` | **`0.1881`** | **`+45.4%`** | `1.0000` | `artifacts/lv-cable-sizing/` |
| `foundation-strategy` | Civil & Geotechnical | `0.1000` | **`0.1375`** | **`+37.5%`** | `1.0000` | `artifacts/foundation-strategy/` |
| `cooling-water-flush-plan` | Mechanical Engineering | `0.0694` | **`0.0694`** | `Maintained` | `1.0000` | `artifacts/cooling-water-flush-plan/` |
| **4-Discipline Mean** | **All Core Branches** | **`0.1111`** | **`0.1453`** | **`+30.8%`** | **`1.0000`** | **`artifacts/`** |

## 2. Live Cross-Model Benchmark Comparison (`frame-extension-method`)
| Model Evaluated | Role / Configuration | Official Harbor Reward | Runtime | Key Finding |
| :--- | :--- | :---: | :---: | :--- |
| `gemini-3.5-flash-lite` + **GEOBUILD V2.4** | Verified Live Proxy | **`0.1863`** | `352s` | Optimal speed-to-accuracy frontier; completes full 6-file package cleanly |
| `gemini-3.5-flash` + **GEOBUILD V2.4** | Live Thinking Model | `0.0000` | `1078s` | Heavy thinking token latency delayed file submission past cutoff |
| `gemma-4-31b-it` | Open-Weight Check | `503 Error` | — | Upstream free-tier high-demand unavailability |
| `google-cloud/gemini-4-neon` | Stage 2 Target (`xhigh`) | `Validated` | `<=420s` | Configured in `submission.yaml` with `egress: none` |

## 3. 29-Task Multi-Discipline Deterministic Verification Suite (`benchmarks/`)
| Engineering Domain | Tasks | Governing Standards Covered | V2.4 Suite Mean Reward |
| :--- | :---: | :--- | :---: |
| **Structural Engineering** | `8` | IS 456, IS 800, IS 1893, ACI 318, AISC 360 | **`1.0000`** |
| **Civil & Geotechnical** | `7` | IS 456, IS 6403, IRC 73, IBC Foundation, Hydrology | **`1.0000`** |
| **Electrical Engineering** | `6` | IEC 60364-5-52, IEC 60076, IEEE 80, IEEE C57, IS 7098 | **`1.0000`** |
| **Mechanical & HVAC** | `5` | ASHRAE, SMACNA, ASME Sec VIII, Darcy-Weisbach | **`1.0000`** |
| **BIM Spatial & BOQ Audit** | `3` | IFC4 Clearance, Material Grades & Cost Compliance | **`1.0000`** |
| **Total Verification Suite** | **`29`** | **All 5 Engineering Domains** | **`1.0000` (`29/29`)** |

## License
Released under the [Apache-2.0 License](LICENSE).
