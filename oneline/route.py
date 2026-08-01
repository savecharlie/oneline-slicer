"""One continuous walk over everything a layer has to print.

This is the general version of what `path.chain` does for nested contours. The
problem has a name -- **Route Inspection**, or the Chinese Postman problem:
given a set of edges that must all be traversed, find the shortest closed walk
that covers them, adding as little as possible.

Our layer is exactly that. The walls are required edges. The infill is required
edges. What we add is connectors. `chain` is the special case where every
required edge is a closed loop nested inside another, so a spanning tree suffices
and the answer is always one walk. Once infill is in the mix the required edges
are open segments in the interior and a tree is no longer enough -- parity is.

The construction, and why each step is there:

  1. **Node the network at its crossings.** Two lines that cross are not two
     lines, they are four half-lines meeting at a junction the walk may pass
     straight through. This step alone does most of the work: measured on a
     maze-disc layer, noding the adaptive-cubic lattice turned 43 segments into
     569 edges over 220 nodes and left EVERY interior node at even degree
     (4, 8 and 12). Even degree is precisely the condition for a walk to enter
     and leave freely, so the entire interior costs nothing to traverse.

  2. **Connect the components.** Noding does not join pieces that never touch.
     Cheapest legal hop between components, chosen by Prim's -- the same step
     `chain` already does, just over components instead of contours.

  3. **Fix the parity.** After 1 and 2 the only odd-degree nodes are the loose
     ends -- and on a real layer all of them lie half a line width in from the
     boundary, which is exactly where the innermost wall runs. A walk cannot
     both arrive at and leave an odd node the right number of times, so each
     odd node must be visited once more: pair them up by minimum-weight
     matching over shortest paths, and duplicate the edges along each path.
     Because those paths run along the wall, which is being printed anyway,
     this is an ordering cost rather than extra plastic.

  4. **Euler circuit.** Now every node is even and the graph is connected, so a
     closed walk covering every edge exists, and Hierholzer's algorithm finds
     it.

Every emitted piece is tagged with how it should be printed:

    "required"   real geometry -- extrude
    "connector"  a hop we added to join components -- extrude if legal, else travel
    "retrace"    an edge covered a second time by the parity fix -- do NOT
                 extrude again, it is already there; travel or move at zero flow

That last tag is the whole reason this module returns tags instead of a bare
polyline. A Chinese Postman solution traverses some edges twice, and a slicer
that extrudes on both passes has quietly doubled the material there.
"""
import math

import numpy as np

SNAP = 3          # decimal places for welding coincident endpoints (1 um)
ARC_MM = 2.0      # a closed loop is cut into arcs this long, so that it has
                  # dense attachment points. This is NOT cosmetic: a connector
                  # can only join at a NODE, so with too few arcs the nearest
                  # node between two concentric rings 0.6 mm apart can be a
                  # quarter-circumference away and the join is refused as
                  # "too far". At 4 arcs per loop the maze disc reported 48 of
                  # 50 components with no legal link and paid 545 travels.
MIN_EDGE = 1e-4


def _key(p):
    return (round(float(p[0]), SNAP), round(float(p[1]), SNAP))


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def node_network(paths):
    """Split every path at every crossing with every other path.

    Returns a list of Nx2 arrays whose interiors no longer intersect. Shapely's
    `unary_union` does exactly this for linework and does it properly (it is a
    planar noding, not a pairwise split), which matters because three lines
    through one point must produce one node, not three.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    lines = []
    for p in paths:
        p = np.asarray(p, float)
        if len(p) < 2:
            continue
        # drop repeated points; a zero-length segment makes shapely unhappy
        keep = np.r_[True, (np.abs(np.diff(p, axis=0)) > 1e-12).any(axis=1)]
        p = p[keep]
        if len(p) >= 2:
            lines.append(LineString(p))
    if not lines:
        return []
    u = unary_union(lines)
    geoms = list(u.geoms) if u.geom_type.startswith("Multi") else [u]
    return [np.asarray(g.coords, float) for g in geoms
            if g.geom_type == "LineString" and g.length > MIN_EDGE]


def build(paths):
    """Noded network -> a MultiGraph whose edges carry their geometry."""
    import networkx as nx

    G = nx.MultiGraph()
    for arr in node_network(paths):
        a, b = _key(arr[0]), _key(arr[-1])
        length = float(np.linalg.norm(np.diff(arr, axis=0), axis=1).sum())
        if a == b and length <= MIN_EDGE:
            continue
        if a == b:
            # A closed loop is a single self-edge with exactly one node, and a
            # component with one node can only ever be joined to the rest by a
            # BRIDGE -- and a bridge must be crossed twice (that is a theorem,
            # not a shortcoming of the search). Splitting the loop into arcs
            # gives it several distinct nodes, so it can be SPLICED instead:
            # in on one connector, round the loop, out on another. Zero
            # retrace. This is the same move `chain` makes on nested contours.
            n = max(int(_length(arr) / ARC_MM), 2)
            for piece in _split_closed(arr, n):
                G.add_edge(_key(piece[0]), _key(piece[-1]), geom=piece,
                           length=_length(piece), kind="required")
            continue
        G.add_edge(a, b, geom=arr, length=length, kind="required")
    return G


def _split_closed(arr, n):
    """Cut a closed polyline into `n` arcs of roughly equal length."""
    arr = np.asarray(arr, float)
    seg = np.linalg.norm(np.diff(arr, axis=0), axis=1)
    cum = np.r_[0.0, np.cumsum(seg)]
    total = cum[-1]
    if total <= MIN_EDGE or len(arr) < n + 1:
        return [arr]
    cuts = [int(np.searchsorted(cum, total * k / n)) for k in range(n)]
    cuts = sorted(set(min(max(c, 0), len(arr) - 1) for c in cuts))
    if len(cuts) < 2:
        return [arr]
    out = []
    for k in range(len(cuts)):
        i, j = cuts[k], cuts[(k + 1) % len(cuts)]
        piece = arr[i:j + 1] if j > i else np.vstack([arr[i:], arr[1:j + 1]])
        if len(piece) >= 2 and _length(piece) > MIN_EDGE:
            out.append(piece)
    return out or [arr]


def connect_components(G, legal=None, limit=float("inf")):
    """Prim's over components: cheapest legal hop until the graph is connected.

    `legal(a, b)` says whether we may extrude from a to b (short, and over
    material that already exists). A hop that is not legal is still added when
    nothing better exists -- the layer must be printed either way -- but it is
    tagged so the emitter travels instead of drawing through the air.
    """
    import networkx as nx

    comps = [set(c) for c in nx.connected_components(G)]
    if len(comps) <= 1:
        return G, 0

    added = 0
    while len(comps) > 1:
        pairs = []
        for i in range(1, len(comps)):
            for a in comps[0]:
                for b in comps[i]:
                    pairs.append((_dist(a, b), a, b, i))
        pairs.sort(key=lambda t: t[0])

        # Prefer the closest LEGAL pair, not merely the closest pair. Taking
        # the nearest one and travelling when it happened to be illegal cost
        # 545 travels on the maze disc -- the nearest gap between two pieces is
        # very often the one that cuts across a corridor, while a legal join a
        # millimetre further along exists and is free.
        chosen = None
        for cand in pairs:
            if legal is None:
                if cand[0] <= limit:
                    chosen = cand
                    break
            elif legal(cand[1], cand[2]):
                chosen = cand
                break
        d, a, b, i = chosen if chosen else pairs[0]

        # ONE connector, deliberately. A second connector at distinct nodes
        # looks like a splice but is not: it leaves FOUR odd nodes instead of
        # zero, and the parity fix then has to pay for them with paths through
        # the components. Measured -- it doubled the number of flow stops. A
        # join between genuinely disjoint pieces is a bridge, and an Euler walk
        # crosses a bridge twice; that is a theorem, so the only real cure is
        # to have no bridge, i.e. let the infill touch the walls.
        ok = bool(legal(a, b)) if legal else (d <= limit)
        G.add_edge(a, b, geom=np.array([a, b], float), length=d,
                   kind="connector" if ok else "travel")
        added += 1
        comps[0] |= comps[i]
        comps.pop(i)
    return G, added


def fix_parity(G):
    """Make every degree even by duplicating shortest paths between odd nodes.

    The pairing is a minimum-weight perfect matching over the odd nodes, with
    the shortest path through the graph as the cost. Duplicated edges are
    retagged `retrace`: the geometry is already on the plate, so the second
    pass must not extrude.
    """
    import networkx as nx

    odd = [n for n, d in G.degree() if d % 2]
    if not odd:
        return G, 0, 0.0

    # shortest paths among the odd nodes only
    H = nx.Graph()
    for i, s in enumerate(odd):
        lengths, paths = nx.single_source_dijkstra(G, s, weight="length")
        for t in odd[i + 1:]:
            if t in lengths:
                H.add_edge(s, t, weight=lengths[t], path=paths[t])
    if H.number_of_edges() == 0:
        return G, 0, 0.0

    match = nx.min_weight_matching(H)

    cost = 0.0
    for s, t in match:
        path = H[s][t]["path"]
        cost += H[s][t]["weight"]
        for u, v in zip(path[:-1], path[1:]):
            # duplicate the cheapest parallel edge between u and v
            k, data = min(G[u][v].items(), key=lambda kv: kv[1]["length"])
            geom = data["geom"]
            if _key(geom[0]) != u:
                geom = geom[::-1]
            G.add_edge(u, v, geom=geom, length=data["length"], kind="retrace")
    return G, len(match), cost


def circuit(G, start=None):
    """Hierholzer's Euler circuit, emitted as tagged runs of points."""
    import networkx as nx

    if G.number_of_edges() == 0:
        return []
    if not nx.is_connected(G):
        raise ValueError("graph is not connected; call connect_components")
    if any(d % 2 for _, d in G.degree()):
        raise ValueError("odd degrees remain; call fix_parity")

    src = None
    if start is not None:
        s = (float(start[0]), float(start[1]))
        src = min(G.nodes, key=lambda n: _dist(n, s))

    out = []
    for u, v, k in nx.eulerian_circuit(G, source=src, keys=True):
        d = G[u][v][k]
        geom = d["geom"]
        if _key(geom[0]) != u:
            geom = geom[::-1]
        out.append((geom, d["kind"]))
    return out


def walk(paths, start=None, legal=None, limit=float("inf")):
    """The whole pipeline: node, connect, fix parity, walk.

    Returns (runs, stats) where runs is a list of (Nx2 points, kind).
    """
    G = build(paths)
    if G.number_of_edges() == 0:
        return [], dict(edges=0)

    import networkx as nx
    nodes0 = G.number_of_nodes()
    edges0 = G.number_of_edges()
    comps0 = nx.number_connected_components(G)
    odd0 = sum(1 for _, d in G.degree() if d % 2)

    G, n_conn = connect_components(G, legal, limit)
    G, n_pairs, retrace = fix_parity(G)
    runs = circuit(G, start)

    req = sum(d["length"] for _, _, d in G.edges(data=True)
              if d["kind"] == "required")
    add = sum(d["length"] for _, _, d in G.edges(data=True)
              if d["kind"] != "required")
    return runs, dict(
        nodes=nodes0, edges=edges0, components=comps0, odd=odd0,
        connectors=n_conn, parity_pairs=n_pairs, retrace_mm=retrace,
        required_mm=req, added_mm=add,
        overhead=(add / req if req else 0.0), runs=len(runs),
    )


def stitch(runs):
    """Collapse consecutive runs into one polyline where they already meet.

    The Euler circuit is one continuous walk by construction, so this is only
    a presentation step: it turns hundreds of tiny edges back into the handful
    of long polylines a human (or a gcode viewer) wants to look at. Kind
    changes force a break, because the emitter treats them differently.
    """
    out = []
    for geom, kind in runs:
        if out and out[-1][1] == kind and _key(out[-1][0][-1]) == _key(geom[0]):
            out[-1] = (np.vstack([out[-1][0], geom[1:]]), kind)
        else:
            out.append((np.asarray(geom, float), kind))
    return out


def anchor_ends(segments, boundary, max_arc=None):
    """Pair every loose infill end along the boundary, so NOTHING is odd.

    This is the answer to "why retrace at all". A Chinese Postman solution
    duplicates edges to fix parity, and a duplicated edge is motion that
    deposits nothing -- the nozzle traces plastic it already laid. That is
    strictly worse than not needing the fix.

    The odd nodes are never in the interior; the lattice self-crosses and every
    crossing is even. They are the loose ends where infill lines stop at the
    boundary, each one a T-junction of degree 3. So instead of paying for them
    afterwards, remove them: run an arc ALONG the boundary from one loose end
    to the next, and both become degree 4.

    The arc is not a trick to satisfy the arithmetic. It is `infill_anchor` --
    Orca spends `infill_anchor` / `infill_anchor_max` doing the same thing for
    the same reason, so infill is welded to the wall instead of merely touching
    it. So the material is doing structural work, where a retrace does none.
    The trade is the whole point:

        retrace   ~N mm of motion, zero material, flow stops N times
        anchor    ~N mm of motion, N mm of useful bead, flow never stops

    Same motion. One of them prints something.

    `segments` are the infill polylines; `boundary` is the region they were
    clipped to. Returns the arcs to add as required geometry.
    """
    from shapely.geometry import LineString, Point

    if not segments or boundary is None or boundary.is_empty:
        return []

    rings = []
    polys = (boundary.geoms if boundary.geom_type == "MultiPolygon"
             else [boundary])
    for poly in polys:
        rings.append(poly.exterior)
        rings.extend(poly.interiors)

    ends = []
    for s in segments:
        s = np.asarray(s, float)
        for pt in (s[0], s[-1]):
            ends.append(Point(float(pt[0]), float(pt[1])))

    # attach each end to its nearest ring, by arc position along that ring
    per_ring = {i: [] for i in range(len(rings))}
    for p in ends:
        i = min(range(len(rings)), key=lambda k: rings[k].distance(p))
        if rings[i].distance(p) > 1e-3:
            continue                       # not a boundary end; leave it
        per_ring[i].append(rings[i].project(p))

    out = []
    for i, ts in per_ring.items():
        ring = rings[i]
        ts = sorted(set(round(t, 6) for t in ts))
        if len(ts) < 2:
            continue
        L = ring.length
        # pair consecutive ends; the choice of parity (0-1,2-3.. vs 1-2,3-4..)
        # is the cheaper of the two ways to pair points on a cycle
        gaps = [ts[(k + 1) % len(ts)] - ts[k] for k in range(len(ts) - 1)]
        gaps.append(L - ts[-1] + ts[0])
        even = sum(gaps[0::2])
        odd = sum(gaps[1::2])
        offset = 0 if even <= odd else 1
        n = len(ts)
        for k in range(offset, offset + n, 2):
            a, b = ts[k % n], ts[(k + 1) % n]
            arc = _arc(ring, a, b)
            if arc is None:
                continue
            if max_arc is not None and _length(arc) > max_arc:
                continue
            out.append(arc)
    return out


def _arc(ring, t0, t1):
    """The piece of `ring` from arc-length t0 to t1, going forwards."""
    L = ring.length
    if abs(t1 - t0) < 1e-9:
        return None
    coords = np.asarray(ring.coords, float)
    # cumulative arc length of the ring's vertices
    seg = np.linalg.norm(np.diff(coords, axis=0), axis=1)
    cum = np.r_[0.0, np.cumsum(seg)]
    if t1 < t0:
        t1 += L
    ts = np.linspace(t0, t1, max(int((t1 - t0) / 0.3) + 2, 2))
    pts = []
    for t in ts:
        tt = t % L
        j = int(np.searchsorted(cum, tt) - 1)
        j = min(max(j, 0), len(seg) - 1)
        f = (tt - cum[j]) / seg[j] if seg[j] > 0 else 0.0
        pts.append(coords[j] + f * (coords[j + 1] - coords[j]))
    a = np.asarray(pts, float)
    keep = np.r_[True, (np.abs(np.diff(a, axis=0)) > 1e-9).any(axis=1)]
    a = a[keep]
    return a if len(a) >= 2 else None


def _length(a):
    return float(np.linalg.norm(np.diff(a, axis=0), axis=1).sum())
