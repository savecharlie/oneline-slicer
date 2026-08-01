"""Organic (tree) supports, generated from the model.

This is the half we were missing. The toolpath side already threads support
islands into one line; what it needed was real supports to thread -- grown from
the model's own overhangs rather than modelled by hand.

The algorithm is the standard tree-support one (Cura's, and Orca's
TreeSupport3D), reduced to its essentials:

  1. per layer, the OVERHANG is whatever the layer covers that the layer below
     could not reach: region_i minus (region_{i-1} grown by the horizontal
     distance one layer of the maximum overhang angle buys you).
  2. seed nodes on the overhang. Each node is a point with a radius.
  3. walk DOWNWARD. Each layer, a node may move horizontally by at most
     `layer * tan(angle)` -- so branches lean, but never further than they can
     be printed. They lean toward the nearest place they can rest.
  4. nodes that come within reach MERGE, and the merged node carries the
     combined load, so its radius grows. That is what makes it a tree rather
     than a forest of posts.
  5. a node may never enter the model, dilated by the clearance. That is the
     collision constraint, and it is why branches curve around a part instead
     of through it.

Orca's version of this is 18,571 lines. Most of that is performance, multi
material, interfaces and years of edge cases. The shape of the thing is small.
"""
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from . import path as P


def route_around(a, b, obstacle, pad=0.35):
    """Shortest path from a to b that does not enter `obstacle`.

    A straight web between two branches on opposite sides of a part cannot
    exist -- so go AROUND. The free space is the plane minus the part, and the
    shortest route through it bends around the obstacle's corners, so a
    visibility graph over those corners plus the two endpoints gives it
    exactly. Returns a polyline; [a, b] when the straight shot is already
    clear.
    """
    seg = LineString([a, b])
    if obstacle is None or not seg.intersects(obstacle):
        return [np.asarray(a, float), np.asarray(b, float)]
    ring = obstacle.buffer(pad).simplify(0.25)
    verts = []
    for g in ([ring] if ring.geom_type == "Polygon" else ring.geoms):
        verts += list(g.exterior.coords)[:-1]
    if not verts:
        return None
    pts = [np.asarray(a, float)] + [np.asarray(v, float) for v in verts] \
        + [np.asarray(b, float)]
    n = len(pts)
    blocked = obstacle.buffer(-1e-6)

    def visible(i, j):
        s = LineString([pts[i], pts[j]])
        return not s.crosses(blocked) and not s.within(blocked)

    import heapq
    dist = {0: 0.0}
    prev = {}
    pq = [(0.0, 0)]
    seen = set()
    while pq:
        d, i = heapq.heappop(pq)
        if i in seen:
            continue
        seen.add(i)
        if i == n - 1:
            break
        for j in range(n):
            if j in seen or j == i or not visible(i, j):
                continue
            nd = d + float(np.hypot(*(pts[i] - pts[j])))
            if nd < dist.get(j, 1e18):
                dist[j] = nd
                prev[j] = i
                heapq.heappush(pq, (nd, j))
    if n - 1 not in dist:
        return None
    path, k = [], n - 1
    while k != 0:
        path.append(pts[k])
        k = prev[k]
    path.append(pts[0])
    return path[::-1]


class Node:
    __slots__ = ("xy", "r", "load")

    def __init__(self, xy, r, load=1.0):
        self.xy = np.asarray(xy, float)
        self.r = r
        self.load = load


def _regions(mesh, layer):
    """Every layer's solid cross-section, bottom-up."""
    lo, hi = mesh.bounds[0][2], mesh.bounds[1][2]
    n = int(np.floor((hi - lo) / layer))
    out = []
    for i in range(n):
        r = P.layer_region(mesh, lo + (i + 0.5) * layer)
        out.append(None if (r is None or r.is_empty) else r)
    return out


def generate(mesh, layer=0.28, angle=40.0, tip_r=0.7, max_r=2.6,
             clearance=0.55, z_gap=0.30, merge_slack=0.8, seed_step=3.0,
             min_overhang=1.2, attract=14.0, web=0.5, web_max=18.0):
    """Grow a support tree. Returns [polygon-or-None] per layer, bottom-up."""
    regs = _regions(mesh, layer)
    n = len(regs)
    step = layer * np.tan(np.radians(angle))       # horizontal reach per layer
    gap_layers = max(1, int(round(z_gap / layer)))

    # --- 1. overhangs: what each layer adds that the one below cannot hold
    seeds = {}
    for i in range(1, n):
        cur, below = regs[i], regs[i - 1]
        if cur is None:
            continue
        held = below.buffer(step) if below is not None else None
        over = cur if held is None else cur.difference(held)
        if over.is_empty or over.area < min_overhang:
            continue
        pts = []
        for g in ([over] if over.geom_type == "Polygon" else over.geoms):
            if g.area < min_overhang:
                continue
            minx, miny, maxx, maxy = g.bounds
            xs = np.arange(minx, maxx + seed_step, seed_step)
            ys = np.arange(miny, maxy + seed_step, seed_step)
            for x in xs:
                for y in ys:
                    if g.contains(Point(x, y)):
                        pts.append((x, y))
            if not pts:
                pts.append((g.representative_point().x,
                            g.representative_point().y))
        if pts:
            seeds[i] = pts

    # --- 2. walk down, leaning, merging, avoiding the part
    out = [None] * n
    active = []
    for i in range(n - 1, -1, -1):
        # nodes born here, a gap below the surface they hold up
        for j in (i + gap_layers,):
            for p in seeds.get(j, ()):
                active.append(Node(p, tip_r))
        if not active:
            continue

        keep = regs[i].buffer(clearance) if regs[i] is not None else None
        for nd in active:
            # lean toward the axis of the plate; that is the direction that
            # eventually gets a branch home
            if keep is not None and keep.contains(Point(*nd.xy)):
                # inside the part: push straight out to the nearest legal spot
                b = keep.boundary
                d = b.interpolate(b.project(Point(*nd.xy)))
                v = np.array([d.x, d.y]) - nd.xy
                L = np.hypot(*v)
                if L > 1e-9:
                    nd.xy = nd.xy + v / L * min(step, L + 0.01)
            else:
                # Branches merge because they are drawn TOWARDS EACH OTHER on
                # the way down, not because they happen to collide. Without
                # this the nodes descend in parallel and you get a forest of
                # posts: measured 44 islands at the plate and 2 at the cap,
                # which is a tree upside down.
                others = [o for o in active if o is not nd]
                if others:
                    d = np.array([np.hypot(*(o.xy - nd.xy)) for o in others])
                    k = int(np.argmin(d))
                    if d[k] < attract:
                        v = others[k].xy - nd.xy
                        nd.xy = nd.xy + v / max(d[k], 1e-9) * min(step, d[k] / 2)
                        continue
                pull = -nd.xy / max(np.hypot(*nd.xy), 1e-9)
                nd.xy = nd.xy + pull * step * 0.35

        # --- 3. merge
        merged = []
        for nd in sorted(active, key=lambda a: -a.r):
            for m in merged:
                if np.hypot(*(m.xy - nd.xy)) < m.r + nd.r + merge_slack:
                    w = m.load + nd.load
                    m.xy = (m.xy * m.load + nd.xy * nd.load) / w
                    m.load = w
                    m.r = min(max_r, tip_r * np.sqrt(w))
                    break
            else:
                merged.append(nd)
        active = merged

        for nd in active:
            nd.r = min(max_r, max(nd.r, tip_r * np.sqrt(nd.load)))

        shapes = [Point(*nd.xy).buffer(nd.r, quad_segs=16) for nd in active]

        # WEB THE BRANCHES TOGETHER.
        #
        # Separate branches cannot be joined by a toolpath without extruding
        # across open air -- there is nothing under the connector. Threading
        # them anyway is how you get 266 connectors averaging 7.8 mm crossing
        # the model and thin air, which is what the first version did.
        #
        # So do not connect the PATH, connect the STRUCTURE. A thin web grown
        # between adjacent branches is real material with real material beneath
        # it, because the nodes move only a fraction of a millimetre per layer
        # and the web moves with them. The support then presents ONE region per
        # layer and the ordinary fill walks it -- no crossing, nothing to hold
        # up, and the whole tree lifts off as one piece.
        #
        # Minimum spanning tree, so it is the least webbing that connects
        # everything: n-1 members, never a redundant one.
        if web > 0 and len(active) > 1:
            pts = np.array([nd.xy for nd in active])
            reached = [0]
            rest = list(range(1, len(active)))
            while rest:
                best = None
                for a in reached:
                    for b in rest:
                        d = float(np.hypot(*(pts[a] - pts[b])))
                        if best is not None and d >= best[0]:
                            continue
                        # GO AROUND. A straight web that hits the part is not
                        # a dead end, it is a detour: route it through the free
                        # space instead of giving up and leaving two islands.
                        route = route_around(pts[a], pts[b], keep)
                        if route is None:
                            continue
                        d = float(sum(np.hypot(*(route[k + 1] - route[k]))
                                      for k in range(len(route) - 1)))
                        if best is not None and d >= best[0]:
                            continue
                        best = (d, a, b, route)
                if best is None:            # nothing reachable at all
                    break
                d, a, b, route = best
                rest.remove(b)
                reached.append(b)
                if d <= web_max:
                    shapes.append(LineString(route).buffer(web / 2,
                                                           cap_style=2))

        discs = unary_union(shapes)
        if keep is not None:
            discs = discs.difference(keep)
        out[i] = None if discs.is_empty else discs
    return out
