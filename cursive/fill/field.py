"""The field between the walls. Rings are its level sets.

Ivy: *"forget about spirals for a minute and think about rings. i bet we can
make the median shape of the inner and outer walls. Trace a line that stays
equidistant from the wall, and then subdivide. that gives us our field"*

This is better than what I was doing and it removes three separate failures at
once, so it is worth being exact about why.

Offsetting inward from ONE boundary is a local operation that knows nothing
about the other side. It fragments (the coin's annulus shattered into blobs,
which is where the 46 crossings and the 24 mm join came from), it leaves a
medial seam where the two families stop short of each other (39.4 mm^2, the
"huge gap"), and it keeps the outer wall's straight octagon flats straight all
the way in while the bore stays round, so the two never blend.

A field between BOTH boundaries has none of those problems, because it is
defined everywhere in the region at once:

    t(p) = d_outer(p) / (d_outer(p) + d_inner(p))

    t = 0   on the outer wall
    t = 1   on the hole wall
    t = 0.5 is Ivy's median -- the curve equidistant from both

Its level sets are a continuous family of closed curves that morph from the
shape of one wall into the shape of the other. Straight blends into curved by
construction rather than by patching. There is no seam, because there is no
place where two families have to meet -- it is one family. And there is no
fragmentation, because t is smooth and bounded between two real boundaries.

Subdividing t is then the whole of "how many rings", and the spiral is just the
same field walked continuously -- t rising by one step per revolution instead of
in jumps. Rings first, though: the field is the thing to get right, and it is
checked by measuring the distance between consecutive rings, which should be one
bead everywhere.
"""
import math

import numpy as np


def rasterize(region, pitch):
    """(mask, origin, pitch) covering the region with a small margin."""
    from shapely.geometry import Polygon
    from shapely.prepared import prep

    minx, miny, maxx, maxy = region.bounds
    pad = 4.0 * pitch
    ox, oy = minx - pad, miny - pad
    nx = int(np.ceil((maxx - minx + 2 * pad) / pitch))
    ny = int(np.ceil((maxy - miny + 2 * pad) / pitch))

    # rasterise by scanline against the polygon: exact, and far faster than
    # testing a million points one at a time
    from matplotlib.path import Path
    ys, xs = np.mgrid[0:ny, 0:nx]
    P = np.column_stack([(xs.ravel() + 0.5) * pitch + ox,
                         (ys.ravel() + 0.5) * pitch + oy])

    def _mask(poly):
        m = np.zeros(len(P), bool)
        for g in ([poly] if poly.geom_type == "Polygon"
                  else getattr(poly, "geoms", [])):
            if g.geom_type != "Polygon":
                continue
            m |= Path(np.asarray(g.exterior.coords)).contains_points(P)
            for h in g.interiors:
                m &= ~Path(np.asarray(h.coords)).contains_points(P)
        return m.reshape(ny, nx)

    return _mask, (ox, oy), (nx, ny)


def build(region, pitch=0.08, offset_depth=0.0):
    """Return (t, inside, origin, pitch). `t` is NaN outside the region.

    `offset_depth` (mm) makes the field OFFSET-LIKE within that distance of the
    outer wall, handing over to the plain ratio deeper in. 0 disables it and
    gives exactly the old field. See the comment on the blend below.

    d_outer is measured from the region's outer boundary only, and d_inner from
    the holes only -- not "distance to the nearest boundary", which would give
    the medial axis a ridge on both sides and no sense of direction.
    """
    from scipy.ndimage import distance_transform_edt
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    _mask, origin, (nx, ny) = rasterize(region, pitch)

    gs = ([region] if region.geom_type == "Polygon"
          else [g for g in getattr(region, "geoms", [])
                if g.geom_type == "Polygon"])
    filled = unary_union([Polygon(g.exterior) for g in gs])
    holes = [Polygon(h) for g in gs for h in g.interiors]

    inside = _mask(region)
    d_out = distance_transform_edt(_mask(filled)) * pitch

    if holes:
        hmask = _mask(unary_union(holes))
        d_in = distance_transform_edt(~hmask) * pitch
    else:
        # NO HOLE: the second boundary is the part's own CENTRES.
        #
        # Ivy: *"we just treat the centers of parts, we treat that point like a
        # wall. And run median lines. that'll split the field but the line stays
        # one and follows the field as a guide."* And, on this bug: *"don't over
        # fit for the chip."*
        #
        # This branch used to be `inf`, which made t = d_wall/(d_wall+inf) = 0
        # EVERYWHERE. A constant field has no level sets, so `rings_at` returned
        # nothing and `one_line` returned None -- silently. Measured before the
        # fix: a solid disc gave t range 0.0-0.0 and 0 points, while the SAME
        # disc with a bore gave 3962; `examples/mushroom.stl` sliced to 0 layers
        # and wrote a header-only file with no error. Every part in the test
        # suite has a hole, which is why nothing ever caught it.
        #
        # THE CENTRAL POINT, NOT THE SKELETON. Ivy: *"you just have to treat the
        # central point like a wall."*
        #
        # The first version of this used skimage's `medial_axis` -- the full
        # branching skeleton -- on the reasoning that the medial axis is "where
        # a hole would be". That works, in that the part slices, and it is
        # WRONG in the way that matters: a skeleton BRANCHES, and the level sets
        # of a distance-to-skeleton field change topology at every branch, so
        # rings split and merge and the single stroke has to cross itself to get
        # round them. Measured on the mushroom: 46 crossings against an
        # invariant of zero.
        #
        # A single point does not branch. Its level sets are simple nested
        # closed curves -- which is exactly the coin's bore, and exactly why the
        # coin has always worked. So the second boundary is the part's deepest
        # point: the maximum of the distance transform, the one place furthest
        # from every wall. `centred()` still holds the general story for shapes
        # that genuinely need several centres and median lines between them.
        peak = np.unravel_index(np.argmax(np.where(inside, d_out, -1.0)),
                                d_out.shape)
        ridge = np.zeros_like(inside, dtype=bool)
        ridge[peak] = True
        d_in = distance_transform_edt(~ridge) * pitch

    with np.errstate(invalid="ignore", divide="ignore"):
        # OFFSET-LIKE NEAR THE WALL, RATIO DEEPER IN -- ONE FIELD, NO SEAM.
        #
        # Ivy: *"do we account for where variable bead width? we should track
        # where they are so we can reroute the next pass."* We did not. The
        # walls are exact offsets at fixed depths, the field picked its own
        # levels with no idea where the last wall's edge landed, and the
        # remainder between them was absorbed by fattening whatever bead fell
        # in the gap. Measured on layer 1: the band at 17.3-18.6 mm -- the last
        # field rings before the wall -- ran 16.2% of its length over 0.65 mm
        # against a 0.6 nominal, while the bulk of the fill sat flat at 0.600.
        #
        # The obvious fix is forbidden. Placing another EXACT offset there is
        # what produced 826 crossings: `buffer` is equidistant in Euclidean
        # distance, a level set is equidistant in the field, and on an octagon
        # those families diverge, so blending between them shears the point
        # correspondence. One exact wall works; two notions of parallel do not.
        #
        # So make the FIELD offset-like instead, and blend rather than butt the
        # two together. `t = d_out / Weff`, where the effective width used in
        # the ratio is the LOCAL width deep inside and a CONSTANT reference
        # width at the wall:
        #
        #     u    = clip(d_out / offset_depth, 0, 1)      0 at wall, 1 deep in
        #     Weff = Wref + (Wloc - Wref) * u
        #
        # At the wall u = 0, so Weff is constant and the level sets of t are
        # level sets of d_out -- true distance contours, parallel to the wall by
        # construction, one bead apart because a level step IS a distance step.
        # Deep inside u = 1 and it is exactly the old ratio field, which is what
        # keeps the octagon blending into the circle. In between it is one
        # continuous field, so there is no seam for a blend to shear across.
        #
        # *** MEASURED, AND IT IS WORSE. DEFAULT OFF (`offset_field=False`). ***
        #
        # Prediction was that the fat band at 17.3-18.6 mm would flatten.
        # Measured on layer 1, share of that band over 0.65 mm:
        #
        #     ratio field (before)     16.2%    widest bead 0.714 mm
        #     offset-like field         22.5%    widest bead 0.724 mm
        #     and 18.6-20.0 mm went from 0.708 to 0.758 mm
        #
        # Invariants all held -- 0 crossings, 100.00% wall, 1 travel -- so it is
        # not broken, it just does not do the thing it was built to do. The
        # hypothesis is dead; do not revive it without fixing the half below.
        #
        # WHY, as far as I got: `levels_for_spacing` was not changed to match.
        # It still takes n from the mean width and spaces levels uniformly in t.
        # Under the ratio field a level self-adjusts to the LOCAL width, so a
        # uniform t step tracks the local geometry; under this field near the
        # wall it does not, so where the local width differs from Wref the rings
        # land at the wrong depth and the remainder gets fatter, not thinner.
        # Finishing this means choosing near-wall levels at t = k*spacing/Wref
        # and blending that into (k+0.5)/n deeper in -- the two halves have to
        # move together or the change is worse than nothing.
        Wloc = d_out + d_in
        t = d_out / Wloc
        if offset_depth and offset_depth > 0:
            fin = inside & np.isfinite(Wloc)
            if fin.any():
                Wref = float(np.median(Wloc[fin]))
                u = np.clip(d_out / float(offset_depth), 0.0, 1.0)
                Weff = Wref + (Wloc - Wref) * u
                t_off = d_out / np.where(np.abs(Weff) < 1e-9, np.nan, Weff)
                t = np.where(np.isfinite(t_off), t_off, t)

    # OUTSIDE VALUES MATTER. Filling everything outside the part with one
    # sentinel makes the field jump across every level at the boundary, and the
    # contour finder dutifully returns a spurious ring hugging each wall -- 62
    # contours for 31 levels, doubled everywhere. Fill each side with a value
    # BEYOND the levels it borders: past the outer wall t is already 0, so go
    # below it; inside a hole t is already 1, so go above.
    outside_hole = (~inside) & (d_out > 0)
    t = np.where(inside, t, -1.0)
    t = np.where(outside_hole, 2.0, t)
    return t, inside, origin, pitch, d_out, d_in


def levels_for_spacing(d_out, d_in, inside, spacing, anchor=None):
    """How many rings fit between the walls, and at which t.

    The physical gap between two level sets is not uniform in t -- t is a ratio,
    so where the part is wide the same step in t is a bigger step in mm. The
    number of rings is set by the WIDEST place, since that is where a uniform-t
    family would leave a hole.
    """
    width = (d_out + d_in)[inside]
    width = width[np.isfinite(width)]
    if not len(width):
        return 1, np.array([0.5])
    # The number of rings comes from the TYPICAL width, not the widest place.
    # Sizing to the widest packs the rings too tightly everywhere else: with
    # n from the 99.5th percentile the measured ring-to-ring distance came out
    # 0.347 mm against a 0.540 mm bead, which is a third of every bead laid on
    # top of its neighbour.
    n = max(1, int(round(float(np.mean(width)) / spacing)))
    # sample t at ring centres: half a bead in from each wall, evenly between
    ts = (np.arange(n) + 0.5) / n

    # ANCHOR THE LADDER TO THE WALL THAT IS ACTUALLY LAID.
    #
    # Ivy: *"we should track where they are so we can reroute the next pass."*
    #
    # The ladder above starts half a spacing from the BOUNDARY, but the boundary
    # is not what the nozzle put down -- there is an exact offset wall sitting at
    # depth w/2, and the monotone filter in `one_line` then throws away every
    # field ring that fails to clear it by 0.70*spacing. So the first surviving
    # ring lands wherever it happens to land, anywhere inside a window one level
    # step wide, and that uncontrolled leftover is the junction remainder that
    # `advance_widths` fattens a bead to swallow. Measured on layer 1: 16.2% of
    # the 17.3-18.6 mm band over 0.65 mm against a 0.600 nominal, while the bulk
    # of the fill sat flat.
    #
    # Anchoring instead of filtering: put ring 0 at `anchor` -- one bead-spacing
    # past the wall's real depth -- and step by exactly `spacing` from there.
    # Then no ring needs rejecting and there is no remainder to absorb. The
    # depths are converted to t against the TYPICAL width, the same quantity n
    # comes from, so the two stay consistent.
    if anchor is not None and anchor > 0:
        Wtyp = float(np.mean(width))
        if Wtyp > 2 * anchor + spacing:
            # keep the same clearance at the far wall as at the near one
            n = max(1, int(math.floor((Wtyp - 2 * anchor) / spacing)) + 1)
            ts = (anchor + np.arange(n) * spacing) / Wtyp
            ts = ts[(ts > 0.0) & (ts < 1.0)]
            if len(ts):
                return len(ts), ts
    return n, ts


def rings_at(t, ts, origin, pitch):
    """Iso-contours of the field, as closed polylines in part coordinates."""
    from skimage import measure

    ox, oy = origin
    field = np.nan_to_num(t, nan=-1.0)
    out = []
    for lv in ts:
        for c in measure.find_contours(field, lv):
            if len(c) < 8:
                continue
            xy = np.column_stack([(c[:, 1] + 0.5) * pitch + ox,
                                  (c[:, 0] + 0.5) * pitch + oy])
            out.append((float(lv), xy))
    return out


def one_line(region, w, spacing, pitch=0.08, angle=0.0,
             wall_loops=3, density=1.0, outward=False, blend=True,
             hop_after=1e9, inherited=None, offset_field=False,
             anchor_levels=True, wall_ease=0.0,
             uniform_walls=True, fermat=False):
    """The whole layer as ONE curve, walls exact, via the field.

    The rings are already a clean nested family -- one contour per level, one
    bead apart, covering everything -- so turning them into a single stroke is
    just blending each into the next over one revolution, the same way a vase
    drifts in Z. What makes it work here and not before is that these rings come
    from a field defined between BOTH walls, so consecutive rings are always the
    same closed curve moved over by a bead. Nothing fragments, so no blend ever
    sweeps across the part.

    The outermost and innermost rings are replaced by EXACT polygon offsets. The
    field is sampled on a raster, so its contours carry the grid's staircase --
    invisible in the fill, unacceptable on a surface you can see. No level of
    the field lands exactly half a bead from the wall anyway, because that depth
    is a different t wherever the part is a different width.

    Returns (curve, stats).
    """
    from shapely.geometry import LineString, MultiLineString
    from .spiralize import resample_aligned, _perimeter

    # far enough in that the handover happens in buried infill, not on a
    # surface: the walls plus a couple of beads.
    t, inside, origin, pit, d_out, d_in = build(
        region, pitch=pitch,
        offset_depth=(spacing * (max(wall_loops, 1) + 2)) if offset_field else 0.0)
    # one bead-spacing past the exact wall that is actually laid at w/2
    n, ts = levels_for_spacing(d_out, d_in, inside, spacing,
                               anchor=(w * 0.5 + (max(wall_loops, 1) + 0.5) * spacing)
                               if anchor_levels else None)
    if density < 1.0:
        n, ts = sparse_levels(d_out, d_in, inside, spacing, wall_loops, density)
    rs = rings_at(t, ts, origin, pit)
    if not rs:
        return None, {}
    rs.sort(key=lambda r: r[0])
    rings = [xy for _lv, xy in rs]

    # EVERY WALL IS AN EXACT OFFSET, NOT A LEVEL SET.
    #
    # Ivy, off the printed part: *"Walls are wavy on one side... It's being
    # forced to do this by the geometry and your code somehow. Remainders go in
    # infill not walls."*
    #
    # She had it exactly. Only the FIRST pass was a true polygon offset; every
    # pass behind it was a field level set, and `t` is a RATIO, so a level sits
    # at the same fraction of the local width rather than at a fixed depth.
    # Measured on a layer: wall 2 ran 0.443-0.555 mm behind the wall (0.112 mm
    # of wander) and wall 3 ran 0.986-1.140 mm (0.155 mm), with the error
    # growing outward. A quarter of a bead of slop in the wall stack, worst
    # exactly where the field's width changes -- the octagon-to-circle side.
    #
    # So the walls come from `buffer` at fixed depths and are perfectly
    # parallel by construction, and the field only starts once they are done.
    # The spacing remainder then lands in the infill, where nobody sees it.
    ext, hol, wall_rings = [], [], []
    for k in range(max(wall_loops, 1)):
        gk = region.buffer(-(w * 0.5 + k * spacing), join_style=2,
                           mitre_limit=4.0)
        if gk.is_empty:
            break
        gs = ([gk] if gk.geom_type == "Polygon"
              else [q for q in getattr(gk, "geoms", [])
                    if q.geom_type == "Polygon"])
        e = [np.asarray(q.exterior.coords, float) for q in gs]
        h = [np.asarray(x.coords, float) for q in gs for x in q.interiors]
        if k == 0:
            ext, hol = e, h
        wall_rings.append((e[:1], h[:1] if h else []))
    if not ext:
        return None, {}
    off = region.buffer(-w * 0.5, join_style=2, mitre_limit=4.0)

    # KEEP THE SEQUENCE MONOTONE. The exact offsets sit half a bead from each
    # wall, but no level of the field lands at exactly that depth, so a field
    # ring can end up NEARER a wall than the exact offset is. The blend into it
    # then runs backwards and the two cross -- measured, one crossing at 96% of
    # the way along the curve, right at the bore. Drop any field ring that is
    # not comfortably clear of both exact walls.
    # KEEP THE SEQUENCE MONOTONE. The exact offsets sit half a bead from each
    # wall, but no level of the field lands at exactly that depth, so a field
    # ring can end up NEARER a wall than the exact offset is. The blend into it
    # then runs backwards and the two cross -- measured, 26 crossings over the
    # part, all of them at a wall.
    #
    # A distance guard against the two walls only fixed some. The real property
    # wanted is that the sequence marches steadily inward: each ring at least a
    # good part of a bead beyond the one before, and clear of the wall it is
    # heading for. Walk the rings in order and keep only those that advance.
    # CLEARANCE FROM THE WALL. Not a full bead: 0.92 of one dropped a ring and
    # took solid-layer coverage from 98.11% to 95.71%, which is a hole in the
    # top surface bought to fix a ridge that was never this filter's to fix --
    # the ridge is over-extrusion, and `advance_widths` is what answers it.
    # Swept: 0.92 -> 95.71%, 0.80 -> 97.29%, 0.70 -> 98.11%, and it plateaus
    # below that. So 0.70, and the extrusion does the rest.
    #
    # Ivy off the print: "the outer walls are raised... you aren't accounting
    # for something." Measured on a layer: the first interior pass sat 0.494 mm
    # from the exact wall against a 0.540 mm bead spacing -- 9% of a bead laid
    # on top of the wall, on every layer, which stacks into a ridge you can see
    # and feel. A half-bead guard let that through; a pass has to advance a
    # whole bead or it is extruding into ground that is already occupied.
    # THE GUARD MUST NAME THE WALL THAT IS ACTUALLY LAID LAST.
    #
    # This comment has said "the field must clear the LAST exact wall, not the
    # first" since the walls became offsets, and the code underneath it said
    # `ext[0]`. Both were right at the time: with one exact wall the first wall
    # IS the last one. Turning on `uniform_walls` lays three, and the guard went
    # on checking the outermost -- so a field ring was free to land in the gap
    # between wall 2 and wall 3, where the sequence then had to walk backwards
    # to reach it.
    #
    # That is the whole of the 12 crossings, and they were never about two
    # notions of parallel shearing against each other. Measured on the coin at
    # --gradual 3: layers 9 and 10 only, 6 each, worst overlap 3.185 mm -- far
    # too deep to be a blend artefact, and confined to exactly the layers whose
    # levels come from `sparse_levels`, which does not take the anchor and so
    # picks depths that fall inside the wall stack.
    #
    # NAMING ONE WALL IS THE BUG. THE GUARD HAS TO CLEAR THE WHOLE STACK.
    #
    # First correction, and it was WRONG IN THE OTHER DIRECTION -- recorded
    # because the failure is the instructive half. Swapping `ext[0]` for
    # `ext[-1]` made it far worse: 12 crossings became 384, spread over every
    # layer instead of two, worst overlap 7.7 mm. The reason is that this test
    # is `distance(ring, prev) >= step`, which is a test for being FAR from one
    # curve, not for being outside a band. Starting from the DEEPEST wall, a
    # ring sitting in the gap between wall 1 and wall 2 is comfortably far from
    # wall 3 and sails through. Measured on a sparse layer: the old guard kept
    # 5 of 6 rings and the new one kept 6, and the extra one put a 1.116 mm step
    # in a sequence that is otherwise 0.53 -- a ring dropped inside the wall
    # stack, which the walk then has to double back for.
    #
    # So the real predicate is distance to the UNION of every wall actually
    # laid. With one wall that is exactly the old behaviour, which is why the
    # old code was right for as long as there was one.
    step = spacing * 0.70
    inner_ext = [e[0] for e, _h in wall_rings if e]
    inner_hol = [h[0] for _e, h in wall_rings if h]
    if uniform_walls and len(wall_rings) > 1:
        laid = MultiLineString([np.asarray(r, float)
                                for r in inner_ext + inner_hol])
        prev = LineString(inner_ext[-1])
    else:
        laid = MultiLineString([np.asarray(r, float)
                                for r in ext[:1] + (hol[:1] if hol else [])])
        prev = LineString(ext[0])
    # ...and it must clear the LAST bore wall too, not the first. Checking only
    # the ring nearest the hole let field rings land on top of bore walls 2 and
    # 3, and blending across them crossed: 712 crossings the moment the walls
    # became exact offsets.
    mid, mid_t = [], []
    for lv, r in zip([l for l, _x in rs], rings):
        if len(r) < 4:
            continue
        ls = LineString(r)
        if laid.distance(ls) < step:
            continue                      # inside the wall stack, or past it
        if prev.distance(ls) < step:
            continue                      # has not advanced past the last one
        mid.append(r)
        mid_t.append(lv)
        prev = ls

    # EXISTING PASSES FIRST, THEN THE EXPANSION.
    #
    # Ivy: *"When expanding you need to do the line above the existing spiral
    # first THEN the expansion."*
    #
    # A gradual layer keeps the rings of the layer below and adds new ones
    # BETWEEN them. Walked in plain radial order the two kinds interleave, so
    # every new pass gets laid while the gaps on both sides of it are still
    # empty -- it is bridging across nothing. Lay the inherited rings first and
    # the same pass has solid bead either side to land on.
    #
    # Which makes the layer spiral IN on what is already there and back OUT on
    # what is new, and finish at the wall where the next layer wants to start.
    # MEASURED, AND IT DOES NOT WORK IN ONE LINE. Walking the inherited rings
    # first and the new ones after puts an inherited ring inside every gap the
    # expansion has to drift across, so each drift crosses it: 12 crossings on
    # layer 12 and 17 on layer 13, and none anywhere else. Ivy's ordering and
    # zero crossings are mutually exclusive for interleaved densification.
    #
    # Radial order still gives each new pass ONE neighbour already laid -- the
    # outer one -- which is the most that is available without crossing the
    # part. Crossings lose, because they are what makes it not cursive.
    # REVERTED, AND THE REASON IS WORTH KEEPING. Making every wall an exact
    # polygon offset is right in principle -- Ivy measured the wander off the
    # part and said "remainders go in infill not walls" -- but offsets and field
    # level sets are parallel in DIFFERENT metrics. `buffer` is equidistant in
    # Euclidean distance; a level set is equidistant in the field. On an octagon
    # those families diverge, so blending from an exact offset into a field ring
    # shears the point correspondence and the passes cross: 826 of them.
    #
    # One exact wall works because there is one transition and the drift is a
    # single bead. Three do not. The real fix is to make the FIELD itself
    # offset-like near the wall -- level sets of d_wall rather than of the
    # ratio, transitioning to the ratio deeper in -- so there is no seam between
    # two different notions of parallel. That is the next piece of work.
    # EVERY WALL LOOP AT A UNIFORM DIAMETER, REMAINDER INTO THE INFILL.
    #
    # Ivy, off the third coin: *"can we make wall loop dia be uniform? Not
    # change the width at all and make the infill take it."* Her own line from
    # months back, again: *"Remainders go in infill not walls."*
    #
    # Until now only ONE wall was a true polygon offset (`ext[:1]`); every pass
    # behind it was a field level set, and `t` is a RATIO, so its physical depth
    # rides on local width -- wall 2 wandering 0.112 mm, wall 3 0.155 mm. That
    # is the wavy, and it is on the surface she looks at.
    #
    # This puts every wall loop on an exact `buffer` offset at a fixed depth, so
    # the wall stack is parallel by construction and one width throughout, and
    # the field starts past them with the ladder anchored -- so the spacing
    # remainder lands in the fill where nobody sees it.
    #
    # *** ON BY DEFAULT. IT WORKS, AND IT WAS NEVER THE THING I BLAMED. ***
    #
    # The history matters more than the result, because I was wrong twice in a
    # way that would have buried her fix for good.
    #
    #     826 crossings   every wall exact, before the anchored ladder
    #      12 crossings   with the ladder -- layers 9 and 10 ONLY
    #       0 crossings   with the guard below fixed
    #
    # From 826 to 12 I concluded that offsets and level sets are "parallel in
    # different metrics" and that blending between them shears -- a real
    # phenomenon, correctly describing the 826, and NOT what the 12 were. The
    # tell was sitting in the output the whole time: 12 crossings confined to
    # two layers, with a worst overlap of 3.185 mm. A blend shearing against a
    # neighbouring pass grazes it by a fraction of a bead. Three millimetres is
    # a stroke walking somewhere else entirely. A defect that appears on two
    # layers out of eighteen is not a property of the geometry; it is a
    # property of those two layers, which are the ones whose levels come from
    # `sparse_levels`.
    #
    # The cause was the monotone guard naming ONE wall while three were laid.
    # See the comment on `laid` below. Nothing about the field had to change.
    #
    # THE SECOND WRONG THING, and the reason this sat unused for a day: from
    # those 12 I wrote down that this was a two-part fix and that neither half
    # worked without the other -- uniform walls needing an offset-like field,
    # and that needing `levels_for_spacing` rewritten to match. That is a
    # tidy story built on one misread number, and it made a one-line bug look
    # like a research project. Measured now, `offset_field` contributes nothing
    # here: 0.6% of the layer uncovered with it and 0.6% without.
    #
    # WHAT IT IS ACTUALLY WORTH, measured on the coin, solid layers:
    #
    #                       uncovered   worst shortfall   filament
    #     one exact wall         9.4%        +1.238 mm     1496.6 mm
    #     every wall exact       0.2%        +0.049 mm     1683.9 mm
    #
    # In the outer 2.7 mm -- the wall region, the part she looks at -- 58-70%
    # of it was uncovered and is now 0-2.2%. That is not a texture problem. The
    # outer wall was a single bead standing over a 1.2 mm void, on every solid
    # layer, because the anchored ladder starts the field 1.5 spacings past
    # where the LAST wall would be and only one wall was ever laid. It was
    # proud and wavy because there was nothing underneath it.
    #
    # Ivy said "remainders go in infill not walls" three times in one day and
    # was right every time.
    if uniform_walls and len(wall_rings) > 1:
        seq = inner_ext + mid + list(reversed(inner_hol))
    else:
        seq = ext[:1] + mid + (hol[:1] if hol else [])
    seq = [r for r in seq if len(r) >= 4]
    if len(seq) < 2:
        return None, {}

    # FERMAT: GO IN ON EVERY OTHER RING, TURN ROUND IN THE FILL, COME BACK OUT.
    #
    # Ivy: *"what geometry would allow us to do sparse infill and turn around in
    # it so we can alternate inside outside starting points without reversing
    # direction on the wall..."* -- and then the sharper half: *"you have to
    # force the fermat spirals to support each other and then grow towards each
    # other as the infill ends in z."*
    #
    # The published answer to the first question is Connected Fermat Spirals
    # (Zhao et al., SIGGRAPH 2016), whose abstract states her requirement
    # almost verbatim: *"it is always possible to start and end a Fermat spiral
    # fill at approximately the same location on the OUTER BOUNDARY of the
    # filled region."* Unlike Peano or Hilbert curves it is made of long,
    # low-curvature paths, which is this project's whole thesis.
    #
    # WHAT IT FIXES, and it is the bug she found on the printed part. Walking
    # alternate layers bore-outward killed the 140 degree reversals on the wall
    # but broke the sparse fill, and she read it off the plastic before any
    # instrument did: *"the infill spiral layer alternately flips or something.
    # you can't do that. it's not self supporting that way."* She is right and
    # the mechanism is exact -- inward and outward layers put their RINGS at the
    # same radii, but the DRIFT between rings runs the other way round, so at a
    # 3.6 mm sparse pitch the drift of one layer crosses radii where the layer
    # below has nothing. Backtracking used to hide this by walking the identical
    # curve; reversing the level order does not.
    #
    # Fermat removes the need to alternate AT ALL. Both ends land on the outer
    # boundary, so every layer can be identical -- same direction, same
    # structure, drift stacking exactly on drift, which is her older rule
    # ("follow the spiral all the way up. Don't reverse, backtrack") satisfied
    # without a reversal anywhere. The only turn-round is the U-turn, and it is
    # buried in the fill where nothing looks at it.
    #
    # The traversal is just a reordering of a family we already have -- the
    # field's level sets are already nested and one bead apart:
    #
    #     now       0 -> 1 -> 2 -> 3 -> 4 -> 5 -> bore    ends at the bore
    #     Fermat    0 -> 2 -> 4 -> bore -> 5 -> 3 -> 1    ends beside the wall
    #
    # Cost, stated up front: consecutive rings are now TWO spacings apart, so
    # each revolution drifts about 1.07 mm instead of 0.54. `hop_after` is
    # 1e9 -- the ring-and-jog branch is already dead and everything spirals --
    # so this does not flip solid layers onto rings plus a spoke; it only
    # doubles the drift. The layer ends one spacing inside the outer wall
    # rather than on it, so the join to the next layer is about half a bead.
    # AND THE RETURN LEG WINDS THE OTHER WAY. THAT IS WHAT A U-TURN IS.
    #
    # First attempt reordered the rings and left the winding alone -- 480
    # crossings, and the geometry says they were unavoidable. `resample_aligned`
    # forces every ring counterclockwise, so both legs advance with the angle.
    # Write the radius at angle theta with rings a spacing `s` apart:
    #
    #     inward  (0 -> 2)   r = r0 - 2s * theta/2pi     starts OUTSIDE
    #     outward (3 -> 1)   r = r3 + 2s * theta/2pi     starts INSIDE
    #
    # One starts outside the other and ends inside it, so they must cross, once
    # per revolution, for every pair. No clearance fixes that; it is a sign
    # error in the parametrisation.
    #
    # A real Fermat spiral has the return leg at exactly one spacing inside the
    # outgoing leg AT THE SAME ANGLE -- threading the gap the 2s pitch left --
    # which forces `r = r1 - 2s * theta/2pi`, decreasing with theta while being
    # walked outward. That is a curve wound the other way. So reverse the point
    # order of the return rings, and the two legs are one spacing apart
    # everywhere and cannot meet.
    #
    # Which means a Fermat fill DOES reverse direction -- once, at the U-turn,
    # in the middle of the infill. That is not a compromise, it is precisely
    # what Ivy asked for: *"turn around IN it."* The reversal she banned is the
    # one on the exposed wall, and this moves it to the one place in the layer
    # where nothing looks at it and a moment of dwell does no harm.
    # AND IT HAS TO HAPPEN AFTER RESAMPLING. `resample_aligned` FORCES the
    # winding counterclockwise, so reversing the point order of `seq` here is
    # silently undone -- measured, byte-identical output and the same 480
    # crossings. The flags are carried to the R list below instead.
    # THE WALLS ARE NOT PART OF THE FERMAT, AND THAT IS THE WHOLE DIFFERENCE.
    #
    # Splitting the WHOLE sequence by parity put the U-turn on the innermost
    # bore ring -- the last element of `seq` -- so the winding changed on an
    # exposed surface, which is the one thing Ivy ruled out. Fermat applies to
    # the FILL; the wall stacks stay in order at both ends, as surfaces laid
    # consecutively.
    #
    #     outer walls, in order            CCW, the surface
    #     even fill rings, inward          CCW
    #     bore walls, in order             CCW, the surface
    #     odd fill rings, outward          CW   <- the winding changes HERE
    #
    # For an annulus that is as good as it gets, and the reason is topology
    # rather than tuning: a single stroke cannot start on the outer boundary,
    # end on the outer boundary, and visit BOTH wall stacks without reversing
    # somewhere. Putting the reversal at the first fill ring after the bore
    # means both walls are traversed cleanly in one direction and the turn
    # happens in the infill, one spacing off the surface. Which is where she
    # asked for it.
    # *** MEASURED, AND IT IS WORSE. NOT THE ANSWER. ***
    #
    #     whole-sequence parity      74 crossings, 1 travel, join 0.07 mm
    #     walls held out of it      102 crossings, 3 travels, join 13.09 mm
    #
    # The break is where the return leg starts. `tail` runs OUTERMOST bore wall
    # to innermost, so after it the nozzle sits at the innermost bore ring --
    # and the first return fill ring is adjacent to the OUTERMOST bore wall,
    # three spacings back out past everything just laid. The walk has to cross
    # the whole bore stack to get there, and the layer no longer ends anywhere
    # near where the next one starts.
    #
    # Kept as a stone rather than deleted, because the REASON it fails is the
    # useful part and it is topological, not a bug: for an annulus a single
    # stroke cannot start on the outer boundary, end on the outer boundary, and
    # visit both wall stacks without reversing somewhere -- and wherever the
    # reversal goes, the innermost thing in the layer is the bore, which is a
    # surface. Zhao et al. do not hit this because connected Fermat spirals
    # DECOMPOSE a region with holes into simply-connected sub-regions first,
    # and fill each with its own spiral. That decomposition is the missing
    # piece, not a better ordering of the rings we already have.
    rev = [False] * len(seq)
    if fermat and len(seq) >= 4:
        n_in = len(seq[0::2])
        seq = seq[0::2] + seq[1::2][::-1]
        rev = [False] * n_in + [True] * (len(seq) - n_in)

    # SPIRAL OUTWARD WITHOUT TURNING ROUND.
    #
    # Ivy, looking at the seams on the printed part: *"the look like they're
    # from changing direction there or something"* -- and she is right, I put
    # that there. Alternating layers by reversing the point order (`c[::-1]`)
    # makes every layer join a direction REVERSAL: the nozzle decelerates to a
    # stop, turns around, and accelerates away, with pressure still in the
    # melt. It oozes at that moment, in the same place, every other layer.
    #
    # Alternating is still wanted -- it is what keeps consecutive layers
    # meeting so the Z step needs no travel. But it should reverse the LEVEL
    # ORDER, not the point order. Walk the rings from the inside out instead of
    # the outside in, and every ring is still traversed counterclockwise (the
    # winding is forced in `resample_aligned`), so the nozzle keeps circling
    # the same way and merely drifts outward. No stop, no turn, no ooze.
    if outward:
        seq, rev = seq[::-1], rev[::-1]

    c = region.centroid
    centre = np.asarray([c.x, c.y], float)
    # Points per revolution, sized off the LONGEST ring rather than the first.
    # Reversing the sequence for an outward spiral makes the first ring the
    # bore -- 33 mm round instead of 125 mm -- so the outer wall was being
    # resampled to 256 points instead of 500 and lost its octagon corners.
    # Measured: outer wall 99.53%, a 0.20 mm break, on outward layers only, and
    # present in the RAW curve before any simplification.
    N = int(np.clip(int(max(_perimeter(r) for r in seq) / 0.25), 256, 4000))
    R = [resample_aligned(r, N, centre, angle) for r in seq]
    # the Fermat return leg winds the other way; see the note above `rev`
    R = [(r[::-1] if rv else r) for r, rv in zip(R, rev) if r is not None]
    if len(R) < 2:
        return None, {}

    out = [np.vstack([R[0], R[0][:1]])]          # exact outer wall, complete
    u = np.linspace(0.0, 1.0, N, endpoint=False)[:, None]
    closed_last = True                            # R[0] has just been walked
    for k, (a, b) in enumerate(zip(R[:-1], R[1:])):
        # ALWAYS SPIRAL. The ring-hop branch below was added to stop a sparse
        # spiral drifting 3.6 mm per revolution through open air -- but that is
        # only air if the layer BELOW is somewhere else. Ivy: *"no alternating
        # layer will pour plastic into nowhere. you need to follow the spiral
        # all the way up. Don't reverse, backtrack."*
        #
        # Backtracking the identical curve means every pass lands exactly on
        # the pass beneath it, so the drift is supported for its whole length
        # and the hop is not needed. And the hop was expensive: all the jogs
        # landed at the same angle and stacked into a radial SPOKE crossing the
        # part, which is the diagonal seam she has been looking at. Rings plus
        # a spoke is not a spiral, and she said so: "it SHOULD just spiral".
        gap = float(np.min(np.linalg.norm(a - b, axis=1)))
        # THE U-TURN IS NOT A BLEND. IT IS A U-TURN.
        #
        # The one place the inward leg meets the return leg is the one place
        # where `a` and `b` are wound OPPOSITELY. `resample_aligned` starts
        # both at the same angle, so a[i] sits at phi + 2*pi*i/N while b[i]
        # sits at phi - 2*pi*i/N -- the interpolation `(1-u)*a[i] + u*b[i]`
        # therefore joins points on opposite SIDES of the part and sweeps the
        # blend straight across the middle. Measured before this: 3 crossings
        # per sparse layer and 5 per solid one, on all 18 layers, worst overlap
        # 1.4 mm -- one bad transition cutting through every ring it passes.
        #
        # Blending is the wrong tool by nature here, not by tuning. The two
        # rings are one spacing apart, so the honest move is to close the
        # inward leg and step across: walk `a` to its end, jog inward, and
        # start `b` from there. That is the physical U-turn, and it is the
        # single reversal a Fermat fill is allowed -- in the middle of the
        # infill, which is where Ivy asked for it.
        # MEASURED, AND IT WAS WORSE. Forcing the hop branch here took 74
        # crossings to about 180, because arriving from a blend means the
        # curve is already sitting ON `a` without having traced it, so
        # `out.append(np.vstack([a, a[:1]]))` walks the whole ring a second
        # time -- the exact double-trace this file already records as costing
        # 316 crossings once before. The blend is left in place and the
        # ORDERING is what changed instead; see the `rev` construction above.
        if blend and gap <= spacing * hop_after:
            # KEEP THE DRIFT OFF THE EXACT WALLS. Ivy, off the best coin we
            # have printed: *"the bore wall stands proud a little... and i
            # noticed the proud half circle in the bore is a mirror reflection
            # 180 of where the wavy walls are (which are also proud)."*
            #
            # She is describing one mechanism seen at both ends. The blend is
            # LINEAR over a whole revolution, so on the transition that lands on
            # the exact bore wall the curve closes on it gradually and spends
            # roughly half a turn within half a bead of it. Measured on layer 5,
            # distance from the bore wall to the pass beside it, by sector:
            #
            #     90-135 deg  2.152 mm      270-315 deg  0.930 mm
            #    135-180 deg  2.021         315-360 deg  0.577
            #    180-225 deg  1.658           0- 45 deg  0.402   <- lapped
            #    225-270 deg  1.307
            #
            # The bore ring's own centreline is 0.297 mm off the wall, so at
            # 0-45 deg two 0.6 mm beads sit 0.105 mm apart -- stacked. The same
            # thing happens at the OUTER wall on the first transition, which
            # already carried a note here ("the first blended revolution BEGINS
            # on the wall it has just finished laying"). And the stroke's start
            # and end angles are within 1 degree of each other, so the two
            # lapped arcs land on opposite halves of the part. That is exactly
            # the 180 degree mirror she felt with a finger.
            #
            # So ease the transitions that touch an exact wall instead of
            # drifting linearly across them: leave the outer wall QUICKLY, and
            # hold off the bore until LATE. Interior transitions stay linear --
            # they land in fill, where a remainder is invisible, which is the
            # thing she has said all day: the waves go in the infill, not the
            # walls.
            #
            # *** MEASURED, AND IT BREAKS THE ZERO-CROSSINGS INVARIANT.
            #     DEFAULT OFF (`wall_ease=0.0`). ***
            #
            #     wall_ease 0.0 (linear)   0 crossings   bore lapped ~180 deg
            #     wall_ease 1.5            6 crossings
            #     wall_ease 2.0            9 crossings
            #     wall_ease 3.0            9 crossings   lapped arc down to ~45 deg
            #
            # It WORKS at what it was built for -- at 3.0 the sectors that used
            # to sit 0.58-0.93 mm off the bore moved out to 1.12-1.77 mm, and
            # the lapped arc shrank from about 180 degrees to about 45. It is
            # not a tuning failure either; every non-zero value crosses.
            #
            # The reason is structural. Easing does not remove drift, it
            # REDISTRIBUTES it: holding near ring `a` for most of the turn means
            # the rest of the turn has to move faster, and that fast swing
            # sweeps across passes already laid. Crossings lose, always -- they
            # are what makes it not cursive.
            #
            # The untried idea, which does not have this problem: converge onto
            # the wall over TWO revolutions at half a bead each, instead of one
            # revolution eased. Every part of every turn stays slow, so nothing
            # sweeps. It costs one extra ring near the wall and needs the ring
            # ladder to know about it, so it is a real piece of work, not a
            # knob.
            uu = u
            if wall_ease and wall_ease > 1.0:
                if k == 0:
                    uu = u ** (1.0 / wall_ease)   # off the outer wall, fast
                elif k == len(R) - 2:
                    uu = u ** wall_ease           # onto the bore wall, late
            out.append(a * (1.0 - uu) + b * uu)   # spiral: drift over one turn
            closed_last = False
            continue
        # RINGS, NOT A SPIRAL, WHERE THE PASSES ARE FAR APART.
        #
        # Ivy off the print: *"The sparse spirals are printing into nowhere.
        # They need to support each other."*
        #
        # A spiral drifts from one pass to the next over a whole revolution. At
        # solid density that drift is 0.54 mm and lands on the bead below it.
        # At 15% it is 3.6 mm, so the bead spends the ENTIRE turn at radii
        # where the layer beneath has nothing -- extruded into air for a full
        # revolution, every revolution. That is exactly what she is looking at.
        #
        # So where the next pass is more than about a bead away, walk the ring
        # ALL the way round -- so it lands squarely on the ring below it -- and
        # cross to the next one in a single short radial step. The unsupported
        # length drops from a whole revolution to one 3.6 mm jog per ring.
        # WALK b, NOT a. `a` was already walked -- either by the line above
        # this loop (for R[0]) or by the previous iteration. Re-walking it here
        # traced the ring TWICE, and after simplification the two copies do not
        # coincide exactly, so they weave across each other: 316 crossings on a
        # single sparse layer, index separation a constant 163 -- one bore-ring
        # revolution. Ivy spotted it in Orca's preview; every check I had ran on
        # the polyline BEFORE arcs were emitted and reported zero.
        #
        # Invisible on solid layers because they take the blend branch above.
        # It appeared the moment sparse infill started actually working.
        if not closed_last:
            out.append(np.vstack([a, a[:1]]))     # blend left `a` unclosed
        out.append(b[:1])                         # jog across to the next ring
        out.append(np.vstack([b, b[:1]]))         # and walk it, complete
        closed_last = True
    # The exact hole wall, complete -- but STARTING WHERE THE BLEND ARRIVED.
    # The last blend finishes at the ring's final sample, so tracing the ring
    # from its first sample doubles back a fraction of a turn and clips the
    # blend. Measured: exactly one crossing per layer, every layer, all of them
    # here. Roll the ring so it begins under the nozzle and simply carries on.
    if not closed_last:
        k = N - 1
        out.append(np.vstack([np.roll(R[-1], -k, axis=0), R[-1][k:k + 1]]))
    curve = np.vstack(out)
    return curve, dict(levels=n, rings=len(R), ts=list(mid_t))


def trim(curve, rounds=64, max_lobe=0.05, protect=None, keep=None):
    """Cut the curve where it crosses itself. The crossing IS the end.

    Ivy: *"Those crossings are your signal of where the ends should be"*

    Which is the right way round, and better than what I was doing -- hunting
    the geometric cause of each crossing one at a time. A self-crossing means
    the curve has come back over ground it already covered; the lobe between
    the two crossing segments is plastic laid twice. So splice it out at the
    intersection point and let the curve end, or continue, from there.

    Repeated until the curve is simple. Coverage is measured afterwards rather
    than argued about, because splicing out a lobe removes real bead as well as
    redundant bead, and only the number says which.
    """
    from shapely.geometry import LineString
    from shapely.strtree import STRtree

    c = np.asarray(curve, float)
    for _ in range(rounds):
        n = len(c)
        if n < 4:
            break
        segs = [LineString([c[i], c[i + 1]]) for i in range(n - 1)]
        tree = STRtree(segs)
        # ONLY SHORT LOBES. Splicing out everything between two crossing
        # segments removes real bead along with the redundant bead, and on an
        # OUTWARD spiral the exact outer wall is at the END of the curve -- so
        # the first crossing found deleted the whole wall. Measured: raw curve
        # 100.00% wall, after trim 5.51%, a 120 mm break.
        #
        # A genuine overlap is a few percent of the curve. Anything bigger is
        # the curve's actual body, and cutting it is not a repair.
        limit = max(8, int(n * max_lobe))
        hit = None
        for i, a in enumerate(segs):
            for t in tree.query(a):
                j = int(t)
                if j <= i + 1 or (j - i) > limit:
                    continue
                if not a.crosses(segs[j]):
                    continue
                # NEVER CUT NEAR A WALL. On an outward spiral the exact walls
                # are at the END of the curve, and trim removed 174 points that
                # happened to be wall -- outer wall 100.00% before, 5.51% after,
                # a 120 mm break. A crossing sitting on a surface you can see is
                # not worth a repair that can delete the surface.
                if protect is not None and keep is not None:
                    if (protect.distance(a) < keep
                            or protect.distance(segs[j]) < keep):
                        continue
                hit = (i, j, a.intersection(segs[j]))
                break
            if hit:
                break
        if not hit:
            break
        i, j, p = hit
        try:
            q = np.array([p.x, p.y], float)
        except AttributeError:
            break
        c = np.vstack([c[:i + 1], q[None, :], c[j + 1:]])
    return c


def sparse_levels(d_out, d_in, inside, spacing, wall_loops, density):
    """Walls at bead spacing, then INFILL at bead/density. One level schedule.

    Ivy: *"i see you've thrown out the rest of the program though. my skirt. The
    infill"* -- and she is right, the field example printed every layer 100%
    solid, which is not infill, it is a solid part.

    The field makes sparse infill almost free, because `t` is a RATIO and the
    levels do not have to be evenly spaced. Put the first `wall_loops` of them
    one bead apart -- those are the walls, and they stay exact -- then space the
    rest at bead/density. Same field, same single curve, same exact surface;
    only the interior thins out.

    And because t is a ratio, a level sits at the same FRACTION of the local
    width everywhere, so where the part is wider the sparse rings spread further
    apart on their own -- which `bead_widths` then answers with a wider bead.
    """
    width = (d_out + d_in)[inside]
    width = width[np.isfinite(width)]
    if not len(width):
        return 1, np.array([0.5])
    W = float(np.mean(width))
    step = spacing / max(density, 1e-3)

    # ACROSS THE WHOLE FIELD, NOT HALF OF IT.
    #
    # `t` runs 0 at the walls to 1 at the far side, so a depth schedule has to
    # reach W, not W/2. Stopping at half meant t never exceeded 0.5, which
    # fills the outer half of the part and abandons the rest. On the coin that
    # left ONE infill ring at r=15 and a nine-millimetre band of nothing
    # between it and the bore -- which is what Ivy was looking at when she said
    # the sparse spirals were printing into nowhere. They were not printing
    # into nowhere so much as barely printing at all.
    depths, d = [], spacing * 0.5
    while d < W:
        depths.append(d)
        d += spacing if len(depths) < max(wall_loops, 1) else step
    if not depths:
        depths = [W * 0.25]
    ts = np.asarray(depths, float) / W
    ts = ts[ts < 0.999]
    if not len(ts):
        ts = np.array([0.5])
    return len(ts), ts


def centred(region, pitch=0.08):
    """The field with the part's CENTRES treated as walls too.

    Ivy: *"we just treat the centers of parts, we treat that point like a wall.
    And run median lines. that'll split the field but the line stays one and
    follows the field as a guide. One isn't necessarily the other"*

    The last sentence is the one that matters and it is the opposite of what I
    had been assuming. Every piece of machinery I built tonight -- the 2-opt
    merge, the ladder, the pocket recursion -- came from taking it for granted
    that a field which splits forces a path which splits, so the pieces then
    have to be sewn back together. Sewing is what nicked the walls.

    If the field is a GUIDE rather than a template, none of that is needed. The
    field says which way to go and how far apart to stay. The curve reads it and
    keeps going, across a median line and into the next region, without anything
    having to be joined -- because nothing was ever cut.

    Concretely: `build` normalises between the outer wall and the holes, which
    only works while there are exactly two boundaries to interpolate. Here the
    second boundary is the part's own centre -- the ridge of the distance
    field, which is where a hole WOULD be if the part had one. That is defined
    for any shape:

        t = d_wall / (d_wall + d_centre)

        t = 0  on every real wall, outer or hole
        t = 1  on the centres
        the median lines between centres are where t's level sets change
        topology, and where the single curve crosses from one region to the next

    Returns (t, inside, origin, pitch, d_wall, d_centre, ridge).
    """
    from scipy.ndimage import distance_transform_edt
    from skimage.morphology import medial_axis

    _mask, origin, (nx, ny) = rasterize(region, pitch)
    inside = _mask(region)
    d_wall = distance_transform_edt(inside) * pitch

    # the centres: the medial axis, which is exactly "every point that is
    # locally as far from the walls as it can be"
    ridge, _ = medial_axis(inside, return_distance=True)
    ridge = ridge & inside
    if not ridge.any():
        ridge = d_wall >= (d_wall.max() - pitch)
    d_centre = distance_transform_edt(~ridge) * pitch

    with np.errstate(invalid="ignore", divide="ignore"):
        t = d_wall / (d_wall + d_centre)
    t = np.where(inside, t, -1.0)
    return t, inside, origin, pitch, d_wall, d_centre, ridge


def sample(grid, pts, origin, pitch):
    """Bilinear sample of a raster at part coordinates."""
    ox, oy = origin
    x = (np.asarray(pts, float)[:, 0] - ox) / pitch - 0.5
    y = (np.asarray(pts, float)[:, 1] - oy) / pitch - 0.5
    ny, nx = grid.shape
    x = np.clip(x, 0, nx - 1.001)
    y = np.clip(y, 0, ny - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    g = grid
    return ((g[y0, x0] * (1 - fx) + g[y0, x0 + 1] * fx) * (1 - fy)
            + (g[y0 + 1, x0] * (1 - fx) + g[y0 + 1, x0 + 1] * fx) * fy)


def bead_widths(curve, region, n, w, layer, pitch=0.08, wmin=None, wmax=None,
                centres=False):
    """Per-point bead width: as wide as the gap the field leaves there.

    Ivy: *"can we extrude more to fill more when the lines are further apart?"*

    Yes, and the field already knows by how much. `t` is a RATIO, so a level
    step is a bigger step in millimetres where the part is wider -- which is
    why the rings are not perfectly evenly spaced and why a sliver survives in
    a few places. Forcing even spacing is the wrong fix. The gap between one
    pass and the next at a point is exactly

        (d_wall + d_centre) / n

    the local width divided by the ring count, and a bead THAT wide fills it
    exactly. Nothing is left over, so no gap fill and no guard against slivers
    is needed anywhere.

    This is what Arachne does for walls (Cura's variable-width contouring),
    driven here by the field instead of by a skeletal trapezoidation.

    Clamped to what the nozzle can actually lay: too thin and the bead breaks
    up, too wide and it piles. Returns (widths, stats).
    """
    if wmin is None:
        wmin = w * 0.70
    if wmax is None:
        wmax = w * 1.45
    if centres:
        t, inside, origin, pit, d_w, d_c, _r = centred(region, pitch=pitch)
    else:
        t, inside, origin, pit, d_w, d_c = build(region, pitch=pitch)
    total = d_w + d_c
    total = np.where(np.isfinite(total), total, 0.0)
    gap = sample(total, curve, origin, pit) / max(n, 1)
    # A bead of width w laid at height h only ADVANCES w - h*(1 - pi/4): its
    # ends are rounded, so neighbouring passes tuck into each other. Setting the
    # width equal to the gap therefore leaves every bead 0.043 mm short, and
    # measured that way "variable width" scored WORSE than fixed -- 98.02%
    # against 98.83%. The width that fills a gap is the gap plus that overlap.
    W = gap + layer * (1.0 - math.pi / 4.0)
    Wc = np.clip(W, wmin, wmax)
    return Wc, dict(want_min=float(W.min()), want_max=float(W.max()),
                    used_min=float(Wc.min()), used_max=float(Wc.max()),
                    clipped=float(np.mean(W != Wc)))


def advance_widths(curve, w, layer, wmin=None, wmax=None, skip=None,
                   nominal=None, slew=0.05, walls=None):
    """Bead width from the ACTUAL gap to the neighbouring pass.

    Ivy, off the printed part: *"the outer walls still being too tall. you
    aren't accounting for something."*

    What I was not accounting for is inherent to a spiral and no filter can
    remove it. The first blended revolution BEGINS on the wall it has just
    finished laying and only drifts a full bead away over a whole turn -- so for
    the first fraction of that turn it is extruding on top of the wall. One
    bead's worth of extra plastic on the outer wall, on every layer, stacking
    into a ridge. Measured: a pass 0.073 mm from the wall while the bead is
    0.540 mm wide.

    `bead_widths` cannot see it, because it asks the FIELD how far apart passes
    ought to be. This asks the CURVE how far apart they actually are: for every
    point, the distance to the nearest part of the curve that is not its own
    neighbourhood. Where the spiral hugs the wall that distance is nearly zero,
    so the width drops and almost nothing is extruded -- which is right, the
    ground is already covered. Where passes spread, it widens, which is Ivy's
    earlier "extrude more to fill more when the lines are further apart",
    measured against the real neighbour instead of an average.
    """
    from scipy.spatial import cKDTree

    c = np.asarray(curve, float)
    n = len(c)
    if n < 8:
        return np.full(max(n - 1, 1), w)
    if wmin is None:
        # How thin the bead may taper where it is riding alongside something
        # already laid. Swept against BOTH failures at once, because they pull
        # opposite ways -- too thin leaves a sliver, too fat rebuilds the ridge:
        #     0.25*w  coverage 98.11%  volume +0.1%
        #     0.45*w  coverage 98.50%  volume +0.9%
        #     0.60*w  coverage 98.89%  volume +1.8%
        #     0.75*w  coverage 99.35%  volume +3.0%   <- the raised wall, back
        # Ivy's complaint was the ridge, so volume is the constraint and 0.45
        # is the most coverage available inside 1%.
        wmin = w * 0.45
    if wmax is None:
        wmax = w * 1.45
    if nominal is None:
        nominal = w
    # a point's own neighbourhood along the curve, in points: enough to skip
    # the bead itself but not the pass beside it
    if skip is None:
        step = float(np.median(np.linalg.norm(np.diff(c, axis=0), axis=1)))
        skip = max(4, int(round((w * 2.5) / max(step, 1e-6))))

    tree = cKDTree(c)
    gaps = np.full(n, nominal)
    k = min(n, 2 * skip + 8)
    d, idx = tree.query(c, k=k)
    for i in range(n):
        far = np.abs(idx[i] - i) > skip
        if far.any():
            gaps[i] = d[i][far][0]

    W = np.clip(gaps + layer * (1.0 - math.pi / 4.0), wmin, wmax)

    # WIDTH CHANGES GRADUALLY OR NOT AT ALL. Ivy, off the printed surface:
    # *"we should make width variations have to be gradual. no sudden tapers.
    # that's an almost pen lift and it reads badly."*
    #
    # She is describing the right thing. Measured on the emitted file before
    # this existed: the width could step 0.128 mm between consecutive segments
    # over a median segment of 0.487 mm -- 0.26 mm/mm, with a worst case of
    # 0.40 mm/mm, and 1.5% of segments changing faster than 0.10 mm/mm. A step
    # that size inside half a millimetre is a visible ledge in the surface;
    # from the nozzle's side it is very nearly a stop and restart.
    #
    # So rate-limit dW/ds against arc length: forward pass then backward pass,
    # each allowed to move the width by at most `slew` per millimetre
    # travelled. Two passes are needed -- one direction alone leaves the
    # violation on the other side of every peak.
    #
    # 0.05 mm/mm means a quarter-millimetre of width change is spread over
    # 5 mm of bead, which is a taper the eye reads as a curve rather than a
    # step. It sits well above the p95 of 0.039 that the fill legitimately
    # uses, so it clips the steps without flattening the compensation.
    if slew and slew > 0 and n > 2:
        ds = np.linalg.norm(np.diff(c, axis=0), axis=1)
        for _ in range(2):
            for i in range(1, n):                      # forward
                lim = slew * max(ds[i - 1], 1e-6)
                W[i] = min(max(W[i], W[i - 1] - lim), W[i - 1] + lim)
            for i in range(n - 2, -1, -1):             # backward
                lim = slew * max(ds[i], 1e-6)
                W[i] = min(max(W[i], W[i + 1] - lim), W[i + 1] + lim)

    # THE SKIP WINDOW HIDES THE WALL, AND THE SLEW LIMITER ATE THE FIX.
    #
    # Ivy, off the print: *"of course it still bumping up against the wall
    # because you didn't account for it or something."* Measured on layer 0:
    # the closest a fill centreline came to a wall centreline was 0.100 mm --
    # two 0.6 mm beads with 0.5 mm of overlap, laid at FULL WIDTH, with 7.1% of
    # the fill overlapping the wall by more than 0.05 mm.
    #
    # Two bugs stacked. First, `skip` above excludes everything within ~2.5
    # beads of ARC LENGTH along the curve so a point cannot measure its own
    # bead -- and where the stroke LEAVES the wall it comes back alongside it
    # within a short arc length, so the wall sits inside that window and `gaps`
    # never sees it. Second, when the wall distance WAS folded into `gaps`, the
    # slew limiter smoothed the taper straight back out: dropping 0.600 to the
    # 0.270 floor needs 0.33 mm of width change, which at 0.05 mm/mm takes
    # 6.6 mm of travel, and the overlap is only 1.8 mm long. The fix measured
    # byte-identical to no fix at all.
    #
    # So the wall clamp goes AFTER the slew limiter and is not negotiable by
    # it. A taper onto a wall is exactly where a fast change is wanted and it is
    # the one place it cannot be seen -- it is under the bead that is already
    # there. Ivy: *"it needs to know the size of the actual bead it makes and
    # the plastic it leaves behind."* This is the smallest honest piece of that:
    # the width now knows about the one bead we are certain of.
    if walls is not None:
        from shapely.geometry import Point
        dw = np.array([walls.distance(Point(*p)) for p in c])
        cap = np.clip(dw + layer * (1.0 - math.pi / 4.0), wmin, wmax)
        W = np.minimum(W, cap)

    # per-SEGMENT width: the mean of its endpoints
    return 0.5 * (W[:-1] + W[1:])
