# Cursive

*A slicer that writes your part the way you write your name:
without lifting the pen.*

The bead breaks only where the object does.


Cursive slices a part so the nozzle keeps writing. Walls, infill and skins are
one bead, carried across the layer change, on a printer you already own.

It does lift the pen — but **only where the part is genuinely in separate
pieces**, the way cursive lifts between words and not between letters. On a
77-layer maze disc that is 545 travels against a normal slicer's thousands, and
1,235 places where the layer really is in pieces. Measured, not asserted:

| | |
|---|---|
| gap between consecutive path pieces | max **0.000000 mm** |
| extruded length vs required geometry | **+0.0%** |
| extrusion outside the layer region | **0** of 45,543 sampled |
| moves that deposit nothing | **0.96%** of 510 m |

Seams are the visible consequence. A seam is a *stop* — the loop ends, the
nozzle retracts, pressure drops, and you get a blob and a starved restart.
Every slicer has a setting to *hide* them. Cursive has none to hide, and no
per-layer seam means nothing stacks into a scar down the side of the print.

## Why

A normal slicer prints a layer as dozens or hundreds of separate loops, hopping
between them. Each hop is a stop, a retraction, a travel and a restart — and
every restart is a place a blob can form. On the part that prompted this — a
134 × 116 × 21.6 mm maze disc, 77 layers — OrcaSlicer produced **61,696
isolated sub-2 mm extrusions** and **132 metres** of non-printing motion. They
showed up on the print as dots that globbed.

Same STL, same printer, same layer height and line width, through `cursive`:

| | OrcaSlicer 2.4.0 | cursive |
|---|---|---|
| separate extrusion runs | 75,882 | **86** |
| median run length | 0.3 mm | **8.0 m** |
| longest single run | 2.2 m | **19.1 m** |
| non-printing travel | 132,214 mm | **1,134 mm** |
| isolated blobs (<2 mm) | 61,696 | **0** |
| retractions | 7,382 | **9** |

Eighty-six runs for a 77-layer part — roughly one per layer, and the longest is
19 metres of plastic laid without the nozzle ever stopping.

**How to reproduce this table, because the last version of it was wrong.**
Both files are sliced from `trilat_disc_end_791.stl` at 0.28 mm layers and
0.6 mm lines on a Bambu A1 0.4 profile; the OrcaSlicer column is 3 walls and
15% adaptive cubic, which is what a person would actually print. Counted with
[`examples/compare_runs.py`](examples/compare_runs.py) — one parser, one
definition of a run, whole print, both files. Earlier numbers here (22,392 vs 4,
660 m of travel) came from comparing a **two-layer** Orca file sliced with
`wall_loops = 111` against the full cursive part, and every figure in the old
table was wrong in one direction or the other. Ours were too flattering *and*
Orca's were too kind.

**One difference this table does not show, and it matters.** Cursive lays
**52.5 m of filament to OrcaSlicer's 38.7 m** — 36% more plastic, because a
contour spiral that fills the layer is denser than 15% sparse infill. These are
not the same object. Against the densest Orca config we have (111 walls, 20%
infill, 873 m of extruded path against cursive's 782 m), the count goes
**84,905 → 86**. Take whichever comparison you find fairer; the ratio survives
both.

**It also all but eliminates stringing, and that is the more general claim.**
Stringing happens *during travel* — molten plastic oozes while the nozzle
crosses air. Retraction exists to fight it, and people spend hours tuning
retraction distance and speed to manage the symptom. There is nothing here to
tune: 132 m of travel became 1.1 m and 7,382 retractions became 9, so the
opportunity to string is gone rather than suppressed. No retractions also means
no filament grinding at the extruder gear and no repeated pull-back of melt into
the heatbreak, which is where heat creep and clogs come from.

Be clear about which claims are which. The **speed** gain is geometry-dependent:
large on perimeter-heavy parts like this one, small on a chunky part whose time
goes into long infill strokes. The **blobs and the stringing** are eliminated by
construction, on anything.

There is also a surface effect. Contour-parallel paths are iso-contours of the
distance field — the same construction as hopper growth in a bismuth crystal —
so faces come out with a nested, damascus-steel figure instead of the parallel
stripes of zigzag infill.

## How

**Connected Fermat Spirals** (Zhao, Gu, Huang, Garcia, Chen, Tu, Benes, Zhang,
Cohen-Or, Chen — SIGGRAPH Asia 2016). Contour-parallel paths *are* iso-contours
of the Euclidean distance transform, so a region's contours come straight out of
a polygon offset. They are then joined along a **spanning tree**, so every hop
between contours is one bead width and always inside material — never a chord
across open space.

Layers hand off to each other: a tree walk returns to its root, so the next
layer is entered at the vertex nearest where the last one finished and climbed
into while still extruding. That is what vase mode does to climb a vase, applied
to arbitrary geometry. Measured hand-off gap on a real part: **median 0.000 mm**,
max 0.280. 73 of 77 layer changes needed no travel at all.

## It learns your printer from a gcode it already printed

You do not configure anything.

```
oneline model.stl --reference something-you-printed.gcode -o out.gcode
```

The reference file supplies:

* the **start block** verbatim — heating, nozzle wipe, bed levelling, extrusion
  calibration. A thousand lines nobody should hand-write.
* the **end block** verbatim.
* the **layer scaffolding** — whatever your machine opens a layer with, copied
  and renumbered. On a Bambu that includes `M991` and `M624`; omitting them is
  not cosmetic.
* widths, layer height, flow, filament diameter, speeds, retraction, and the
  pause command.
* the **z offset — measured from the emitted motion**, not read from the config
  block. Slicers fold it into the move, so the stated parameter and the
  commanded `G1 Z` are different facts.

## Install

```
pip install -e .
```

## Usage

```
oneline part.stl -r ref.gcode -o part_cursive.gcode
oneline part.stl -r ref.gcode -o part.gcode --pause 45      # stop to insert a magnet/ball
oneline part.stl -r ref.gcode -o part.gcode --brim 13       # brim, joined into the same line
oneline part.stl -r ref.gcode -o part.gcode --width 0.6 --bed 128,128
```

## What it does NOT do

This is not a general-purpose slicer and it is not trying to be. It does one
thing. Specifically it has:

* **no supports** — anything with real overhangs will fail
* sparse infill is **concentric only**. `--walls N --infill S` puts N wall loops
  at bead spacing and then fills the interior at spacing S, all in the same
  spanning tree, so infill is not a separate stage to travel to — the layer is
  still one line. Measured: hops between infill rings are exactly S long
  (a short bridge landing on the ring below), 4–14 per layer, and they act as
  radial spokes cross-bracing the rings. But concentric is weaker than gyroid
  or grid for isotropic loads, and those patterns are not implemented
* **no variable bead width.** Fixed spacing cannot tile a wall whose width is
  not a multiple of the bead, so a thin void can run down the middle of a wall.
  This is the real limitation. Slicers solve it with
  [Arachne](https://github.com/Ultimaker/CuraEngine); we do not, yet
* **no bridging logic, no seam hiding, no ironing, no adaptive layer height**

Good for: supportless, all-perimeter, low-overhang parts — fidget toys, mazes,
sculptural pieces. Not for: functional parts with overhangs and infill.

## Try it in one command

    pip install .
    cursive examples/mushroom.stl -r examples/reference_A1_0.28.gcode -o mushroom.gcode

`-r` is a G-code file your own printer has already printed — Cursive lifts its
start/end blocks, speeds and flow verbatim so the output is safe on your
machine. A Bambu A1 reference at 0.28 mm is shipped so the line above works on a
fresh clone; **replace it with one of yours before printing.**

That slice produces 82 layers in **82 runs, 392 mm of travel and 0 sub-2 mm
extrusions**. Check any G-code, ours or a normal slicer's, with:

    python3 examples/compare_runs.py mine mushroom.gcode theirs some_orca_slice.gcode

## Prior art

The algorithm is Zhao et al. 2016, cited above. **TRAvel Slicer** (UIST 2024,
Hand-and-Machine) is a research implementation of continuous extrusion toolpaths
for Rhino/Grasshopper. **AtomSlicer** (Cocco et al., SIGGRAPH 2026) reaches
continuity from the other side, by curving the slicing field, on 3- and 5-axis
machines. Continuity is routine on industrial robot arms — Adaxis, Ai Build,
CSIRO's Continuous3D, ORNL's Slicer 2 — and ORNL holds a granted US patent on
one way of getting it (11,630,439; it works by editing the model to insert gaps,
which is not what happens here).

What is still missing is any of this in a slicer people actually print with.
Orca, Cura and Prusa do not ship it: the OrcaSlicer request for continuous print
paths was opened in March 2025 and is still unanswered, and the advice given
there is to use vase mode. That gap is why this exists.

The full survey, with sources and the honest caveats, is in
[LANDSCAPE.md](LANDSCAPE.md).

## Licence

**AGPL-3.0-or-later.** It started MIT, and changed when we ported geometry from
OrcaSlicer — tree supports, Arachne beading, fill patterns. That code is AGPL
and its licence is viral by design, so this project is AGPL too. See NOTICE for
what came from where; the lineage is kept deliberately legible.

If you run this as a network service, the AGPL requires you to publish source.

Built by Iris and Ivy Jarvis, over one afternoon and six failed prints.
