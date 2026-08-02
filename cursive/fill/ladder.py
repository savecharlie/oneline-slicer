"""The layer as one ladder of COMPLETE rings. Walls never broken.

Ivy: *"no. walls must be complete"*

She was reading the render, and the measurement agreed: the outer wall was
99.53% complete with a 0.60 mm break, on 14 of 18 layers. The cause is not a
bug, it is the 2-opt merge doing exactly what it is defined to do -- fuse two
closed loops by DELETING one edge from each. On buried infill a deleted edge is
invisible. On a wall it is a nick in the surface of the part.

Working out how to avoid it produced the real constraint, which is worth
writing down because it decides the architecture:

    A nest of concentric complete rings can only be ENTERED ONCE. To go in and
    come back out you must cross every ring you passed on the way in. So a
    stroke either breaks a ring, or crosses one, or the nest is an END of the
    stroke.

A stroke has two ends. The coin has two nests -- the outer wall and the bore --
so the coin is solvable exactly: start inside one nest, finish inside the other,
and let the interior be an OPEN path between them rather than a closed loop.

Which makes the whole layer a single ladder, and the walls are simply its first
and last rungs:

    bore wall (exact)  ->  outward, one bead at a time  ->  outer wall (exact)

Every ring is traversed completely, so nothing is broken. Every step between
rungs is one bead, so nothing is jumped. Nothing crosses, because concentric
rings and radial one-bead steps cannot.

The limit, stated plainly rather than discovered later: this needs the inward
offsets to stay well behaved, and on a part with a waist or a branch they
fragment -- the pocket problem that `pockets.py` and Zhao et al.'s Connected
Fermat Spirals exist to solve. `hcycle.py` covers those regions instead, at the
cost of a break in the interior. Here, on a region whose offsets nest cleanly,
this is exact and there is no reason to accept anything less.
"""
import numpy as np

from . import chain as CH


def levels(region, w, spacing, max_rings=4000):
    """Successive inward offsets: [(depth, [rings])], outermost first.

    Depth 0 is half a bead in from the true surface -- the outer wall -- and
    every step after that is one bead. On a region with a hole each level
    yields two rings: the exterior, marching inward, and the hole's ring,
    marching outward. They approach each other and meet at the medial axis,
    which is where the ladder turns around.
    """
    out = []
    for k in range(max_rings):
        g = region.buffer(-(w * 0.5 + k * spacing), join_style=2,
                          mitre_limit=4.0)
        if g.is_empty:
            break
        rs = CH.rings(g)
        if not rs:
            break
        out.append((k, g, rs))
    return out


def _classify(lv):
    """Split each level's rings into 'from the outside' and 'from a hole'.

    A ring bounding the polygon's own area is an exterior; a ring bounding a
    hole is an interior. Shapely already knows which is which -- `rings` puts
    exteriors first per part -- but ordering has to survive the polygon
    splitting into several parts, so it is recomputed from the geometry.
    """
    outer, holes = [], []
    for k, g, _rs in lv:
        gs = ([g] if g.geom_type == "Polygon"
              else [q for q in getattr(g, "geoms", [])
                    if q.geom_type == "Polygon"])
        for q in gs:
            outer.append((k, np.asarray(q.exterior.coords, float)))
            for h in q.interiors:
                holes.append((k, np.asarray(h.coords, float)))
    return outer, holes


def ladder(region, w, spacing):
    """Ordered rings, hole-side first, then back out to the wall.

    Returns (loops, stats). Feed them to `chain.chain`, which walks each loop
    ALL the way round before stepping to the next -- so every ring, walls
    included, comes out complete.
    """
    lv = levels(region, w, spacing)
    if not lv:
        return [], dict(levels=0)
    outer, holes = _classify(lv)

    # hole rings from the hole outward (deepest k last), then exterior rings
    # from the middle back out to the surface (deepest k first).
    holes.sort(key=lambda t: t[0])
    outer.sort(key=lambda t: -t[0])
    loops = [r for _k, r in holes] + [r for _k, r in outer]

    return loops, dict(levels=len(lv), hole_rings=len(holes),
                       outer_rings=len(outer))
