# Draft: OrcaSlicer feature discussion

**NOT POSTED, AND NOT READY TO BE.** Ivy set two gates on Jul 31 and they are
hard ones:

1. **An infill-routed part has to come off the plate.** Everything about infill
   in this draft is verified in software only. Until a real part with real
   infill has printed, none of it goes public.
2. **The speed claim has to be measured, like for like.** Same object, sliced
   normally and sliced by us, both printed, both timed by the clock. Not
   estimates — the slicer's own ETA is not evidence, and ours would not be
   either.

Her reasoning, which is right: a post that says "probably faster" gets taken
apart on exactly that point, and should be.

Everything numeric below was measured on this machine and is reproducible from
this repo; nothing is an estimate dressed as a measurement.

**The experiment, so it is ready rather than improvised:** print
`routed_coupon_v1.gcode`, then the same `coupon.stl` sliced normally in
OrcaSlicer with matching settings (0.28 mm layers, 0.6 mm lines, 3 walls, 15%
adaptive cubic, same filament and temperatures), and time both by wall clock
from first extrusion to last. Roughly 20 minutes each. The comparison must also
report the two parts' mass, because a faster print that used less plastic has
not proved anything.

---

## Continuous-toolpath mode: printing a layer as one extrusion

### What it is

A slicer normally emits a layer as many separate extrusions — each perimeter
loop, each infill line — joined by travel moves with a retraction at every
break. This proposes an ordering mode that emits the whole layer as **one
continuous path**, and carries that path across the layer change so the print
is, as nearly as the geometry permits, a single bead.

It is an **ordering** change, not a geometry change. The walls, the infill and
the supports are whatever OrcaSlicer already generates. What differs is the
order they are traversed in and where the path is allowed to break.

### Prior art, up front

The within-layer half of this is **Connected Fermat Spirals** — Zhao, Gu, Huang,
Garcia, Chen, Tu, Benes, Zhang, Cohen-Or, Chen, *SIGGRAPH Asia 2016*. Their key
observation is that contour-parallel toolpaths are iso-contours of the Euclidean
distance transform, so they nest, and a spanning tree over the nesting lets you
splice them into one path without ever crossing air.

That paper covers contours. Two things here are not from it, and I would like
them checked by people who know this code better than I do:

- **carrying the path across the layer change.** A tree walk returns to its
  root, so the next layer can be entered where the last one finished and climbed
  into while still extruding. Vase mode does this for single-wall spirals; this
  does it for arbitrary geometry. Measured hand-off gap on a real part: median
  0.000 mm.
- **treating the layer as a Route Inspection problem.** Once infill is included
  the required edges are no longer nested loops and a spanning tree is not
  enough. Node the network at its own crossings, connect components, then fix
  the odd-degree vertices with a minimum-weight matching, and an Euler circuit
  exists. `chain`-style contour splicing is the special case of this where every
  required edge happens to be a closed loop.

### Why the post-processing route has a ceiling

The obvious way to try this is to reorder finished G-code. It does not get you
there: a post-processor can only rejoin fragments that already end near each
other. The information needed — which regions are adjacent, what lies beneath,
where a connector would cross air — is present at generation time and largely
gone by the time G-code exists.

**Measured Aug 2 2026, and the suspicion was right.** The old reference file was
`orca_truncated.gcode` — a **two-layer** slice carrying `wall_loops = 111` in
its config — compared against the full 77-layer cursive part. Not the same
footing, not a configuration anyone prints.

Re-sliced properly: the same STL through OrcaSlicer 2.4.0 at 3 walls / 15%
adaptive cubic / 0.28 mm / 0.6 mm lines, full part, counted with
`examples/compare_runs.py` against the cursive file with the same parser:

| | OrcaSlicer | cursive |
|---|---|---|
| separate extrusion runs | 75,882 | 86 |
| non-printing travel | 132,214 mm | 1,134 mm |
| retractions | 7,382 | 9 |

The argument stands and is stronger than the version that was written down —
but note that the *published* numbers were wrong in both directions, ours
included (the README claimed 4 runs and 92 mm of travel; the real file has 86
and 1,134). Caveat that has to travel with the table: cursive lays 36% more
filament than the 15%-infill slice, so the two are not printing the same
density. Against a 20%-infill / 111-wall Orca slice, closer in extruded length,
the count is 84,905 → 86.

That is the argument for this being a mode inside the slicer rather than a
plugin on the end of it.

### Measured results

A 134 x 116 x 21.6 mm part (a maze disc, many islands per layer), sliced with
3 wall loops and adaptive-cubic infill at 15%, 0.28 mm layers, 0.6 mm lines:

| | |
|---|---|
| gap between consecutive path pieces | max **0.000000 mm** |
| extruded length vs required geometry | **+0.0%** — every edge covered exactly once |
| extrusion outside the layer region | **0** of 45,543 sampled moves |
| zero-flow moves | 4,900 mm of 510 m of path — **0.96%** |
| travels for the whole 77-layer print | **545** |

Those 545 travels are close to the floor the geometry allows: summed over the
print there are **1,235** places where a layer is in genuinely separate pieces,
and 56% of those were joined with a legal connector running over existing
material rather than a travel.

On a simpler part (44 x 30 x 5 mm slab with a bore, skins and sparse infill):
**72 zero-flow moves totalling 48 mm out of 24,216 mm — 0.2%.**

### Two consequences worth naming

**Seams — and there is literature on what they cost.** Grübel, Wihanto, Wiese,
Ghavidelnia, Eberl & Mylo, *"Seams matter: introducing seam-induced defects and
their structural and mechanical influence in 3D printed thin-walled structures
and metamaterials"* (2026) took micro-CT to seam voids and then broke things:
seam-induced voids reduce local cross-sectional area by **more than 36%** -- a
larger effect than interlayer voids -- and **non-distributed seams cost up to
32% strength in beams and up to 80% in thin-walled unit cells**. Randomly
distributed seams, notably, cost nothing measurable.

That is the honest frame for any strength claim here. Against a print with
ALIGNED seams the mechanism is established and the penalty is large. Against a
print with randomised seams, the paper says the strength is already recovered,
so removing seams entirely should be expected to match it rather than beat it.
We have not measured strength ourselves and will not claim it -- we can only
point at what the literature says having seams costs, and note that we do not
have any.

**Seams.** A seam is a stop: the loop ends, the nozzle retracts, pressure drops,
and you get a blob and a starved restart. That is why seam placement is a
setting — it hides the artefact rather than removing it. A continuous path has
no stop on the loop, and because there is no per-layer seam there is nothing to
stack into a vertical scar. What remains is the small number of bridge
crossings, which land on material already down.

**Crossing infill.** Patterns that self-cross (adaptive cubic declares
`is_self_crossing() = true`) deposit twice at every crossing. Measured: 170
degree-4 junctions on one layer, crossing at 60 degrees, **3.1% excess volume**
concentrated in those spots. An Euler circuit is free to choose *which* incoming
edge pairs with which outgoing at a node — spend that freedom on turns rather
than straight-throughs and the two traversals hug opposite sides. Straight-
through crossings fell from **222 of 341 to 2**, and rounding the resulting
corners cut between-pass overlap a further **21%**. This is available to any
slicer that routes the layer as a whole; it is not available to one that emits
the lines independently.

### Where it could attach

Two candidate points, and I do not know which is right:

- `ShortestPath.cpp`, `chain_and_reorder_extrusion_entities()` — the natural
  home, since this *is* an ordering pass, but it currently receives entities
  without the region context needed to decide whether a connector may extrude.
- A stage between fill generation and G-code export, with access to the layer's
  regions and the layer below.

The blocking question is the one I would most like an answer to: **what is the
right place to ask "may I extrude from here to there?"** Everything else falls
out of that. The rule is that a connector may be extruded only if it is short
and lies over material that already exists — get that wrong and the toolpath
draws through open air, which it did here until it was caught.

### Status and honesty

Working implementation in Python at <repo>, AGPL-3.0, with OrcaSlicer's fill
and Arachne machinery ported across and credited in NOTICE. It is a research
prototype, not a patch: it has printed real parts in contour-only mode, and the
infill-routed version has been verified in software but **not yet printed**.

Things I have not measured and will not claim: that it is faster. A like-for-
like comparison against a normal slice of the same object has not been run.
See the gates at the top — this draft does not go out until it has been.

Interested in whether this is wanted at all before writing any C++.
