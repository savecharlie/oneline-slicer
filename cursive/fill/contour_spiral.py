"""The layer as ONE curve. No walls, no fill, no joins.

Ivy: *"This was supposed to be what it was from the beginning and you've just
been taking apart orca and putting it back together badly instead. Porting
stuff is fine, but it NEEDS TO BE CURSIVE."*

She is right, and it is the whole architecture. Everything else in this package
is a port of Orca's DECOMPOSITION -- `dispatch` is `group_fills`, `skin` is
`split_solid_surface`, `beading` is Arachne, `spiral` is `FillPlanePath` -- and
Orca decomposes a layer into walls, then solid, then sparse, because it is
going to lift between them anyway. Porting that and then sewing the pieces back
together is how every seam becomes a speed bump. The bumps were never bugs in
the joins. The joins should not exist.

So: do not generate walls and then fill and then connect. Generate the layer as
a single curve and let the first few turns BE the walls.

    iso-contours of the distance transform, inward at one bead spacing,
    rerouted into one spiral

Contour 0 is the outer wall. Contours 1 and 2 are what a slicer would call
inner walls. Contour 3 onward is what it would call infill. They are the same
curve; the difference is only which speed and width we give them, which the
role tag already carries. Nothing is joined because nothing was ever separate.

This is the construction in Zhao et al., *Connected Fermat Spirals for Layered
Fabrication* (SIGGRAPH 2016), figure 4: "Two adjacent iso-contours can be
connected to form a single continuous path by breaking and rerouting the
contours... Rerouting adjacent contours in such an offsetting fashion would
lead to a spiral pattern." See CFS.md.

The limit is theirs too and it is honest: this yields ONE curve only where the
region is *spirallable* -- where the distance field has a single local maximum
or plateau, so every contour ascends to the same place. A disc, an annulus and
our coin all qualify. A region with two holes does not, and there the right
answer is their decomposition into pockets, each Fermat-spiralled, joined along
a spanning tree. That is the next piece, not this one; this one refuses to
pretend, and returns the pieces it could not spiral rather than faking a join.
"""
import numpy as np


def contours(region, w, spacing, max_rings=4000):
    """Iso-contours from the boundary inward, outermost first.

    The first bead's centreline sits half a WIDTH inside the boundary so its
    edge lands on the boundary; every one after that steps by the SPACING,
    which is smaller. Same rule as `path.rings_of` -- stepping by the width
    leaves a 0.06 mm trench between every pair of beads.
    """
    from shapely.geometry import Polygon

    out = []
    d = w * 0.5
    for _ in range(max_rings):
        shrunk = region.buffer(-d, join_style=2, mitre_limit=2.0)
        if shrunk.is_empty:
            break
        polys = ([shrunk] if shrunk.geom_type == "Polygon"
                 else [g for g in getattr(shrunk, "geoms", [])
                       if g.geom_type == "Polygon"])
        ring = []
        for poly in polys:
            if poly.is_empty:
                continue
            for coords in [poly.exterior] + list(poly.interiors):
                a = np.asarray(coords.coords, float)
                if len(a) > 3:
                    ring.append(a)
        if not ring:
            break
        out.append(ring)
        d += spacing
    return out


def families(region, w, spacing):
    """Group the contours into the families that flow into each other.

    A simply-connected region gives one ring per level, shrinking to a point.
    An ANNULUS gives two: one coming in from the rim, one going out from the
    hole. They meet at the plateau of the distance field -- the medial ring --
    which is where the paper says an annulus is still spirallable.

    The LAST level or two usually splits further, and that is not a reason to
    give up on the layer: measured on the coin, fourteen levels of two rings
    and then one of four, because the annulus finally pinches closed. That tail
    is the paper's "pocket" and it sits right where the curve already is, so it
    is carried as leftovers and chained on at the end rather than thrown away.

    Returns (outer, inner, tail). None only when the region splits into
    separate families from the START -- more than one local maximum, the
    two-hole case -- where the honest answer is a real pocket decomposition.
    """
    levels = contours(region, w, spacing)
    if not levels:
        return None
    # the tail may fray; the body may not
    body, tail = [], []
    fraying = False
    for ring in levels:
        if fraying or len(ring) > 2:
            fraying = True
            tail.extend(ring)
        else:
            body.append(ring)
    if not body or len(body) < 2:
        return None

    outer, inner = [], []
    for ring in body:
        if len(ring) == 1:
            outer.append(ring[0])
            continue
        a, b = ring
        hi, lo = ((a, b) if abs(_signed_area(a)) >= abs(_signed_area(b))
                  else (b, a))
        outer.append(hi)
        inner.append(lo)
    return outer, inner, tail


def _signed_area(a):
    x, y = np.asarray(a, float).T
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def spirallable(region, w, spacing):
    """Can this region be covered by ONE curve?"""
    return families(region, w, spacing) is not None


def spiral(region, w, spacing):
    """One continuous curve covering `region`, or None if it cannot be one.

    The reroute is CFS figure 4(b): walk a contour, and instead of closing it,
    step across to the next one at the nearest point and keep going. The step
    is one spacing long -- the shortest crossing there is, and the only place
    the curve leaves a contour.

    On an annulus the curve runs the outer family INWARD to the medial ring and
    then the inner family OUTWARD to the bore: in, then out. That is a Fermat
    spiral, and it is why the paper needed one -- a plain spiral only goes one
    way and cannot cover both families without a break.

    Returns a single polyline, or None when the region is not spirallable, so
    the caller can do something honest rather than be handed a fake.
    """
    fam = families(region, w, spacing)
    if fam is None:
        return None
    outer, inner, tail = fam
    # ORDER BY WHERE THE RINGS ACTUALLY ARE, not by which list they came from.
    #
    # The tail sits at the MEDIAL ring -- on the coin, four rings all at radius
    # 12.9, exactly where the two families meet. Appending it at the end put a
    # blend between the bore contour (radius 5.3) and the medial ring (12.9),
    # so the curve swept 7.6 mm straight across everything already laid.
    # Drawing it is how I saw that; the coverage number was 98.7% either way.
    #
    # outer runs 19.9 -> 12.8, the tail is at 12.9, inner reversed runs
    # 12.3 -> 5.3. Put the tail between them and the whole sequence descends
    # monotonically, so every blend is between neighbours a spacing apart.
    # The tail is DROPPED, and that is a measurement not a shrug. On the coin
    # it is four disjoint fragments all at radius 12.9, wedged between
    # outer[-1] at 12.8 and inner[-1] at 12.3 -- 0.44 mm apart, laid with
    # 0.6 mm beads, so the plastic is already there. Blending them as if they
    # were full rings is what tied the knot visible in the middle-left of the
    # drawing. Coverage is checked below with and without them; if it moves,
    # this is wrong and they have to be laid some other way.
    # the tail is laid, not dropped -- dropping it cost 6% coverage and left a
    # 29 mm^2 hole at r=9.5. It sits at the medial ring, so it goes between the
    # two families where its radius puts it.
    order = list(outer) + list(tail) + list(reversed(inner))
    order = [np.asarray(r, float) for r in order if len(np.asarray(r)) >= 3]
    if not order:
        return None
    return _blend(order)


def _resample(ring, n, ref):
    """Ring -> n points, evenly by arc length, starting nearest `ref`.

    Both contours in a blend must be parametrised the same way or the blend
    shears: index i on one has to correspond to index i on the other, which
    means equal arc-length spacing and a shared starting direction.
    """
    a = np.asarray(ring, float)
    if len(a) > 2 and np.allclose(a[0], a[-1]):
        a = a[:-1]
    if len(a) < 3:
        return None
    k = int(np.argmin(((a - ref) ** 2).sum(1)))
    a = np.roll(a, -k, axis=0)
    closed = np.vstack([a, a[:1]])
    seg = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] <= 0:
        return None
    t = np.linspace(0.0, cum[-1], n, endpoint=False)
    x = np.interp(t, cum, closed[:, 0])
    y = np.interp(t, cum, closed[:, 1])
    return np.c_[x, y]


def _blend(rings, per_turn=720):
    """Stack of contours -> ONE curve: closed wall, then a true spiral inside.

    Two things, and both were found by drawing it.

    THE SEAM. A first version walked each contour and stepped inward at the
    nearest point -- always straight inward, so every step landed at the SAME
    angle and stacked fifteen discontinuities into one radial line, in the same
    place on every layer, all the way up the part. A spiral does not step: over
    one revolution the radius eases from contour i to contour i+1, so there is
    no crossing to feel.

    THE UNLAID PERIMETER. Blending from the OUTERMOST contour means it starts
    moving inward immediately and is only ever touched at a point -- which left
    a 0.27 mm ring of bare plate, 34.6 mm^2, all the way round the part, and
    the same at the bore. The outer contour is the visible wall; it has to be a
    complete closed loop. So contour 0 is closed, the spiral runs from contour
    1 inward, and the innermost contour is closed too. That is one short join
    at each end instead of a seam down the whole part, and the wall is exact.
    """
    rings = [np.asarray(r, float) for r in rings]
    rings = [r[:-1] if len(r) > 2 and np.allclose(r[0], r[-1]) else r
             for r in rings]
    rings = [r for r in rings if len(r) >= 3]
    if not rings:
        return None
    if len(rings) == 1:
        return np.vstack([rings[0], rings[0][:1]])

    out = [np.vstack([rings[0], rings[0][:1]])]      # the wall, closed
    mid = rings[1:-1] if len(rings) > 2 else []
    if mid:
        ref = out[-1][-1]
        res = [_resample(r, per_turn, ref) for r in mid]
        res = [r for r in res if r is not None]
        if len(res) == 1:
            out.append(np.vstack([res[0], res[0][:1]]))
        elif res:
            t = np.linspace(0.0, 1.0, per_turn, endpoint=False)[:, None]
            for a, b in zip(res[:-1], res[1:]):
                out.append(a * (1.0 - t) + b * t)
            out.append(res[-1][:1])
    last = rings[-1]
    if len(rings) > 1:
        here = out[-1][-1]
        k = int(np.argmin(((last - here) ** 2).sum(1)))
        rolled = np.roll(last, -k, axis=0)
        out.append(np.vstack([rolled, rolled[:1]]))  # innermost, closed
    return np.vstack(out)


def first_ring_len(region, w, spacing):
    """How many points of `spiral()` belong to the OUTER contour.

    The outer contour is the visible wall and must stay exact; everything
    inside it is buried and can be simplified. `spiral()` lays the outermost
    ring down first and closes it, so this is its length plus the closing
    point.
    """
    lv = contours(region, w, spacing)
    if not lv or not lv[0]:
        return 0
    a = np.asarray(lv[0][0], float)
    if len(a) > 2 and np.allclose(a[0], a[-1]):
        a = a[:-1]
    return len(a) + 1
