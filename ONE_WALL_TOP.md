# One wall on top — checklist

Ivy's idea, and her words for why: *"one wall holds the dimension, one stroke
seals it."* Orca has the setting (`only_one_wall_top`, **off** in her profile —
read out of `~/…/OrcaSlicer` presets, not assumed from a filename; confirm
against whatever profile the coupon is actually sliced with before quoting it).

Unblocked by `1ed1f58`: the diagonal skin is only worth extending outward now
that it is correct.

## What it is

Where a layer has a **top surface**, only the OUTER wall runs all the way
round. The inner walls are omitted over that surface, and the skin grows out to
take the space instead. Three wall/skin boundaries become one — and a boundary
is where a top surface shows a seam.

## How Orca does it (read, not remembered)

`PerimeterGenerator.cpp:1377` — after the first loop (`i == 0`) and only when
there is a layer above, call `split_top_surfaces(last, top_fills, last,
fill_clip)` (`:574`). Distilled, dropping the machinery we do not have
(interface shells, gap-fill collection, Orca's bridge margin):

1. `top = orig − upper_slices`, i.e. the part of this layer with nothing above
   it. Bridges are excluded first.
2. Skip anything narrower than `min_width_top_surface`
   (`max(ext_spacing/2 + 10, …)`) — a sliver of exposed top is not worth
   dropping a wall for. **This is the same class of guard as
   `dispatch.printable`; reuse that thinking, do not invent a second one.**
3. `inner = orig − offset(top, offset_top_surface + min_width_top_surface −
   ext_spacing/2)` — what still gets the remaining loops.
4. `fill_clip = offset(orig, −ext_spacing)` — the "virtual second perimeter"
   the top fill is clipped back to, so the skin stops where wall 1 would have
   been rather than running into the outer wall.

## Steps

- [x] **1. The region.** `emit_route.layer_paths` already has `cls[D.TOP]` and
      `reg`. Compute the one-wall region and the reduced wall set beside the
      existing `P.rings_of` call. No emission yet — print areas and compare
      against the layer's own geometry.
- [x] **2. Walls.** `rings_of(reg, w, max_levels=wall_loops)` becomes: level 0
      everywhere, levels 1..n-1 clipped to `inner`. `rings_of` returns
      `(level, ring)` already, so the level is in hand.
- [x] **3. Skin.** The top fill region grows from `inners[i]` out to
      `fill_clip`. Feed the grown region to `solid_fill` — it is width-aware
      as of `1ed1f58`, so nothing there needs changing.
- [x] **4. Guard.** Do not drop a wall where the exposed top is a sliver, and
      do not drop one on a bridge. The internal-bridge layer already gets its
      own treatment; keep them from fighting.
- [x] **5. Verify, independently of the emitter.** The check that has actually
      caught things: buffer every laid bead at the width it will be extruded
      at, intersect with the region. Must stay 100.0% covered with no new
      spill. Then: wall/skin boundary count on the top layer, before and
      after — that is the number this feature exists to move.
- [x] **6. Both example parts.** Coupon and `cable_clip`, and `verify_gcode`
      PASS on both. Remember a PASS on its own is worth nothing here.

## Not in scope

Gap fill. Orca collects gaps in the same loop and we have no gap fill at all;
dropping a wall may open one. If step 5 shows a void, that is the finding —
write it down, do not paper over it.

---

## Done — `emit_route._one_wall_top`, Aug 1

    layer 17, the top face
      wall loops the skin meets   6 -> 2      (no orphan stubs survived)
      wall path                   543.6 -> 182.1 mm
      skin region                 1031.4 -> 1129.3 mm^2
      layer coverage              99.90%, void 1.2 mm^2
                                  (14/15/16, untouched, are 99.91/99.93/99.92)

No void opened, so the gap-fill worry did not materialise on these parts. It
still could on a part where a dropped wall leaves a wedge; the check that would
see it is `layer_cover` — beads straight off the gcode against the mesh.

**It is not a setting and must not become one.** A top surface is the whole
condition. Ivy, the same day: *"you upload the stl and cursive just prints it
right. no fiddling with settings. it knows what to do from the part."*
