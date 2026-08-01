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
