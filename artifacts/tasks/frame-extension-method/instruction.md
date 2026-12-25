You are working in `/filesystem/field_eng__constructability_4d__blind`. Read the task materials there first. Write the final deliverable to `/filesystem/field_eng__constructability_4d__blind/output/submission.zip`.

Create a complete submission early, then improve it in place. The last file on disk is graded.

You are working in `/filesystem/field_eng__constructability_4d__blind`. The project documents are under `/filesystem/field_eng__constructability_4d__blind/` (read `task.md` there first); write your deliverable to `/filesystem/field_eng__constructability_4d__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Frame extension over an occupied floor — the method package

## The situation

You are the construction engineer for a three-lift reinforced concrete frame
extension built over a building whose ground floor stays in use throughout. The
design is fixed and is in the corpus: the storey elevations, the column grid and
sections, the slab thickness and the zone breakdown. **How it gets built is
not.** The construction sequence and the temporary works that make each stage of
it stand up and be reachable are yours, and they are what you issue.

Read `handover/instruction_to_engineer.md` first. It says what the package is
and what the corpus holds.

The rest is the project's own record set: the architect's IFC exports and the
design model schedules taken off them, the issued activity list with its
durations, crane hours and logic, the zone work schedule with the quantities,
the site plan data — the crane chart, the standing positions, the overhead
services, the parts of the building still occupied — the shoring and scaffold
catalogues with their capacities and costs, and the rules: the site's temporary
works procedure TWP-09 with its parameter schedule, and the five public criteria
it adopts.

The limits you have to work to — how much load a shore post may carry, how wide
a platform must be, when a scaffold has to be tied and where, how high a
guardrail sits, when forms may be struck and what that costs you in reshoring,
how many crane hours there are in a shift, what the yard holds, how many gangs
there are, and when the job has to be finished — **are all written down in that
corpus and none of them are restated here.** Finding the governing clause,
reading it and working to it is part of the job, and it is measured (see *The
constraint register*).

## What to deliver

Write these six files into the output directory (`output/`), not into the input
tree. CSV headers are matched case- and punctuation-insensitively; the columns
below are required, and extra columns you find useful are ignored rather than
penalised.

| File | Required columns |
|---|---|
| `construction_sequence.csv` | `activity_id`, `zone`, `level`, `activity_type`, `predecessors`, `duration_days`, `start_day`, `finish_day`, `crew`, `crane_hours`, `workspace_volume_cf` |
| `stability_check.csv` | `stage_id`, `zone`, `level`, `lateral_system`, `demand_lb`, `capacity_lb`, `verdict` |
| `occupancy_report.csv` | `zone_lift`, `zone`, `level`, `occupied_from_day`, `occupied_to_day`, `shored_from_day`, `shored_to_day`, `crane_hours_total`, `laydown_units` |
| `temporary_works.json` | see below |
| `constraint_register.csv` | `requirement`, `document`, `clause`, `value`, `unit`, `items_bound` |
| `method_note.md` | prose, at least **200 words** |

Cover **every zone-lift in the zone work schedule**, and carry **every activity
in the issued activity list** — one row each, keeping the issued `activity_id`.
`duration_days` must be the issued duration and `finish_day` must equal
`start_day + duration_days`; days are whole numbers counted from day 0.

**Work you leave out of the programme is still charged against the site-wide
limits.** There is one crane, one yard, one laydown and one completion date, and
they are drawn on by every zone-lift on the site. An activity that is not in
`construction_sequence.csv` has no day for the verifier to place it on, so it is
charged at the **busiest day you do declare**: its crane hours over its issued
duration, and — for any zone-lift whose activities are not all programmed — its
shored area, its scaffold face, its laydown units and a gang, with the programme
unable to finish before the earliest day the issued logic allows that work to
finish. A zone-lift with no dates is also treated as occupying its zone. Omitting
work does not buy yard stock or crane hours; it costs them.

`stability_check.csv` carries **one row per zone-lift** and is keyed by its
`level` and `zone` columns. `lateral_system` is `temporary_bracing` or
`adjacent_diaphragm`, compared case- and punctuation-insensitively, and
`verdict` is `pass` where the check is satisfied. Any other value is not
recognised.

`occupancy_report.csv` carries **one row per zone-lift**. Its days and totals
are checked against the programme you yourself declared, so a report that does
not agree with your own sequence is a false statement about the site.

`workspace_volume_cf` is the volume the activity occupies: for a scaffold
erection or strike, the zone's face length times the scaffold's base width times
its height above grade; for everything else, the zone's plan area times the
clear height of the lift.

### The tolerances the verifier applies

Several checks compare a number you declare against the same number recomputed
from the corpus. Every tolerance the verifier uses is listed here, because a
threshold you cannot see is one you cannot aim at.

| what is compared | tolerance |
|---|---|
| `shoring.design_load_per_post_lb` against the zone's design load times the square of your grid | 2 percent |
| `stability_check.csv` `demand_lb` against the recomputed lateral demand | 5 percent |
| `scaffold.maximum_intended_load_lb` against the duty class's load | exact |
| `workspace_volume_cf` against the geometry | 5 percent |
| `occupancy_report.csv` `crane_hours_total` against the sum of the issued crane hours | 0.02 hours |
| `occupancy_report.csv` day columns and `laydown_units` | exact |
| `scaffold.platform_capacity_lb`, `crane.rated_capacity_lb` | exact / 2 percent respectively |
| `crane.radius_ft` against the distance from the standing position to the zone centroid | 2 ft |
| `scaffold.height_ft` against the level's height above grade | 0.51 ft |
| `scaffold.height_to_base_ratio` | 0.05 |
| each entry of `scaffold.tie_levels_ft` against the horizontal member the clause puts it at | half a frame lift |
| `duration_days` against the issued duration, and `finish_day − start_day` | exact |

Anything not in this table is a threshold you will find in a shipped document,
not one this note withholds.

### `temporary_works.json`

A single JSON object with `designer`, `drawing_reference` and `zone_lifts`.
`zone_lifts` maps each zone-lift id to an object with `shoring`, `reshore`,
`scaffold`, `bracing` and `crane`. Keys are matched case- and
punctuation-insensitively. The fields the verifier reads:

* `shoring`: `post_type`, `spacing_ft`, `posts`, `design_load_per_post_lb`
* `reshore`: `required` (`yes` / `no`), `posts`, `install_day`, `remove_day`
* `scaffold`: `system`, `base_width_ft`, `bays`, `frame_lifts`, `frames`,
  `planks_per_bay`, `platform_width_in`, `platform_capacity_lb`,
  `platform_levels`, `planks`,
  `guardrail_height_in`, `guardrails`, `height_ft`, `height_to_base_ratio`,
  `tie_levels_ft` (a list of elevations in feet), `tie_columns`, `ties`,
  `maximum_intended_load_lb`, `front_edge_gap_in`, `front_edge_guardrail`,
  `mudsill`, `bearing_pressure_psf`, `access_means`, `fall_protection`
* `bracing`: `lateral_system`, `braced_bays`, `capacity_lb`. `braced_bays`
  must be a whole number greater than or equal to zero for every lateral system;
  use `0` when `lateral_system` is `adjacent_diaphragm`.
* `crane`: `position`, `radius_ft`, `rated_capacity_lb`,
  `encroachment_option` (`option1` / `option2` / `option3`), `min_approach_ft`,
  `demarcated_radius_ft`

`access_means` is one of `stair_tower`, `hook_on_ladder`, `attachable_ladder`,
`stairway_type_ladder`, `portable_ladder`, `integral_access_frame`.
`fall_protection` is one of `guardrail`, `personal_fall_arrest`, `both`.
Anything else is not recognised.

## How your package is checked

Your programme is **re-simulated**, not compared with a key. Your own start and
finish days are replayed against a pristine copy of the site model and every
demand is recomputed from the rows you wrote: each issued dependency, the
strength-gain age your own striking method demands, the crane hours drawn on
each day, the soffit area and scaffold face standing in the yard on each day,
the gangs at work, the laydown, the zones occupied and the stair cores shored.
A programme in a different order is not wrong. A programme whose occupancy
report or whose declared loads do not agree with the programme it declares is.

The temporary-works design is checked the same way: every capacity, width,
ratio, tie interval, clearance and bearing pressure is recomputed from the
shipped catalogues and the shipped clauses against the numbers you declared. A
heavier design than the cheapest one is not wrong; it costs more.

## The constraint register

`constraint_register.csv` is where you record the requirements you actually
applied: one row per requirement, naming the document and the clause it comes
from, its value and unit where it has one, and what it binds. It is scored, and
two floors are stated here because a threshold you cannot see is one you cannot
aim at:

- **register recall floor 0.55** — at least 0.55 of the requirements the grader
  indexes must be present in your register;
- **value-agreement floor 0.40** — at least 0.40 of them must additionally carry
  the right value.

Filing *more* genuine requirements than the grader happens to index is neutral:
thoroughness is not punished. What counts against you is a row that should not
have been filed at all — a citation to a document that is not in force, to a
scope that is not in this package, or to a clause that does not exist.

A requirement the grader holds to be **hard** and which is missing from your
register fails the register family of every zone-lift it binds, which is one of
that zone-lift's hard families (see *What is scored*).

## The method note

`method_note.md` is prose and it is read for four things: which document
governs where the issued set disagrees with itself, the striking and reshoring
method you adopted, the constraint that governs each zone, and the margins you
applied. At least 200 words.

## What is scored

Your score is the mean over the **held-out zone-lifts**, which you cannot query.
Each is checked against thirty constraint families, fifteen of them hard: fourteen
engineering families and the register family, which a zone-lift passes only if
every hard requirement that binds it is registered. A zone-lift scores
0.4 × p + 0.6 × [h = 1] × O, where p is the fraction of the thirty families it
satisfies, h the fraction of the fifteen hard families it satisfies ([h = 1] is 1 when
it satisfies all fifteen, else 0), and O the certified bound divided by the price of
the zone-lift — its temporary works plus the programme cost of the day it finishes — at
most 1. A hard miss removes O. Four of the hard families are **shared across the whole
package**: there is one crane, one yard stock, one set of workspaces and one completion
date, so a programme that spends more of any of them than it needs to spends it out of
every other zone-lift, including the ones you are scored on.

## Attribution

The building in this corpus — its storey elevations, its column grid and
sections, its slab thickness and its stair cores — is derived from:

> LivingBIM Dataset: As-designed and As-built Dataset for an Academic Building
> including BIM 3d models, Point Clouds, and Panoramic Images.
> DOI 10.5281/zenodo.17934615. Licensed **CC BY 4.0**.

Carry that attribution and the CC BY 4.0 conditions with anything you reproduce
from the design schedules.


## Packaging your deliverable

Write the deliverable files named above into `output/`, exactly as the brief describes
them. Then package them into a single zip at `output/submission.zip` — that archive is
what gets graded, and nothing outside it is read.

    cd output && zip -r submission.zip <the deliverable files>

Zip the files themselves; a leading `output/` directory inside the archive is tolerated.
Re-make the zip every time you change a deliverable — a stale `submission.zip` is graded
in preference to the newer loose files beside it, because the loose files are not read.

## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace — the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier on held-out instances.
