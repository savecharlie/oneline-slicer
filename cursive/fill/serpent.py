"""One unbroken stroke across a surface, obstacles and all.

Ivy, looking at a printed top face: *"cursive creates quality. Picking up the
pencil on the top for instance creates visible boundaries between where it was
picked up. Design a pathfinder that goes diagonal from one corner to another and
doesn't stop even for the hole."*

That inverts what I had been assuming. I treated continuity as a cost paid FOR
quality -- accept some lifts, get the order right, monotonic wins. But a lift on
the visible face IS the defect. Every restart is a pressure drop and leaves a
mark, so a perfectly ordered surface full of lifts is still a marked surface.
The order was never the point; the not-stopping was.

So this fills a region with a single stroke:

    lines at a fixed angle, corner to corner
    where a line is CUT by a hole, walk around the hole's rim to the far piece
    at the end of each line, turn onto the next along the outer rim
    never lift

The rim walks are the trick. A hole splits a line into two pieces, and the
obvious move is to lift over it -- which is exactly the mark we are trying to
remove. Instead the stroke follows the hole's edge round to where the line
resumes. That plastic is not waste: it lands on the hole's own perimeter, which
has to be printed anyway.

The angle is fixed and diagonal by default. Diagonal because a stroke running
corner to corner crosses the part's longest dimension, so it needs the fewest
turns; and because a 45-degree grain does not line up with the walls, so the
eye reads it as texture rather than as stripes ending at an edge.
"""
import math

import numpy as np


def _ring_walk(ring, a, b, step=0.4, the_long_way=False):
    """Points along `ring` from the point nearest a to the point nearest b."""
    from shapely.geometry import Point

    ta, tb = ring.project(Point(*a)), ring.project(Point(*b))
    L = ring.length
    fwd = (tb - ta) % L
    bwd = (ta - tb) % L
    if (fwd <= bwd) != the_long_way:
        n = max(int(fwd / step) + 2, 2)
        ts = [(ta + fwd * i / (n - 1)) % L for i in range(n)]
    else:
        n = max(int(bwd / step) + 2, 2)
        ts = [(ta - bwd * i / (n - 1)) % L for i in range(n)]
    return np.array([ring.interpolate(t).coords[0] for t in ts], float)


def _rings_of(region):
    """Outer boundary first, then every hole."""
    polys = (region.geoms if region.geom_type == "MultiPolygon" else [region])
    poly = max(polys, key=lambda g: g.area)
    return poly.exterior, list(poly.interiors)


def stroke(region, spacing, angle=math.radians(45.0), step=0.4):
    """Fill `region` with ONE continuous polyline. Returns a list (usually 1).

    Falls back to more than one stroke only when the region is genuinely in
    disconnected pieces -- the same rule as everywhere else in Cursive: the
    line breaks only where the object does.
    """
    from shapely.geometry import LineString

    if region is None or region.is_empty:
        return []

    outer, holes = _rings_of(region)
    minx, miny, maxx, maxy = region.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    reach = math.hypot(maxx - minx, maxy - miny)
    c, s = math.cos(angle), math.sin(angle)

    # the parallel lines, ordered across the sweep direction
    rows = []
    n = int(reach / spacing) + 2
    for i in range(-n // 2, n // 2 + 1):
        off = i * spacing
        px, py = cx - s * off, cy + c * off
        ln = LineString([(px - c * reach, py - s * reach),
                         (px + c * reach, py + s * reach)])
        clipped = ln.intersection(region)
        if clipped.is_empty:
            continue
        parts = ([clipped] if clipped.geom_type == "LineString"
                 else [g for g in getattr(clipped, "geoms", [])
                       if g.geom_type == "LineString"])
        pieces = [np.asarray(p.coords, float) for p in parts
                  if p.length > spacing * 0.25]
        if pieces:
            # order the pieces along the line so a hole is crossed in sequence
            pieces.sort(key=lambda a: (a[0][0] * c + a[0][1] * s))
            rows.append(pieces)

    if not rows:
        return []

    # walk it
    strokes = []
    path = None
    last = None
    for r, pieces in enumerate(rows):
        # alternate direction each row -- that is the serpentine
        seq = pieces if r % 2 == 0 else [p[::-1] for p in reversed(pieces)]
        for k, piece in enumerate(seq):
            if path is None:
                path = piece
                last = piece[-1]
                continue
            link = _bridge(region, outer, holes, last, piece[0], step)
            if link is None:
                from shapely.geometry import LineString as _L
                if not region.covers(_L([last, piece[0]])):
                    # genuinely unreachable without leaving the material --
                    # start a new stroke rather than draw through air
                    strokes.append(path)
                    path, last = piece, piece[-1]
                    continue
                path = np.vstack([path, piece])
            else:
                path = np.vstack([path, link, piece])
            last = piece[-1]
    if path is not None and len(path) >= 2:
        strokes.append(path)
    return strokes


def _bridge(region, outer, holes, a, b, step, pad=0.05):
    """Get from a to b WITHOUT leaving the material. Never returns a jump.

    Straight if the straight line stays inside. Otherwise a visibility graph
    over the region's own corners: the shortest route inside a polygon always
    bends at its vertices, so the corners plus the two endpoints, joined
    wherever the segment stays inside, contains the answer exactly. Dijkstra
    picks it out.

    The first version tried to guess which rim to follow and fell back to a
    straight vstack when it could not decide. That is a LIFT wearing a
    connector's clothes -- it produced a single 40.8 mm jump and 263 mm of path
    outside the part. A bridge that cannot find a route must say so, not
    quietly teleport.
    """
    import networkx as nx
    from shapely.geometry import LineString, Point

    direct = LineString([a, b])
    if region.covers(direct):
        return None

    inner = region.buffer(-pad)
    if inner.is_empty:
        inner = region
    polys = (inner.geoms if inner.geom_type == "MultiPolygon" else [inner])

    nodes = [tuple(a), tuple(b)]
    for poly in polys:
        for ring in [poly.exterior] + list(poly.interiors):
            nodes.extend(tuple(c) for c in ring.coords[:-1])

    G = nx.Graph()
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            seg = LineString([nodes[i], nodes[j]])
            if region.covers(seg):
                G.add_edge(i, j, weight=seg.length)
    try:
        idx = nx.shortest_path(G, 0, 1, weight="weight")
    except Exception:
        return None
    if len(idx) <= 2:
        return None
    pts = [nodes[k] for k in idx[1:-1]]
    return np.asarray(pts, float)
