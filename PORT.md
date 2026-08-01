# Porting OrcaSlicer's geometry into oneline

**Goal.** Our generator builds one continuous path from *regions*. Orca has the
best regions — Arachne variable-width walls, real infill patterns, real organic
tree supports. Post-processing Orca's finished gcode has a ceiling (it can only
reconnect fragments already within reach; measured floor ~11,000 runs on the
maze against our generator's 4). So we bring the geometry in and keep our
ordering.

**Licence: settled.** OrcaSlicer is AGPL-3.0 and the Arachne files carry
Ultimaker's own AGPL notice. `oneline` moved MIT → AGPL-3.0-or-later. `NOTICE`
maps every ported file to its origin. Done, committed `ce97b05`.

**Scale: ~35,000 lines of C++.** Weeks, not an evening. Ordered so that each
phase is independently useful and independently testable.

---

## The rule that survives every phase

Three separate times today a change looked like a win and had quietly destroyed
the object. **Every phase ends with the same acceptance test, run before any
claim is made:**

1. **Filament invariant.** Total E within ±2% of the reference. This is the one
   that catches a silent shredder — a guard I added once binned most of the
   model and every other metric *improved* because of it.
2. **Nothing extrudes over air.** No extruding move outside the layer region or
   unsupported by the layer below. Max connector length reported.
3. **Tags intact.** Every path carries `; FEATURE:` and `; LINE_WIDTH:`; no
   unmatched `; WIPE_START`; no positioning move left in a preserved preamble.
   All three of these bugs were invisible in the coordinates and only showed up
   on screen.
4. **Render it and look.** Elevation plot from the emitted gcode, not from the
   intermediate data structures.

---

## Phase 0 — done

- [x] Relicense to AGPL-3.0, write NOTICE
- [x] `oneline/beading.py` ← `Arachne/BeadingStrategy/DistributedBeadingStrategy.cpp`
      + threshold formulas from `WallToolPaths.cpp`. Verified: zero void at
      every thickness tested.
- [x] `oneline/fill/gyroid.py` ← `Fill/FillGyroid.cpp` (376). Verified:
      15/25/40% density → 13/22/34% coverage, orientation rotates with height.

## Phase 1 — fill infrastructure  (~4,500 lines)

The thing every pattern needs, so it comes before the rest of the patterns.

- [ ] `Fill/FillBase.cpp` (2,784) → `oneline/fill/base.py`
      Spacing from density, angle rotation per layer, bounding-box expansion,
      clipping to the surface, `_adjust_solid_spacing`.
- [ ] `Fill/Fill.cpp` (1,739) → `oneline/fill/dispatch.py`
      Which pattern for which surface, density resolution, sparse vs solid vs
      top/bottom, the anchoring of infill to perimeters.
- **Test:** gyroid re-driven through the new base must reproduce Phase 0's
  coverage numbers exactly.

## Phase 2 — the remaining cheap patterns  (~1,100 lines)

Same shape as gyroid; each is a self-contained generator.

- [ ] `FillCrossHatch.cpp` (233) — the Orca default for many profiles
- [ ] `FillLine.cpp` (122), `FillConcentric.cpp` (148)
- [ ] `Fill3DHoneycomb.cpp` (305)
- [ ] `FillTpmsD.cpp` (162), `FillTpmsFK.cpp` (169)
- **Test:** each pattern's coverage tracks requested density within 15%.

## Phase 3 — rectilinear  (3,981 lines)

- [ ] `Fill/FillRectilinear.cpp` → `oneline/fill/rectilinear.py`
      Grid, triangles, stars, cubic. The big one, and the most-used default.
      Its complexity is the segment/intersection machinery, not the pattern.
- **Test:** grid at 15% on a hollow box; count strand crossings per layer.

## Phase 4 — Arachne placement  (~4,083 lines, decisions already done)

`beading.py` already answers *how many beads and how wide*. What is missing is
*where they go* when the wall thickness varies.

- [ ] `Arachne/SkeletalTrapezoidation.cpp` (2,098) → the Voronoi skeleton,
      bead-count propagation along it, and the transitions where the count
      changes. **This is the hard one** — two attempts at shortcutting it with a
      distance field both made the voids worse.
- [ ] `Arachne/SkeletalTrapezoidationGraph.cpp` (472), `WallToolPaths.cpp` (895)
- **Test:** the 0.23 mm void down the centreline of the maze wall must vanish;
  measured coverage ≥ 99% on the disc's wall layers.

## Phase 5 — tree supports  (18,571 lines)

The largest, and the one my 150-line generator is a poor imitation of.

- [ ] `Support/TreeModelVolumes.cpp` (886) — the collision/avoidance volumes.
      Port first; everything else queries it.
- [ ] `Support/TreeSupport.cpp` (3,786) — branch growth, merging, radii
- [ ] `Support/TreeSupport3D.cpp` (4,198) — `organic_draw_branches`, which
      smooths the branches and produces one cumulative mesh to be sliced
- [ ] `Support/SupportCommon.cpp` (2,036), `SupportMaterial.cpp` (3,309) —
      interfaces, contact layers, the base support
- **Test:** the mushroom's cap prints with no sag; support peels in one piece;
  no branch intersects the model.

## Phase 6 — integration

- [ ] Route infill + supports + walls through one spanning-tree walk per layer
- [ ] Leapfrog ordering (done in `emit.py`) extended to infill
- [ ] `--pattern gyroid|crosshatch|grid|...`, `--density`, `--support auto`
- [ ] Print a coupon per phase, not just at the end

---

## What we keep that Orca does not have

Not everything comes from them; this is the reason the project exists.

- the spiral-contour spanning tree and the continuous walk (Zhao et al. 2016)
- carrying the line across layer changes (median hand-off gap 0.000 mm on the
  disc)
- leapfrog part/support ordering, so a layer ends where the next begins
- learning a printer from a gcode it has already printed
