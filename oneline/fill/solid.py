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

        # Collect the lines column by column, keeping them in x order.
        cols = []
        n = int(width / spacing) + 2
        for k in range(n):
            x = minx + k * spacing
            clipped = LineString([(x, miny), (x, maxy)]).intersection(region)
            if clipped.is_empty:
                continue
            parts = ([clipped] if clipped.geom_type == "LineString"
                     else list(getattr(clipped, "geoms", [])))
            segs = [np.asarray(p.coords, float) for p in parts
                    if p.geom_type == "LineString" and p.length >= spacing * 0.5]
            if segs:
                cols.append(segs)
        return self._serpentine(cols, region, spacing)

    def _serpentine(self, cols, region, spacing):
        """Join the lines into strips laid strictly in order, alternating.

        This is the ORDERING half of Orca's monotonic top surface, and the
        ordering is the whole of it. Their traversal sets
        `going_up = it->is_low()` and walks left to right -- so the path zig-zags
        up one line and down the next while the LINES are laid in strict
        adjacency order. Direction alternates; order does not.

        That is why our first top skins came out rough. Handing the router a bag
        of independent lines let the Euler circuit lay them in whatever order
        suited the walk, so each new line landed against plastic that had cooled
        minutes earlier and the overlap direction was arbitrary. Same geometry,
        same material, visibly worse surface.

        A break in the strip is not a failure -- Orca splits into separate
        monotonic regions for exactly the same reason, when a line's neighbour
        is not a single clean overlap. We break when the hop to the next line
        would leave the region.

        Bonus, and it is not small: a strip has TWO loose ends instead of two
        per line, so anchoring has almost nothing left to pair.
        """
        from shapely.geometry import LineString

        out, strip, last_end = [], None, None
        for segs in cols:
            # within a column take the piece nearest the running end
            if last_end is not None and len(segs) > 1:
                segs = sorted(segs, key=lambda a: min(
                    float(np.hypot(*(a[0] - last_end))),
                    float(np.hypot(*(a[-1] - last_end)))))
            seg = segs[0]
            if last_end is not None:
                # enter this line at whichever end is closer -- that is the
                # alternation, and it falls out rather than being imposed
                if (np.hypot(*(seg[-1] - last_end))
                        < np.hypot(*(seg[0] - last_end))):
                    seg = seg[::-1]
                hop = LineString([last_end, seg[0]])
                if hop.length <= spacing * 2.5 and region.covers(hop):
                    strip = np.vstack([strip, seg])
                    last_end = seg[-1]
                    for extra in segs[1:]:
                        out.append(extra)
                    continue
            if strip is not None:
                out.append(strip)
            strip, last_end = seg, seg[-1]
            for extra in segs[1:]:
                out.append(extra)
        if strip is not None:
            out.append(strip)
        return out
