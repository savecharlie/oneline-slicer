# Cursive — handoff

**Written Aug 1 2026, end of a ~24h session.** Repo is `~/projects/oneline`
(directory still named `oneline`; the package inside is `cursive`).

---

## What this is

A slicer. It started as an ordering pass on top of OrcaSlicer and became a
slicer, because every defect Ivy found on a printed part turned out to be a
whole feature we didn't have.

**The claim, stated so it is true:** *the bead breaks only where the object
does.* Not "one line" — the old name `oneline` promised that and we don't
deliver it, because a layer in genuinely separate pieces must break. Cursive is
handwriting: letters joined, the pen lifted only between words.

Named by Ivy. **Spandrel is the studio; Cursive is what the studio made.**

---

## The skin over-extrusion — FIXED, Aug 1 (`d1ffe81`, `f1cb65f`)

Two causes, neither visible to `verify_gcode.py`, which PASSed throughout.

1. **`inners` was spelled out twice.** The stack is built with an inset of
   `0.5*w + overlap*spacing`; dimensional compensation rebuilt one layer's
   inner with `overlap*w` — 0.21 mm apart, mutated in place mid-loop. So every
   compensated layer's infill region was wider than its neighbours', and
   `classify`, which is nothing but difference-of-neighbours, read the hairline
   as a TOP SURFACE on every middle layer of a straight prism. Now one
   `inner_of()` called from both places.
2. **`classify` called a 0.3 mm ring a surface.** Ported Orca's own disposal
   (`Fill.cpp`, "merge very small areas that is smaller than a single line
   width"): shrink a piece by half a line spacing and if it vanishes it is not
   a surface — it falls through to sparse. See `dispatch.printable`.

Then, found while measuring that: **a 45° sweep is the wrong instrument for a
ribbon.** On a real ~1,000 mm² skin the pen's walk between rows is 17–20% of
the path — the honest price of not lifting. On layer 3's 98 mm² shell ring it
was **95%**. Orca splits this case too (`detect_narrow_internal_solid_infill`
→ `split_solid_surface` → `ipConcentricInternal`), and so does `skin.fill` now:
opening-by-one-spacing is the core and gets swept, the rest gets rings. A
ribbon thinner than one bead gets a single centreline bead, with
`beading.BeadingStrategy` deciding how many and how wide.

    filament (coupon)   5,531 → 1,748 mm
    layer 3             3,609 mm at 95% walk → 180.3 mm at 0%
    coverage            100.0% on all seven solid layers, checked independently
                        of the emitter (buffer the beads, intersect the region)

`verify_gcode` PASS, 0/8211 sampled moves outside the layer region, filament
−0.27%. But the PASS is still worth nothing on its own — it checks emitted E
against path × width × layer, all from the same assumption, so it can see an
inconsistency and never a wrong premise. The coverage check above is the one
that is independent; keep using it.

Then the ribbon's bead needed its own **width**, and the emitter picked flow
per ROLE block — one `_e_per_mm` for solid, one for the bridge, one for the
top — so a 0.545 mm bead was going down at 0.60. A role now may be
`(name, width)` instead of `name`, and since the router *already* breaks a run
whenever the role changes, a differing width lands in its own run for free.
Nothing new was built; the channel was there since `fbd5842`.

    layer 3 coverage    110.1% -> 100.0%, spill 9.9 -> 0.002 mm^2
    gcode               `; LINE_WIDTH: 0.545` over 180 mm, its own bucket in
                        the acceptance test's arithmetic

(Correcting a number I put here earlier: the over-extrusion was 1.13 mm of
filament, not 2.5 — I had used the ribbon's perimeter, 360 mm, where the bead
runs down its centreline, 180 mm. The re-slice moved filament by 1.1 mm, which
is what says the arithmetic is now right.)

Last good build before all this: `f91e07f`.

---

## State

### Works, tested, committed
| | where | evidence |
|---|---|---|
| continuous walk (Route Inspection) | `route.py` | max gap 0.000000 mm, +0.0% extruded vs required |
| inside-router | `inside.py` | 6 cases inc. one that must fail; returns None, never teleports |
| navmesh (indexed visibility) | `inside.Navmesh` | 22.3s → 1.13s, 12 routes identical to reference |
| diagonal skin | `fill/skin.py` | 1 stroke on slab / one bore / two bores, 0 mm outside |
| kissed corners | `route.kiss_corners` | 90° → 21.8°; predicted time 12.6 → 8.7 min |
| adaptive cubic | `fill/adaptive.py` | 3.2% density mid-part → 30.4% at the shell |
| gyroid, crosshatch | `fill/` | density tracks request |
| beading (how many/how wide) | `beading.py` | zero void at 5,990 thicknesses |
| Arachne skeleton | `arachne/skeleton.py` | rectangle medial axis exact; wedge transitions ±0.014 mm |
| internal bridge layer | `emit_route` | roof unsupported 25% → 0.7% |
| dimensional compensation | `compensate.py` | spread 0.86 → 0.23 mm, calibrated off Ivy's calipers |
| machine learned from gcode | `machine.py` | widths, speeds, temps, z-offset read from a file it printed |

### Not done
- **Arachne toolpath generation.** Skeleton/bead counts/transitions/half-edge
  graph all verified. `generateToolpaths` — the trapezoidation walk — is NOT
  ported. **THREE shortcut attempts have failed**, the last one clipping offset
  contours to bead-count regions. Do the real port.
- **Arc fitting.** Orca emits 481 `G2`/`G3` moves per coupon; we emit ~40 and no
  `G3`. `enable_arc_fitting = 1`, `resolution = 0.012`.
- **Supports.** Nothing. Cursive cannot print an overhang.


---

## The gates (agreed, not yet passed)

1. **Print an infill-routed part.** Done many times, but never one we were happy
   with.
2. **Speed, measured with a clock.** NOT passed. `motion.py` predicts 8.7 min
   against Orca's 13.8 — but it also predicts 13.8 for Orca's own file when
   Orca's own estimate is **22m49s**, a 65% disagreement. **The simulator is
   optimistic and unvalidated. Do not quote its absolute numbers.** Needs both
   files printed, timed by wall clock, and both parts weighed — a faster print
   that laid more plastic proves nothing.

`DISCUSSION.md` is a drafted OrcaSlicer post, **gated on both** of the above.

---

## CONTINUITY — the measurement this project is named after (Aug 1)

Ivy stopped a coin on its first layer: *"it's not cursive. make it cursive"*,
then *"i don't just want to avoid lifts, i want to avoid stops in extrusion."*

She was right and nothing we had could see it. Every check was about where
plastic GOES — coverage, widths, filament reconciliation, nothing outside the
region — and all of them PASSed a file in which **30% of the nozzle's motion
over the part laid nothing**. A retrace costs no filament, adds no path and
stays inside the region, so it is invisible to every aggregate.

`examples/continuity.py` measures it, and `verify_gcode` now FAILS below 95%.

**The cause was one thing.** The cursive skin reaches the router as ONE atomic
edge between TWO nodes — `nodes=2, edges=1`, because a single unbroken stroke
is the point. Both ends are odd. `fix_parity` insisted every node be even, so
it duplicated that edge — the whole skin — and the copy is walked at zero flow.
A graph with two odd nodes has an Eulerian **PATH**: every edge once, nothing
laid twice. We were repairing the most cursive object there is into a circuit.
Generalised since: with more than two odd nodes, leave the DEAREST matched pair
standing as the walk's ends.

Hierholzer needs no evenness, only the right STARTING node — begun at an even
one it strands edges and silently drops geometry, so `walk` picks the source
from the odd pair.

                    continuity   retrace    travel   pen-lifts
    Orca                 80.1%     606 mm   7592 mm         264
    cursive coupon       98.3%      44 mm    458 mm          34
    cursive coin         99.0%      37 mm    263 mm          31
    cursive clip         90.9%   — genuinely several islands up top

That Orca row is the first like-for-like baseline this project has ever had for
the thing it is named after. It belongs in `DISCUSSION.md`.

## Tried and REVERTED: the top surface joining the walk (Aug 1)

Layer 17 is 3 beads because the top surface is emitted in its own block outside
the router. Moving it into the walk as an `atomic` path looks obviously right --
`atomic` exists precisely to hand the router something it must keep whole and
in order, and the solid skin already goes through it that way.

It made every other layer perfect and ruined the one that matters:

    layers 0-13, 15, 16    99.x% -> 100.0% continuity
    layer 17               99.x% ->  69.5%, with 1,575 mm of RETRACE
    beads on 17                3 -> 2

1,575 mm of dry dragging across the face you look at is worse than the two extra
beads it bought. **The acceptance test caught it** -- the continuity check added
the same day failed at 94.7% against its 95% floor.

WHY, so the next attempt starts from here: with one-wall-top there is only one
wall loop on a top layer, so the graph is a couple of even loops plus ONE long
atomic edge. That edge's two ends are odd, and connecting it to a loop makes two
more -- four odd nodes, and the matching pays for them by duplicating a path the
length of the top surface. The dearest-pair trail only spares one of the two
pairs. Fixing this properly means the connectors must land so that the top
edge's own ends ARE the trail's ends; splitting at closest approach is not
enough on its own.

## Lessons that cost hours

- **Measure the property you are CLAIMING, not the one that is easy.** Four
  checks, all of them about where plastic goes, none about whether the bead
  stops — on a slicer whose entire claim is that the bead does not stop. The
  gap held for the whole project and was closed by Ivy looking at a first
  layer. Before trusting a green suite, ask what it would have to measure for
  a PASS to mean the thing you actually say.
- **Every real defect came off the plastic, not off a metric.** Seams, rough
  skin, sagging bridge, hourglass, the wall trench, walls too tall — Ivy found
  all of them by looking at parts while every number said fine.
- **A self-consistent check cannot catch a wrong premise.** Filament matched
  path because both came from the same bad bead model. This has now bitten
  FOUR times. The escape is a check whose two sides come from different
  places: for a fill, buffer the laid beads by half a width and intersect
  with the region it was asked to fill. Geometry in, geometry out, the
  emitter's arithmetic nowhere in it.
- **A number written twice will disagree with itself.** The whole phantom-
  surface bug was one inset expression typed out in two functions. Not a
  typo — both were plausible. Give it a name and call the name.
- **`h·(1 − π/4)` appears TWICE and both must be right together:** flow
  (`h·(w − h(1−π/4))`, not `w·h` — we over-extruded 14% for a day) and spacing
  (`w − h(1−π/4)`, not `w` — a 0.06 mm trench between every bead). Fixing one
  alone makes the print worse.
- **A profile has a value PER FEATURE, not one value.** We used the outer-wall
  *width* everywhere, then the outer-wall *speed* everywhere, then one
  acceleration everywhere. Three times.
- **We only ever checked where plastic goes, never how the machine moves or how
  the plastic cools.** Acceleration (M204: Orca 463, us 2) and fan (full on
  bridges, OFF on top surfaces) were both untouched and both mattered more than
  most of the geometry work.
- **Build the risky primitive on its own and test it first.** The router only
  came right when it was extracted and given a case that must fail. Buried
  inside a fill, its silent fallback — return a straight line when no route
  exists — was invisible and produced 40 mm jumps.
- **Do not `s.replace(old, new)` when `new` contains `old`.** Corrupted
  `emit_route.py` twice, once to 125,000 lines. Use a guarded slice, assert the
  count, and parse BEFORE writing.

---

## Ivy's asks that are still open

- ~~every layer between infill and the last surface must be cursive~~ — done
  Aug 1 (`d1ffe81`, `f1cb65f`)
- ~~one-wall-top and seal with the diagonal stroke, kissing the wall~~ — done
  Aug 1 (`47466c6`), 6 wall loops on the top face -> 2. See `ONE_WALL_TOP.md`
- finish Arachne **properly**
- all arcs unless a line is truly straight
- the coupon should be something useful — `examples/cable_clip.py` exists
  (screw-down cable clip, external bridge in plain sight) but has not printed
- muqarnas cell as the eventual torture test; it becomes the supports test

## The aim, in Ivy's words (Aug 1)

> you upload the stl and cursive just prints it right. no fiddling with
> settings. it knows what to do from the part.

This is the thing to judge a feature against, and it is already how most of the
file works: `machine.learn` reads widths, speeds and temps off a gcode file it
printed; `classify` derives surface kinds from the layer stack rather than
being handed tags; `beading` picks bead count and width from a measured
thickness; `compensate` is calibrated off Ivy's calipers; one-wall-top fires
because a top surface is there, not because a box is ticked. **When a new
behaviour wants a knob, that is the signal it has not been finished** — find
what in the part already implies the answer.

## Things Ivy has said about how to work

- pick one thing and do it right instead of getting something on the bed
- don't be a guilt monster about mistakes
- she measures, she looks, she is right about the plastic
