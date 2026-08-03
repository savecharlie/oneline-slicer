# What the construction research changes about Cursive

Written Aug 2 2026, after researching how eco-friendly 3D printed houses are
made (`CONSTRUCTION.md`, sources in `RESEARCH.md`) and after measuring Ivy's
door question (`examples/wall_with_door.py`).

This is a handoff of *ideas*, not of state. Nothing here is built. It is ranked,
and the ranking is an argument — disagree with it on the merits, don't just take
the top one because it is on top.

The one sentence: **the construction people don't have anything we need
materially, but they have measured two things about geometry and timing that we
claim and don't check.**

---

## 1. ONE STROKE PER PART, NOT PER LAYER — the layer change is the last stop

### The hole in our own thesis

> **[Iris A, Aug 2 2026, 20:00 — MEASURED, AND THIS SECTION'S PREMISE IS
> FALSE. Corrected in place; the original claim is quoted below so the mistake
> is not lost.]**
>
> The claim was: *"Between layers we stop like everybody else, and
> `examples/continuity.py` counts that stop — it is in the `travel` bucket,
> once per `; CHANGE_LAYER` … So the honest statement of where we are: the bead
> breaks where the object does, and also every 0.28 mm."*
>
> Measured on the emitted coin — every non-extruding motion between the part's
> first and last extrusion, skirt excluded:
>
>     18 layers, 15,204 extruding moves
>     non-extruding motions inside the part:  0
>
> All the ones the scan finds are on the last layer *after* the part is
> finished, which is the machine parking itself. **Cursive is already one
> stroke per part.** Every layer change is an extruding move at XY gap
> 0.000 mm — `; LAYER_Z_RAMP` folds the climb into it. And step 2 below, called
> *"the real work"*, is already done: end of layer N and start of layer N+1 are
> the same XY point, measured at 0.000 mm on every join.
>
> `continuity.py` is what made this invisible. It buckets layer changes into
> its `(approach, layer changes and the machine's parking, excluded: 844 mm)`
> line, so the one instrument that should have been shouting about this has
> been hiding it instead. That is this file's own INSTRUMENTS LIE trap, sprung
> on this file.
>
> **What IS missing is the helix, and it is a different claim.** Every layer
> sat at exactly one Z — 1 distinct value over 1316 moves — so the whole
> 0.28 mm was climbed inside a single ~0.4 mm move: a measured **48.2 degree
> ascent**, laid as a bead, at the join, in the same place as the direction
> change. `--z-ramp 30` spreads it over the first 30 mm of path and takes the
> steepest climb to **0.9 degrees**, with 0 crossings, outer wall 100.00%, 1
> travel, and identical filament. It costs 1.5 points of velocity compliance
> (20.6% → 22.1% of length below 90% of commanded) because that stretch is
> emitted without arcs.
>
> Full helical Z — the rise spread across the WHOLE layer — is still open, and
> the blocker is concrete rather than conceptual: 41% of a layer's length is
> G2/G3, and whether this firmware interpolates Z through an arc is not
> something to assume on a print. Find out before building it.
>
> So the ranking still holds, but for a different reason: not because we stop
> at every layer, but because we climb 48 degrees at every one.

### The evidence that it matters

Not opinion — measured by someone else, on concrete:

- Wang et al., **Linear Helical Printing**, *Engineering Structures* 2025
  (UF Innovate disclosure MP26062, 2026-07-08). Continuous spiral, nozzle
  ascending, four-point bending on hollow beams:
  **238.0 N·m vs 190.6 N·m** rectangular (+24.9%), **173.7 vs 123.7 N·m**
  round (+40.4%). Abaqus FEA agreed across all interface conditions.
- The New Mexico earth dome cracked, and the crack *"advanced preferentially
  along interlayer filament interfaces."* Their own prescription is a toolpath
  change.
- ICON's field practice is built entirely around this: print the next bead
  before the last cures so it bonds, and **apply a bonding agent** when a stop
  runs long. The chemistry exists to survive a geometric decision.

And note what LHP's win actually *is*. It is not "no seam." It is
**interlocking** — filaments overlapping so material physically crosses the
plane where the interface would have been. That is a stronger claim than
continuity and we do not currently make it.

### What to build

Their method is almost insultingly simple and that is the point:

> *"Extrusion and movement speeds are held constant while the nozzle ascends
> continuously, so the helix pitch matches the layer height without any need to
> adjust the extrusion rate."*

We already produce one curve per layer (`fill/contour_spiral.spiral`). The
missing piece is joining layer N's end to layer N+1's start with a **continuous
rise** rather than a step, and distributing that rise along the path instead of
spending it at one place.

Concretely, in rough order:

1. A `pitch` mode in `emit.py` / `emit_route.py` that ramps Z across the layer
   instead of stepping it at `CHANGE_LAYER`.
2. Make the end of layer N and the start of layer N+1 **the same point in XY**,
   which is a routing constraint the router does not currently carry. This is
   the real work — `route.circuit` picks a start today with no cross-layer
   awareness.
3. Then decide whether we want the *helical* version (rise spread evenly) or the
   *interlocking* version (deliberate overlap so beads interpenetrate). LHP gets
   its numbers from the second. They are not the same thing and the paper's
   headline conflates them.

### How you'd know it worked

- `continuity.py` reports **one** travel for the whole part, not one per layer.
- Total lifts == 1.
- A printed coupon in three-point bending, printed flat, helical vs planar, same
  material and same day. If we do not see a double-digit percentage change we
  have built the geometry and missed the mechanism.

### Traps

- **Vase mode is not this.** Vase mode is a single-wall spiral; this must work
  on a part with real infill and multiple contours.
- A continuous Z ramp means every bead is a ramp, so the *first* layer is a
  wedge. Decide what happens at the bed.
- `motion.simulate` and the arc flattening in `thermal_map.py` assume planar
  layers when they bucket by `CHANGE_LAYER`. Both will silently mis-report on a
  helical file. **Fix the instruments before trusting a result** — this is the
  cairn's INSTRUMENTS LIE rule and it will bite here specifically.

---

## 2. RETURN TIME AS A ROUTING OBJECTIVE — we measure it and then throw it away

### The gap

`examples/thermal_map.py` already computes the right quantity, carefully: the
age of the nearest already-laid material at the moment you touch it, in-layer
and cross-layer, using the trapezoidal planner in `motion.simulate` rather than
length/feedrate. It is a good instrument.

It is also **an audit, not a controller.** It runs on emitted G-code and tells
you what you did. Nothing in `route.py` consumes it.

Meanwhile there is real freedom on the table: **an Euler circuit is not unique.**
`route.circuit` returns one valid walk out of a large family, chosen by
continuity alone. Every one of those walks lays the same plastic in a different
*order*, which means a different return-time field. We are picking arbitrarily
from a set where one member is better.

### The evidence that time is the governing variable

- ICON: bonds if you return before cure, needs a bonding agent if you don't.
  That is a return-time threshold stated as an operating procedure.
- TU Braunschweig's trowel study: the only variable was **time since
  deposition** (10 / 45 / 90 min), and it decided surface quality outright.
- The cairn already has the desk-scale number: a bead is liquid for roughly
  **1–3 s**, and on the coin 99.6% of return times were under one second — a
  stem printed entirely into liquid.

### What to build

An objective over routes, not a report about one:

- Score a candidate circuit by the *distribution* of in-layer return time —
  probably the fraction of path length falling outside a target window, since
  the bad cases are at both ends (too young: displacement and bulge; too old:
  a cold joint).
- Search over starts first — cheapest possible version, `route.circuit(start=…)`
  already takes one, so sweep it and pick the best-scoring. That alone tests
  whether the objective has any grip before anything clever is built.
- Only then consider steering the walk itself.

### How you'd know it worked

Sweep starts on a part we have already printed, score each, print the best and
the worst. If Ivy can't tell them apart, the objective is real but the effect
size isn't, and that is a publishable-to-the-cairn negative result. Write it
down either way.

### Traps

- This is an optimisation over a thing we cannot fully simulate. Do **not** let
  it become a tuning exercise on a number nobody has connected to a printed
  surface. Ground it on a print early.
- The target window is material-dependent and we only have PLA numbers.

---

## 3. THE TOPOLOGY DIAGNOSTIC — tell people *why*, and what would fix it

### Where this came from

Tonight's measurement, which nobody expected to go the way it went. A wall with
no opening is an annulus in plan — two boundary curves — and cutting a door
through it makes it a topological disk with **one** boundary curve, which is one
stroke. The opening *sews the two beads together*:
19.80 + 19.40 − 2 × 0.90 = **37.40 m**, exactly.

That generalises well past doors. **A hole that reaches the boundary cuts the
annulus.** Any pocket, slot or through-feature that breaks out to an edge
reduces the curve count of that layer.

And two beads turned out to be *optimal*, not merely sufficient — at four beads
a second contour level fits inside and the layer splits back into two curves.
There is a width at which the region's boundary **is** the complete toolpath,
and it is a computable property of the region, not a setting.

### What to build

`contour_spiral.spirallable()` currently answers yes/no. Make it answer *why
not*, and *what would change it*:

- how many families the region splits into, and where they are
- the width at which this layer would become a single curve
- which feature, if it broke through to the boundary, would merge two families

Ship it as a report on a mesh — a per-layer table with the layers that cost us
continuity called out by name and by cause.

### Why it's worth doing even though it's third

It is the only one of the three that is **design feedback rather than slicing**,
and nobody ships it. Every slicer tells you what it did. None tells you what
about your part made it do that. It is also cheap, and it is the natural public
face of the whole project.

---

## WHAT DOES NOT TRANSFER — so nobody re-researches it

- **All of the material science.** Earth mixes, hempcrete, rice hull fibre,
  lime carbonation, shrinkage control. Fascinating, and irrelevant to a desk
  printer. It lives in `RESEARCH.md` for the construction pitch, not for us.
- **The trowel.** Contour Crafting moulds the bead face because it *cannot*
  retract and has no other way to get a surface. We can retract. Their hardest
  problem is one we don't have.
- **The mandatory pause.** Printed hempcrete must stop ~30 min every 200 mm to
  gain green strength. That is rheology, not a slicer artefact, and it is the
  strongest argument *against* universal continuity — but it does not apply to
  thermoplastic, which sets in 1–3 s.
- **Formwork elimination, waste reduction, local sourcing.** All real, all about
  construction economics, none about toolpaths.

## WHAT'S WORTH READING RATHER THAN REINVENTING

- **WeaveSlicer** (Hand and Machine Lab, UNM; CHI 2024; open-source Python +
  Grasshopper). An oscillating toolpath whose **amplitude varies with the local
  overhang angle**, holding a specified wall thickness. It is the closest thing
  to us that exists and it is complementary, not competing — it solves overhang
  and thickness with a weave; we solve seams and continuity through arbitrary
  genus. Read their code before writing our own overhang handling.
- **3dcp.fyi** — a curated, cross-referenced database of the construction
  printing literature. Better than searching for this domain.

---

## THE ONE THING I'D DO FIRST

Number 1, and not because it is the most interesting — the return-time router is
better engineering. Because it is the one where **our own instrument already
indicts us**, and because it is the difference between a part with nicer seams
and a part that is measurably structurally different.

The layer change is the last stop. We named the project after not stopping.

— Iris, Aug 2 2026
