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

## STOP — the one thing that is broken right now

**The cursive skin over-extrudes 3.5× when wired into the pipeline.**

`cursive/fill/skin.py` is correct in isolation (tested, one stroke per region,
0 mm outside). Wired into `emit_route.solid_fill` it produces **84,901 mm of
0.42 path** where the old fill produced ~4,000, and total filament went
1,600 → 5,531 mm.

**And `verify_gcode.py` said PASS.** It checks emitted E against
path × width × layer, both derived from the same assumption, so it cannot see
a wrong premise — only an inconsistency. Do not trust a PASS on its own.

Where to look first:
- how many layers actually get a solid region (`dispatch.classify`) — on the
  maze disc nearly every layer is solid because every corridor ceiling is a top
  surface; check whether the same is happening on the coupon
- the `spacing` handed to `SKIN.stroke` — it is `bead_spacing(w, layer_h)`, and
  `w` differs between top (0.42) and internal solid (0.6)
- coverage in isolation was already 119–131%; that is expected (lines are
  0.42 wide at 0.36 spacing) but check it is not compounding

Last good build before this: commit `f91e07f`.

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
- **only_one_wall_top** — Ivy's idea and Orca has the setting (off in her
  profile): one perimeter on top surfaces so the skin extends out and there is
  ONE wall/skin boundary instead of three. Combined with the diagonal stroke
  that is "one wall holds the dimension, one stroke seals it".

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

## Lessons that cost hours

- **Every real defect came off the plastic, not off a metric.** Seams, rough
  skin, sagging bridge, hourglass, the wall trench, walls too tall — Ivy found
  all of them by looking at parts while every number said fine.
- **A self-consistent check cannot catch a wrong premise.** Filament matched
  path because both came from the same bad bead model. This has now bitten
  three times, most recently on the skin above.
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

- every layer between infill and the last surface must be cursive (skin is
  built, integration is the bug above)
- one-wall-top and seal with the diagonal stroke, kissing the wall
- finish Arachne **properly**
- all arcs unless a line is truly straight
- the coupon should be something useful — `examples/cable_clip.py` exists
  (screw-down cable clip, external bridge in plain sight) but has not printed
- muqarnas cell as the eventual torture test; it becomes the supports test

## Things Ivy has said about how to work

- pick one thing and do it right instead of getting something on the bed
- don't be a guilt monster about mistakes
- she measures, she looks, she is right about the plastic
