#!/usr/bin/env python3
"""Continuous-toolpath fill: one unbroken line per region.

Ivy, Jul 31 2026: "can you write code that prints this in as close to 1 line as
possible?" -- the same day we measured that this part's blobs are 1808 ISOLATED
short extrusions, each one a start, a stop and a travel. So the fix is a path
with nothing to restart.

Method: Connected Fermat Spirals (Zhao et al., SIGGRAPH 2016). The paper's own
construction is iso-contours of the Euclidean distance transform, rerouted. An
iso-contour at distance d IS `region.buffer(-d)` -- the paper uses Clipper for
exactly this -- so the contours come out of shapely directly, no raster needed.

The Fermat property (start AND end on the outer boundary) falls out of ordering
the nested rings 1,3,5,... inward then ...,6,4,2 outward. On this part most walls
are thin enough for two levels, where that degenerates to the obvious thing: out
along one side, U-turn, back along the other.
"""
import numpy as np
from shapely.geometry import Polygon, MultiPolygon, LineString
from shapely.ops import unary_union


def rings_of(region, w, max_levels=64, spacing=None, inner_w=None):
    """Iso-contours of `region`, as (level, ring) closed arrays.

    The FIRST bead's centreline sits half a WIDTH inside the boundary, so its
    edge lands on the boundary. Every bead after that is stepped by the
    SPACING, which is smaller:

        depth(i) = w/2 + i * spacing        spacing = w - h(1 - pi/4)

    Stepping by the width instead leaves a gap between every pair of beads --
    0.06 mm at 0.6 x 0.28, a tenth of a line. It did not show while we were
    over-extruding 14%, because the surplus filled the gaps; it appeared the
    moment the flow was fixed. Ivy, on a printed wall: "the outer wall and
    inner wall are higher than the space between".
    """
    sp = w if spacing is None else spacing
    out = []
    depths = []
    d = w * 0.5
    for i in range(max_levels):
        depths.append(d)
        # the OUTER wall is wider than the inner ones (0.6 vs 0.45 on this
        # profile), so the step from loop 0 to loop 1 is the mean of the two
        # widths less the rounding, and every step after that is the inner
        # spacing. Orca's measured gaps: 0.50, then 0.39, 0.39.
        if i == 0 and inner_w:
            d += (w + inner_w) * 0.5 - (w - sp)
        else:
            d += (inner_w - (w - sp)) if inner_w else sp
    for i in range(max_levels):
        d = depths[i]
        shrunk = region.buffer(-d, join_style=2, mitre_limit=2.0)
        if shrunk.is_empty:
            break
        polys = [shrunk] if isinstance(shrunk, Polygon) else list(shrunk.geoms)
        for poly in polys:
            if poly.is_empty or poly.area < (w * w):
                continue
            for coords in [poly.exterior] + list(poly.interiors):
                r = np.asarray(coords.coords, float)
                if len(r) > 3:
                    out.append((i, r))
    return out


def _roll_to(ring, pt):
    """Reopen a closed ring so it starts (and ends) at the vertex nearest pt."""
    r = ring[:-1] if np.allclose(ring[0], ring[-1]) else ring
    k = int(np.argmin(((r - pt) ** 2).sum(1)))
    r = np.roll(r, -k, axis=0)
    return np.vstack([r, r[:1]])          # close it again


def chain(rings, w=0.6, start=None):
    """Join every ring into ONE polyline via the SPIRAL-CONTOUR TREE.

    Nearest-neighbour chaining is wrong and the picture says so: it hops between
    wall-islands along straight chords that cross the open corridors, i.e. it
    extrudes through air. Continuous, and garbage.

    The paper connects contours along a tree instead. A ring at level i is a
    child of the ring at level i-1 it sits inside, so a hop is always one bead
    width and always inside material. Each ring is a CLOSED loop, so walking it
    returns to where it started -- which means a whole subtree starts and ends
    at the same point and can be spliced into its parent's walk without
    retracing anything. That adjacency is what the Fermat rerouting exists to
    buy; closed rings give it for free.
    """
    if not rings:
        return None
    from scipy.spatial import cKDTree
    trees = [cKDTree(r) for _, r in rings]

    def nearest(a, b):
        """(distance, index in ring a, index in ring b) of the closest pair."""
        d, j = trees[b].query(rings[a][1])
        i = int(np.argmin(d))
        return float(d[i]), i, int(j[i])

    # A REAL SPANNING TREE, grown outward from the root -- not a parent lookup.
    # Picking each ring's parent independently does not give a tree: a ring can
    # be parented into a branch the root never reaches, and the walk then never
    # visits it. That silently DROPPED 35 of 104 rings on the web layer -- a
    # third of the layer simply not printed, and nothing about the path looked
    # wrong. Prim's algorithm instead grows one connected tree, so every ring is
    # reached exactly once by construction.
    #
    # Edge weight is the gap between two rings, plus a penalty when they are not
    # on consecutive levels -- the paper's spiral-contour tree weights encode
    # exactly this preference, because a hop between adjacent levels is one bead
    # and always lies in material.
    # Root on the OUTERMOST contour, and on the part of it nearest where we
    # are coming from. Rooting on "whichever ring has the most vertices" put
    # the tour's start -- and therefore its end, since it is closed -- on an
    # inner infill ring deep inside the part, so every crossing to the support
    # became a travel.
    lvl0 = [k for k, (l, _) in enumerate(rings) if l == 0] or list(range(len(rings)))
    if start is not None:
        root = min(lvl0, key=lambda k: float(
            ((rings[k][1] - np.asarray(start)) ** 2).sum(1).min()))
    else:
        root = max(lvl0, key=lambda k: len(rings[k][1]))
    n = len(rings)
    best = {}                      # unattached ring -> (weight, parent, entry pt)
    kids = {}

    def relax(a):
        for b in range(n):
            if b in seen:
                continue
            d, i, _ = nearest(b, a)       # i indexes ring b -- the entry vertex
            wgt = d + (0.0 if abs(rings[a][0] - rings[b][0]) == 1 else 2.0 * w_hint)
            if b not in best or wgt < best[b][0]:
                best[b] = (wgt, a, rings[b][1][i])

    w_hint = w
    seen = {root}
    relax(root)
    while len(seen) < n:
        b = min(best, key=lambda k: best[k][0])
        _, parent, entry = best.pop(b)
        kids.setdefault(parent, []).append((b, entry))
        seen.add(b)
        relax(b)
    roots = [root]

    def walk(k, entry):
        """Returns (points, level-per-point).

        The level travels with the path so the gcode can pick a feedrate per
        contour: only the OUTERMOST contour is a visible surface and needs the
        slow outer-wall speed. Running all 787 m of the disc at 40 mm/s -- the
        speed Ivy reserves for outer walls -- would have made the continuous
        path print SLOWER than Orca despite deleting 658 m of travel.
        """
        ring = _roll_to(rings[k][1], entry)
        lvl = rings[k][0]
        tree = cKDTree(ring)
        splices = [(int(tree.query(q)[1]), c, q) for c, q in kids.get(k, [])]
        pieces, levels, at = [], [], 0
        for i, c, q in sorted(splices):       # in the order the parent meets them
            pieces.append(ring[at:i + 1])
            levels.append(np.full(len(pieces[-1]), lvl))
            p2, l2 = walk(c, q)
            pieces.append(p2)
            levels.append(l2)
            at = i
        pieces.append(ring[at:])
        levels.append(np.full(len(pieces[-1]), lvl))
        return np.vstack(pieces), np.concatenate(levels)

    pts, lv = [], []
    for k in roots:
        a, b = walk(k, start if start is not None and not pts
                    else rings[k][1][0])
        pts.append(a)
        lv.append(b)
    if not pts:
        return None
    return np.vstack(pts), np.concatenate(lv)


def brim_rings(region, w, loops):
    """Loops OUTSIDE the part, for the first layer.

    Levels count backwards (-1, -2, ...) so the outermost brim loop is still
    exactly one level from the part's own level 0 -- the spanning tree then
    treats brim and part as consecutive contours and joins them with a
    one-bead hop, which is what makes the brim part of the same single line
    instead of a separate object with its own start and stop.

    Brim loops MERGE as they grow outward, so islands that start separate end
    up sharing a brim and therefore sharing a path. On this coupon that is not
    cosmetic: the first layer is several free-standing wall islands, a couple
    of them ~6 mm across, and nothing else holds them to the plate.
    """
    out = []
    for i in range(loops):
        grown = region.buffer((i + 0.5) * w, join_style=2, mitre_limit=2.0)
        polys = [grown] if isinstance(grown, Polygon) else list(grown.geoms)
        for poly in polys:
            r = np.asarray(poly.exterior.coords, float)
            if len(r) > 3:
                out.append((-(i + 1), r))
    return out


def sparse_rings(region, w, wall_loops, spacing, max_levels=400):
    """Wall loops at bead spacing, then the interior at infill spacing.

    Both come out as ordinary contours, so the same spanning tree walks walls
    and infill as one object -- there is no separate "infill stage" to travel
    to. Level numbering continues through, so the emitter still knows which
    contour is the visible outer wall.
    """
    out = []
    for i in range(wall_loops):
        d = (i + 0.5) * w
        shrunk = region.buffer(-d, join_style=2, mitre_limit=2.0)
        if shrunk.is_empty:
            return out
        polys = [shrunk] if isinstance(shrunk, Polygon) else list(shrunk.geoms)
        for poly in polys:
            for coords in [poly.exterior] + list(poly.interiors):
                r = np.asarray(coords.coords, float)
                if len(r) > 3:
                    out.append((i, r))
    base = wall_loops * w
    for k in range(max_levels):
        d = base + (k + 0.5) * spacing
        shrunk = region.buffer(-d, join_style=2, mitre_limit=2.0)
        if shrunk.is_empty:
            break
        polys = [shrunk] if isinstance(shrunk, Polygon) else list(shrunk.geoms)
        for poly in polys:
            if poly.area < spacing * spacing * 0.25:
                continue
            for coords in [poly.exterior] + list(poly.interiors):
                r = np.asarray(coords.coords, float)
                if len(r) > 3:
                    out.append((wall_loops + k, r))
    return out


def fill(region, w, brim=0, start=None, wall_loops=None, infill_spacing=None):
    """One continuous path per connected component of `region`.

    With `brim`, the whole layer is filled as ONE path where the brim allows:
    the brim loops merge over the gaps between islands, so the tree can reach
    every island through the brim without ever crossing open air.
    """
    if brim:
        rings = brim_rings(region, w, brim)
        polys = [region] if isinstance(region, Polygon) else list(region.geoms)
        for poly in polys:
            rings += rings_of(poly, w)
        r = chain(rings, w, start)
        return [r] if r is not None and len(r[0]) > 1 else []
    polys = [region] if isinstance(region, Polygon) else list(region.geoms)
    paths = []
    for poly in polys:
        rs = (sparse_rings(poly, w, wall_loops, infill_spacing)
              if wall_loops and infill_spacing else rings_of(poly, w))
        r = chain(rs, w, start)
        start = None      # only the first component honours the hand-off
        if r is not None and len(r[0]) > 1:
            paths.append(r)
    return paths


def layer_region(mesh, z):
    """The solid cross-section of `mesh` at height z, in the MESH's own XY.

    `to_2D()` with no argument picks its own plane frame, and it picks a
    DIFFERENT one per layer: sections of this coupon came back offset by
    -19.47, -20.61, -19.71 and -19.00 in x at four heights. Self-consistent
    within a layer -- which is why every fill and coverage number was still
    valid -- but as gcode it would have stacked the layers up to 1.6 mm out of
    register with each other. Hand it an explicit transform that just drops z
    and the frame is the mesh's own.
    """
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    T = np.eye(4)
    T[2, 3] = -z
    pl, _ = sec.to_planar(to_2D=T, check=False)
    g = unary_union(list(pl.polygons_full))
    return None if g.is_empty else g


def _pts(p):
    """fill() yields (points, levels); accept either that or bare points."""
    return p[0] if isinstance(p, tuple) else p


def stats(paths):
    n = len(paths)
    length = sum(np.linalg.norm(np.diff(_pts(p), axis=0), axis=1).sum()
                 for p in paths)
    return n, length


def verify(paths, region, w):
    """Does the path ever leave the material? That is the whole question.

    A long hop is the tell: every legitimate move is either along a contour or
    one bead across to the next one, so anything past ~2w is a chord through a
    corridor. Checked geometrically too, because a short hop can still cut a
    corner across a concave notch.
    """
    worst, outside, nlong = 0.0, 0.0, 0
    for p in paths:
        p = _pts(p)
        seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
        worst = max(worst, seg.max())
        nlong += int((seg > 2.5 * w).sum())
        for a, b in zip(p[:-1][seg > 1e-9], p[1:][seg > 1e-9]):
            s = LineString([a, b])
            if not region.covers(s):
                outside += s.length - s.intersection(region).length
    return worst, nlong, outside


def skirt_lead_in(region, w, loops=2, gap=2.0, lead=None, target_pt=None,
                  enter_from=None):
    """A skirt that is the BEGINNING of the part's bead, not a separate loop.

    Ivy's design. A normal skirt is a detached ring: you print it, retract,
    travel to the part, and start again -- so the thing whose job is to get the
    flow stable ends with a retraction, which is the one event that
    destabilises flow. Absurd once you see it.

    This walks the outer skirt loop, steps in to the inner loop, walks that,
    and then runs a single straight lead-in into the part wall. One unbroken
    bead from the first millimetre of the print to the last. The nozzle is
    primed and the pressure is steady by the time it reaches anything that
    matters.

    It detaches because the lead-in is exactly ONE line wide and touches the
    part at one point: a fingernail under the skirt and it snaps off there,
    leaving a single nub instead of a torn edge.

    Returns one polyline, ending ON the part's outer wall so the walk can
    continue straight into it.
    """
    import numpy as np
    from shapely.geometry import LineString, Point

    if region is None or region.is_empty:
        return None
    lead = w if lead is None else lead

    rings = []
    for k in range(loops):
        r = region.buffer(gap + (loops - 1 - k) * w)
        if r.is_empty:
            continue
        poly = (max(r.geoms, key=lambda g: g.area)
                if r.geom_type == "MultiPolygon" else r)
        rings.append(np.asarray(poly.exterior.coords, float))
    if not rings:
        return None

    # where the part's own wall starts -- the lead-in must land on it
    inner = region.buffer(-w / 2.0)
    if inner.is_empty:
        return None
    tgt_poly = (max(inner.geoms, key=lambda g: g.area)
                if inner.geom_type == "MultiPolygon" else inner)
    target = np.asarray(tgt_poly.exterior.coords, float)

    # START AT THE FRONT, between the part and the purge.
    #
    # Ivy: "make sure the skirt starts between the part and the extrusion it
    # makes on the front of the plate. it carries strings over and part of the
    # purpose of the skirt is to be a barrier to that."
    #
    # Measured off an emitted file: the A1 draws its purge lines across the
    # FRONT of the plate, at y = -0.5 and y = 1.0, x from 108 to 153. The
    # nozzle then climbs from there to the part, and whatever it is trailing
    # gets laid over everything between. The outermost skirt ring is the
    # barrier that stops it -- but only if the nozzle MEETS it first, so the
    # ring has to begin at its front-most point rather than at whatever vertex
    # shapely happened to put first in the ring's coordinate list.
    #
    # `enter_from` is where the nozzle is coming FROM. Default is straight off
    # the front of the bed, which is where every purge on this machine ends.
    ring0 = rings[0]
    src = (np.asarray(enter_from, float) if enter_from is not None
           else np.array([ring0[:, 0].mean(), -10.0]))
    closed = np.allclose(ring0[0], ring0[-1])
    body = ring0[:-1] if closed else ring0
    j = int(np.argmin(((body - src) ** 2).sum(1)))
    body = np.roll(body, -j, axis=0)
    rings[0] = np.vstack([body, body[:1]]) if closed else body

    out = rings[0]
    for idx, nxt in enumerate(rings[1:], start=1):
        # step inward at the closest pair, so the two loops join without a jump
        d = np.hypot(*(nxt[:, None, :] - out[None, -1, :]).T)
        j = int(np.argmin(d))
        body = np.roll(nxt[:-1], -j, axis=0)
        if target_pt is not None and idx == len(rings) - 1:
            # The LAST ring is the one that adapts. Two constraints pull in
            # opposite directions: the outer ring must BEGIN at the front (it
            # is the string barrier and the nozzle has to meet it first), and
            # the path must END where the part's bead begins (or the layer is
            # two beads). A closed loop ends where it starts, so both cannot
            # hold on the same ring -- so the outer ring stays whole and
            # front-started, and this inner priming loop is walked only as far
            # as the point nearest the part's start. It goes the LONG way
            # round, so almost all of it is still laid.
            tgt = np.asarray(target_pt, float)
            m = int(np.argmin(((body - tgt) ** 2).sum(1)))
            n = len(body)
            fwd = body[:m + 1]
            back = np.vstack([body[:1], body[1:][::-1]])
            bm = int(np.argmin(((back - tgt) ** 2).sum(1)))
            back = back[:bm + 1]
            out = np.vstack([out, fwd if len(fwd) >= len(back) else back])
            continue
        out = np.vstack([out, body, nxt[j:j + 1]])

    # Single lead-in. Land it where the part's walk actually BEGINS, not
    # merely on the wall somewhere: those are different points, and the
    # difference was the last break in the coin's first layer -- the skirt
    # ended 22.26 mm from where the bead started, over material, and the
    # nozzle lifted to cross it. A skirt whose whole purpose is to arrive
    # primed and unbroken cannot end with a hop.
    if target_pt is not None:
        return np.vstack([out, np.asarray(target_pt, float).reshape(1, 2)])

    # otherwise, the point of the last ring nearest the part
    d = np.hypot(*(target[:, None, :] - out[None, -1, :]).T)
    j = int(np.argmin(d))
    return np.vstack([out, target[j:j + 1]])
