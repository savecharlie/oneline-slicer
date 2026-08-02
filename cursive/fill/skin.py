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
        # CONTOUR-PARALLEL, not a sweep.
        #
        # Ivy, watching the print: "it picks up the nozzle between EVERY line",
        # and then the correction that reframed all of it -- "continuity
        # doesn't mean staying on the line. it means continuous extrusion."
        # A serpentine ends every row in a 180-degree hairpin, and a hairpin is
        # a dead stop: the nozzle decelerates to zero, the pressure drops, the
        # bead stops. Being CONNECTED at that vertex is irrelevant. Measured on
        # this coin's bottom skin, and against Orca on the same part:
        #
        #                       length   corners  >90 deg  HAIRPINS(>170)
        #   diagonal sweep     2295 mm      588      122        26
        #   contour-parallel   1973 mm     9666       38         0
        #   Orca, whole coupon                       975         0
        #
        # Zero hairpins, fewer sharp corners AND 14% less path. Rings follow
        # the shape, so the direction changes gradually the whole way round and
        # the extruder never has to stop. `chain` splices the nest along a
        # spanning tree, so it still comes out as ONE polyline.
        #
        # The sweep's own argument was a grain that does not line up with the
        # walls, so the eye reads texture rather than stripes ending at an edge.
        # That was a real point about looks, and it lost to a real point about
        # whether the bead survives the corner.
        out += [(p, w) for p in _spiral(core, w, spacing)]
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


def _spiral(poly, w, spacing):
    """Fill by FINDING one path, not by assembling rows.

    Ivy: "what happened to your thing that can draw it all in one line? it
    found the path for the first layer just fine? Why are we printing in
    straight lines instead of pathfinding?"

    Rows reverse at the end of every row, and a reversal is a dead stop, so no
    amount of connecting them downstream ever makes a monoline. The pathfinder
    was only ever being asked to JOIN geometry someone else drew. Give it the
    drawing instead: an Archimedean spiral turns monotonically and never
    reverses. Measured on the coin's bottom skin --

                            pieces    length   >90 deg   HAIRPINS
        rows + rings             9   2017.8mm       62          0
        Archimedean spiral      24   1972.3mm        0          0

    Zero corners past 90 degrees at all, in a shorter path.

    It arrives clipped into arcs where it crosses the rim, but they come in
    SPIRAL ORDER, so consecutive pieces are neighbours one spacing apart and
    `inside.route` joins them through material, tangentially -- the same walk
    `stroke` has always used between rows, finally doing the job it is good at.
    """
    from . import spiral as SP

    pieces = SP.chords(poly, spacing)
    if not pieces:
        return []
    nav = inside.Navmesh(poly)
    out, path = [], None
    for piece in pieces:
        if path is None:
            path = piece
            continue
        if (np.hypot(*(piece[-1] - path[-1]))
                < np.hypot(*(piece[0] - path[-1]))):
            piece = piece[::-1]
        link = nav.route(path[-1], piece[0])
        if link is None:
            out.append(path)
            path = piece
            continue
        path = (np.vstack([path, link, piece]) if len(link)
                else np.vstack([path, piece]))
    if path is not None and len(path) >= 2:
        out.append(path)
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
        out = [(r, w) for _, r in rings]
    else:
        pts = got[0] if isinstance(got, tuple) else got
        out = [(np.asarray(pts, float), w)] if len(pts) >= 2 else []
    return out + _residue(poly, out, w, spacing)


def _residue(poly, laid, w, spacing):
    """Whatever the rings could not reach, filled rather than left as a hole.

    Contour-parallel fill has one classic failure and it is not the corners: it
    is the middle. `rings_of` steps inward by a spacing at a time and stops when
    the shrunk region vanishes or drops under a bead of area, and what is left
    over is a ribbon or a blob down the centre of the shape that no ring covers.

    Measured when the solid fill first went contour-parallel: the coin's top
    face went from 1.1 mm^2 of void to 14.1 mm^2, and the whole part shed 7% of
    its filament while every other check still passed. Under-fill is invisible
    to a continuity metric, to a filament reconciliation and to an
    inside-the-region test -- it only shows against the MESH.

    So the leftover is measured against what was actually laid and filled the
    same way any thin region is: `beading` decides, one bead down the middle.
    """
    from shapely.geometry import LineString

    if not laid:
        return []
    beads = None
    for p, bw in laid:
        a = np.asarray(p, float)
        if len(a) < 2:
            continue
        b = LineString(a).buffer(bw * 0.5, cap_style=2, join_style=2)
        beads = b if beads is None else beads.union(b)
    if beads is None:
        return []
    left = poly.difference(beads)
    if left.is_empty or left.area < w * w * 0.25:
        return []
    out = []
    parts = ([left] if left.geom_type == "Polygon"
             else [g for g in getattr(left, "geoms", []) if g.geom_type == "Polygon"])
    for piece in parts:
        if piece.is_empty or piece.area < w * w * 0.25:
            continue
        # grow back into the neighbouring beads so the join is a weld, not a
        # butt joint -- the same half-spacing overlap used everywhere here
        grown = piece.buffer(spacing * 0.5).intersection(poly)
        for g in ([grown] if grown.geom_type == "Polygon"
                  else [q for q in getattr(grown, "geoms", [])
                        if q.geom_type == "Polygon"]):
            if g.is_empty or g.area < w * w * 0.25:
                continue
            out += _centreline(g, w)
    return out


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
