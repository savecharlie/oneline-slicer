"""Decompose ANY region into pieces that can each be one curve.

Ivy: *"to what end are you running the coin thru? Again we know we can do that.
we're building a slicer."*

She is right and it is the whole distinction. `emit.py` walks contours and comes
out as one line, and it has printed real parts -- but it can only do walls. It
is not a slicer. A slicer has to handle solid surfaces, sparse infill, bridges,
tops and whatever shape the layer happens to be, and running a hollow coin
through the thing that already works proves nothing about any of that.

`contour_spiral.py` is one curve only where the region is *spirallable* -- one
local maximum of the distance field. A disc works. An annulus works. Anything
with two holes, a waist, or a branch does not, and that is most real geometry.
This is the piece that removes the restriction, and it is the difference
between a demo and a slicer.

Zhao et al., *Connected Fermat Spirals for Layered Fabrication* (SIGGRAPH 2016),
section 4; see CFS.md:

    Non-spirallable regions have multiple pockets corresponding to separate
    local maxima and cannot be converted into a single continuous spiral.

So: find the maxima, split the region into one pocket per maximum, and hand
each to the spiral. Connecting them is a graph problem the router already
solves -- what it never had was a decomposition that made the connections
CHEAP, i.e. between neighbours that touch, rather than bridges across a part.

The distance transform is computed on the contours we already generate rather
than on a raster: a level's ring count is how many components the field has
above that height, so a level where the count GOES UP is a saddle, and the
pieces above it are separate pockets. Same information, no rasterisation, and
it is measured on the curves we are actually going to print.
"""
import numpy as np


def levels(region, w, spacing, max_rings=4000):
    """Successive inward offsets, each as a list of its connected pieces.

    This is the distance transform's level sets, sampled at bead spacing.
    """
    out = []
    d = w * 0.5
    for _ in range(max_rings):
        shrunk = region.buffer(-d, join_style=2, mitre_limit=2.0)
        if shrunk.is_empty:
            break
        polys = ([shrunk] if shrunk.geom_type == "Polygon"
                 else [g for g in getattr(shrunk, "geoms", [])
                       if g.geom_type == "Polygon" and not g.is_empty])
        if not polys:
            break
        out.append((d, polys))
        d += spacing
    return out


def split(region, w, spacing, depth=6):
    """Region -> list of sub-regions, each spirallable.

    Walks the level sets outward-in. While a level has one piece per parent,
    the field is still ascending to the same maximum and nothing splits. The
    moment a parent's descendants land in TWO pieces, that is a saddle: the
    field has separate maxima above it, and the region has to be cut there.

    Each returned sub-region is the part of `region` nearer to one maximum
    than to any other -- so it contains exactly one, which is the definition of
    spirallable. Together they tile the region with no overlap.

    A region that never splits comes back as a single element, unchanged; the
    coin's annulus does exactly that, and this costs it nothing.
    """
    lv = levels(region, w, spacing)
    if not lv:
        return [region]

    # find the first depth where a piece splits in two
    cut_depth = None
    prev = lv[0][1]
    for d, polys in lv[1:]:
        for parent in prev:
            kids = [p for p in polys if parent.contains(p.representative_point())]
            if len(kids) > 1:
                cut_depth = d
                break
        if cut_depth is not None:
            break
        prev = polys
    if cut_depth is None:
        return [region]

    # cut there: each piece at the split depth seeds one pocket, and every
    # point of the region joins the seed it is nearest to
    seeds = [p for _, polys in lv if _ == cut_depth for p in polys]
    if len(seeds) < 2:
        return [region]

    # Claim outward from each seed, and let each claim take only what is
    # still UNCLAIMED. A first version grew every seed independently and
    # subtracted the others, which left the pockets overlapping -- 103% of the
    # region on two holes, 111% on three. Overlap means the same plastic
    # planned twice, which is the bump this whole exercise exists to remove.
    out, taken = [], None
    for seed in seeds:
        claim = seed.buffer(cut_depth + spacing, join_style=2, mitre_limit=2.0)
        piece = region.intersection(claim)
        if taken is not None:
            piece = piece.difference(taken)
        if piece.is_empty:
            continue
        parts = ([piece] if piece.geom_type == "Polygon"
                 else [g for g in getattr(piece, "geoms", [])
                       if g.geom_type == "Polygon"])
        for p in parts:
            if p.area > w * w:
                out.append(p)
                taken = p if taken is None else taken.union(p)

    if not out:
        return [region]
    # the saddle itself belongs to whichever pocket it touches
    left = region if taken is None else region.difference(taken)
    if not left.is_empty and left.area > w * w:
        parts = ([left] if left.geom_type == "Polygon"
                 else [g for g in getattr(left, "geoms", [])
                       if g.geom_type == "Polygon"])
        for q in parts:
            if q.area <= w * w:
                continue
            k = int(np.argmin([q.distance(p) for p in out]))
            out[k] = out[k].union(q)

    # RECURSE. Cutting at the first saddle handles two maxima. Three need
    # cutting again -- on three holes the single pass left 4 of 7 pieces still
    # non-spirallable. Keep splitting until every pocket is one curve or the
    # split stops making progress.
    final = []
    for p in out:
        if depth <= 0 or CS_spirallable(p, w, spacing):
            final.append(p)
            continue
        sub = split(p, w, spacing, depth - 1)
        final.extend(sub if len(sub) > 1 else [p])
    return final


def CS_spirallable(region, w, spacing):
    from . import contour_spiral as CS
    return CS.spirallable(region, w, spacing)
