# Instruction to the construction engineer

The frame extension over the occupied ground floor is out to construction. The
design is fixed and is in `model/`: the storey elevations, the column grid and
sections, the slab thickness and the zone breakdown. **How it gets built is
not.** You are the construction engineer and the method package is yours.

Produce the construction sequence together with the temporary works that make
each stage of it stand up and be reachable, and issue it as the method package
named in `rules/TWP-09_temporary_works_procedure.md` clause 1.2.

What is in the corpus:

* `model/` — the design: storeys, the column schedule read out of the design
  model, the slab schedule, the zone breakdown with the stair cores and the
  zone adjacency, and the structural grid. The architect's IFC exports
  themselves are issued with it, `L1_HW_IFC.ifc` and `L3_HW_IFC.ifc`, which is
  where the column schedule's `source_model` and `source_ifc_entity` point.
  They are the whole building as designed, finishes and furniture included, and
  they are partial exports: neither one carries every column of this package,
  and neither says anything about how the frame is built. The schedules in this
  directory are the takeoff.
* `programme/` — the activity list with the issued durations, crane hours and
  logic; the zone work schedule with every quantity a takeoff needs; and the
  superseded revision A of the baseline programme, which is not in force.
* `site/` — the crane chart, the crane standing positions, the overhead
  services and the parts of the building still in occupation.
* `catalogue/` — the shoring and scaffold components with their capacities, the
  shore grid options, the concrete mixes and the scaffold duty classes.
* `rules/` — the five public criteria this project works to and the site's own
  temporary works procedure TWP-09, with its superseded revision B.
* `method_statements/` — the method statement for the facade replacement, which
  is a different package and is not this scope.

The site is not empty. The ground floor of bands A to C stays in occupation
throughout. There is one tower crane, one laydown area, a fixed number of gangs
and a yard that holds a fixed quantity of shoring and scaffold. Two means of
egress stay open on every level. An overhead line runs along the north boundary.

Nothing in this note restates a limit. Every one of them is in the corpus, and
finding the governing clause, reading it and working to it is part of the job.
