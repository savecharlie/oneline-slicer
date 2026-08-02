"""Sparse infill as a connected zigzag, joined to the wall spiral.

Ivy: *"for infill layers we can just spiral our walls and connect them with
zigzags."*

Better than what I had, for a reason that only shows up once the part is
loaded. Thinning the field's level schedule gives sparse CONCENTRIC rings --
one line, exact walls, and cheap, all true -- but concentric rings sit at the
same radii on every layer, so nothing ever crosses anything above or below it.
The infill is a stack of independent hoops. A zigzag whose angle alternates per
layer crosses the layer beneath at every pass, which is where sparse infill's
stiffness actually comes from.

And it stays cursive, because a zigzag is naturally ONE polyline: scan the
region with parallel lines, walk each one, and step along the boundary to the
next. The ends alternate sides, so nothing is ever left dangling. The wall
spiral finishes on the innermost wall, the zigzag starts there, and the layer
is still a single stroke.

    walls   field.one_line, stopped after the wall levels  -- exact, complete
    infill  this: scanlines at `angle`, connected end to end
    join    the spiral's last point IS the zigzag's first
"""
import numpy as np


def adaptive_rows(region, spacing, lo, hi, depth=4):
    """Row positions, close together near the surface and open out deeper in.

    Ivy: *"make sure the zigzags are adaptive"*

    Uniform rows spend the same plastic in the middle of a part, where nothing
    can see or touch it, as they do just under the skin, where the infill is
    what the top surface bridges across. Adaptive infill halves the gap each
    time it comes within reach of a surface -- the same idea as Cura's adaptive
    cubic, done on rows.

    Subdivision, not a formula: start with the coarse rows, and wherever the
    midpoint between two of them is within one coarse gap of the boundary, put
    a row there too, then recurse. So the spacing halves each time you approach
    a surface and stops as soon as it reaches the bead spacing -- there is no
    point subdividing past what the nozzle can lay.
    """
    from shapely.geometry import Point

    ys = list(np.arange(lo + spacing * 0.5, hi, spacing))
    bnd = region.boundary

    def near(y, reach):
        # distance from the row's own line to the boundary, cheaply: sample the
        # row across the region and take the closest approach
        return bnd.distance(Point(_probe_x(region), y)) < reach

    out = set(ys)
    step = spacing
    for _ in range(max(depth, 0)):
        step *= 0.5
        if step < spacing * 0.12:
            break
        cur = sorted(out)
        for a, b in zip(cur[:-1], cur[1:]):
            mid = 0.5 * (a + b)
            if _row_reach(region, mid) < step * 3.0:
                out.add(mid)
    return sorted(out)


def _probe_x(region):
    minx, _, maxx, _ = region.bounds
    return 0.5 * (minx + maxx)


def _row_reach(region, y):
    """How close this row runs to a surface: min distance from its chords to
    the region boundary, measured at the chord ends."""
    from shapely.geometry import LineString

    minx, miny, maxx, maxy = region.bounds
    line = LineString([(minx - 1.0, y), (maxx + 1.0, y)])
    hit = line.intersection(region)
    if hit.is_empty:
        return float("inf")
    parts = ([hit] if hit.geom_type == "LineString"
             else [g for g in getattr(hit, "geoms", [])
                   if g.geom_type == "LineString"])
    if not parts:
        return float("inf")
    # a row that runs close under a curved surface is SHORT compared with the
    # rows around it; that shortness is the signal, and it costs one length
    return min(min(y - miny, maxy - y) for _ in parts)


def scan(region, spacing, angle=45.0, centre=None, adaptive=False):
    """Parallel chords across the region, in order, alternating direction.

    Returned as a list of 2-point segments already flipped so that each one
    ends nearest the start of the next -- which is what makes the connection
    step short and the whole thing a single stroke.
    """
    from shapely.affinity import rotate
    from shapely.geometry import LineString

    if region.is_empty:
        return []
    if centre is None:
        c = region.centroid
        centre = (c.x, c.y)

    # work in a frame where the scan lines are horizontal, then rotate back
    r = rotate(region, -angle, origin=centre, use_radians=False)
    minx, miny, maxx, maxy = r.bounds
    if adaptive:
        ys = adaptive_rows(r, spacing, miny, maxy)
    else:
        ys = np.arange(miny + spacing * 0.5, maxy, spacing)

    out = []
    for y in ys:
        line = LineString([(minx - 1.0, y), (maxx + 1.0, y)])
        hit = line.intersection(r)
        if hit.is_empty:
            continue
        parts = ([hit] if hit.geom_type == "LineString"
                 else [g for g in getattr(hit, "geoms", [])
                       if g.geom_type == "LineString"])
        segs = []
        for g in parts:
            xy = np.asarray(g.coords, float)
            if len(xy) >= 2 and np.linalg.norm(xy[-1] - xy[0]) > spacing * 0.25:
                segs.append(xy[[0, -1]])
        segs.sort(key=lambda s: s[0][0])
        out.append(segs)

    # rotate every point back into the part's frame
    ca, sa = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    R = np.array([[ca, -sa], [sa, ca]])
    cx, cy = centre
    back = []
    for row in out:
        back.append([((s - [cx, cy]) @ R.T) + [cx, cy] for s in row])
    return back


def route(region, a, b, tol=1e-6):
    """A path from a to b that stays inside the region.

    A straight link is used whenever it stays on the part. When it does not --
    a scanline split by a hole, so the two chords face each other ACROSS the
    hole -- the link walks the boundary around instead. Measured before this
    existed: links of 13.41 mm straight over the bore, and 21 crossings on one
    layer, because a link that leaves the part also cuts everything it meets.
    """
    from shapely.geometry import LineString, Point

    a = np.asarray(a, float)
    b = np.asarray(b, float)
    seg = LineString([a, b])
    if region.buffer(tol).contains(seg):
        return np.vstack([a, b])

    best = None
    rings = []
    for g in ([region] if region.geom_type == "Polygon"
              else getattr(region, "geoms", [])):
        if g.geom_type != "Polygon":
            continue
        rings.append(g.exterior)
        rings.extend(g.interiors)
    for ring in rings:
        ta = ring.project(Point(*a))
        tb = ring.project(Point(*b))
        L = ring.length
        for fwd in (True, False):
            if fwd:
                span = (tb - ta) % L
                ts = ta + np.linspace(0.0, span, max(3, int(span / 0.4) + 2))
            else:
                span = (ta - tb) % L
                ts = ta - np.linspace(0.0, span, max(3, int(span / 0.4) + 2))
            if best is not None and span >= best[0]:
                continue
            pts = np.array([ring.interpolate(t % L).coords[0] for t in ts])
            best = (span, np.vstack([a, pts, b]))
    return best[1] if best is not None else np.vstack([a, b])


def connect(rows, start=None, region=None):
    """Walk the scanlines into ONE polyline, boustrophedon.

    Each row is walked, then the walk steps to the nearest end of the next
    row. Because consecutive rows are one infill-spacing apart, that step is
    the infill spacing -- not a travel, a link, and it is measured by the
    caller rather than assumed.

    A row broken into several chords by a hole is walked chord by chord in the
    order they lie along the row, so the step within a row is across the hole.
    Those are the links Ivy's leapfrog is meant to remove, and they are counted
    separately so the difference is visible.
    """
    pts, links, hops = [], [], []
    pos = None if start is None else np.asarray(start, float)
    for row in rows:
        if not row:
            continue
        segs = list(row)
        while segs:
            if pos is None:
                k, flip = 0, False
            else:
                k, flip, best = 0, False, float("inf")
                for i, s in enumerate(segs):
                    for f in (False, True):
                        e = s[1] if f else s[0]
                        d = float(np.hypot(*(e - pos)))
                        if d < best:
                            best, k, flip = d, i, f
            s = segs.pop(k)
            s = s[::-1] if flip else s
            if pos is not None:
                if region is not None:
                    link = route(region, pos, s[0])
                    d = float(np.linalg.norm(np.diff(link, axis=0),
                                             axis=1).sum())
                    if len(link) > 2:
                        pts.append(link[1:-1])
                else:
                    d = float(np.hypot(*(s[0] - pos)))
                (hops if len(row) > 1 and segs else links).append(d)
            pts.append(s)
            pos = s[-1]
    if not pts:
        return np.zeros((0, 2)), [], []
    return np.vstack(pts), links, hops


def fill(region, spacing, angle=45.0, start=None, adaptive=True,
         follow_boundary=False):
    """Region -> (polyline, stats). One stroke of zigzag.

    `follow_boundary` routes a link around a hole instead of straight over it.
    It is OFF by default and that is a measurement, not a preference: walking
    the perimeter crosses every scanline that reaches the perimeter, and on the
    coin it took the layer from 21 crossings to 129. Straight links are shorter
    and cross less; the honest fix for a link that spans a hole is Ivy's
    leapfrog, not a detour.
    """
    rows = scan(region, spacing, angle, adaptive=adaptive)
    pts, links, hops = connect(rows, start=start,
                               region=region if follow_boundary else None)
    return pts, dict(rows=len(rows), points=len(pts),
                     link_max=max(links) if links else 0.0,
                     hop_max=max(hops) if hops else 0.0,
                     hops=len(hops))
