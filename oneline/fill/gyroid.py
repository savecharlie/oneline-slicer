"""Gyroid infill.

Ported from OrcaSlicer, src/libslic3r/Fill/FillGyroid.cpp (AGPL-3.0; see NOTICE).
Their optimised branch is a marching-squares extraction of the iso-zero contour
of the standard gyroid implicit surface, and their own comment says why they
prefer it to the analytical asin wave generator: it gives smoother transitions
between the vertical and horizontal regimes.

    F(x,y,z) = sin(fx x) cos(fy y) + sin(fy y) cos(fz z) + sin(fz z) cos(fx x)

with fx = fy = 2*pi/period, and fz = omega * that. Orca's note on omega, kept
because it is the interesting part: setting fz anisotropically tightens the wave
along the layer-stacking axis, which shortens the effective vertical strand and
improves column-buckling resistance under Z compression.

We take the contour and hand it to the ordinary chaining, so gyroid infill joins
the same single line as the walls rather than being a separate stage to travel
to. That is the whole point of porting it rather than reimplementing it.
"""
import numpy as np


def field(bounds, z, period, omega=1.0, px=0.15):
    """The gyroid scalar field sampled over `bounds` at height z."""
    minx, miny, maxx, maxy = bounds
    baseline = 2.0 * np.pi / max(period, 1e-3)
    fx = fy = baseline
    fz = omega * baseline
    xs = np.arange(minx, maxx + px, px)
    ys = np.arange(miny, maxy + px, px)
    X, Y = np.meshgrid(xs, ys)
    a, b, c = fx * X, fy * Y, fz * z
    F = np.sin(a) * np.cos(b) + np.sin(b) * np.cos(c) + np.sin(c) * np.cos(a)
    return F, xs, ys


def curves(region, z, period, omega=1.0, px=0.15, simplify=0.05):
    """Gyroid polylines clipped to `region`, as a list of Nx2 arrays."""
    from skimage.measure import find_contours
    from shapely.geometry import LineString

    F, xs, ys = field(region.bounds, z, period, omega, px)
    out = []
    for c in find_contours(F, 0.0):
        # find_contours returns (row, col) in index space
        pts = np.column_stack([xs[0] + c[:, 1] * px, ys[0] + c[:, 0] * px])
        if len(pts) < 3:
            continue
        line = LineString(pts).simplify(simplify)
        clipped = line.intersection(region)
        if clipped.is_empty:
            continue
        parts = ([clipped] if clipped.geom_type == "LineString"
                 else list(getattr(clipped, "geoms", [])))
        for p in parts:
            if p.geom_type != "LineString" or p.length < period * 0.25:
                continue
            out.append(np.asarray(p.coords, float))
    return out


def period_for(density, spacing):
    """Gyroid period that yields roughly `density` at this line spacing.

    A gyroid layer contributes about two strand-crossings per period, so the
    line-to-line distance is period/2; solving for the density Orca reports
    gives period = 2 * spacing / density.
    """
    density = min(max(float(density), 0.01), 1.0)
    return max(2.0 * spacing / density, spacing)
