"""Which way to run the lines when the layer below is mostly air.

Ported from OrcaSlicer, src/libslic3r/BridgeDetector.cpp (AGPL-3.0; see NOTICE).

The first solid layer above sparse infill is a **bridge**. Underneath it is not
a surface, it is a lattice with gaps, and lines laid across those gaps in the
wrong direction have nothing to land on -- they sag, and every layer stacked on
top inherits the sag, all the way up to the face you can see. Ivy spotted this
on a printed coupon: *"the first layer after the infill it's just trying to
print across but that wont work. it needs to find short paths to bridge. Like a
spider closing the gap."*

That is precisely what `BridgeDetector::detect_angle` does, and the method is
almost blunt:

  1. take a set of candidate directions
  2. for each, cover the region with parallel lines at the line spacing
  3. clip them to the region
  4. count only the lines whose **both endpoints** land on anchor -- material
     that actually exists on the layer below
  5. keep the direction with the greatest total anchored length

No cleverness about the infill pattern, no geometry of the lattice. Just: which
way do most lines land with both feet on something solid.

**We can do this better than Orca can, and for once it is not a boast.** Their
anchor region is derived from the layer below's *surfaces*. We generated the
layer below's *toolpaths*, so we know where the plastic actually is, strand by
strand -- including the gaps inside sparse infill that a surface-based anchor
map has to approximate. `anchors_from_paths` uses that.
"""
import math

import numpy as np


def anchors_from_paths(paths, width):
    """The material a layer actually laid down, as a region.

    Buffering each toolpath by half its line width gives the real footprint of
    the plastic -- strands and all -- rather than the region it was clipped to.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    buf = []
    for p in paths:
        p = np.asarray(p, float)
        if len(p) < 2:
            continue
        buf.append(LineString(p).buffer(width / 2.0, resolution=4))
    if not buf:
        return None
    return unary_union(buf)


def candidate_angles(region, step=math.radians(5.0)):
    """Directions to try: a sweep, plus the region's own edge directions.

    `bridge_direction_candidates` tries the angles of the anchor edges, on the
    reasoning that a bridge usually wants to run square to whatever it is
    landing on. The sweep is here so a lattice with no dominant edge still gets
    a decent answer.
    """
    angles = set()
    n = max(int(math.pi / step), 1)
    for i in range(n):
        angles.add(round(i * math.pi / n, 6))
    try:
        ring = (region.exterior if region.geom_type == "Polygon"
                else max(region.geoms, key=lambda g: g.area).exterior)
        c = np.asarray(ring.coords, float)
        for a, b in zip(c[:-1], c[1:]):
            d = b - a
            if np.hypot(*d) > 1e-6:
                angles.add(round(math.atan2(d[1], d[0]) % math.pi, 6))
    except Exception:
        pass
    return sorted(angles)


def detect_angle(region, anchors, spacing, step=math.radians(5.0)):
    """Best bridging direction for `region` over `anchors`.

    Returns (angle_radians, worst_unsupported_span_mm, stats). The direction
    chosen is the one whose LONGEST unsupported span is shortest -- ties broken
    on the mean -- because a bridge fails at its worst span, not on average.
    """
    from shapely.geometry import LineString

    if region is None or region.is_empty or anchors is None or anchors.is_empty:
        return None, 0.0

    minx, miny, maxx, maxy = region.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    reach = math.hypot(maxx - minx, maxy - miny)

    best, best_gap, stats = None, None, {}
    for angle in candidate_angles(region, step):
        c, s = math.cos(angle), math.sin(angle)
        gaps = []
        k = int(reach / spacing) + 1
        for i in range(-k // 2, k // 2 + 1):
            off = i * spacing
            px, py = cx - s * off, cy + c * off
            a = (px - c * reach, py - s * reach)
            b = (px + c * reach, py + s * reach)
            clipped = LineString([a, b]).intersection(region)
            if clipped.is_empty:
                continue
            # THE UNSUPPORTED PART is the line minus the anchors. Counting
            # anchored ENDPOINTS was useless -- a clipped line always ends on
            # the region boundary, which is the wall, which is always
            # supported, so every angle scored 100%. What sags is the span in
            # the MIDDLE, and that is what has to be minimised. Ivy: "it needs
            # to find short paths to bridge."
            air = clipped.difference(anchors)
            if air.is_empty:
                continue
            for p in ([air] if air.geom_type == "LineString"
                      else list(getattr(air, "geoms", []))):
                if p.geom_type == "LineString" and p.length > 1e-9:
                    gaps.append(p.length)
        if not gaps:
            return angle, 0.0, dict(max_gap=0.0, mean_gap=0.0, n=0)
        g = np.array(gaps)
        # the worst single span decides whether it droops; the mean decides
        # how much of the surface is mediocre. Rank on the worst.
        score = (g.max(), g.mean())
        if best_gap is None or score < best_gap:
            best, best_gap = angle, score
            stats = dict(max_gap=float(g.max()), mean_gap=float(g.mean()),
                         n=len(g))
    if best is None:
        return None, 0.0, dict(max_gap=0.0, mean_gap=0.0, n=0)
    return best, stats["max_gap"], stats


def _pt(c):
    from shapely.geometry import Point
    return Point(c[0], c[1])
