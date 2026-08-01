"""The skeleton half of Arachne: where the beads go when the wall varies.

Ported from OrcaSlicer, src/libslic3r/Arachne/SkeletalTrapezoidation.{cpp,hpp}
(AGPL-3.0; the Arachne files carry Ultimaker's own AGPL notice -- see NOTICE).

`beading.py` already answers *how many beads and how wide* for a given
thickness. This answers *where*, which is the part that needs the medial axis:
you cannot know the local wall thickness of an arbitrary polygon without it.

**Two earlier attempts at this failed, and both failed the same way.** I tried
to replace the Voronoi with a raster distance field, twice, on the grounds that
a distance transform also gives distance-to-boundary. It does -- at pixel
resolution, on a grid, with no topology. What it does not give is the *skeleton
graph*: which ridge connects to which, where the thickness is locally maximal,
and where a bead count must transition. Both attempts made the voids six times
worse (2.2% -> 14.7%). The third attempt is this one, and it uses the real
thing.

`pyvoronoi` wraps **boost::polygon**'s Voronoi -- the same library Orca calls.
So this is not an approximation of their diagram, it is their diagram.

The pipeline, following the C++:

    segments -> Voronoi -> keep the primary edges (the medial axis proper)
    -> distance_to_boundary at every vertex
    -> classify each edge central / non-central   (`updateIsCentral`)
    -> bead count from thickness at central nodes (`updateBeadCount`)

Central is not a tidy-up. A Voronoi of a polygon contains a spur running into
every convex corner, and those spurs are not wall -- they are the corner itself.
Orca's test, transcribed: an edge is central when the change in distance along
it is small compared to its length,

    dR < dD * sin(transitioning_angle / 2)

i.e. the ridge is running *along* the shape rather than diving into a corner.
An obtuse corner produces a spur that fails this test, which is exactly what
should happen.
"""
import math

import numpy as np

from ..beading import BeadingStrategy

#: pyvoronoi works in integers; 1000 gives micron resolution on millimetre input
SCALE = 1000


class Skeleton:
    """Medial axis of a polygon, annotated with thickness and bead count."""

    he = None                     # half-edge arrays; see build()

    def __init__(self, verts, edges, dist, central, bead_count, sites):
        self.verts = verts            # (N,2) float, mm
        self.edges = edges            # list of (i, j)
        self.dist = dist              # (N,) distance to boundary, mm
        self.central = central        # (E,) bool
        self.bead_count = bead_count  # (N,) int, -1 where unset
        self.sites = sites            # the input segments, mm

    @property
    def thickness(self):
        """Local wall thickness at each skeleton vertex."""
        return self.dist * 2.0

    def central_edges(self):
        return [e for e, c in zip(self.edges, self.central) if c]

    def stats(self):
        c = int(np.count_nonzero(self.central))
        bc = self.bead_count[self.bead_count >= 0]
        return dict(
            vertices=len(self.verts), edges=len(self.edges), central=c,
            noncentral=len(self.edges) - c,
            thickness_min=float(self.thickness.min()) if len(self.dist) else 0,
            thickness_max=float(self.thickness.max()) if len(self.dist) else 0,
            bead_counts=dict(zip(*[x.tolist() for x in
                                   np.unique(bc, return_counts=True)]))
            if len(bc) else {},
        )


def _rings(poly):
    out = [np.asarray(poly.exterior.coords, float)[:-1]]
    for r in poly.interiors:
        out.append(np.asarray(r.coords, float)[:-1])
    return out


def _seg_distance(p, a, b):
    """Distance from point p to segment ab."""
    ab = b - a
    L2 = float(ab @ ab)
    if L2 < 1e-18:
        return float(np.hypot(*(p - a)))
    t = max(0.0, min(1.0, float((p - a) @ ab) / L2))
    return float(np.hypot(*(p - (a + t * ab))))


def build(polygon, strategy=None, transitioning_angle=math.radians(50.0)):
    """Polygon -> Skeleton.  `constructFromPolygons` + the two update passes.

    `transitioning_angle` is Arachne's `transitioning_angle` setting; its
    default in Orca is 50 degrees and it appears here only through
    `sin(angle/2)`, the centrality cap.
    """
    import pyvoronoi

    strategy = strategy or BeadingStrategy(0.45)
    pv = pyvoronoi.Pyvoronoi(SCALE)

    segs = []
    for ring in _rings(polygon):
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            if np.hypot(*(b - a)) < 1e-9:
                continue
            segs.append((a, b))
            pv.AddSegment([[float(a[0]), float(a[1])],
                           [float(b[0]), float(b[1])]])
    if not segs:
        return None
    pv.Construct()

    vs = pv.GetVertices()
    verts = np.array([[v.X, v.Y] for v in vs], float)
    if not len(verts):
        return None

    # distance_to_boundary: every Voronoi vertex is equidistant from the sites
    # that define it, so the nearest input segment gives it directly.
    A = np.array([s[0] for s in segs])
    B = np.array([s[1] for s in segs])
    dist = np.empty(len(verts))
    for k, p in enumerate(verts):
        ab = B - A
        L2 = np.einsum("ij,ij->i", ab, ab)
        t = np.clip(np.einsum("ij,ij->i", p - A, ab) / np.maximum(L2, 1e-18),
                    0, 1)
        proj = A + t[:, None] * ab
        dist[k] = float(np.hypot(*(p - proj).T).min())

    inside = np.array([polygon.contains(_pt(p)) for p in verts])

    # HALF-EDGE structure, not a set of undirected edges.
    #
    # Arachne is written against a half-edge graph and leans on it constantly:
    # `generateTransitionEnd` recurses through `edge.next` and
    # `edge.twin->next`, and `generateTransitionMids` can safely SKIP downhill
    # edges only because the uphill twin is guaranteed to exist. Storing each
    # edge once broke that -- transcribing the skip literally discarded every
    # edge whose stored direction ran downhill and silently found zero
    # transitions. Patching each site with a swap works until the traversal
    # itself is the algorithm, which is where the ends are. So: build the real
    # thing.
    #
    # We do not have to construct it. boost::polygon already did -- `twin` is
    # given directly, and a cell's `edges` are the ordered ring around it,
    # which IS `next`. Orca reads the same relations off the same library.
    raw = pv.GetEdges()
    he_from = np.full(len(raw), -1, int)
    he_to = np.full(len(raw), -1, int)
    he_twin = np.full(len(raw), -1, int)
    he_next = np.full(len(raw), -1, int)
    for k, e in enumerate(raw):
        he_from[k], he_to[k], he_twin[k] = e.start, e.end, e.twin
    for cell in pv.GetCells():
        ring = [k for k in cell.edges if 0 <= k < len(raw)]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            he_next[a] = b

    def usable(k):
        i, j = he_from[k], he_to[k]
        return (raw[k].is_primary and 0 <= i < len(verts) and
                0 <= j < len(verts) and i != j and inside[i] and inside[j])

    # `edges` keeps ONE direction per pair for the undirected views that want
    # it (rendering, stats); the half-edge arrays above are the real structure.
    edges, seen = [], set()
    for k in range(len(raw)):
        if not usable(k):
            continue
        i, j = int(he_from[k]), int(he_to[k])
        if (j, i) in seen:
            continue
        seen.add((i, j))
        edges.append((i, j))

    # updateIsCentral, transcribed
    cap = math.sin(transitioning_angle * 0.5)
    outer_filter = strategy.transition_thickness(0) / 2.0
    central = np.zeros(len(edges), bool)
    for k, (i, j) in enumerate(edges):
        if max(dist[i], dist[j]) < outer_filter:
            continue
        dR = abs(dist[j] - dist[i])
        dD = float(np.hypot(*(verts[j] - verts[i])))
        central[k] = dR < dD * cap

    # updateBeadCount: only on nodes reached by a central edge
    bead = np.full(len(verts), -1, int)
    for k, (i, j) in enumerate(edges):
        if central[k]:
            for n in (i, j):
                bead[n] = strategy.optimal_bead_count(dist[n] * 2.0)
    sk = Skeleton(verts, edges, dist, central, bead, segs)
    sk.he = dict(v_from=he_from, v_to=he_to, twin=he_twin, next=he_next,
                 usable=np.array([usable(k) for k in range(len(raw))]))
    return sk


def _pt(p):
    from shapely.geometry import Point
    return Point(float(p[0]), float(p[1]))


class Transition:
    """Where along a skeleton edge the bead count changes.

    `SkeletalTrapezoidation::TransitionMiddle`. The wall does not jump from n
    beads to n+1 at a point -- Arachne spreads the change over a transition
    length so the new bead grows in rather than appearing. This records the
    MIDDLE of that change; the ends come later.
    """

    __slots__ = ("edge", "pos", "lower_bead_count", "mid_r")

    def __init__(self, edge, pos, lower_bead_count, mid_r):
        self.edge = edge                        # index into Skeleton.edges
        self.pos = pos                          # mm along the edge from `from`
        self.lower_bead_count = lower_bead_count
        self.mid_r = mid_r                      # distance-to-boundary there

    def point(self, sk):
        i, j = sk.edges[self.edge]
        a, b = sk.verts[i], sk.verts[j]
        L = float(np.hypot(*(b - a)))
        t = 0.0 if L < 1e-12 else self.pos / L
        return a + (b - a) * t

    def __repr__(self):
        return (f"<Transition {self.lower_bead_count}->"
                f"{self.lower_bead_count + 1} at r={self.mid_r:.3f}>")


def transition_mids(sk, strategy):
    """`generateTransitionMids`, transcribed.

    Only central edges running from a LOWER distance-to-boundary to a higher
    one are considered. The C++ can simply SKIP `start_R > end_R` because its
    graph is a half-edge structure and the uphill twin always exists. We store
    each edge once, so skipping would silently drop every edge whose stored
    direction happens to run downhill -- which on the wedge was all of them,
    and the first run found zero transitions. Orient instead of skip.

    The position is a straight linear interpolation: the distance-to-boundary
    varies linearly along a Voronoi edge, so the point where it reaches the
    transition thickness is found by proportion, not by search.
    """
    out = []
    for k, (i, j) in enumerate(sk.edges):
        if not sk.central[k]:
            continue
        if sk.dist[i] > sk.dist[j]:
            i, j = j, i                 # orient uphill; see the note above
            flipped = True
        else:
            flipped = False
        start_r, end_r = sk.dist[i], sk.dist[j]
        if start_r == end_r:
            continue
        sb, eb = sk.bead_count[i], sk.bead_count[j]
        if sb < 0 or eb < 0 or sb == eb:
            continue
        edge_size = float(np.hypot(*(sk.verts[j] - sk.verts[i])))
        for c in range(int(sb), int(eb)):
            mid_r = strategy.transition_thickness(c) / 2.0
            mid_r = min(max(mid_r, start_r), end_r)
            denom = end_r - start_r
            mid_pos = edge_size * (mid_r - start_r) / denom if denom else 0.0
            # positions are stored measured from the edge's OWN start vertex
            out.append(Transition(k, edge_size - mid_pos if flipped else
                                  mid_pos, c, mid_r))
    return out
