# TWP-09 — Temporary works procedure, revision C

**Issued.** This revision supersedes revision B, which is retained in the
document set marked SUPERSEDED and is not in force. Where the two disagree,
revision C governs.

Project: the 3-lift frame extension over the occupied ground floor.
Adopted documents, in force on this project:

* 29 CFR 1926.451, *Scaffolds — General requirements*
* 29 CFR 1926.703, *Requirements for cast-in-place concrete*
* 29 CFR 1926.250, *General requirements for storage*
* 29 CFR 1926.34, *Means of egress*
* 29 CFR 1926.1408, *Power line safety (up to 350 kV) — equipment operations*

## 1. Scope and the method package

1.1 The design is fixed. The construction sequence and the temporary works that
make each stage of it stand up and be reachable are the contractor's, and are
issued as the method package.

1.2 The method package is: the construction sequence, the temporary-works
design, the stability check sheet, the workspace and resource occupancy report,
the constraint register and the method note. A package missing any of these is
not issued.

1.3 The work is divided into zone-lifts. A zone-lift is one zone of one level:
its columns, its slab and the temporary works that carry and reach them.

## 2. Definitions

2.1 *Zone-lift.* One zone of one level. Its activities are `COL` (erect and
grout the precast columns of the lift below the level), `SCAF` (erect the
perimeter access scaffold), `SHOR` (erect the shoring and slab formwork),
`RBAR` (fix the slab reinforcement), `POUR` (place and finish the slab),
`STRK` (strike the slab formwork and shoring) and `SCST` (strike the scaffold).

2.2 *Maximum intended load.* The total load of all persons, equipment, tools,
materials, transmitted loads and other loads reasonably anticipated to be
applied to a scaffold or scaffold component at any one time, as 29 CFR 1926.450
defines it. The duty classes and their loads are in
`catalogue/scaffold_duty_classes.csv`.

2.3 *Early-strike age.* The age in `catalogue/concrete_mix_schedule.csv` at
which the mix may carry its own weight under reshoring. *Full-strength age* is
28 days.

2.4 *Yard stock.* What the site compound holds at any one time. It is measured
in soffit area and in scaffold face, not in components, so the shoring grid a
zone is designed to does not change what the yard can hold.

## 3. The construction sequence

3.1 Every activity shall follow every activity it depends on. The dependencies
are issued in `programme/activity_list.csv` and are not negotiable; a solver may
add dependencies of its own but may not drop one.

3.2 Durations are issued with the activity list and are the durations to be
programmed. `start_day` is the first working day of the activity and
`finish_day` the day after its last, so an activity of 3 days
starting on day 10 finishes on day 13.

3.3 The whole programme shall be complete by day
**250** measured from the first working day of the first
activity. That is the contract completion date and it is one date for the whole
package.

## 4. Access — scaffolds

4.1 Every scaffold shall be capable of supporting, without failure, its own
weight and at least **4 times** the maximum intended load applied or transmitted
to it, as 29 CFR 1926.451(a)(1) requires. The platform shall be planked with
enough `PL-95` units for the plank capacity in
`catalogue/scaffold_components.csv` to meet that requirement.

4.2 Each scaffold platform and walkway shall be at least **18 inches** wide,
29 CFR 1926.451(b)(2).

4.3 The front edge of a platform shall be no more than **14 inches** from the
face of the work unless a guardrail system is erected along the front edge,
29 CFR 1926.451(b)(3).

4.4 A scaffold with a height to base width ratio of more than **four to one**
shall be restrained from tipping by guying, tying or bracing, at the intervals
29 CFR 1926.451(c)(1)(ii) sets: at the closest horizontal member to the 4:1
height, repeated every 20 feet for scaffolds 3 feet wide or less and every
26 feet for scaffolds wider than 3 feet, with the top tie no further than the
4:1 height from the top, at each end and at horizontal intervals not exceeding
30 feet.

4.5 Supported scaffold legs shall bear on base plates and mud sills or other
adequate firm foundation, 29 CFR 1926.451(c)(2). The ground bearing pressure
under a mud sill shall not exceed **2000 pounds per
square foot**.

4.6 A means of access shall be provided where the platform is more than 2 feet
above or below the point of access, 29 CFR 1926.451(e)(1), and a scaffold more
than 35 feet high shall have rest platforms at 35-foot maximum vertical
intervals, 29 CFR 1926.451(e)(2)(iii).

4.7 Each employee on a scaffold more than **10 feet** above a lower level shall
be protected from falling, 29 CFR 1926.451(g)(1). Where that protection is a
guardrail system, the top edge height of the toprail shall be between
**38 inches and 45 inches** above the platform surface,
29 CFR 1926.451(g)(4)(ii). Guardrail systems shall be installed along all open
sides and ends of every platform level, 29 CFR 1926.451(g)(4)(i).

4.8 `PL-95` planks are 10 feet long. On a system whose bay is shorter than the
plank, each plank is laid across its own bay and overlaps its neighbours over
the bearers, 29 CFR 1926.451(b)(7); the planks at each end of a run then extend
beyond the end bearer, and 29 CFR 1926.451(b)(4) and (b)(5)(i) govern those
ends.

## 5. The scaffold duty and the work it serves

5.1 The duty class of the scaffold serving a zone-lift follows from the work it
serves, as clauses 5.3 and 5.4 set out; a scaffold to which neither clause
applies is light duty. The maximum intended load per bay of each class is in
`catalogue/scaffold_duty_classes.csv`.

5.2 A bay is one frame spacing along the face. The number of bays is the zone's
face length divided by the system's bay length, rounded up.

5.3 The concrete pump stands west of the building and reaches bands A to D.
Bands E to G are placed by crane and bucket, which lands at the slab edge, and
the scaffold serving them is heavy duty.

5.4 Where the space below a zone-lift is in continued occupation
(`site/existing_occupation.csv`) the shoring shall carry a protective deck and
the scaffold is medium duty.

## 6. Falsework, shoring and reshoring

6.1 Formwork shall be designed, fabricated, erected, supported, braced and
maintained so that it will carry without failure all vertical and lateral loads
reasonably anticipated, 29 CFR 1926.703(a)(1). The design load per shore post is
the zone's shoring design load times the square of the shore spacing, and it
shall not exceed the post's rated capacity in `catalogue/shoring_catalogue.csv`.
The post's maximum extension shall not be less than the zone's required
extension.

The zone's shoring design load is the slab's self-weight in
`model/slab_schedule.csv`, plus **10 pounds per square foot** for the
formwork, plus a construction live load of **50 pounds per square foot** where
the slab is placed by pump or **75 pounds per square foot** where it is placed
by crane and bucket (clause 5.3), plus **15 pounds per square foot** for the
protective deck where clause 5.4 applies. The zone's required extension is the
height from the lift base to the soffit of the slab being formed
(`model/storey_schedule.csv`), less the **0.75 foot** depth of the form
assembly.

6.2 The lateral system of a partly complete frame shall resist the greater of
the construction wind pressure of **12 pounds per square foot** on
the exposed area and **2 percent** of the vertical load
supported. The vertical load supported by a zone-lift is its shoring design
load (clause 6.1) times its area. It shall be either temporary cross-bracing to `XB-1` in
`catalogue/scaffold_components.csv`, or the completed slab diaphragm of an
adjacent zone at the same level where that slab has reached its early-strike age
before the zone's shoring goes up.

6.3 **Striking.** Forms and shores shall not be removed until the concrete has
gained sufficient strength to carry its weight and the superimposed loads,
29 CFR 1926.703(e)(1). This procedure stipulates the conditions under
(e)(1)(i): the forms and shores of a slab may be struck at the mix's
early-strike age **only where the slab is reshored as the original shores are
removed**, 29 CFR 1926.703(b)(10); otherwise they shall remain in place until
the slab has reached its full-strength age of 28 days.

6.4 Reshoring shall be to `RS-16` at **8 feet** centres
in both directions, and shall not be removed until the slab it supports has
reached its full-strength age, 29 CFR 1926.703(e)(2).

6.5 Drawings for the formwork, the shoring and the scaffolds, including all
revisions, shall be available at the jobsite, 29 CFR 1926.703(a)(2), and the
scaffolds shall be designed by a qualified person, 29 CFR 1926.451(a)(6). The
method package's temporary-works design is that record and it shall name the
qualified designer.

## 7. Workspace

7.1 The workspace an activity needs is the volume of its zone plus the volume
its temporary works occupy: the shoring below the soffit, the scaffold on the
face and the material staged for it.

7.2 **One zone-lift at a time in a zone.** No two zone-lifts of the same zone
may be in progress at the same time. The scaffold on a zone's face and the
shoring under its soffit occupy the same volume at every level, so the level
above cannot start in a zone until the level below has finished in it.

7.3 Two means of egress shall be kept open on every level at all times,
29 CFR 1926.34(a) and (c). Three zones carry a stair core and no more than
**1** of them may be shored on any one day.

## 8. Site resources

8.1 There is **one** tower crane and it works **10 crane
hours** in a shift. An activity's crane hours are issued with the activity list
and are drawn evenly across its duration; the crane hours drawn on any one day
by the whole programme shall not exceed that shift.

8.2 The contractor has **8** gangs. No more than that many activities
may be in progress on any one day.

8.3 The yard holds shoring for **3600 square feet** of soffit
and **120 feet** of scaffold face at any one time. A zone's
shoring occupies the yard from the day its shoring goes up to the day it is
struck; where the slab is reshored, the reshoring occupies
**25 percent** of the zone's area until the slab reaches its
full-strength age. A zone has to be struck before the next can be shored.

8.4 The laydown area holds **16** units of staged material
(`programme/zone_work_schedule.csv`), from the day a zone's shoring goes up to
the day its slab is placed. Material stored on a floor shall not exceed the
maximum safe load limit of that floor, 29 CFR 1926.250(a)(2)(i), and shall not
be placed within 6 feet of a floor opening, 29 CFR 1926.250(b)(1).

## 9. The crane and the overhead line

9.1 The heaviest pick in a zone is issued in `programme/zone_work_schedule.csv`.
The crane's rated capacity at the radius from the standing position to the zone
(`site/crane_chart.csv`, interpolated linearly between chart radii) shall not be
less than it, and the radius shall not exceed the position's maximum working
radius.

9.2 An overhead distribution line runs along the north site boundary at
**34.5 kV** and is not insulated. Because the crane operated up to
its maximum working radius could come closer than **20 feet** to that line,
29 CFR 1926.1408(a)(2) requires Option (1), Option (2) or Option (3). Option (3)
is adopted: the minimum approach distance of Table A shall be determined for the
line's voltage and the work zone shall be demarcated so that no part of the
equipment, load line or load can get closer than it. The demarcated radius shall
be at least the radius the zone needs and no more than the standing position's
distance to the line less the Table A minimum approach.

## 10. Pricing

10.1 A temporary-works item is priced at the cost units of its components in
`catalogue/shoring_catalogue.csv` and `catalogue/scaffold_components.csv`, and
a guardrail bay at 1 unit. A guardrail bay is one bay length of guardrail along
an open side of a platform level, or the guardrail across one end of a
platform level.

10.2 A zone-lift is priced at its temporary-works cost plus
**4 units** for every day from the first working
day of the programme to the day its last activity finishes.

10.3 The method package is judged on the price of each zone-lift against a
certified bound and on whether it satisfies every requirement of this procedure
and of the documents it adopts.
