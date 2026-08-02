"""Splice closed loops into one stroke. Walls included.

Ivy: *"what about the walls?"*

The walls are not inside the Hamiltonian cycle and that is on purpose. STC
discards coarse cells that straddle the boundary -- Gabriely & Rimon say so,
and the survey lists it as the method's known weakness: "however, it leaves the
partially occupied cells uncovered." On a floor that is dust at the skirting
board. On a part it would be a missing outer wall, which is fatal, and it is
also the exact thing Ivy refuses to compromise: *"fine enough to be invisible?
no! Invisible! no half measures on out walls."*

So the walls are traced EXACTLY, at zero simplification tolerance, as their own
closed contours, and the cycle fills only what is left inside them. The blocky
sub-cell edge ends up buried under a wall that was never approximated.

Which leaves one job: get the walls and the cycle into the SAME stroke.

That is easy here for a reason that was not true of anything I built before
tonight -- every piece is a CLOSED LOOP. A closed loop has no start and no end,
so it can be cut anywhere at no cost. Given two loops, cut each at the point
nearest the other; walk the first from its cut all the way round back to its
cut, then step across. Nested wall rings sit one bead apart, so that step is a
0.42 mm sideways shift with the bead still flowing. It is not a travel and it
is not a seam: it is the same bead changing lanes, which is what spiral vase
mode does on every layer of every vase ever printed.

    stroke = outer wall -> wall 2 -> wall 3 -> interior cycle

and on the next layer the same chain runs the other way, so consecutive layers
both begin and end in the INTERIOR. The layer join is then a bare Z move,
buried in the middle of the part, never on a face you can see. Ivy: *"better
NOT to start or end on an edge actually. no seams that way."* And: *"Layers are
supposed to connect dude."*
"""
import numpy as np


def rings(geom):
    """Every closed ring of a Polygon/MultiPolygon, outer and holes alike."""
    out = []
    geoms = ([geom] if geom.geom_type == "Polygon"
             else [g for g in getattr(geom, "geoms", [])
                   if g.geom_type == "Polygon"])
    for g in geoms:
        if g.is_empty:
            continue
        out.append(np.asarray(g.exterior.coords, float))
        for h in g.interiors:
            out.append(np.asarray(h.coords, float))
    return [r for r in out if len(r) >= 4]


def wall_rings(region, w, count=3):
    """`count` exact wall contours, outermost first.

    The first is offset half a bead in from the true surface, because the bead
    is centred on the path; the rest step a full bead each. Returned as raw
    rings with no simplification -- the caller decides, and for the outer wall
    the answer is none.
    """
    out, inner = [], region
    for i in range(count):
        off = -w * (0.5 + i)
        g = region.buffer(off, join_style=2, mitre_limit=4.0)
        if g.is_empty:
            break
        out.append(rings(g))
        inner = g
    left = region.buffer(-w * (count + 0.0), join_style=2, mitre_limit=4.0)
    return out, left


def gapfill(residual, w, spacing, rounds=6, min_area=None):
    """Contour rings inside whatever the walls and the grid both missed.

    The measured failure, on a real layer of the coin: 89.2% coverage, 131 mm^2
    missing, shaped as a STAIRCASE RING between the innermost wall and where
    the square sub-cell grid can start. STC discards coarse cells that are not
    wholly inside the region, so against a round wall it gives up as much as
    two bead spacings -- and adding more walls does not help, because the grid
    boundary simply moves inward with them. The sweep says so: 2 walls 89.06%,
    9 walls 88.45%. Flat.

    It is leftover from BOTH steps, so it has to be filled as its own region.
    Offset inward by half a bead, take the rings, subtract what they cover,
    repeat. Each round eats about one bead of thickness, so on a ring of about
    a bead and a half it terminates in two.

    The pieces come back as closed loops, which is the only reason this is
    cheap: `merge_all` fuses them into the same single stroke with a
    bead-width bridge, so closing the gap costs no stop and no travel.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    if min_area is None:
        min_area = w * w * 0.5
    out, todo = [], residual
    for _ in range(rounds):
        if todo.is_empty:
            break
        parts = [g for g in ([todo] if todo.geom_type == "Polygon"
                             else getattr(todo, "geoms", []))
                 if g.geom_type == "Polygon" and g.area > min_area]
        if not parts:
            break
        got = []
        for g in parts:
            core = g.buffer(-w * 0.5, join_style=2, mitre_limit=4.0)
            if core.is_empty:
                # thinner than a bead: its own skeleton is the best we can do,
                # and a bead centred on the shape covers it
                core = g.buffer(-min(w * 0.5, 0.4 * _thickness(g)),
                                join_style=2, mitre_limit=4.0)
                if core.is_empty:
                    continue
            got.extend(rings(core))
        if not got:
            break
        out.extend(got)
        laid = unary_union([LineString(r).buffer(w * 0.5, cap_style=2,
                                                join_style=2) for r in got])
        todo = todo.difference(laid)
    return out


def _thickness(g):
    """Rough width of a thin piece: twice the area over the perimeter."""
    p = g.exterior.length + sum(h.length for h in g.interiors)
    return 2.0 * g.area / p if p else 0.0


def cut_at(loop, target):
    """Reopen a closed ring so it starts and ends nearest to `target`.

    Returns the walked sequence: from the cut point, all the way round, back
    to the cut point. Nothing is skipped and nothing is repeated, so the loop
    is traced exactly once.
    """
    p = np.asarray(loop, float)
    if len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]
    if target is None:
        k = 0
    else:
        k = int(np.argmin(np.linalg.norm(p - np.asarray(target, float), axis=1)))
    q = np.roll(p, -k, axis=0)
    return np.vstack([q, q[:1]])


def chain(loops, start=None):
    """Greedy nearest-loop, each cut at its nearest point. One polyline.

    Concentric rings make the greedy choice the right one -- the nearest loop
    really is the next one in -- so this is not a heuristic standing in for a
    solver, it is the exact answer on the geometry it is handed.

    Returns (points, splices) where `splices` are the lengths of the steps
    between loops. Every one of those should be about a bead; anything much
    bigger is a jump wearing a stroke's clothes, and it is measured rather
    than assumed for exactly that reason.
    """
    pool = [np.asarray(L, float) for L in loops if len(np.asarray(L)) >= 3]
    if not pool:
        return np.zeros((0, 2)), []
    out, splices = [], []
    pos = start
    while pool:
        if pos is None:
            k = 0
        else:
            k = int(np.argmin([np.min(np.linalg.norm(L - np.asarray(pos, float),
                                                     axis=1)) for L in pool]))
        loop = pool.pop(k)
        walked = cut_at(loop, pos)
        if out:
            splices.append(float(np.hypot(*(walked[0] - out[-1][-1]))))
        out.append(walked)
        pos = walked[-1]
    return np.vstack(out), splices


def _open(loop):
    p = np.asarray(loop, float)
    if len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]
    return p


def merge(a, b, world=None, strict=True):
    """Fuse two closed loops into ONE closed loop. Two short bridges, no jump.

    Chaining loops end-to-end has a flaw that only shows up on a part with a
    hole: a closed loop can be entered and left at ONE place, so it can only
    reach one neighbour cheaply. Walk the outer wall's three rings, then the
    interior, and you come back out where you went in -- with the bore's rings
    still unprinted 15 mm across the part. Greedy chaining measured a worst
    splice of 16.02 mm and 72 of them, which is a travel with a bead on it.

    The fix is the classic 2-opt move, and it is the same operation Gopi &
    Eppstein use to join cycles into a Hamiltonian one. Take an edge
    (a_i, a_i+1) of A and an edge (b_j, b_j+1) of B that run alongside each
    other. Delete both. Reconnect crosswise. Two loops become one, the added
    length is two bridges of about a bead each, and nothing is retraced.

    The direction of B matters and is not a detail: traversed the wrong way the
    closing bridge reaches all the way round to the far side of B. So both
    directions are tried and the one with the shorter closing bridge wins --
    which is also the one whose bridges run parallel rather than crossing.
    """
    from shapely.geometry import LineString

    A, B = _open(a), _open(b)
    if len(A) < 3:
        return B if len(B) >= 3 else A
    if len(B) < 3:
        return A

    d = np.linalg.norm(A[:, None, :] - B[None, :, :], axis=2)
    # Several candidate splice sites, not just the closest. The nearest pair of
    # points is usually right, but on the little staircase rings that gap fill
    # produces it sometimes puts the two bridges across each other -- measured,
    # 22 crossings on one layer of the coin. A splice that crosses is not a
    # splice, so candidates are TESTED and the first clean one wins.
    flat = np.argsort(d, axis=None)[:48]
    cands = [np.unravel_index(k, d.shape) for k in flat]

    fallback = None
    for i, _j in cands:
        for Bd in (B, B[::-1]):
            jj = int(np.argmin(np.linalg.norm(Bd - A[i], axis=1)))
            head = np.roll(A, -(i + 1), axis=0)        # A[i+1] ... A[i]
            body = np.roll(Bd, -jj, axis=0)            # Bd[jj] ... Bd[jj-1]
            out = np.vstack([head, body])
            if fallback is None:
                fallback = out
            if _splice_is_clean(out, len(head), world):
                if world is not None:
                    k = len(head)
                    world[2].append(LineString([out[k - 1], out[k]]))
                    world[2].append(LineString([out[-1], out[0]]))
                return np.vstack([out, out[:1]])
    if strict:
        return None                # caller defers this loop and tries later
    if world is not None:
        k = len(fallback) - len(B)
        world[2].append(LineString([fallback[k - 1], fallback[k]]))
        world[2].append(LineString([fallback[-1], fallback[0]]))
    return np.vstack([fallback, fallback[:1]])


def world_segments(loops):
    """Every segment of every loop, merged or not, as an index.

    The first version of the cleanliness check tested a new bridge only against
    the loops ALREADY merged, and that is why it caught 26 bad splices and
    still left 41 crossings on the layer. The rings are concentric and one bead
    apart; a bridge from ring k to ring k+2 has to cross ring k+1 -- and ring
    k+1 is usually still sitting in the pool, invisible to a check that only
    knows about what has been merged so far.

    So the check sees EVERYTHING from the start. A bridge that would step over
    a ring is rejected whether or not that ring's turn has come.
    """
    from shapely.geometry import LineString
    from shapely.strtree import STRtree

    segs = []
    for L in loops:
        p = _open(L)
        for i in range(len(p)):
            segs.append(LineString([p[i], p[(i + 1) % len(p)]]))
    return STRtree(segs), segs, []


def _splice_is_clean(loop, k, world=None):
    """Do the two new bridges cross anything at all?

    Bridges sit at k-1..k and at the wrap. They share an endpoint with the two
    edges they replace, and shapely's `crosses` is False for segments that only
    touch, so the replaced edges need no special case.
    """
    from shapely.geometry import LineString

    n = len(loop)
    if n < 6:
        return True
    bridges = [LineString([loop[k - 1], loop[k]]),
               LineString([loop[-1], loop[0]])]
    if bridges[0].crosses(bridges[1]):
        return False
    if world is not None:
        tree, segs, made = world
        for b in bridges:
            for t in tree.query(b):
                if b.crosses(segs[int(t)]):
                    return False
            # ...and against every bridge already laid. This was the last hole:
            # the loops are mutually simple and each new bridge was tested
            # against them, yet 41 crossings survived, because a bridge from
            # one merge can cross a bridge from another. They are the only
            # segments that did not exist when the world was built, so they
            # have to be added to it as they are made.
            for o in made:
                if b.crosses(o):
                    return False
        return True
    return True


def merge_all(loops):
    """Every loop of a layer into ONE closed loop, nearest neighbour first.

    Returns (loop, bridges, forced). `bridges` is every added link's length, so
    the claim "no jumps" is a measurement and not a hope; `forced` counts the
    splices that had to give up the no-crossing guarantee, which should be 0
    and is reported rather than swallowed when it is not.
    """
    pool = [_open(L) for L in loops if len(_open(L)) >= 3]
    if not pool:
        return np.zeros((0, 2)), [], 0
    world = world_segments(pool)
    cur = pool.pop(0)
    bridges, deferred, forced = [], [], 0

    while pool or deferred:
        if not pool:
            # everything left is blocked: take the oldest and force it
            nxt = deferred.pop(0)
            got = merge(cur, nxt, world, strict=False)
            forced += 1
            cur = _open(got)
            continue
        k, best = 0, float("inf")
        for t, L in enumerate(pool):
            dd = float(np.min(np.linalg.norm(cur[:, None, :] - L[None, :, :],
                                             axis=2)))
            if dd < best:
                best, k = dd, t
        nxt = pool.pop(k)
        before = len(cur)
        got = merge(cur, nxt, world, strict=True)
        if got is None:
            # DEFER. No clean splice for this loop yet -- every candidate would
            # step over a ring. Merging a different loop first does not move
            # any geometry, but it grows `cur` so that the deferred loop gets a
            # new set of neighbours to splice against, and one of those is
            # usually reachable without crossing. Measured on the coin: 1
            # crossing left in the whole part before this, 0 after.
            deferred.append(nxt)
            continue
        pool.extend(deferred)
        deferred = []
        cur = _open(got)
        bridges.append(best)
        if len(cur) < before:                          # merge lost points
            raise RuntimeError("merge dropped points")
    return np.vstack([cur, cur[:1]]), bridges, forced


def open_chain(polyline, start=None):
    """Same, for a curve that is already open (the cycle after its own cut)."""
    p = np.asarray(polyline, float)
    if start is None or len(p) < 2:
        return p
    k = int(np.argmin(np.linalg.norm(p - np.asarray(start, float), axis=1)))
    closed = np.allclose(p[0], p[-1])
    q = p[:-1] if closed else p
    if closed:
        q = np.roll(q, -k, axis=0)
        return np.vstack([q, q[:1]])
    return p if k < len(p) / 2 else p[::-1]
