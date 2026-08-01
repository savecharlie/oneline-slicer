"""Solid surface fill: straight parallel lines, alternating per layer.

Top and bottom skins want straight lines. Not concentric rings -- nested
offsets cover the area but leave a void wherever they collide at varying
thickness, which would make Arachne a hard dependency just to get a clean top.
Ivy called that: we do not need concentric fill.

And not the pattern-at-100% either, which was the obvious next idea and does
not work. Adaptive cubic's density lives in its OCTREE, built once for the
whole object; passing `density=1.0` at fill time changes nothing because the
lattice is already fixed. Measured: a "solid" layer came out at 10% coverage,
exactly the sparse value.

So: the simple case, written directly. This is NOT the `FillRectilinear.cpp`
port that Phase 3 dropped -- those 3,981 lines are the segment/intersection
machinery serving grid, triangles, stars, cubic and the monotonic orderings.
A single set of parallel lines clipped to a region is forty lines, and it is
all a skin needs.

Two things kept from `FillBase`, because they are not optional:

  * the spacing is adjusted so a whole number of lines spans the surface
    (`adjust_solid_spacing`), otherwise every skin leaves a sliver at the far
    wall that then needs gap-fill;
  * the direction alternates 0/90 per layer, so consecutive skins cross.
"""
import math

import numpy as np

from .base import Fill, adjust_solid_spacing, extended_bounding_box


class FillSolid(Fill):
    """Parallel lines at one line width, clipped to the surface."""

    density_adjust = 1.0
    uses_infill_direction = True          # skins DO alternate, unlike gyroid

    def _single(self, region, params):
        from shapely.geometry import LineString

        minx, miny, maxx, maxy = extended_bounding_box(region.bounds)
        width = maxx - minx
        if width <= 0:
            return []

        spacing = params["distance"]
        if params.get("solid"):
            spacing = adjust_solid_spacing(width, spacing)

        out = []
        n = int(width / spacing) + 2
        for k in range(n):
            x = minx + k * spacing
            clipped = LineString([(x, miny), (x, maxy)]).intersection(region)
            if clipped.is_empty:
                continue
            parts = ([clipped] if clipped.geom_type == "LineString"
                     else list(getattr(clipped, "geoms", [])))
            for p in parts:
                if p.geom_type != "LineString" or p.length < spacing * 0.5:
                    continue
                out.append(np.asarray(p.coords, float))
        return out
