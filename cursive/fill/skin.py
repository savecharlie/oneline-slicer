"""The skin, written in one stroke, diagonally, without lifting the pen.

Ivy, twice: *"design a pathfinder that goes diagonal from one corner to another
and doesn't stop even for the hole"*, and then *"you picked up the pencil.
Every layer between the infill and the last surface needs to be cursive."*

Both times I gave her half of it -- ordered lines with lifts between them -- and
both times the lifts were the visible defect. A pen-lift on a solid surface is a
pressure drop and a mark, so a perfectly ordered surface full of lifts is still
a marked surface. Order was never the point. Not stopping was.

This does both:

    diagonal      lines at 45 degrees, corner to corner. Longest runs, fewest
                  turns, and a grain that does not line up with the walls -- so
                  the eye reads texture rather than stripes ending at an edge.
    in order      consecutive lines are adjacent, so each bead lands against
                  its neighbour's warm edge (Orca's monotonic ordering).
    unbroken      between one line and the next the nozzle WALKS through the
                  material -- around a hole, along an edge -- rather than
                  lifting. `inside.route` guarantees the walk stays on
                  material or admits it cannot.

It applies to every solid layer, not only the visible one. The layers under the
skin are what the skin lies on; a mark in them is a bump in it.

The path breaks only where `inside.route` returns None -- which means the
region genuinely is in separate pieces, the same rule as everywhere else here.
"""
import math

import numpy as np

from .. import inside


def fill(region, w, spacing, angle=math.radians(45.0)):
    """Sweep the part of `region` wide enough to sweep; ring the rest.

    A diagonal sweep is the right instrument for a surface and the wrong one
    for a ribbon. Measured on the coupon: on a real 1,000 mm^2 skin the pen's
    walk between rows is 16-20% of the path -- the honest price of not lifting.
    On layer 3's genuine 98 mm^2 shell ring it was **95%**: 3,427 mm of walking
    to lay 182 mm of bead, because at 45 degrees each row crosses a thin ring
    in two slivers on opposite sides of the part, and the pen has to travel all
    the way round between them. Nothing was wrong with the walk. The sweep was
    wrong about the shape.

    Orca already knows this and does the same split
    (`detect_narrow_internal_solid_infill` -> `split_solid_surface` ->
    `ipConcentricInternal`, Fill.cpp): take the morphological OPENING of the
    region by one line spacing as the "core", sweep that, and fill what is left
    concentrically. The opening is exactly the set of points a sweep can reach
    with room to turn around.

    Concentric is not a consolation prize here -- it is the most cursive fill
    there is. A ring followed around itself is one closed loop: no rows, no
    connections, nothing to walk between. `chain` splices nested rings along a
    spanning tree, so a whole nest comes out as ONE polyline.

    The two halves are grown back into each other by half a spacing before the
    rings are struck, because they otherwise abut exactly and an exact abutment
    is a trench -- the same 0.06 mm lesson that `bead_spacing` exists for. Orca
    makes the same choice ("expand the normal infills to avoid gaps").

    Returns (path, width) pairs, because a bead laid in a 0.545 mm ribbon is
    not the same bead as the sweep next to it and the emitter has to be told
    so. `stroke` still returns bare paths -- it is tested in isolation and only
    ever lays one width.
    """
    from .. import path as P

    if region is None or region.is_empty:
        return []
    polys = ([region] if region.geom_type == "Polygon"
             else [g for g in getattr(region, "geoms", [])
                   if g.geom_type == "Polygon"])
    out = []
    for poly in polys:
        if poly.is_empty or poly.area < w * w:
            continue
        core = poly.buffer(-spacing).buffer(spacing).intersection(poly)
        if core.is_empty or core.area < w * w:
            out += _rings(poly, w, spacing, P)       # all ribbon
            continue
        out += [(p, w) for p in stroke(core, spacing, angle=angle)]
        narrow = poly.difference(core)
        if narrow.is_empty or narrow.area < w * w:
            continue
        # each ribbon separately: `chain` hops between rings along straight
        # chords, which is only inside material while the rings nest. Handed a
        # ring round the part AND a ring round the bore it would hop across the
        # bore -- the exact "extrudes through air" its own docstring warns of.
        grown = narrow.buffer(spacing * 0.5).intersection(poly)
        pieces = ([grown] if grown.geom_type == "Polygon"
                  else [g for g in getattr(grown, "geoms", [])
                        if g.geom_type == "Polygon"])
        for piece in pieces:
            if piece.is_empty or piece.area < w * w:
                continue
            out += _rings(piece, w, spacing, P)
    return out


def _rings(poly, w, spacing, P):
    """Concentric fill of one connected piece, as one polyline where it can be.

    Falls through to `_centreline` when the piece is thinner than one bead.
    `rings_of` starts its first contour half a WIDTH inside the boundary, so on
    a ribbon narrower than `w` it takes w/2 off each side, collapses, and
    returns nothing -- which is not "no fill needed", it is a hole in the
    shell. Measured on the coupon's layer 3: two ribbons of 75.0 and 23.3 mm^2,
    both a near-constant 0.545 mm across against a 0.60 mm bead, and `rings_of`
    gave 0 rings for both. Silence from a fill function has to mean "nothing
    was there", never "I could not".
    """
    rings = P.rings_of(poly, w, spacing=spacing)
    if not rings:
        return _centreline(poly, w)
    got = P.chain(rings, w)
    if got is None:
        return [(r, w) for _, r in rings]
    pts = got[0] if isinstance(got, tuple) else got
    return [(np.asarray(pts, float), w)] if len(pts) >= 2 else []


def _centreline(poly, w):
    """One bead down the middle of a ribbon too thin to hold two.

    How many beads and how wide is not a guess -- `beading.BeadingStrategy` is
    Orca's DistributedBeadingStrategy, ported and tested, and it answers a
    0.545 mm thickness against a 0.60 mm optimum with exactly one bead of
    0.545 centred at 0.2725 from the edge. That is the whole decision; this
    only has to lay the curve it names.

    The curve is the ribbon's outer boundary walked inward by that offset,
    which for an annulus is a single closed loop -- the most continuous fill
    there is, and the reason a thin shell ring is worth routing this way rather
    than sweeping it (a 45-degree sweep spent 95% of its path walking between
    slivers on opposite sides of the part).

    The width beading names travels WITH the curve, because it is not the width
    of anything else on the layer -- 0.545 against the 0.60 the solid block is
    extruding at is 11.3% of flow, and on a visible ledge that is a ridge.
    """
    from ..beading import BeadingStrategy

    t = 2.0 * poly.area / poly.length if poly.length else 0.0
    if t <= 0:
        return []
    bead = BeadingStrategy(optimal_width=w).compute(t)
    if not bead.bead_widths:
        return []
    out = []
    for d, bw in zip(bead.toolpath_locations, bead.bead_widths):
        try:
            curve = poly.exterior.offset_curve(-d)
        except Exception:
            continue
        for g in ([curve] if curve.geom_type == "LineString"
                  else list(getattr(curve, "geoms", []))):
            a = np.asarray(g.coords, float)
            if len(a) >= 2:
                out.append((a, float(bw)))
    return out


def stroke(region, spacing, angle=math.radians(45.0), min_piece=0.25):
    """Fill `region` with as few continuous strokes as its shape allows."""
    from shapely.geometry import LineString

    if region is None or region.is_empty:
        return []

    minx, miny, maxx, maxy = region.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    reach = math.hypot(maxx - minx, maxy - miny)
    c, s = math.cos(angle), math.sin(angle)

    # rows across the sweep direction, each split into pieces by the geometry
    rows = []
    n = int(reach / spacing) + 2
    for i in range(-n // 2, n // 2 + 1):
        off = i * spacing
        px, py = cx - s * off, cy + c * off
        clipped = LineString([(px - c * reach, py - s * reach),
                              (px + c * reach, py + s * reach)]).intersection(region)
        if clipped.is_empty:
            continue
        parts = ([clipped] if clipped.geom_type == "LineString"
                 else [g for g in getattr(clipped, "geoms", [])
                       if g.geom_type == "LineString"])
        pieces = [np.asarray(p.coords, float) for p in parts
                  if p.length > spacing * min_piece]
        if pieces:
            # along-row order, so a hole is passed rather than jumped over
            pieces.sort(key=lambda a: a[0][0] * c + a[0][1] * s)
            rows.append(pieces)
    if not rows:
        return []

    # walk them in serpentine order, connecting through the material
    nav = inside.Navmesh(region)
    strokes, path = [], None
    for r, pieces in enumerate(rows):
        # Enter each row at whichever END is nearer, rather than alternating by
        # row parity. Parity works while every row has the same shape, and
        # breaks the moment a diagonal row stops landing on the same pair of
        # edges -- across a rectangle at 45 degrees the rows start as corner
        # triangles, become full spans, then shrink, and at each change parity
        # picks the far end. Measured: connections of 0.51 mm at the start and
        # a 42.43 mm reach across the part later on.
        seq = list(pieces)
        if path is not None and seq:
            here = path[-1]
            if (np.hypot(*(seq[-1][-1] - here))
                    < np.hypot(*(seq[0][0] - here))):
                seq = [q[::-1] for q in reversed(seq)]
        for piece in seq:
            if path is None:
                path = piece
                continue
            if (np.hypot(*(piece[-1] - path[-1]))
                    < np.hypot(*(piece[0] - path[-1]))):
                piece = piece[::-1]
            link = nav.route(path[-1], piece[0])
            if link is None:
                # genuinely unreachable: the bead breaks where the object does
                strokes.append(path)
                path = piece
                continue
            path = (np.vstack([path, link, piece]) if len(link)
                    else np.vstack([path, piece]))
    if path is not None and len(path) >= 2:
        strokes.append(path)
    return strokes
