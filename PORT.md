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
      + the two threshold formulas from `WallToolPaths.cpp`.
      **CORRECTION, Jul 31.** This line said "verified: zero void at every
      thickness tested" and it was false in both halves: the file had never
      been committed -- no commit in this repository ever added it -- and no
      such test had ever run. It was found when `arachne/skeleton.py` went to
      import it. Written and tested for real on Jul 31: 5,990 thicknesses from
      0.01 to 6.00 mm, **worst void exactly 0.000 mm**, widths + left_over ==
      thickness everywhere, toolpath locations monotonic and in range. The
      claim is now true instead of asserted. A document is not a deliverable.
- [x] `oneline/fill/gyroid.py` ← `Fill/FillGyroid.cpp` (376). Verified:
      15/25/40% density → 13/22/34% coverage, orientation rotates with height.

## Phase 1 — fill infrastructure

The thing every pattern needs, so it comes before the rest of the patterns.

- [x] `Fill/FillBase.cpp` (2,784) → `oneline/fill/base.py`
      `_adjust_solid_spacing`, `_infill_direction`, `_layer_angle`,
      `extended_object_bounding_box`, `align_to_grid`, the boundary shrink in
      `fill_surface`, and density → line spacing.
      **2,400 of those 2,784 lines are deliberately NOT ported**, and the
      reason is in the module docstring: `connect_infill` (~1,450) and
      `connect_base_support` (~950) exist to splice infill line-ends into
      longer runs by walking the perimeter. That is Orca's answer to *our*
      question and a strictly weaker one — it can only join ends that already
      share a boundary, where our spanning tree joins everything in the layer.
      Porting it would mean carrying a competitor to our own core.
      **Deferred, not dismissed:** the one thing it has that we lack is
      *anchoring* (`infill_anchor` = 400%, `infill_anchor_max` = 20 mm — run a
      bounded distance along the wall so infill is welded to it, not merely
      touching). That is a real quality feature and it wants its own job.
- [x] `Fill/Fill.cpp` (1,739) → `oneline/fill/dispatch.py`
      `group_fills`' decision table: which pattern and density for top, bottom,
      internal-solid, sparse and bridge, plus role, angle source and anchoring.
      Skipped: the infill-rotation *template metalanguage* (~330 lines of regex
      DSL letting a profile write "45,-45,90/2" to drive angle per layer); the
      default path through it is one line and that is what is ported. Also
      skipped: multi-extruder assignment, lattice/locked-zag skin params.
      **Plus geometry Orca does not do here.** Orca arrives at `group_fills`
      with surfaces already tagged by its slicing stage; our layers are bare
      polygons, so `classify()` derives the tags from the layer stack --
      top = this layer minus the one above, bottom = minus the one below,
      internal solid = the union over each shell offset (per offset, not one
      lookahead, so a hole opening three layers up still thickens this one).
      Verified against a 20 mm cube with an 8x8x4 void: the layer under the
      void classifies TOP at 64.00 mm2 and the one over it BOTTOM at 64.00 mm2
      -- the void cross-section exactly -- and the solid shell is exactly
      `top_shell` layers thick. Picture: `examples/out/classify_phase1.png`.
      **The subtlety that matters here specifically:** sparse infill spacing is
      computed at the object's NOMINAL layer height, never the current layer's,
      "so that internal infill will be aligned over all layers" (their comment).
      With adaptive layer height -- non-negotiable on this printer -- a spacing
      derived from the current height drifts and sparse infill stops landing on
      the layer below. Solid and bridge do the opposite, deliberately.
- **Result.** The test as written — "reproduce Phase 0's numbers exactly" — was
  the wrong test, because Phase 0's numbers came from constants I had *guessed*
  rather than read. Reading them changed two:
  - period was `2·spacing/density`; Orca's is `2π·spacing/(2.44·density)`.
    The 2.44 is `FillGyroid::DensityAdjust`, the ratio of gyroid's line length
    per unit area to rectilinear's — it is what makes a requested density mean
    the same *mass* whichever pattern you pick. My periods were ~22% tight.
  - minimum surviving fragment was `period/4`; Orca's is `0.8·spacing`, and
    their comment says why: above that you start deleting the short infill
    lines that tie thin walls together.
  - also missing entirely: `CorrectionAngle = −45°`, and the ω anisotropy that
    shortens the vertical strand against column buckling.

  Measured, 6-layer mean, 40 mm square, 0.42 spacing, density as a fraction of
  a fully-solid fill's line length:

  | requested | Phase 0 | Phase 1 |
  |---|---|---|
  | 15% | 13.0% (−13%) | 14.0% (−6.7%) |
  | 25% | 22.0% (−12%) | 23.5% (−6.0%) |
  | 40% | 34.0% (−15%) | 38.3% (−4.3%) |

  The residual is uniform across densities, so it is a calibration offset and
  not a bug — raster resolution was tested as the cause and **killed** (0.05 mm
  and 0.15 mm give identical length to three figures). Settling it properly
  means measuring Orca's own gyroid line length on the same box; logged, not
  guessed at. Picture: `examples/out/gyroid_phase1.png`.

## Phase 2 — infill patterns  (gyroid, crosshatch, adaptive cubic)

Same shape as gyroid; each is a self-contained generator.

**A bug CrossHatch exposed, which had been in gyroid since Phase 0.** There is a
split running through Orca's whole Fill directory that is invisible unless you
go looking for it: some patterns consume the `direction` pair that
`fill_surface` hands them, and some ignore it and read the raw `this->angle`
member instead.

| reads | patterns |
|---|---|
| `direction.first` | FillLine, FillHoneycomb |
| `this->angle` | FillGyroid, FillCrossHatch, Fill3DHoneycomb, FillTpmsD/FK |

The second group therefore gets **no per-layer 0/90 alternation and not the
trailing +90 degrees**, and the reason is structural: those patterns already
vary with z and build geometry that runs *between* layers. Rotating a gyroid 90
degrees every layer severs its vertical strands, which is the whole thing
gyroid is for.

My `base.Fill` applied the alternation to everything, so gyroid had been wrong
through Phase 0 and Phase 1. **The density metric could not see it** — line
length inside the region is near enough rotation-invariant, so the numbers were
identical before and after. It only surfaced because CrossHatch's own direction
flip (period ~20 layers) fought the base's (period 1 layer) and produced a
render that flipped on every single layer, deleting the transform layers whose
entire purpose is to avoid an abrupt switch. Fixed with a class flag
`uses_infill_direction`. Before/after: `examples/out/gyroid_alternation_bug.png`.

The lesson, for the phases to come: **a scalar that tracks well is not evidence
the geometry is right.** Render the layer sequence and look at it.

- [x] `FillCrossHatch.cpp` (233) — Orca's default on many profiles.
      Verified: holds a direction for ~6 layers, morphs through ~3 transform
      layers, then flips, and density tracks request (100% -> 99.9%, sparse
      within 3-11%). Picture: `examples/out/crosshatch_z.png`.

### Scope cut, Ivy, Jul 31: gyroid and adaptive cubic, and nothing else.

"that's all anyone should ever need" — and she is right about her own prints:
her profile slices `sparse_infill_pattern = adaptivecubic`. Gyroid covers
isotropic strength, adaptive cubic covers everything else by putting the
material where the model actually is. CrossHatch stays because it is already
done and cost nothing.

**Dropped: Line, Concentric, 3DHoneycomb, TpmsD, TpmsFK** (~900 lines).
**Dropped: all of Phase 3, `FillRectilinear.cpp` (3,981 lines)** — adaptive
cubic is self-contained and does not touch it. Net ~3,300 lines of C++ we now
never have to bring across, and the second-largest phase disappears.

- [x] `Fill/FillAdaptive.cpp` (1,570) → `oneline/fill/adaptive.py`
      An octree over the mesh, subdivided only where a cube actually contains a
      triangle, so infill is dense against the shell and coarse through the
      middle. Ported: the corner-standing rotation, `make_cubes_properties`,
      the exact triangle/AABB separating-axis test, `insert_triangle`, the
      three 120-degree directions with their three traversal orders, and
      `generate_infill_lines_recursive` including the wall-addressing that
      merges a line across adjacent cubes.

      **The rotation is the part that looks arbitrary and is not.**
      `octree_rot = (5pi/4, 215.264 deg, pi/6)`, and 215.264 = 180 + 35.264,
      where 35.264 deg = `atan(1/sqrt(2))` is the angle that tips a cube onto a
      vertex. Standing on a corner is what makes a horizontal slice cut every
      cube identically at three directions 120 degrees apart, at any height --
      and it is where the sqrt(3)/sqrt(2)/sqrt(6) in the cube properties come
      from (body diagonal, face diagonal, corner-to-edge).

      Verified on a 60 mm sphere at 40%, sliced at the equator, local density
      by annulus: **3.2% through the middle rising monotonically to 30.4% at
      the shell** -- ten times denser where the surface is. Whole-layer average
      19% against 40% requested, which is the design, not a shortfall: the
      request sets the spacing at full subdivision and the interior is
      deliberately coarser. That is the material adaptive cubic saves.
      Picture: `examples/out/adaptive_check.png`.

      Cost on the real maze disc (13,636 faces): octree 0.5 s once, then 32 ms
      per layer, ~2.5 s for all 77 layers.

      **A measurement lesson, logged because it nearly sent me chasing a
      non-bug.** My first radial check binned each segment by its MIDPOINT, so
      the long lattice lines spanning the whole sphere dumped their entire
      length into the centre bin and reported the gradient BACKWARDS. The
      geometry was right the whole time; the metric was wrong. It was the
      render that settled it -- exactly the rule written one phase earlier.
      Measure by clipping into the region, never by classifying a long segment
      by a single point on it.

**The consequence of dropping Rectilinear, said out loud rather than
discovered later.** Top, bottom and internal-solid surfaces were going to be
filled by monotonic/rectilinear, which lives in the file we just cut. They will
instead be filled by our own `rings_of` + `chain` — repeated inward offsets,
which *is* concentric solid fill, and which is already one continuous line
where monotonic rectilinear is not. That is a straight win except for one
thing: concentric fill leaves voids where the offsets collide at varying
thickness. That is exactly what Arachne fixes. **So this cut promotes Phase 4
from optional to load-bearing.** Good trade — 3,981 lines dropped in exchange
for a dependency that was on the list anyway.

## Phase 3 — Arachne placement  (~4,083 lines, decisions already done)

**Stage A DONE (Jul 31): `oneline/arachne/skeleton.py`.** Polygon -> Voronoi ->
medial axis with distance-to-boundary, centrality, and bead count per node.

`pyvoronoi` wraps **boost::polygon**'s Voronoi, which is the library Orca
itself calls -- so this is their diagram, not an approximation of it. That
matters, because the two previous attempts at this phase both tried to replace
the Voronoi with a raster distance field and both made voids six times worse
(2.2% -> 14.7%). A distance transform gives distance-to-boundary at pixel
resolution; what it cannot give is the skeleton GRAPH -- which ridge connects
to which, where thickness is locally maximal, where a bead count must change.

Verified against shapes whose medial axis is known analytically:

* 40 x 10 rectangle -> one central edge, y in [5.000, 5.000],
  x in [5.000, 35.000] -- exactly mid-height, exactly W-H long, starting at
  H/2 -- with distance_to_boundary 5.000 along all of it.
* tapered wedge, 0.4 mm to 3.0 mm over 60 mm -> bead count climbs 1 -> 6 with
  the thickness, which is the whole reason Arachne exists.

`updateIsCentral` transcribed: an edge is central when `dR < dD * sin(angle/2)`,
i.e. the ridge runs ALONG the shape rather than diving into a corner. The
Voronoi of any polygon has a spur into every convex corner and those spurs are
not wall -- an obtuse corner fails the test, which is the intent.

**Stage B DONE: `generateTransitionMids`.** Where along the skeleton the bead
count changes. Verified on the wedge against positions computed by hand -- all
five transitions found, worst error **0.014 mm** across positions spanning 8 to
50 mm, and that residual is not error but the real difference between
inscribed-circle thickness and perpendicular width on a taper.

| n->n+1 | thickness | x measured | x predicted | err |
|---|---|---|---|---|
| 1->2 | 0.765 | 8.427 | 8.423 | +0.004 |
| 2->3 | 1.283 | 20.372 | 20.365 | +0.007 |
| 3->4 | 1.665 | 29.201 | 29.192 | +0.009 |
| 4->5 | 2.183 | 41.146 | 41.135 | +0.012 |
| 5->6 | 2.565 | 49.975 | 49.962 | +0.014 |

**A porting trap worth naming, because it will recur in the rest of Arachne.**
The C++ simply SKIPS edges where `start_R > end_R`, because its graph is a
half-edge structure and the uphill twin always exists. We store each edge once,
so transcribing the skip literally silently discarded every edge whose stored
direction happened to run downhill -- on the wedge that was all of them, and the
first run reported zero transitions rather than failing. Orient, do not skip.
Anywhere Arachne relies on twin half-edges, the literal transcription is wrong.

Remaining for Phase 3: `filterTransitionMids`, `generateTransitionEnds` /
`applyTransitions` (spreading each change over a transition length so a bead
grows in rather than appearing), then `generateToolpaths`.

**Why this phase exists, CORRECTED Jul 31.** It was justified here as
load-bearing because solid surfaces were to be filled concentrically and
concentric fill is what Arachne makes void-free. **That reason is dead** --
concentric fill was dropped the same night ("we don't need concentric fill")
and skins are straight parallel lines now.

The real reason it is still worth doing is the WALLS. `emit_route` builds
perimeters with `rings_of(reg, w, max_levels=3)` -- fixed-width offsets. Where a
wall is thinner than three line widths, or where its thickness varies along its
length, fixed offsets cannot fit and leave a void down the middle. That is the
problem Arachne was built for and it is untouched by the skin decision.

So: still worth doing, no longer blocking. Downgraded from load-bearing to a
quality improvement, because the thing it was blocking no longer exists.

`beading.py` already answers *how many beads and how wide*. What is missing is
*where they go* when the wall thickness varies.

- [ ] `Arachne/SkeletalTrapezoidation.cpp` (2,098) → the Voronoi skeleton,
      bead-count propagation along it, and the transitions where the count
      changes. **This is the hard one** — two attempts at shortcutting it with a
      distance field both made the voids worse.
- [ ] `Arachne/SkeletalTrapezoidationGraph.cpp` (472), `WallToolPaths.cpp` (895)
- **Test:** the 0.23 mm void down the centreline of the maze wall must vanish;
  measured coverage ≥ 99% on the disc's wall layers.

## Phase 4 — tree supports  (18,571 lines)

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

**Design input from Ivy (Jul 31): our branches can be thinner than Orca's,
because we connect them.** Orca's own config names the reason it thickens them
-- `tree_support_branch_diameter_angle`, default 5 degrees: *"the angle of the
branches' diameter as they gradually become thicker towards the bottom. An
angle of 0 will cause the branches to have uniform thickness over their length.
A bit of an angle can increase stability of the organic support."* That taper
exists to stop a lone slender branch tipping or buckling.

We thread every support island on a layer into one continuous line, so the
branches are not independent towers -- they are members of a braced frame, tied
to their neighbours at *every layer*. Euler's critical load goes as 1/L^2, so
bracing at 0.2 mm intervals does not improve the buckling margin, it removes
buckling as the sizing constraint altogether. What is left is plain compression
and bed adhesion, both far weaker constraints.

Size of the prize, at Orca's own defaults (2 mm organic tip, 5 deg angle,
20 mm tall branch -> 5.5 mm at the base): frustum 236 mm^3 vs a uniform 2 mm
cylinder at 63 mm^3, so **~73% less plastic per branch**, and a small footprint
that peels rather than levers off.

This is a mechanism plus arithmetic, NOT a measurement -- it is a prediction to
test in Phase 5, not a result. The debt it creates: the connecting strands must
themselves be self-supporting, and they are what the frame's stiffness depends
on, so they are structural now and not merely a path convenience.

## How infill joins the single line  (measured, Jul 31)

Ivy asked the load-bearing question: how do the fill lines connect to the rest?
Measured on a real maze-disc layer with adaptive cubic at 15%.

**The interior is free.** The adaptive lattice self-crosses -- Orca declares
`is_self_crossing() = true` -- so noding it at its own crossings turns 43 raw
segments into 569 edges over 220 nodes, with this degree histogram:

    degree  1 -> 86 nodes
    degree  4 -> 58
    degree  8 -> 23
    degree 12 -> 53

Every interior node is EVEN. Even degree is exactly the condition for a walk to
enter and leave freely, so no connector is needed anywhere inside.

**The only odd nodes are the loose ends, and they are all on the wall.** 86 odd
nodes = 2 x 43 segments, and all 86 lie at exactly 0.210 mm from the layer
boundary -- half a line width, the `fill_boundary` shrink -- which is precisely
where the innermost wall loop's centreline runs.

**So the wall is the connector.** The walk runs the inner wall; each time it
meets an infill end it dives into the lattice, crosses it, exits at another end,
and resumes the wall. Infill never has to be joined to infill.

Two real costs, not hand-waved:

1. *Parity.* A wall through an infill end makes that node degree 3, which breaks
   the Euler condition. 40 pairing arcs, 244 mm total, median 6.42 mm. Those
   arcs lie ALONG the wall, which is printed anyway -- so it is an ordering
   choice, not extra plastic.
2. *Components.* The lattice came out in 6 pieces, largest holding 210/220
   nodes. The 5 islands need real connectors, which is what our existing Prim's
   spanning tree already does.

The formal problem is **Route Inspection (Chinese Postman)** -- cover every
required edge, minimise what you add. Our current `chain()` is its special case
where the required edges are nested closed loops. So the implementation is a
generalisation of what exists, not a new mechanism:

    node at crossings -> add wall rings as required edges -> Prim's to connect
    components -> minimum-weight matching on odd nodes -> Euler circuit -> walk

**This retires a Phase 1 judgement call.** I skipped 2,400 lines of
`connect_infill` as a weaker spanning tree but flagged anchoring as "deferred,
not dismissed". Anchoring is not a quality nicety: pairing the infill ends along
the wall IS the parity fix above, and therefore the mechanism that makes one
continuous line possible. Promote it out of the debt list and into Phase 5.

## Route Inspection walk — BUILT and measured (Jul 31)

`oneline/route.py`. node -> connect components -> fix parity -> Euler circuit.

Driven on a real maze-disc layer, 3 wall loops + adaptive cubic at 15%
(4,733 mm of required geometry, 6 wall rings and 43 infill segments):

| | |
|---|---|
| gap between consecutive pieces | **max 0.000000 mm** |
| extruded vs required | **+0.0%** — every edge covered exactly once |
| connectors needed | **0** — the walls already joined the infill's 6 islands |
| parity | 43 pairs, 251 mm of zero-flow retrace (5.3%) |
| time | 0.4 s for the layer |

Two things the numbers say that are worth keeping:

* **The walls do the connecting for free.** The infill alone came out in 6
  components; add the wall rings and the whole layer is 1. Not a single
  invented connector.
* **The 251 mm is optimal, not merely acceptable.** It comes from a
  minimum-weight perfect matching over shortest paths, so no ordering of this
  geometry does better. Reducing it further means changing *where infill lines
  end* — i.e. anchoring — not smarter routing.

### Getting to one bead  (Ivy: "what good is being forced to trace the path?")

She was right, and the first version was not good enough. A retrace is motion
that deposits nothing -- the nozzle traces plastic it already laid. Three fixes,
each measured on the same maze layer:

| | flow stops | dead motion |
|---|---|---|
| Chinese Postman as written | 91 | 658.8 mm |
| + anchor the loose ends | 4 | 7.4 mm |
| + split closed loops into arcs | 4 | 2.72 mm |
| + tune the infill overlap to 1.5·w | **2** | **1.36 mm** |

Out of 4,912 mm printed. **480x less dead motion**, and 0.03% of the path.

1. **Anchoring.** The odd nodes are never interior -- they are loose infill ends
   at the boundary, each a degree-3 T. Run an arc ALONG the boundary from one
   loose end to the next and both become degree 4. The arc is not a trick to
   satisfy the arithmetic: it is `infill_anchor`, and it welds the infill to the
   wall. Same motion as a retrace, except it prints something.
2. **Closed loops split into arcs.** A closed ring is one self-edge with ONE
   node, and a one-node component can only be joined by a bridge. Split it into
   4 arcs and it can be entered and left at different places.
3. **Infill overlap.** Fewer separate components means fewer bridges.

**A wrong turn, kept because the measurement killed it.** I tried joining
components with TWO connectors at distinct nodes, reasoning it made a cycle
instead of a bridge. It does not: it leaves FOUR odd nodes rather than zero, and
the parity fix then pays for them through the components. Flow stops doubled,
4 -> 8. Reverted.

**And the fix I predicted would help made things much worse.** Pushing the
infill out until it lands exactly ON the innermost wall centreline (inset 2.0·w)
gave 88 stops and 182 mm dead -- an order of magnitude worse than either
neighbour in the sweep. Touching the wall converts cleanly-pairable ends into
T-junctions that anchoring can no longer pair. Predicted the opposite; the sweep
said no.

**The floor is not zero, and the reason is a theorem.** Genuinely disjoint
pieces -- the wall rings around the bore, separated by a gap from everything
else -- must be joined by bridges, and an Euler walk crosses a bridge twice. The
2 remaining stops are exactly that. The only way past it is geometry, not
routing.

**Honest caveat.** This is one continuous *path*, not one unbroken *bead*: the
flow stops 43 times to retrace wall it has already laid. That is still far
better than 43 retractions — no retract, no z-hop, the nozzle never lifts and
never strings — but it is not the same claim, and the pictures should not be
described as if it were. Picture: `examples/out/route_walk.png`.

## End to end: routed gcode for the whole disc  (Jul 31)

`oneline/emit_route.py`. Walls + adaptive cubic + anchors -> router -> gcode,
77 layers of the maze disc.

    extruding moves        360,880
    travels                    545
    zero-flow retrace        1,186 moves, 4,900 mm  (0.96% of 510 m of path)
    extrusion outside the layer region   0 / 45,543 sampled
    ; FEATURE tags on every path, 0 unmatched WIPE_START

**Two bugs the acceptance test caught, both of which I would have shipped.**

1. *Drawing through air.* `route.walk` was called with no legality test and
   `emit_route` had no branch for a `travel`-tagged run, so connectors that flew
   straight across the bore were extruded: 25 moves, worst 12.53 mm of bead in
   open space. This is the same failure Ivy caught by eye once already ("you
   just draw a line thru the model to connect them"), and it came back the
   moment a new code path was added. The fix is a `legal(a,b)` closure over the
   layer region, and a real travel branch.
2. *A claim built on the broken build.* Before the fix the emitter reported
   **7 retractions for the whole print**, and that number was only small because
   it was cheating -- the connectors that should have been travels were being
   drawn. The true figure is **550**. Recorded because the wrong number was the
   more impressive one, and it was already written down before it was checked.

**Two wrong guesses at the travel count, both killed by measurement:** that
`connect_components` was taking the nearest pair instead of the nearest *legal*
pair (fixed anyway, changed nothing), and that closed rings had too few
attachment nodes (also fixed, also changed nothing). The actual reason was
geometry: at layer 5 the disc is ~50 genuinely separate islands -- wall rings
4.0 mm long, 10-18 mm apart across open air. Nothing can join those.

**And the router beats one-travel-per-island.** Summed over all layers there are
**1,235** places where the layer is in separate pieces, and only **545** became
travels -- 56% were joined with a legal extruded connector running over material
that already exists. Ivy predicted the ceiling ("a lift per island, no biggie");
the measured result is well under it.

## Swerve at the junctions  (Ivy's idea, Jul 31 — measured)

Adaptive cubic self-crosses; Orca declares `is_self_crossing() = true`. Measured
on a maze layer: **170 junctions of degree 4**, crossing at the lattice's
natural 60 degrees, each overlapping over W/sin(60) = 0.69 mm. Excess volume
**20 mm3 of 633 mm3 -- 3.1%**, and concentrated in 170 spots, which is what
knocks a nozzle rather than the average.

Ivy: *"can we make cubic swerve right before the corners?"*

**Yes, and the routing already has the freedom for it.** An Euler circuit does
not care WHICH incoming edge pairs with which outgoing at a node; Hierholzer
will take any pairing. Spend that freedom: pair the four edges as two TURNS
rather than two straight-throughs, and the two traversals hug opposite sides of
the node instead of crossing dead centre. Then round the turns.

Raster measurement of one 4-way lattice node, bead width 0.6:

| scheme | double-deposited | void at node | strands weld? |
|---|---|---|---|
| straight through (a real crossing) | 0.416 mm2 | 0.431 | yes |
| turn pairing, sharp corner | 0.291 (70%) | 0.431 | yes |
| **turn pairing + swerve r=0.30** | **0.032 (8%)** | 0.438 (+1.6%) | **yes** |
| turn pairing + swerve r=0.45 | 0.000 | 0.583 (+35%) | NO |
| turn pairing + swerve r=0.60 | 0.000 | 0.834 (+93%) | NO |

**r = W/2 is the optimum and the last 8% is a trap.** Swerving further does
reach zero overlap, but only by pulling the two strands apart until they no
longer touch -- trading over-extrusion for lost infill bonding AND a 35% larger
void. At r=0.30 the layer's junction excess falls from 3.1% to about 0.25%.

This is not repairing damage we caused. Orca prints adaptive cubic as separate
crossing lines and eats the full overlap. We can do better *because* we route
the layer as one walk and therefore know which traversal is the second one.

**BUILT** -- `_turn_circuit` (a Hierholzer that leaves on the sharpest
available turn) and `swerve` (arc of radius W/2 at true crossings), both on by
default in `emit_route`. Coupon re-verified: PASS, filament -0.01%, 0 moves
outside the region.

**Result on a real layer, and it is smaller than the bench test promised.**
Turn pairing works structurally: straight-through crossings fell from **222 of
341 to 2**, median turn deviation 0 deg -> 60 deg. The swerve then cut
between-pass overlap from **72.62 mm2 to 57.52 mm2, -21%** -- not the 92% the
isolated-node raster suggested. The bench model assumed a clean 4-way X with
long straight approaches; real lattice junctions sit close to their neighbours
and there is less room to dodge into. Cost: -35 mm of extrusion, i.e. free.

**THREE broken metrics on the way here, all of which said "no effect" or
"worse".** Recorded because the pattern is the lesson, not the numbers:

1. `_trim_end` indexed a reversed cumsum with `searchsorted` and was off by one
   segment, returning None whenever the last segment was longer than the trim
   radius -- i.e. nearly always. The swerve silently did nothing and every
   reading came back byte-identical with it on and off. **A no-op and a null
   result look exactly alike in a summary table.**
2. Whole-layer "double-covered area" counted every polyline's own consecutive
   segments overlapping at their shared vertex. The swerve adds ~8 vertices per
   junction, so it manufactured the very artefact being measured and reported
   +22% when the truth was -21%.
3. Comparing against the networkx circuit is invalid: with straight-through
   pairing both passes often belong to ONE stitched polyline, so the
   neighbourhood holds a single piece and the node is silently skipped -- 82
   nodes counted instead of 141.

The metric was wrong three times and the geometry was right all three times.

## Solid skins  (Jul 31)

`dispatch.py` was ported in Phase 1, verified to the square millimetre -- and
then never wired in, so the pipeline made lovely toolpaths for objects with no
top skin. Now wired: the region stack is sliced up front (classification needs
the layer above and below), surfaces are classified on the INFILL regions
rather than the raw layer regions (else the walls, always present, mask every
top), and solid gets its own fill.

**Three attempts at the solid fill, two of them wrong:**

1. *Concentric rings* (`rings_of` on the solid region). Covers the area and the
   router swallows it whole since the rings nest -- but it voids where offsets
   collide at varying thickness, which would have made Arachne a hard
   dependency just for a clean top. **Ivy: "we don't need concentric fill."**
2. *The layer's own pattern at density 1.0.* The obvious next idea, and it does
   nothing: adaptive cubic's density lives in the OCTREE, built once per
   object, so passing `density=1.0` at fill time changes no geometry at all.
   Measured -- a "solid" layer came back at 10% coverage, exactly the sparse
   value.
3. **`fill/solid.py`: straight parallel lines.** Forty lines. This is NOT the
   `FillRectilinear.cpp` we dropped -- those 3,981 lines serve grid, triangles,
   stars, cubic and the monotonic orderings. A single set of parallel lines
   clipped to a region is all a skin needs. Keeps `adjust_solid_spacing` (so
   the skin does not leave a sliver at the far wall) and the 0/90 per-layer
   alternation (so consecutive skins cross).

Verified on a closed 40x28x6 box: layers 0-2 solid at 97% coverage
(`bottom_shell=3`), layers 3-16 sparse at 10%, layers 17-20 solid
(`top_shell=4`), and the line count alternates 43/63 per layer, which is the
crossing. Anchors appear only on layers that have loose ends.

**And anchoring had to be extended to every fill, not just sparse.** Solid skin
is hundreds of separate parallel lines and therefore has by far the most loose
ends on the layer. Anchoring only the sparse infill took the coupon from 72
zero-flow moves to **1,435**, and 58 mm of dead motion to **937 mm**. Anchoring
all of it puts it back: **72 moves, 48 mm of 24,216 mm -- 0.2%.**

## Known issue: routing cost on solid-heavy parts  (Jul 31)

The coupon routes in seconds. **The maze disc does not.** A full re-run with
solid skins was killed at 43 minutes without finishing, and a 10-layer sample
timed out at 2 minutes -- so some layers cost tens of seconds each, against a
cProfile of one representative layer that said 2.44 s. That is a 14x gap
between the profile and reality, which means the profiled layer was not
representative, not that the profile was wrong.

Why the disc is the hard case, and it is not a bug: **a maze is nearly solid
by area**. Every corridor ceiling is a top surface and every floor a bottom, so
`classify` marks large solid regions on almost every layer, not just at the top
and bottom of the part. A mid-height layer carries **951 fill paths and 951
anchor arcs**; the coupon carries a handful.

What is NOT the cause, measured: parity. Odd-node counts came back 0, 2 and 0
on the three layers checked, so anchoring is doing its job perfectly and the
expensive minimum-weight matching never fires. Graph build is 0.4 s.

Not chased further tonight -- it blocks nothing, since the gate is printing the
coupon. Suspects for when it matters, in order: `anchor_ends` does a
nearest-ring search per loose end over every ring in the layer (the maze has
many), and `node_network`'s `unary_union` over a few thousand linestrings.

## Gate 2 groundwork: what an Orca slice of the same STL revealed  (Jul 31)

Ivy sliced `coupon.stl` in OrcaSlicer with matching settings (verified against
its own config block: 0.28 layer, 0.6/0.45 widths, 3 walls, adaptive cubic 15%,
4/3 shells, 2.4 mm brim). Comparing the two files before printing either found
two things, and one of them is a defect.

**1. Our part was a layer short.** `nlayers = floor(height / layer)` gives
17 layers for a 5.00 mm part at 0.28 -- 4.76 mm, against Orca's 18. Fixed to
`ceil`; each layer samples its own midpoint, so the final layer samples at
4.90 mm, still inside the mesh, and prints. **This is exactly what the gate was
for.** Every internal check we run compares our output against our own
intentions, and a systematically short part passes all of them.

**2. We use more filament, and now it is priced.** Measured by regenerating the
coupon with anchoring off:

| | filament | dead motion |
|---|---|---|
| anchoring on | 1657.6 mm | 48 mm / 72 moves |
| anchoring off | 1579.9 mm | 1688 mm / 1729 moves |

Anchoring costs **+4.9% filament** and buys **1,640 mm less dead motion and
1,657 fewer flow stops**. That is the whole one-bead result with a price on it,
and it is a purchase rather than drift -- without anchoring we are within
**1.0%** of Orca's material on the same geometry.

**Unexplained and flagged:** at the corrected 18 layers we use 1711.3 mm against
Orca's 1564.0 mm, **+9.4%**. Anchoring accounts for about half. The remaining
~4% is not yet explained -- likely the solid-skin spacing against their
monotonic ordering -- and it must be explained before any speed claim, because
a faster print that laid 9% more plastic has proved nothing.

## The top surface, and a real tension  (Ivy, Jul 31: "see how they do it")

The first printed top skin was not smooth. Orca's is, and the reason is NOT the
pattern -- it is the **order**. Their traversal sets `going_up = it->is_low()`
and walks left to right, so the path zig-zags up one line and down the next
while the LINES are laid in strict adjacency order. Direction alternates; order
does not. Each new bead lands against the previous one's warm edge.

Ours was rough because we handed the router a bag of independent lines and the
Euler circuit laid them in whatever order suited the walk. Measured on the
coupon's top layer, consecutive skin runs came out a median **10.97 mm** apart
where adjacent means **0.60**. Same geometry, same material, worse surface,
purely from ordering.

Two changes, both measured by Spearman rank correlation between a skin line's
position and when it was printed (1.0 = perfectly monotonic):

| | rho |
|---|---|
| router free to re-order | **0.131** -- essentially random |
| serpentine strips, still noded | (halved the gap, but the router still re-ordered) |
| serpentine + **atomic** edges | **0.729** |

`route.build(paths, atomic=...)` adds a path as ONE edge without noding, so the
walk must traverse it end to end. That is the reconciliation of a real tension:
**a single continuous bead wants freedom to re-order; a monotonic surface
forbids it.** An atomic edge keeps the strip's internal order while leaving the
circuit free to choose when to enter it.

**Why it is 0.729 and not 1.0, and what to do about it.** The bore splits the
surface into several strips. Each strip is internally perfect; the router still
picks the order BETWEEN strips freely. Forcing that too means the top layer
cannot be freely routed at all -- which is exactly what Ivy proposed at the
outset ("at least for the last layer"). **DONE.** The TOP surface is now emitted outside the Euler walk, as its own
pass, strips sorted across the fill direction. Bottom and internal-solid still
go through the router -- nobody sees them and continuity is worth more there.

Measured on the emitted G-code (not the intermediate structures) for the final
layer: order fidelity **0.131 -> 0.596**. Cost: travels over the whole coupon
went **6 -> 52**, about 2.5 per layer. On the one layer anyone looks at, that
is the right way round. Filament -0.01%, nothing outside the region, PASS.

**And an attempt that had to be thrown away.** I then tried to implement Orca's
region rule exactly -- `generate_montonous_regions` continues a region only
while the overlap is EXACTLY ONE piece each way, which is what makes a hole end
a region rather than being hopped around. The rule is right and our 0.596
instead of ~1.0 is precisely because we lack it. My implementation of it was
wrong: the bookkeeping that retires a finished strip was incoherent and it
**dropped 30% of the material** -- filament fell 1731 -> 1217 mm -- while
reporting a worse fidelity than before.

The filament invariant caught it in one line. That check exists because a
change can improve every metric you were looking at while quietly destroying
the object, and this is the fourth time tonight it has earned its place.
Reverted; the region rule remains the correct next step, implemented properly.

## What seams actually cost, from the literature  (Jul 31)

Ivy asked whether parts would be stronger this way. There is a 2026 paper that
answers it better than we could: Grübel, Wihanto, Wiese, Ghavidelnia, Eberl &
Mylo, *"Seams matter"*. Micro-CT plus tensile tests with digital image
correlation:

* seam-induced voids reduce local cross-sectional area by **>36%**, a larger
  effect than interlayer voids
* **aligned seams cost up to 32% strength in beams, up to 80% in thin-walled
  unit cells**
* **randomly distributed seams cost nothing measurable**

Which splits the answer honestly. Against a normal print with aligned seams the
mechanism is established and the penalty is large. Against one with randomised
seams, scattering has already recovered the strength, so we should expect to
match rather than beat it.

The number that matters for us: the 80% case was thin-walled cellular unit
cells -- which is exactly what the maze disc is. A lattice of thin walls is the
geometry class where seams hurt most.

**We are not testing this ourselves.** Ivy's call, and it is right: we have no
force gauge, so a break test would rank two parts without measuring either, and
a guess is not evidence. Citing what the literature says seams cost, and noting
we have none, is both stronger and more honest than a homemade snap test.

## Ironing  (Jul 31 — "what else do they do to the top shell?")

Ivy photographed the printed top face: the lines came out parallel and regular
where the ordering had taken hold, with a rougher patch around the bore where
the hole fragments the surface into regions we do not yet split properly. But
the whole face is **corrugated**, and that is not an ordering problem -- it is
what parallel beads look like.

Orca's answer is a separate feature, `Layer::make_ironing`. Not a fill: the
surface is already solid. A second monotonic rectilinear pass over it at

    spacing 0.10 mm   -- six passes across every bead of the skin below
    flow    10%       -- more would be a second skin, not a smoothing
    speed   20 mm/s   -- slow, so the heat has time to melt
    angle   0, FIXED  -- does not alternate with the layer, unlike the skin

laying just enough plastic to re-melt the ridge tops and drag them level.

**It ships DISABLED** (`ironing_type = NoIroning`), which matters for the
comparison: a default Orca top face is corrugated too. The ridges on ours are
not a defect relative to theirs -- neither file irons.

Ported as `FillIroning`. On the coupon: **10,081 mm of ironing path**, filament
1731 -> 1800 mm (+4%, which is the 10% flow over 10 m), travels 52 -> 249. The
cost is time: 10 m at 20 mm/s is **~8.4 minutes on a print that otherwise takes
20**. Off by default here too, for the same reason it is off there.

## Bridging the first solid layer  (Ivy, Jul 31)

*"the first layer after the infill it's just trying to print across but that
wont work. it needs to find short paths to bridge. Like a spider closing the
gap."*

Correct, and it is a distinct failure from the flow bug. The first solid layer
above sparse infill is a **bridge** -- underneath is a lattice, not a surface --
and lines that cross the gaps the wrong way sag, with every layer above
inheriting the sag right up to the visible face.

`oneline/bridge.py`, from `BridgeDetector::detect_angle`. Our anchor map is
better than theirs can be: they infer it from the layer below's surfaces, we
GENERATED the layer below's toolpaths, so `anchors_from_paths` knows where the
plastic is strand by strand.

**The scoring had to change, and the first version was useless.** Orca counts
lines anchored at both ENDS. Transcribed literally that scored every angle at
100%, because a clipped line always ends on the region boundary, which is the
wall, which is always supported. What sags is the span in the MIDDLE. Rewritten
to minimise the longest unsupported span -- ties broken on the mean, since a
bridge fails at its worst span rather than its average.

Measured on the coupon's first solid layer:

| direction | worst span | mean span |
|---|---|---|
| **detected, 30 deg** | **14.10 mm** | **5.34 mm** |
| 0 deg (our even layers) | 16.07 mm | 5.90 mm |
| 90 deg (our odd layers) | 14.10 mm | 6.05 mm |

So detection beats blind alternation -- and it is a second-order fix on a
first-order problem. **Only 25% of that region has anything beneath it and the
worst span is 14 mm.** No angle rescues a 14 mm bridge. The direction is worth
having; what actually needs solving is that there is not enough material under
the first solid layer.

**And that is a whole surface type we did not have.** Reading their emitted
gcode by feature tag:

    13  Sparse infill
    14  Internal Bridge          <- one layer whose only job is to span
    15  Internal solid infill
    16  Internal solid infill
    17  Top surface

They do not beat a 14 mm bridge with a cleverer angle. **They spend a layer
building a floor**, and the two solid layers and the top surface then land on
solid ground. Our first solid layer was trying to be a bridge and a skin at
once, which it cannot be.

**Built.** A solid region is an internal bridge exactly where the layer below
was SPARSE. It gets its own line width (0.45, from their measured E/mm), its
own flow (`internal_bridge_flow` 1.1 -- more mass so it holds its own weight),
its own speed (`internal_bridge_speed` 150% of 20 = 30 mm/s), and its angle
from the detector above, aimed with an anchor map built from the layer below's
ACTUAL toolpaths.

| | bridge layer | above it: unsupported | worst span |
|---|---|---|---|
| Orca | 14 | 3.3% | 0.55 mm |
| **ours** | **14** | **0.7%** | **0.13 mm** |

Same layer index, found independently. From **25% supported with 14 mm spans**
to **99.3% supported with 0.13 mm**. Our bridge path came to 2,254 mm against
their 2,281 -- within 1%, which is the classification agreeing with theirs.

Better than Orca here, and for a reason rather than by luck: their anchor map
is inferred from the layer below's surfaces, ours is the toolpaths we actually
generated, so the bridge lines are aimed at where the plastic really is.

**Ivy found this from the printed part, not from any measurement.** She had the
coupon in her hand.

## The skirt is the start of the bead  (Ivy, Jul 31)

Brims off -- they work and nothing here needs one. In their place, Ivy's idea,
which is better than a brim at the job a skirt is actually for:

A normal skirt is a detached ring. You print it, **retract**, travel to the
part, and start again -- so the feature whose entire purpose is to get the flow
stable ends with the one event that destabilises flow. Absurd once you see it.

`path.skirt_lead_in` walks the outer loop, steps in to the inner loop, walks
that, and runs a single line-wide lead-in straight into the part's wall. One
unbroken bead from the first millimetre of the print onward, nozzle primed and
pressure steady before it touches anything that matters. It detaches because
the lead-in touches the part at exactly one point -- a fingernail underneath
and it snaps there, leaving a nub instead of a torn edge.

On the coupon: 327.8 mm of priming path, zero retractions before the first wall.

## The coupon is now a cable clip

*"we should make the coupon be something useful somehow"* -- fair, we had
printed four slabs and piled them up.

`examples/cable_clip.py`. A screw-down clip that holds a cord against a wall,
and exercises the whole pipeline at once:

* base plate -- walls, sparse infill, top skin
* two countersunk M4 holes -- INTERNAL bridges over each cone, and holes that
  split a layer into separate pieces
* an arch over a 14 mm cable channel -- an **EXTERNAL bridge in plain sight**
* no supports needed, so it stays printable until Phase 4 lands

The arch is the point. Internal bridges are buried and can only be measured;
that one you can judge with your eyes. If the angle detection and the 110%
bridge flow work, its underside is flat. If not, it droops visibly.

46 x 26 x 16 mm, watertight, 6.11 cm3, 58 layers, ~6 g. PASSES: filament
-0.01%, nothing outside the region. Travels are up (413 against the slab's 170)
and honestly so -- through the channel the layer really is two separate legs,
and two islands cost two travels. That is geometry, not routing.

## Filleting the lattice into the roof  (Ivy, Jul 31)

Looking at the printed top face: finer and better, but **globs**, in a ring
around the bore and in discrete patches. Ivy: *"how would you connect a lattice
to a roof? Could we calc where to put material? Fillet into it or something."*

The globs are the lattice/roof junction. Over a strand the roof is supported
and sits at the right height; over a gap it sags a hair; the next solid layer
fills the dip, and that shows as a raised lump. A lattice meeting a plate at a
POINT always does this.

Measured, and the scale of it is the finding: on the coupon's last sparse layer,
**74.8% of the roof above had nothing underneath it** -- 794 of 1061 mm2. The
skin was landing on air across three quarters of its area.

Cura's answer is `gradual_infill_steps`, doubling infill density for the last N
layers under a roof. **OrcaSlicer has no equivalent -- there is no
gradual-infill setting anywhere in its config.**

`bridge.roof_fillet` is the computed version, and we can do it only because we
already build an anchor map from the layer below's ACTUAL toolpaths for bridge
detection. Invert it: the part of the roof not over anchor is exactly where
material is missing. Fill only that, only in the layer beneath.

| | layer-13 infill | roof above unsupported |
|---|---|---|
| off | 203 mm | **74.8%** |
| on | 1516 mm | **1.7%** |

Cost, stated plainly: that layer goes from 203 mm of infill to 1516 -- nearly
solid where the roof needs it -- and whole-part filament rises 1537 -> 1727 mm,
**+12%**. Targeted only at layers under a roof, but not free. Tapering it over
2-3 layers instead of one would spread that, and is the obvious next refinement.

## The hourglass: source found  (Jul 31 / Aug 1)

Ivy measured it on four coupons in a row and it survived every fix, including
the 14% over-extrusion correction -- so it is not flow, and our geometry is
provably constant (43.400 x 29.400 on every layer).

**Source: thermal contraction resisted by local stiffness.** Every layer
shrinks as it cools and pulls inward; whether it actually MOVES depends on what
is bracing it. A layer bonded to solid material cannot move. A layer over
sparse infill has almost nothing holding it.

The tell that proves it is a stiffness effect rather than bed lifting, and it
comes up repeatedly on printer forums: the walls bow inward and then **snap
back to true exactly at the bridge layer** -- the first solid course -- and stay
true above it. Bed lifting straightens progressively; this corrects the instant
stiffness arrives. One thread's title is literally *"Vertical Walls Bowing In
Until Bridge"*.

So a part with a solid bottom shell, a sparse middle and a solid top shell has
an hourglass designed into it. Ours is 3 solid / 11 sparse / 4 solid.

**Prior art and its limit.** The standard compensation is an XY scaling factor
applied to the model before slicing. The SFF 2023 shrinkage-compensation work
(Paderborn, *Determination and Compensation of the Shrinkage Behavior of
Cylindrical Elements in the FDM Process*) states the problem with that
directly: deviation grows with nominal dimension and varies locally, so a
single constant factor over-compensates in one place and under-compensates in
another. Their contribution is adaptive x-y scaling factors.

**What we can do that a pre-process scale cannot.** We generate the toolpath
layer by layer and already classify every layer solid vs sparse, so the
compensation can be a function of the actual cause rather than of size:

    offset(layer) = amount * (1 - solid_fraction(layer))

Solid layers get nothing, fully sparse layers get the full offset, linear
between. `oneline/compensate.py`.

**`amount` defaults to ZERO and is not guessed.** It is a real measured
distance: put calipers across a printed coupon, take the difference between its
waist and its ends, and half of that is the offset. Shipping a plausible
number there would be inventing a physical constant, which is precisely the
class of thing that looks right and is not -- see the phantom `beading.py`
earlier in this file.

## Phase 5 — integration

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
