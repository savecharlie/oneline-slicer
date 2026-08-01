"""Gyroid infill.

Ported from OrcaSlicer, src/libslic3r/Fill/FillGyroid.{cpp,hpp} (AGPL-3.0; see
NOTICE).  Their optimised branch is a marching-squares extraction of the
iso-zero contour of the standard gyroid implicit surface, and their own comment
says why they prefer it to the analytical asin wave generator: it gives smoother
transitions between the vertical and horizontal regimes.

    F(x,y,z) = sin(fx x) cos(fy y) + sin(fy y) cos(fz z) + sin(fz z) cos(fx x)

with fx = fy = 2*pi/period, and fz = omega * that.

REWRITTEN on top of `base.Fill` (Phase 1).  The first cut of this file guessed
at two constants rather than reading them, and both guesses were wrong:

  * period.  I had `2 * spacing / density`.  Orca's is
    `2*pi * spacing / (2.44 * density)` -- so 2.575, not 2.0, and the 2.44 is
    not arbitrary: it is the ratio of gyroid's line length per unit area to
    rectilinear's, which is what makes a requested density mean the same mass
    whichever pattern is chosen.  My periods were ~22% tight.
  * the minimum bit length.  I dropped anything shorter than a quarter period;
    Orca drops below `0.8 * spacing` and says why -- longer than that and you
    start deleting the short infill lines that tie thin walls together.

Also missing: `CorrectionAngle = -45 degrees`, applied on top of the layer
direction, which is what puts gyroid on the diagonal where it prints fastest.

We take the contour and hand it to the ordinary chaining, so gyroid infill joins
the same single line as the walls rather than being a separate stage to travel
to.  That is the whole point of porting it rather than reimplementing it.
"""
import math

import numpy as np

from .base import Fill, align_to_grid, line_spacing

#: FillGyroid::DensityAdjust -- gyroid line length per unit area vs rectilinear
DENSITY_ADJUST = 2.44
#: FillGyroid::PatternTolerance, mm^-2
PATTERN_TOLERANCE = 0.2
#: FillGyroid::CorrectionAngle, degrees
CORRECTION_ANGLE = -45.0


def omega_factor(density_adjusted, spacing, layer_height):
    """Anisotropy of the gyroid along Z.  `compute_omega_factor`, verbatim.

    Orca's reasoning, kept because it is the interesting part: at low density
    the gyroid's vertical strands are long and slender, which is exactly the
    geometry that fails by column buckling.  Tightening fz shortens the
    effective column without touching fx or fy, so the line length per XY slice
    -- and therefore the mass -- is left alone.  Hence the inverse-square-root
    of density: the sparser it is, the more shortening it needs.
    """
    lh_ratio = (layer_height / spacing) if spacing > 0 else 0.5
    correction = 1.0 / math.sqrt(1.0 + lh_ratio)
    raw = math.sqrt(1.0 / max(density_adjusted, 0.1)) * correction
    return min(max(raw, 1.0), 2.0)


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


class FillGyroid(Fill):
    density_adjust = DENSITY_ADJUST
    #: FillGyroid reads `this->angle`, not the direction pair -- see base.Fill
    uses_infill_direction = False

    def __init__(self, spacing, layer_height=0.2, bbox=None, px=0.15,
                 optimized=True):
        super().__init__(spacing, layer_height, bbox)
        self.px = px
        self.optimized = optimized

    def fill(self, region, **kw):
        # CorrectionAngle rides on top of whatever direction the layer wanted.
        kw["angle"] = kw.get("angle", 0.0) + math.radians(CORRECTION_ANGLE)
        return super().fill(region, **kw)

    def _single(self, region, params):
        from skimage.measure import find_contours
        from shapely.geometry import LineString

        density_adj = max(params["density"] * self.density_adjust
                          / max(params["multiline"], 1), 1e-3)
        period = 2.0 * math.pi * self.spacing / density_adj
        omega = (omega_factor(density_adj, self.spacing, self.layer_height)
                 if self.optimized else 1.0)

        # Align the box to the pattern's own period so the phase depends on
        # absolute position -- that is what lets layer N land on layer N-1.
        minx, miny, maxx, maxy = region.bounds
        grid = 2.0 * math.pi * params["distance"]
        minx = align_to_grid(minx, grid)
        miny = align_to_grid(miny, grid)
        expand = 10.0 * self.spacing
        bounds = (minx - expand, miny - expand, maxx + expand, maxy + expand)

        tol = min(self.spacing / 2.0, PATTERN_TOLERANCE)
        px = min(self.px, max(tol, 0.05))

        F, xs, ys = field(bounds, params["z"], period, omega, px)
        minlength = 0.8 * self.spacing
        out = []
        for c in find_contours(F, 0.0):
            # find_contours returns (row, col) in index space
            pts = np.column_stack([xs[0] + c[:, 1] * px,
                                   ys[0] + c[:, 0] * px])
            if len(pts) < 3:
                continue
            line = LineString(pts).simplify(tol / 4.0)
            clipped = line.intersection(region)
            if clipped.is_empty:
                continue
            parts = ([clipped] if clipped.geom_type == "LineString"
                     else list(getattr(clipped, "geoms", [])))
            for p in parts:
                if p.geom_type != "LineString" or p.length < minlength:
                    continue
                out.append(np.asarray(p.coords, float))
        return out


def curves(region, z, period=None, omega=1.0, px=0.15, simplify=0.05,
           spacing=0.42, density=0.15, layer_height=0.2, layer_id=0):
    """Back-compatible entry point: gyroid polylines clipped to `region`."""
    f = FillGyroid(spacing, layer_height, px=px)
    return f.fill(region, density=density, z=z, layer_id=layer_id)


def period_for(density, spacing, multiline=1):
    """The real Orca period: 2*pi * spacing / (density * 2.44)."""
    d = max(float(density) * DENSITY_ADJUST / max(int(multiline), 1), 1e-3)
    return 2.0 * math.pi * float(spacing) / d
