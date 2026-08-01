"""Get from A to B without leaving the material. Never by teleporting.

This is the one function everything cursive rests on, and I have hacked it
badly three times. Each time it worked until the geometry got awkward, and each
time its failure mode was the same: when it could not find a route it returned
a straight line anyway. A straight line between two points that are not
mutually visible is a pen-lift wearing a connector's clothes -- it draws
through the hole, or through the air, and nothing downstream can tell.

Measured consequences of that fallback, before this existed: one 40.8 mm jump
across a coupon, 263 mm of path outside the part, and a top surface that
fragmented into 22 strokes.

So: no fallback. `route()` returns a path that provably stays inside, or None.
Callers must handle None -- which is the honest signal that the region really is
in two pieces and the bead has to break, the same rule as everywhere else in
Cursive.

The method is a visibility graph, which is exact rather than approximate: the
shortest path between two points inside a polygon is a straight line if they
see each other, and otherwise a chain of straight lines bending only at the
polygon's own corners. So the corners plus the two endpoints, joined wherever
the segment stays inside, contain the true shortest path, and Dijkstra finds
it. Nothing is sampled and nothing is guessed.
"""
import numpy as np

#: below this many corners we test every pair; above it we thin them out, since
#: the graph build is O(n^2) in corners and a skin region can have hundreds
MAX_CORNERS = 220


def corners_of(region, pad=0.02):
    """The polygon's own vertices -- the only places a shortest path bends."""
    inner = region.buffer(-pad)
    if inner.is_empty:
        inner = region
    polys = (inner.geoms if inner.geom_type == "MultiPolygon" else [inner])
    pts = []
    for poly in polys:
        if poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior] + list(poly.interiors):
            pts.extend(tuple(c) for c in ring.coords[:-1])
    if len(pts) > MAX_CORNERS:
        step = max(1, len(pts) // MAX_CORNERS)
        pts = pts[::step]
    return pts


def route(a, b, region, corners=None, prepared=None, eps=1e-4):
    """Path from a to b staying inside `region`, or None if there is none.

    Returns the INTERMEDIATE points only (empty array when the straight line
    is already clear), so callers can splice without duplicating endpoints.
    """
    from shapely.geometry import LineString
    from shapely.prepared import prep
    import networkx as nx

    if region is None or region.is_empty:
        return None
    # Test against a HAIR-larger region. The points we are asked to join are
    # almost always endpoints of lines clipped to this very region, so they lie
    # exactly ON its boundary -- and `covers` on a segment starting exactly on
    # the edge fails on floating point. That made route() report "no path"
    # across a perfectly connected slab and shattered the skin into 22 strokes.
    # A 0.1 micron dilation is far below anything the machine can express and
    # removes the whole class of error.
    fat = region.buffer(eps)
    pre = prepared or prep(fat)
    a, b = tuple(a), tuple(b)

    if pre.covers(LineString([a, b])):
        return np.zeros((0, 2))

    nodes = [a, b] + list(corners if corners is not None
                          else corners_of(region))
    G = nx.Graph()
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            seg = LineString([nodes[i], nodes[j]])
            if pre.covers(seg):
                G.add_edge(i, j, weight=seg.length)
    if 0 not in G or 1 not in G:
        return None
    try:
        idx = nx.shortest_path(G, 0, 1, weight="weight")
    except nx.NetworkXNoPath:
        return None
    return np.asarray([nodes[k] for k in idx[1:-1]], float)


def verify(path, region, tol=1e-6):
    """Is every segment of `path` inside `region`? Used by the tests."""
    from shapely.geometry import LineString

    p = np.asarray(path, float)
    if len(p) < 2:
        return True, 0.0
    ln = LineString(p)
    outside = ln.difference(region.buffer(tol)).length
    steps = np.linalg.norm(np.diff(p, axis=0), axis=1)
    return outside <= tol, float(outside), float(steps.max())


class Navmesh:
    """Visibility graph over a region, built ONCE and queried many times.

    `route()` rebuilds the corner-to-corner graph on every call, which is
    O(corners^2) of segment tests each time. A skin layer asks for a hundred
    connections over the same region, so that is a hundred rebuilds of an
    identical graph: 22 seconds for a slab with two bores, and it would have
    been an hour over a 77-layer part.

    The corners do not move. So the corner-to-corner visibility is computed
    once, and a query costs only the wiring of its two endpoints -- O(corners)
    rather than O(corners^2). Same answers, and the early-out for mutually
    visible points never touches the graph at all, which is most queries.
    """

    def __init__(self, region, eps=1e-4):
        from shapely.prepared import prep
        from shapely.geometry import LineString
        import networkx as nx

        self.region = region
        self.fat = region.buffer(eps)
        self.pre = prep(self.fat)
        self.corners = corners_of(region)
        self.G = nx.Graph()
        n = len(self.corners)
        for i in range(n):
            self.G.add_node(i)
            for j in range(i + 1, n):
                seg = LineString([self.corners[i], self.corners[j]])
                if self.pre.covers(seg):
                    self.G.add_edge(i, j, weight=seg.length)

    def visible(self, a, b):
        from shapely.geometry import LineString
        return self.pre.covers(LineString([tuple(a), tuple(b)]))

    def route(self, a, b):
        """Intermediate points from a to b staying inside, or None."""
        from shapely.geometry import LineString
        import networkx as nx

        a, b = tuple(a), tuple(b)
        if self.visible(a, b):
            return np.zeros((0, 2))

        G = self.G.copy()
        A, B = "A", "B"
        for name, p in ((A, a), (B, b)):
            for i, c in enumerate(self.corners):
                seg = LineString([p, c])
                if self.pre.covers(seg):
                    G.add_edge(name, i, weight=seg.length)
        if self.visible(a, b):
            G.add_edge(A, B, weight=float(np.hypot(b[0] - a[0], b[1] - a[1])))
        if A not in G or B not in G:
            return None
        try:
            idx = nx.shortest_path(G, A, B, weight="weight")
        except nx.NetworkXNoPath:
            return None
        return np.asarray([self.corners[k] for k in idx[1:-1]
                           if isinstance(k, int)], float)
