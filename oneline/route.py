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
        G.add_edge(a, b, geom=arr, length=length, kind="required")
    return G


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
        best = None
        for i in range(1, len(comps)):
            for a in comps[0]:
                for b in comps[i]:
                    d = _dist(a, b)
                    if best is None or d < best[0]:
                        best = (d, a, b, i)
        d, a, b, i = best
        ok = bool(legal(a, b)) if legal else (d <= limit)
        G.add_edge(a, b, geom=np.array([a, b], float), length=d,
                   kind="connector" if ok else "travel")
        comps[0] |= comps[i]
        comps.pop(i)
        added += 1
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
