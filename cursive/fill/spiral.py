"""One line, found rather than assembled.

Ivy, after a long evening of me connecting parallel rows together: *"what
happened to your thing that can draw it all in one line? it found the path for
the first layer just fine? Why are we printing in straight lines instead of
pathfinding?"*

That is the question the whole fill was getting wrong. The router only ever
CONNECTED geometry that something else generated -- and what it was handed was
parallel rows, Orca's model, with joins bolted on afterwards. A row-based fill
reverses direction at the end of every row, and a reversal is a dead stop no
matter how well connected it is. You cannot fix that downstream. The lines have
to stop being lines.

Ported from OrcaSlicer, src/libslic3r/Fill/FillPlanePath.cpp
(`generate_archimedean_chords`, AGPL-3.0; see NOTICE). Orca has shipped three
continuous space-filling fills the whole time -- Archimedean chords, Hilbert
curve, octagram spiral -- and I had been reading that source all day without
noticing them.

    r = a + b*theta

with `b` set so one full turn advances exactly one bead spacing, and theta
stepped by `2*acos(1 - resolution/r)` so no chord departs from the true spiral
by more than `resolution`. The turning is monotone: the direction comes round
gradually and never once reverses.

Orca's own FIXME on that function -- *"If used as a solid infill, there is a
gap left at the center"* -- is the same residue that contour-parallel leaves,
and it is handled the same way here rather than rediscovered.

A spiral is also the one fill that likes a hole: centred on the bore, the coin's
solid layers come out as a single line from the hole to the rim with nothing to
clip and nothing to reconnect.
"""
import math

import numpy as np


def chords(region, spacing, resolution=0.05, centre=None):
    """The Archimedean spiral over `region`, clipped, as a list of polylines.

    Returns the pieces in the order the spiral runs, so a caller joining
    consecutive pieces is joining neighbours on the same curve.
    """
    from shapely.geometry import LineString, Point

    if region is None or region.is_empty or spacing <= 0:
        return []

    cx, cy = _centre_of(region) if centre is None else centre
    minx, miny, maxx, maxy = region.bounds
    rmax = math.hypot(max(maxx - cx, cx - minx), max(maxy - cy, cy - miny)) + spacing

    # one turn per bead spacing
    b = spacing / (2.0 * math.pi)
    a = spacing * 0.5
    theta, r = 0.0, a
    pts = [(cx, cy)]
    while r < rmax:
        # Orca's step: bound the chord's departure from the true spiral
        step = 2.0 * math.acos(max(-1.0, min(1.0, 1.0 - resolution / max(r, 1e-6))))
        theta += max(step, 1e-3)
        r = a + b * theta
        pts.append((cx + r * math.cos(theta), cy + r * math.sin(theta)))
        if len(pts) > 400000:
            break
    if len(pts) < 2:
        return []

    clipped = LineString(pts).intersection(region)
    if clipped.is_empty:
        return []
    parts = ([clipped] if clipped.geom_type == "LineString"
             else [g for g in getattr(clipped, "geoms", [])
                   if g.geom_type == "LineString"])
    # KEEP THE ORDER THE SPIRAL ARRIVED IN.
    #
    # This used to sort the arcs by the radius they start at, which scrambles
    # them out of spiral order: an arc that ends on the rim gets joined to one
    # starting near the centre, and the link runs radially straight across
    # everything already laid. Ivy, watching it print: "it's drawing lines from
    # the edge to the center so it's continuous but that makes a speed bump. if
    # we need chords and we're on the outer edge we need to start them on the
    # outer edge."
    #
    # Clipping a LineString yields its pieces in order ALONG the line, so
    # consecutive arcs are already neighbours on the same spiral, separated
    # only by the gap where it stepped outside. Left alone, every join is short
    # and stays at the edge where the curve broke.
    return [np.asarray(g.coords, float)
            for g in parts if g.length > spacing * 0.25]


def _centre_of(region):
    """Spiral about a HOLE when there is one, otherwise the centroid.

    A spiral wants an origin, and the best origin in a region with a hole is
    the hole: the spiral then starts at the bore's edge and unwinds outward, so
    the clip never cuts it and there is nothing to reconnect. Centred anywhere
    else, the bore chops the spiral into arcs and every arc-to-arc join is a
    place the bead can stop.
    """
    try:
        polys = ([region] if region.geom_type == "Polygon"
                 else list(getattr(region, "geoms", [])))
        best = None
        for p in polys:
            for ring in p.interiors:
                from shapely.geometry import Polygon
                h = Polygon(ring)
                if best is None or h.area > best.area:
                    best = h
        if best is not None:
            c = best.centroid
            return float(c.x), float(c.y)
    except Exception:
        pass
    c = region.centroid
    return float(c.x), float(c.y)
