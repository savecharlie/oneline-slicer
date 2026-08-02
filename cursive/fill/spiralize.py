"""Spiral the walls into the fill. Nothing closes, so nothing has to be sewn.

Ivy: *"How fucking hard is it to spiral the walls into the infill and then path
find? And the spiral the inner wall? Fucking think about how simple this should
be."* And: *"You're just doing it wrong. Holding onto old parts and ideas like a
blanky."*

She is right and the blanky was treating walls as closed loops. Every problem
of the last several hours came out of that one assumption:

    closed wall loops  ->  they must be joined  ->  2-opt merge  ->  merging
    DELETES an edge from each loop  ->  a 0.60 mm nick in the outer wall on 14
    of 18 layers.

And the fix I was writing when she stopped me -- a ladder of complete rings
chained one to the next -- still had the walls as loops, just walked more
carefully. Same blanky, tidier grip.

If the wall SPIRALS inward instead of closing, none of that exists. There is no
second loop, so there is nothing to merge, nothing to delete, nothing to nick.
The wall becomes the fill by continuing.

    outer contour, traced EXACTLY, all the way round
      -> then drift inward one bead per revolution
        -> which is the fill
    hole contour, traced EXACTLY, all the way round
      -> then drift outward one bead per revolution
        -> which is the fill
    the two spirals meet in the middle and join.

One curve, wall to wall. The outer wall is exact because the first revolution
IS the offset contour with no drift; the drift only begins once it has closed.

This is the same trick as spiral vase mode, turned sideways: vase mode drifts in
Z over a revolution, this drifts in the offset. It is also the core of Zhao et
al., *Connected Fermat Spirals for Layered Fabrication* -- their spiral is
exactly a continuous blend across the contour levels, and their contribution is
what to do when the levels stop nesting, which is the pocket decomposition.
"""
import numpy as np


def contours(region, w, spacing, max_rings=4000, inset=None):
    """Inward offsets at one bead each. Depth 0 is the exact wall contour.

    `inset` is how far in the first contour sits, normally half a bead. On a
    leftover THINNER than a bead that empties the region outright -- which is
    why the recursion bottomed out on the coin's medial ring and left the
    39.4 mm^2 gap Ivy could see. There the right inset is the region's own
    half-thickness, i.e. its centreline, where one bead covers the lot.
    """
    if inset is None:
        inset = w * 0.5
    out = []
    for k in range(max_rings):
        g = region.buffer(-(inset + k * spacing), join_style=2,
                          mitre_limit=4.0)
        if g.is_empty:
            break
        out.append(g)
    return out


def _ring_of(geom, which, near=None):
    """The exterior ('out') or a hole ('hole') ring of a polygon geometry."""
    gs = ([geom] if geom.geom_type == "Polygon"
          else [q for q in getattr(geom, "geoms", [])
                if q.geom_type == "Polygon" and not q.is_empty])
    best, bd = None, float("inf")
    for q in gs:
        cand = ([np.asarray(q.exterior.coords, float)] if which == "out"
                else [np.asarray(h.coords, float) for h in q.interiors])
        for c in cand:
            if near is None:
                return c
            d = float(np.min(np.linalg.norm(c - near, axis=1)))
            if d < bd:
                bd, best = d, c
    return best


def resample_aligned(ring, n, centre, angle):
    """`n` points evenly along a closed ring, starting at a given ANGLE.

    Alignment is the whole game. Two contours blended point-by-point only make
    a spiral if point i of one sits roughly radially inward of point i of the
    other; if they start at different places the blend shears across the part.

    Aligning by NEAREST POINT to a shared anchor is not good enough, and the
    measurement says so: the outer spiral and the hole's spiral each anchored
    to their own first ring, so they finished at unrelated angles and the join
    between them was 21.09 mm -- a jump right across the part, wearing a
    stroke's clothes. Anchoring both to the same ANGLE about a common centre
    puts every level's start on one ray, so the two spirals finish facing each
    other and the join is a bead.
    """
    p = np.asarray(ring, float)
    if len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]
    if len(p) < 3:
        return None
    # consistent winding: counterclockwise
    area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1)
                        - np.roll(p[:, 0], -1) * p[:, 1])
    if area < 0:
        p = p[::-1]
    a = np.arctan2(p[:, 1] - centre[1], p[:, 0] - centre[0])
    da = np.abs(np.angle(np.exp(1j * (a - angle))))
    k = int(np.argmin(da))
    p = np.roll(p, -k, axis=0)
    q = np.vstack([p, p[:1]])
    d = np.linalg.norm(np.diff(q, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(d)])
    t = np.linspace(0.0, s[-1], n, endpoint=False)
    return np.column_stack([np.interp(t, s, q[:, 0]),
                            np.interp(t, s, q[:, 1])])


def spiral_from(region, w, spacing, side="out", n=None, angle=0.0,
                centre=None, exact_first=True, limit=None, inset=None):
    """Exact contour, then drift one bead per revolution. An OPEN curve.

    `side="out"` starts on the outer wall and spirals inward; `side="hole"`
    starts on a hole's wall and spirals outward (the offsets move a hole's ring
    away from the hole, so the same inward offsetting does both at once).

    Returns (curve, levels_used). The curve begins on the exact wall -- the
    first revolution is the offset contour itself with no drift, so the visible
    surface is never interpolated -- and ends wherever the offsets ran out or
    `limit` levels were used.
    """
    cs = contours(region, w, spacing, inset=inset)
    if not cs:
        return None, 0
    if centre is None:
        # the CENTROID, not representative_point(): on an annulus the latter
        # is merely some point inside the ring, so aligning angles about it put
        # every level's start on a different ray and the two spirals finished
        # 24.5 mm apart instead of a bead.
        c = region.centroid
        centre = (c.x, c.y)
    centre = np.asarray(centre, float)

    # STOP WHERE THE OFFSETS STOP NESTING. A spiral is a blend from one level
    # to the next, and that is only a spiral while the next level is the same
    # ring moved over by a bead. Deeper in, the region fragments -- the coin's
    # annulus breaks into blobs -- and `_ring_of` dutifully returns the nearest
    # surviving scrap, so the blend sweeps clean across the part. Measured: the
    # outer spiral finished at -153 degrees instead of 0, a 24.5 mm join, and
    # 46 crossings. Every one of those is this.
    #
    # The tell is cheap and local: the geometry splitting into several parts,
    # or the ring's perimeter collapsing. Stop there and let whatever is left
    # in the middle be filled as its own region, which is what the pocket
    # decomposition is for.
    rings = []
    near = None
    prev_len = None
    for g in cs:
        if g.geom_type != "Polygon":
            break
        r = _ring_of(g, side, near)
        if r is None:
            break
        ln = _perimeter(r)
        if prev_len is not None and ln < 0.55 * prev_len:
            break
        rings.append(r)
        prev_len = ln
        near = r[0] if near is None else near
    if limit is not None:
        rings = rings[:limit]
    if not rings:
        return None, 0

    if n is None:
        per = max(rings[0].shape[0], int(_perimeter(rings[0]) / 0.25))
        n = int(np.clip(per, 256, 6000))

    R = [resample_aligned(r, n, centre, angle) for r in rings]
    R = [r for r in R if r is not None]
    if not R:
        return None, 0

    out = []
    if exact_first:
        out.append(np.vstack([R[0], R[0][:1]]))     # the wall, exact and shut
    t = np.linspace(0.0, 1.0, n, endpoint=False)[:, None]
    for a, b in zip(R[:-1], R[1:]):
        out.append(a * (1.0 - t) + b * t)           # one revolution of drift
    if len(R) >= 1:
        out.append(R[-1][:1])
    return np.vstack(out), len(R)


def fill(region, w, spacing, depth=0, max_depth=8, angle=0.0, centre=None,
         min_area=None):
    """Spiral in from every boundary, then DO IT AGAIN on what is left.

    Ivy: *"Like make the middle shape and then do it again"* -- and, looking at
    the render, *"there's a huge gap. The straight lines and curves lines should
    blend into each other."*

    Both are the same fix. A single pass of spirals can only run while the
    offsets keep nesting; where the region pinches or fragments the spiral has
    to stop, and whatever it could not reach is left over in the middle. I had
    been patching that leftover as a special case -- gap-fill rings chained in
    at the join -- and it went straight to 2366 crossings and a 24.96 mm jump,
    because those rings are not a special case at all.

    They are a REGION. So hand them back to the same function. Each recursion
    sees a simpler shape than the one before, spirals it from its own
    boundaries, and passes its own leftovers down. It bottoms out when there is
    nothing bigger than a bead left.

    This is the pocket decomposition of Zhao et al.'s Connected Fermat Spirals,
    arrived at by recursion instead of by analysing the medial axis -- and it is
    a great deal less code, because the hard part (what do I do with an awkward
    middle?) is answered by "the same thing you did to the outside".

    Returns a list of open curves, outermost first. Consecutive curves are
    neighbours by construction, so the caller can walk them in order.
    """
    if min_area is None:
        min_area = w * spacing * 2.0
    if depth > max_depth or region.is_empty or region.area < min_area:
        return []
    if centre is None:
        c = region.centroid
        centre = (c.x, c.y)

    from shapely.geometry import LineString
    from shapely.ops import unary_union

    curves = []
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    # A LEFTOVER ABOUT ONE BEAD THICK IS NOT A REGION TO SPIRAL -- it is a
    # centreline. Offsetting it by half a bead shatters it into slivers, which
    # is literally what happened: the coin's medial ring came back as a
    # MultiPolygon at the very first level, the fragmentation guard fired, and
    # the recursion returned nothing. That one ring was the whole 39.4 mm^2
    # gap. One bead laid down its middle covers it exactly.
    thick = _thickness(region)
    if thick < w * 1.6:
        core = region.buffer(-max(0.02, thick * 0.5), join_style=2,
                             mitre_limit=4.0)
        out = []
        for q in ([core] if core.geom_type == "Polygon"
                  else getattr(core, "geoms", [])):
            if q.geom_type != "Polygon" or q.is_empty:
                continue
            r = np.asarray(q.exterior.coords, float)
            if len(r) >= 4:
                out.append(r)
            for h in q.interiors:
                hr = np.asarray(h.coords, float)
                if len(hr) >= 4:
                    out.append(hr)
        return out

    inset = w * 0.5
    out, _ = spiral_from(region, w, spacing, side="out", angle=angle,
                         centre=centre, inset=inset)
    if out is not None and len(out) > 2:
        curves.append(out)
    # one spiral per hole, each starting on that hole's exact wall
    holes = []
    g0 = region.buffer(-inset, join_style=2, mitre_limit=4.0)
    gs = ([g0] if g0.geom_type == "Polygon"
          else [q for q in getattr(g0, "geoms", []) if q.geom_type == "Polygon"])
    for q in gs:
        holes.extend(range(len(q.interiors)))
    if holes:
        hol, _ = spiral_from(region, w, spacing, side="hole", angle=angle,
                             centre=centre, inset=inset)
        if hol is not None and len(hol) > 2:
            curves.append(hol[::-1])          # runs middle -> hole wall

    if not curves:
        return []

    laid = unary_union([LineString(c).buffer(w * 0.5, cap_style=2,
                                             join_style=2) for c in curves])
    left = region.difference(laid)
    parts = [q for q in ([left] if left.geom_type == "Polygon"
                         else getattr(left, "geoms", []))
             if q.geom_type == "Polygon" and q.area > min_area]

    # AND DO IT AGAIN. The middle is just another shape.
    inner = []
    for q in parts:
        inner.extend(fill(q, w, spacing, depth + 1, max_depth, angle))

    if len(curves) == 2:                       # outer ... middle ... hole
        return [curves[0]] + inner + [curves[1]]
    return curves + inner


def _perimeter(ring):
    p = np.asarray(ring, float)
    return float(np.linalg.norm(np.diff(np.vstack([p, p[:1]]), axis=0),
                                axis=1).sum())


def _thickness(g):
    """Rough width of a region: twice its area over its perimeter."""
    try:
        p = g.length
    except Exception:
        return 0.0
    return 2.0 * g.area / p if p else 0.0


def stitch(curves, start=None):
    """Order the pieces and cut each closed one where it is reached.

    `fill` returns pieces in the order it found them, and the centreline rings
    it makes for one-bead leftovers come back as raw closed loops. Concatenated
    as-is that measured a 25.57 mm join and 69 crossings -- a set of correct
    rings assembled carelessly.

    Walking them nearest-first, and cutting each closed ring at the point
    closest to where the nozzle already is, makes every step the distance
    between neighbours instead of the distance between list indices. Closed
    rings are still traced ALL the way round, so nothing is broken.
    """
    pool = [np.asarray(c, float) for c in curves if len(np.asarray(c)) >= 2]
    if not pool:
        return []
    out, pos = [], start
    while pool:
        if pos is None:
            k, rev = 0, False
        else:
            k, rev, best = 0, False, float("inf")
            for t, c in enumerate(pool):
                closed = np.allclose(c[0], c[-1]) and len(c) > 3
                if closed:
                    d = float(np.min(np.linalg.norm(c - pos, axis=1)))
                    if d < best:
                        best, k, rev = d, t, False
                else:
                    for r in (False, True):
                        e = c[-1] if r else c[0]
                        d = float(np.hypot(*(e - pos)))
                        if d < best:
                            best, k, rev = d, t, r
        c = pool.pop(k)
        if np.allclose(c[0], c[-1]) and len(c) > 3:
            from .chain import cut_at
            c = cut_at(c, pos)
        elif rev:
            c = c[::-1]
        out.append(c)
        pos = c[-1]
    return out
