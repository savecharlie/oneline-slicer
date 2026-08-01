r"""CrossHatch infill.

Ported from OrcaSlicer, src/libslic3r/Fill/FillCrossHatch.cpp (AGPL-3.0; see
NOTICE).  Bambu Lab's own pattern, and the header comment credits David Eccles
(gringer) for the transform idea, from his improved 3D honeycomb.

The idea, which is a good one: plain line infill is fast and quiet but weak,
because every layer's lines run the same way and nothing ties them across.
CrossHatch turns the lines 90 degrees every few layers -- and then, instead of
switching abruptly (which just moves the weakness to a single delamination
plane), it spends a few *transform* layers morphing one direction into the
other.  A straight line grows a zigzag, the zigzag deepens, and it arrives as a
line running the other way.

    o---o
   /     \
  /       \
           \       /
            \     /
             o---o
  p1   p2  p3   p4

So the stack is: repeat, repeat, ... , transform (morphing out), transform
(morphing in, opposite direction), repeat, repeat, ...

Two density behaviours that are easy to miss and are not decoration:

  * any density below 100% widens the line spacing by a further 8%.  Their
    comment is just "reduce density"; the pattern lays down more line per unit
    area than its nominal spacing implies, and this is the correction.
  * below 30% density the *repeat* layers get shorter runs relative to the
    transform layers -- `repeat_ratio = clamp(1 - exp(-5*density), 0.2, 1)` --
    so a sparse print gets proportionally more of the crossing geometry and
    less of the plain parallel line.  Orca's note: "optimize the cross-hatch
    infill pattern to improve strength when low infill density is used."

Not ported: `multiline_fill` (drawing each line as N parallel beads).  Default
is 1 and it is orthogonal to the pattern.
"""
import math

import numpy as np

from .base import Fill, align_to_grid

#: transform-layer thickness as a fraction of the grid
TRANS_RATIO = 0.4
#: sub-100% density spacing correction
SPARSE_WIDEN = 1.08


def one_cycle(progress, period):
    """One morph cycle: four points that open from a line into a zigzag.

    `generate_one_cycle`.  At progress 0 the four points are collinear and it
    is a straight line; as progress runs to 1 the offset grows to period/8 and
    the shape becomes the zigzag above.  That continuity is the whole trick --
    a transform layer is never a different pattern from its neighbour, only a
    further-advanced version of it.
    """
    off = progress * period / 8.0
    return np.array([
        [0.25 * period - off,  off],
        [0.25 * period + off,  off],
        [0.75 * period - off, -off],
        [0.75 * period + off, -off],
    ], float)


def transform_pattern(progress, direction, grid, width, height):
    """`generate_transform_pattern` -- the morphing layer."""
    if direction < 0:
        width, height = height, width
    g = grid * 2.0                     # odd and even rows are handled apart
    cyc = one_cycle(progress, g)

    n_cycles = int(width / g) + 2
    row = np.vstack([cyc + [i * g, 0.0] for i in range(n_cycles)])

    n_rows = int(height / g) + 2
    out = [row + [0.0, g * i] for i in range(n_rows)]
    # even rows sit half a grid over and half a grid up, interleaving the odd
    # ones so the effective row pitch is the line spacing, not the grid
    out += [row + [-0.5 * g, (i + 0.5) * g] for i in range(n_rows)]

    if direction < 0:
        out = [p[:, ::-1] for p in out]
    return out


def repeat_pattern(direction, grid, width, height):
    """`generate_repeat_pattern` -- the plain parallel-line layer."""
    if direction < 0:
        width, height = height, width
    n = int(height / grid) + 1
    out = [np.array([[0.0, grid * i], [width, grid * i]], float)
           for i in range(n)]
    if direction < 0:
        out = [p[:, ::-1] for p in out]
    return out


def infill_layers(z, repeat_ratio, grid, width, height):
    """Pick and build this layer's pattern.  `generate_infill_layers`.

    The z bookkeeping is Orca's and the offset at the top is theirs too: they
    push z forward by half a repeat plus a transform "to improve first few
    layer strength and reduce the risk of warping", i.e. so a print does not
    open on a transform layer.
    """
    trans = grid * TRANS_RATIO
    repeat = grid * repeat_ratio
    z = z + repeat / 2.0 + trans
    period = trans + repeat
    remains = z - math.floor(z / period) * period
    trans_z = remains - repeat            # repeat layer comes first

    # Orca casts to int here, which in their scaled integers is a sub-nanometre
    # truncation and does nothing; in millimetres it would be catastrophic, so
    # this is the float comparison their code actually means.
    direction = -1 if (math.fmod(z, period * 2.0) - period) <= 0 else 1

    if trans_z < 0:
        return repeat_pattern(direction, grid, width, height)

    progress = math.fmod(trans_z, trans) / trans
    # split the morph into an opening half and a closing half, running the
    # opposite way, so the two transform layers cross each other
    if progress < 0.5:
        return transform_pattern((progress + 0.1) * 2, direction,
                                 grid, width, height)
    return transform_pattern((1.1 - progress) * 2, -direction,
                             grid, width, height)


class FillCrossHatch(Fill):
    density_adjust = 1.0
    #: FillCrossHatch reads `this->angle`, not the direction pair. Its own
    #: direction flip has a period of many layers; the base alternation would
    #: flip it on EVERY layer and delete the transform layers' whole purpose.
    uses_infill_direction = False

    def _single(self, region, params):
        from shapely.geometry import LineString

        density = params["density"]
        spacing = self.spacing
        grid = params["distance"]
        if density < 0.999:
            grid *= SPARSE_WIDEN

        minx, miny, maxx, maxy = region.bounds
        minx = align_to_grid(minx, grid * 4.0)
        miny = align_to_grid(miny, grid * 4.0)
        w, h = maxx - minx, maxy - miny

        repeat_ratio = 1.0
        if density < 0.3:
            repeat_ratio = min(max(1.0 - math.exp(-5.0 * density), 0.2), 1.0)

        pls = infill_layers(params["z"], repeat_ratio, grid, w, h)

        minlength = 0.8 * spacing
        out = []
        for p in pls:
            p = np.asarray(p, float) + [minx, miny]
            if len(p) < 2:
                continue
            clipped = LineString(p).intersection(region)
            if clipped.is_empty:
                continue
            parts = ([clipped] if clipped.geom_type == "LineString"
                     else list(getattr(clipped, "geoms", [])))
            for q in parts:
                if q.geom_type != "LineString" or q.length < minlength:
                    continue
                out.append(np.asarray(q.coords, float))
        return out
