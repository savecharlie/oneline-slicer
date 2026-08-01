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

from .base import (Fill, adjust_solid_spacing, bead_spacing,
                   extended_bounding_box)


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

        # tile at the BEAD SPACING, not the width -- rounded sides interlock
        spacing = bead_spacing(params["distance"], self.layer_height)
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
        """Split into monotonic regions Orca's way, then weave each.

        `generate_montonous_regions`, and the rule is exact: a region continues
        from one column of lines to the next ONLY while the overlap is exactly
        one piece each way. A hole splits a column into two pieces, so the
        region ends there and a new one begins -- which is what stops a strip
        hopping around an obstacle and laying its lines out of order.

        Attempted once before with bookkeeping I could not follow, and it
        dropped 30% of the material. This version keeps one explicit structure
        -- `live`, mapping a piece index in the PREVIOUS column to the region
        it continues -- and every piece that does not continue a region starts
        one. Nothing can be silently lost, because every piece is placed
        exactly once.
        """
        def spans(piece):
            a = np.asarray(piece, float)
            axis = 1 if abs(a[-1][1] - a[0][1]) >= abs(a[-1][0] - a[0][0]) else 0
            lo, hi = sorted((a[0][axis], a[-1][axis]))
            return lo, hi

        def overlaps(p, q):
            plo, phi = spans(p)
            qlo, qhi = spans(q)
            return min(phi, qhi) - max(plo, qlo) > spacing * 0.5

        done, live, prev = [], {}, []
        for segs in cols:
            nxt = {}
            back = {i: [j for j, sg in enumerate(segs) if overlaps(pv, sg)]
                    for i, pv in enumerate(prev)}
            for j, sg in enumerate(segs):
                facing = [i for i, pv in enumerate(prev) if overlaps(pv, sg)]
                if len(facing) == 1 and len(back[facing[0]]) == 1:
                    i = facing[0]
                    region_lines = live.pop(i, None)
                    if region_lines is None:
                        region_lines = []
                    region_lines.append(sg)
                    nxt[j] = region_lines
                else:
                    nxt[j] = [sg]          # starts its own region
            # any previous piece that found no continuation is finished
            for leftover in live.values():
                if leftover:
                    done.append(leftover)
            live, prev = nxt, segs
        for leftover in live.values():
            if leftover:
                done.append(leftover)

        out = [self._weave(r, region, spacing) for r in done if r]
        return [o for o in out if o is not None and len(o) >= 2]

    def _weave(self, pieces, region, spacing):
        """Zig-zag through a region's lines: up one, down the next."""
        from shapely.geometry import LineString

        out, last = None, None
        for sg in pieces:
            sg = np.asarray(sg, float)
            if out is None:
                out, last = sg, sg[-1]
                continue
            if np.hypot(*(sg[-1] - last)) < np.hypot(*(sg[0] - last)):
                sg = sg[::-1]
            hop = LineString([last, sg[0]])
            if hop.length <= spacing * 3.0 and region.covers(hop):
                out = np.vstack([out, sg])
            else:
                out = np.vstack([out, sg])      # keep it; the router will link
            last = sg[-1]
        return out


class FillIroning(FillSolid):
    """A second pass over a finished top surface, to melt the ridges flat.

    `Layer::make_ironing`. Not a fill -- the surface is already solid. A
    monotonic rectilinear pass at a sixth of the line spacing and a tenth of
    the flow, slow, laying just enough plastic to re-melt the tops of the
    ridges the skin left behind and drag them level.

    Orca's defaults: spacing 0.10 mm, flow 10%, speed 20 mm/s, angle fixed at
    0 (it does NOT alternate with the layer, unlike the skin). It ships
    DISABLED, which is worth knowing before comparing surfaces: a default Orca
    top face is corrugated too.
    """

    FLOW = 0.10
    SPACING = 0.10
    SPEED = 20.0

    uses_infill_direction = False

    def fill(self, region, **kw):
        kw["angle"] = kw.get("angle", 0.0)
        kw["density"] = 1.0
        kw["solid"] = True
        return super().fill(region, **kw)

    def _single(self, region, params):
        params = dict(params)
        params["distance"] = self.SPACING
        return super()._single(region, params)
