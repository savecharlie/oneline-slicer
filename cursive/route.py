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


def build(paths, atomic=(), roles=None, atomic_roles=None):
    """Noded network -> a MultiGraph whose edges carry their geometry.

    `atomic` paths are NOT noded and become ONE edge each, so the walk must
    traverse them end to end in the order they were built.

    This exists because of the top surface. Orca's monotonic skin is smooth
    because its lines are laid in strict adjacency order -- each new bead
    against the previous one's warm edge. We build the skin as a serpentine
    that already has that order, and then the router THREW IT AWAY: noding
    split the strip into edges and the Euler circuit re-ordered them freely.
    Measured on the coupon's top layer, consecutive runs came out a median
    10.97 mm apart when they should be 0.60 -- adjacent lines printed minutes
    apart, which is exactly the rough surface Ivy was looking at.

    A single continuous bead and a monotonic surface are in genuine tension:
    one wants freedom to re-order, the other forbids it. Atomic edges are the
    reconciliation -- the strip keeps its internal order, and the circuit still
    gets to choose when to enter it and where to go next.
    """
    import networkx as nx

    G = nx.MultiGraph()

    # Feature identity has to survive the noding. `unary_union` splits geometry
    # but never MOVES it, so every noded edge still lies on exactly one input
    # path -- we just have to look up which. An STRtree makes that O(log n).
    #
    # Reconstructing the role afterwards from geometry does not work: the Euler
    # walk merges wall and infill into single runs, so a run is not one thing,
    # and classifying it by position left a third of the path at wall speed
    # when walls are a quarter of it. That cost 14.8 minutes against Orca's
    # 13.8 on a part where we lay 14% LESS path.
    lookup = None
    if roles:
        from shapely.geometry import LineString as _LS
        from shapely.strtree import STRtree
        geoms, tags = [], []
        for arr, role in zip(paths, roles):
            a = np.asarray(arr, float)
            if len(a) >= 2:
                geoms.append(_LS(a))
                tags.append(role)
        if geoms:
            tree = STRtree(geoms)

            def lookup(pt):
                try:
                    i = tree.nearest(pt)
                    return tags[int(i)]
                except Exception:
                    return None

    for arr, role in zip(atomic, atomic_roles or [None] * len(atomic)):
        arr = np.asarray(arr, float)
        if len(arr) < 2:
            continue
        a, b = _key(arr[0]), _key(arr[-1])
        L = _length(arr)
        if L <= MIN_EDGE:
            continue
        if a == b:
            # a closed atomic strip still needs two nodes to be enterable
            half = len(arr) // 2
            G.add_edge(a, _key(arr[half]), geom=arr[:half + 1],
                       length=_length(arr[:half + 1]), kind="required",
                       role=role)
            G.add_edge(_key(arr[half]), b, geom=arr[half:],
                       length=_length(arr[half:]), kind="required", role=role)
            continue
        G.add_edge(a, b, geom=arr, length=L, kind="required", role=role)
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
            role0 = None
            if lookup is not None:
                from shapely.geometry import Point as _P
                m = arr[len(arr) // 2]
                role0 = lookup(_P(float(m[0]), float(m[1])))
            for piece in _split_closed(arr, n):
                G.add_edge(_key(piece[0]), _key(piece[-1]), geom=piece,
                           length=_length(piece), kind="required", role=role0)
            continue
        role = None
        if lookup is not None:
            from shapely.geometry import Point as _P
            m = arr[len(arr) // 2]
            role = lookup(_P(float(m[0]), float(m[1])))
        G.add_edge(a, b, geom=arr, length=length, kind="required", role=role)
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


def _split_edge_at(G, u, v, k, pt):
    """Insert a node partway along an edge, keeping its geometry and tags.

    Returns the new node key, or an existing endpoint when `pt` lands on one.
    """
    from shapely.geometry import LineString, Point
    d = G[u][v][k]
    geom = np.asarray(d["geom"], float)
    if _key(geom[0]) != u:
        geom = geom[::-1]
    node = _key(tuple(pt))
    if node == u or node == v:
        return node
    ls = LineString(geom)
    t = ls.project(Point(pt))
    if t <= 1e-9 or t >= ls.length - 1e-9:
        return u if t <= 1e-9 else v
    # split the polyline at the projected distance, keeping every vertex
    run, first = 0.0, [geom[0]]
    second, done = [], False
    for p, q in zip(geom[:-1], geom[1:]):
        seg = float(np.hypot(*(q - p)))
        if not done and run + seg >= t:
            cut = np.asarray(ls.interpolate(t).coords[0], float)
            first.append(cut)
            second = [cut, q]
            done = True
        elif done:
            second.append(q)
        else:
            first.append(q)
        run += seg
    if not done:
        return v
    a1, a2 = np.asarray(first, float), np.asarray(second, float)
    G.remove_edge(u, v, k)
    for arr, x, y in ((a1, u, node), (a2, node, v)):
        if len(arr) >= 2:
            G.add_edge(x, y, geom=arr, length=_length(arr),
                       kind=d["kind"], role=d.get("role"))
    return node


def _closest_between(G, compA, compB):
    """Closest approach between two components, ANYWHERE along their edges.

    Node-to-node was the old question and it is the wrong one. The cursive skin
    reaches the router as a single edge with exactly two nodes, so a node-only
    search could join it to a wall only at its two far ends -- 22.26 mm on the
    coin's first layer -- while the skin runs 0.8 mm from that wall along its
    whole length. Measured: three breaks on layer 0, of 22.26, 11.33 and
    11.33 mm, every one of them reported "straight line stays on material".
    They were not gaps in the object. They were gaps in the question.
    """
    from shapely.geometry import LineString, Point
    from shapely.ops import nearest_points

    def edges_of(comp):
        out = []
        for u, v, k, d in G.edges(keys=True, data=True):
            if u in comp or v in comp:
                g = np.asarray(d["geom"], float)
                if len(g) >= 2:
                    out.append((u, v, k, LineString(g)))
        return out

    ea, eb = edges_of(compA), edges_of(compB)
    if not ea or not eb:
        return None
    best = None
    for ua, va, ka, la in ea:
        for ub, vb, kb, lb in eb:
            d = la.distance(lb)
            if best is None or d < best[0]:
                pa, pb = nearest_points(la, lb)
                best = (d, (pa.x, pa.y), (pb.x, pb.y),
                        (ua, va, ka), (ub, vb, kb))
    return best


def connect_components(G, legal=None, limit=float("inf"), w_touch=0.30):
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

        # If no node-to-node join was legal, ask the better question: where do
        # these two components come CLOSEST, anywhere along their edges? Split
        # whichever edges carry that closest approach and join there. See
        # `_closest_between` -- on the coin's first layer this turns a 22 mm
        # lift into a sub-millimetre step, because the skin was always running
        # alongside the wall and only its ENDS were far away.
        if chosen is None:
            near = _closest_between(G, comps[0], comps[i])
            if near is not None and (legal is None or legal(near[1], near[2])):
                d2, pa, pb, ea, eb = near
                na = _split_edge_at(G, ea[0], ea[1], ea[2], pa)
                # the first split can renumber keys on the second edge, so
                # re-resolve it rather than trusting the stale (u, v, k)
                if G.has_edge(eb[0], eb[1], eb[2]):
                    nb = _split_edge_at(G, eb[0], eb[1], eb[2], pb)
                else:
                    nb = _key(tuple(pb))
                if na in G and nb in G:
                    # TOUCHING IS NOT BRIDGING.
                    #
                    # This file already knows the answer and says so a few
                    # lines down: "A join between genuinely disjoint pieces is
                    # a bridge, and an Euler walk crosses a bridge twice; that
                    # is a theorem, so the only real cure is to have no bridge,
                    # i.e. let the infill touch the walls."
                    #
                    # A connector EDGE is a bridge, so every one of them costs
                    # two odd nodes and the parity fix pays for them with a
                    # duplicated path -- which comes out as a retrace, i.e. the
                    # bead stopping. Traced on the coin: 6 wall loops plus the
                    # skin is 7 components, 6 connectors, 8-12 odd nodes on
                    # every layer, 4-5 duplicated edges each.
                    #
                    # When the two components already come within a bead of one
                    # another there is no gap to bridge -- they are touching,
                    # and the honest thing is to MERGE the two split points
                    # into one node. Contracting instead of connecting leaves
                    # every degree even, so there is nothing for `fix_parity`
                    # to buy and no retrace to emit.
                    if d2 <= w_touch:
                        if na != nb:
                            import networkx as nx
                            nx.relabel_nodes(G, {nb: na}, copy=False)
                            if G.has_edge(na, na):
                                for k in list(G[na][na]):
                                    if G[na][na][k].get("length", 0.0) < 1e-6:
                                        G.remove_edge(na, na, k)
                        comps[0] |= comps[i]
                        comps.pop(i)
                        added += 1
                        continue
                    d, a, b = d2, na, nb
                    chosen = True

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


def fix_parity(G, allow_trail=True):
    """Make every degree even by duplicating shortest paths between odd nodes.

    Returns (G, pairs, cost) or, when it leaves an Eulerian trail standing,
    (G, 0, 0.0, [odd_a, odd_b]).

    The pairing is a minimum-weight perfect matching over the odd nodes, with
    the shortest path through the graph as the cost. Duplicated edges are
    retagged `retrace`: the geometry is already on the plate, so the second
    pass must not extrude.
    """
    import networkx as nx

    odd = [n for n, d in G.degree() if d % 2]
    if not odd:
        return G, 0, 0.0

    # TWO odd nodes is not a defect to repair -- it is an Eulerian TRAIL, and
    # a trail is the most cursive object there is: start at one odd end, finish
    # at the other, every edge crossed exactly once, nothing laid twice.
    # Forcing a CIRCUIT here is what made the skin stop.
    #
    # The cursive skin arrives as ONE atomic edge between TWO nodes -- literally
    # `nodes=2, edges=1` -- because that is the point of it. Both ends are odd,
    # so this duplicated the whole edge to close the loop, and the duplicate is
    # traversed at zero flow. Measured on the coin: 2,214.7 mm of skin laid in
    # one unbroken stroke and then 2,214.7 mm walked back over dry, on every
    # skin layer. 11,403 mm across the part, which is 100% of the skin and 97%
    # of all the retrace in the file.
    #
    # Hierholzer needs no evenness, only the right STARTING node: begun at an
    # odd one it covers every edge and ends at the other. Begun at an even one
    # it strands edges -- so `walk` must pick the source from `odd`, and this
    # returns them for exactly that.
    if allow_trail and len(odd) == 2:
        return G, 0, 0.0, odd

    # shortest paths among the odd nodes only
    H = nx.Graph()
    for i, s in enumerate(odd):
        lengths, paths = nx.single_source_dijkstra(G, s, weight="length")
        for t in odd[i + 1:]:
            if t in lengths:
                H.add_edge(s, t, weight=lengths[t], path=paths[t])
    if H.number_of_edges() == 0:
        return G, 0, 0.0

    match = list(nx.min_weight_matching(H))

    # A trail is FREE, so spend it on the pair that costs the most. With more
    # than two odd nodes every pair but one still has to be duplicated -- but
    # exactly one pair can be left standing as the walk's two ends, and it
    # should obviously be the dearest. On the cable clip's layer 12 the
    # matching wanted 1,408 mm of dry retrace and the single worst pair was
    # nearly all of it.
    #
    # Dropping a pair from the matching leaves precisely two odd nodes, which
    # is what an Eulerian trail needs -- so this stays correct for any even
    # number of odd nodes, not just two.
    ends = None
    if allow_trail and match:
        worst = max(match, key=lambda st: H[st[0]][st[1]]["weight"])
        match.remove(worst)
        ends = list(worst)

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
    if ends is not None:
        return G, len(match), cost, ends
    return G, len(match), cost


def circuit(G, start=None, trail=False):
    """Hierholzer, emitted as tagged runs of points.

    `trail=True` permits exactly two odd nodes and walks an Eulerian PATH
    between them instead of a circuit -- no edge crossed twice, so nothing is
    laid dry. `start` must then already BE one of the odd nodes; walk() picks it.
    """
    import networkx as nx

    if G.number_of_edges() == 0:
        return []
    if not nx.is_connected(G):
        raise ValueError("graph is not connected; call connect_components")
    n_odd = sum(1 for _, d in G.degree() if d % 2)
    if n_odd and not (trail and n_odd == 2):
        raise ValueError("odd degrees remain; call fix_parity")

    src = None
    if start is not None:
        s = (float(start[0]), float(start[1]))
        pool = [n for n, d in G.degree() if d % 2] if trail else list(G.nodes)
        src = min(pool, key=lambda n: _dist(n, s))

    walker = (nx.eulerian_path if trail and n_odd == 2
              else nx.eulerian_circuit)
    out = []
    for u, v, k in walker(G, source=src, keys=True):
        d = G[u][v][k]
        geom = d["geom"]
        if _key(geom[0]) != u:
            geom = geom[::-1]
        out.append((geom, d["kind"], d.get("role")))
    return out


def walk(paths, start=None, legal=None, limit=float("inf"),
         turn=True, swerve_r=0.0, atomic=(), roles=None,
         atomic_roles=None):
    """The whole pipeline: node, connect, fix parity, walk.

    Returns (runs, stats) where runs is a list of (Nx2 points, kind).
    """
    G = build(paths, atomic, roles, atomic_roles)
    if G.number_of_edges() == 0:
        return [], dict(edges=0)

    import networkx as nx
    nodes0 = G.number_of_nodes()
    edges0 = G.number_of_edges()
    comps0 = nx.number_connected_components(G)
    odd0 = sum(1 for _, d in G.degree() if d % 2)

    G, n_conn = connect_components(G, legal, limit)
    res = fix_parity(G)
    G, n_pairs, retrace = res[0], res[1], res[2]
    #: the two odd ends of an Eulerian trail, when one was left standing
    ends = res[3] if len(res) > 3 else None

    # Where the walk STARTS is not cosmetic once a trail is in play. Hierholzer
    # begun at an even node on a graph with two odd ones strands edges -- it
    # would silently drop geometry -- so the source must be one of the odd
    # ends. Of the two, take the one nearer where the nozzle already is; the
    # other becomes the finish.
    src = None
    if ends:
        sp = ((float(start[0]), float(start[1])) if start is not None
              else ends[0])
        src = min(ends, key=lambda n: _dist(n, sp))
    elif start is not None:
        sp = (float(start[0]), float(start[1]))
        src = min(G.nodes, key=lambda n: _dist(n, sp))

    if turn:
        runs = _turn_circuit(G, src)
    else:
        runs = circuit(G, src if src is not None else start, trail=bool(ends))

    if swerve_r > 0:
        runs = swerve(runs, swerve_r, true_crossings(G))

    req = sum(d["length"] for _, _, d in G.edges(data=True)
              if d["kind"] == "required")
    add = sum(d["length"] for _, _, d in G.edges(data=True)
              if d["kind"] != "required")
    return runs, dict(
        nodes=nodes0, edges=edges0, components=comps0, odd=odd0,
        connectors=n_conn, parity_pairs=n_pairs, retrace_mm=retrace,
        junctions=sum(1 for _, d in G.degree() if d >= 4),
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
    for item in runs:
        geom, kind = item[0], item[1]
        role = item[2] if len(item) > 2 else None
        # a role change breaks the run too: wall and infill want different
        # speeds, and merging them across the boundary is what left a third of
        # the path running at wall speed
        if (out and out[-1][1] == kind and out[-1][2] == role
                and _key(out[-1][0][-1]) == _key(geom[0])):
            out[-1] = (np.vstack([out[-1][0], geom[1:]]), kind, role)
        else:
            out.append((np.asarray(geom, float), kind, role))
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


# --------------------------------------------------------------------------
# Swerve: spend the Euler circuit's freedom on not printing twice in one spot
# --------------------------------------------------------------------------
#
# An Euler circuit does not care WHICH incoming edge pairs with which outgoing
# at a node. Hierholzer will take any pairing. That freedom is worth something
# physical: pair the edges as two TURNS rather than two straight-throughs and
# the two traversals hug opposite sides of the junction instead of crossing at
# its centre. Round the turns and they miss each other almost entirely.
#
# Measured on one 4-way lattice node at 60 degrees, bead 0.6 mm:
#
#     straight through      0.416 mm2 double-deposited
#     turn pairing, sharp   0.291  (70%)
#     turn + swerve W/2     0.032  ( 8%)   <- and the strands still weld
#     turn + swerve 0.75W   0.000  ( 0%)   <- but they no longer touch at all,
#                                             and the void grows 35%
#
# So W/2, and not a millimetre more: the last 8% is bought by pulling the
# lattice apart until it stops bonding to itself.

def _edge_dir(geom, node):
    """Direction pointing AWAY from `node` along this edge, in radians."""
    g = np.asarray(geom, float)
    if _key(g[0]) != node:
        g = g[::-1]
    for k in range(1, len(g)):
        v = g[k] - g[0]
        if np.hypot(*v) > 1e-9:
            return math.atan2(v[1], v[0])
    return 0.0


def _turn_circuit(G, start=None):
    """Hierholzer, but at each node leave on the SHARPEST available turn.

    Standard Hierholzer picks an arbitrary unused edge. We pick the one whose
    outward direction is closest in angle to the edge we arrived on, which is
    the tightest turn -- and therefore the traversal that stays furthest from
    the centre of the junction.
    """
    import networkx as nx

    src = start
    if src is None:
        src = next(iter(G.nodes))
    unused = {}
    for u, v, k in G.edges(keys=True):
        unused.setdefault(u, set()).add((v, k))
        unused.setdefault(v, set()).add((u, k))

    dirs = {}
    for u, v, k, d in G.edges(keys=True, data=True):
        dirs[(u, v, k)] = _edge_dir(d["geom"], u)
        dirs[(v, u, k)] = _edge_dir(d["geom"], v)

    def pick(v, arrive):
        opts = unused.get(v)
        if not opts:
            return None
        if arrive is None:
            return next(iter(opts))
        # LEAVE AS STRAIGHT AS YOU CAN.
        #
        # `a` points BACK the way we came. This used to minimise the angle
        # between the outgoing edge and `a`, i.e. it deliberately chose the
        # edge that doubled back -- a U-turn at every junction, justified as
        # "the tightest turn, and therefore the traversal that stays furthest
        # from the centre of the junction". That is a fine goal for not
        # smearing a junction and a disaster for the bead: a U-turn is a dead
        # stop, the nozzle decelerates to zero and the extrusion stops there.
        #
        # Ivy: "continuity doesn't mean staying on the line. it means
        # continuous extrusion." A path can be perfectly connected and still
        # stop at every corner. Measured on the coin: 53 reversals over 170
        # degrees, every one of them at a junction between runs, zero inside
        # any single feature. Orca has none in a whole part.
        #
        # So aim at `a + pi` -- the direction we were already travelling -- and
        # take the straightest continuation available.
        fwd = dirs[(v, arrive[0], arrive[1])] + math.pi
        best, bestd = None, None
        for (u, k) in opts:
            if (u, k) == arrive:
                continue
            d = abs((dirs[(v, u, k)] - fwd + math.pi) % (2 * math.pi) - math.pi)
            if bestd is None or d < bestd:
                best, bestd = (u, k), d
        return best if best is not None else next(iter(opts))

    stack = [(src, None)]
    order = []
    while stack:
        v, arrive = stack[-1]
        nxt = pick(v, arrive)
        if nxt is None:
            order.append(stack.pop())
            continue
        u, k = nxt
        unused[v].discard((u, k))
        unused[u].discard((v, k))
        if not unused[v]:
            unused.pop(v, None)
        if u in unused and not unused[u]:
            unused.pop(u, None)
        stack.append((u, (v, k)))

    out = []
    order.reverse()
    for i in range(len(order) - 1):
        v, _ = order[i]
        u, arrive = order[i + 1]
        if arrive is None:
            continue
        k = arrive[1]
        d = G[v][u][k]
        geom = d["geom"]
        if _key(geom[0]) != v:
            geom = geom[::-1]
        out.append((geom, d["kind"], d.get("role")))
    return out


def true_crossings(G, min_gap=30.0):
    """Degree>=4 nodes that are REAL crossings, not dense-boundary artefacts.

    Not every high-degree node is an X. Where the anchor arcs meet the wall
    stack, several near-parallel beads share a node, and swerving there drags
    the bead into its neighbours -- measured, it made overlap WORSE. A real
    crossing has its incident directions spread out; a boundary stack has two
    tight clusters. Require every consecutive angular gap to exceed `min_gap`.
    """
    out = set()
    for n, d in G.degree():
        if d < 4:
            continue
        angs = sorted(math.degrees(_edge_dir(dd["geom"], n)) % 360
                      for _, _, dd in G.edges(n, data=True))
        if len(angs) < 4:
            continue
        gaps = [(angs[(i + 1) % len(angs)] - angs[i]) % 360
                for i in range(len(angs))]
        if min(gaps) >= min_gap:
            out.add(n)
    return out


def swerve(runs, radius, junctions):
    """Round the walk's turns at `junctions` with an arc of `radius`.

    Trims `radius` off both sides of the corner and replaces it with a circular
    arc centred on the node, so the bead curves around the junction rather than
    driving through its middle.
    """
    if radius <= 0 or not junctions:
        return runs
    out = [(np.asarray(it[0], float), it[1],
            it[2] if len(it) > 2 else None) for it in runs]
    for i in range(len(out) - 1):
        g0, k0, r0 = out[i]
        g1, k1, r1 = out[i + 1]
        if len(g0) < 2 or len(g1) < 2:
            continue
        node = _key(g0[-1])
        if node != _key(g1[0]) or node not in junctions:
            continue
        c = g0[-1]
        a = _trim_end(g0, radius)
        b = _trim_start(g1, radius)
        if a is None or b is None:
            continue
        t0 = math.atan2(a[-1][1] - c[1], a[-1][0] - c[0])
        t1 = math.atan2(b[0][1] - c[1], b[0][0] - c[0])
        d = (t1 - t0 + math.pi) % (2 * math.pi) - math.pi   # short way round
        n = max(int(abs(d) / 0.35) + 2, 3)
        arc = np.array([[c[0] + radius * math.cos(t0 + d * t),
                         c[1] + radius * math.sin(t0 + d * t)]
                        for t in np.linspace(0, 1, n)])
        out[i] = (np.vstack([a, arc]), k0, r0)
        out[i + 1] = (b, k1, r1)
    return out


def _trim_end(g, r):
    """Cut `r` mm off the end of a polyline, walking back from the end.

    The first version indexed a reversed cumulative-sum with searchsorted and
    was off by one segment: it returned None whenever the LAST segment was
    longer than r, which is nearly always. The swerve then silently did
    nothing, and every measurement came out byte-identical with it on and off
    -- which is exactly what a no-op looks like if you only read the summary.
    """
    g = np.asarray(g, float)
    seg = np.linalg.norm(np.diff(g, axis=0), axis=1)
    if seg.sum() <= r * 1.05:
        return None
    acc = 0.0
    for i in range(len(seg) - 1, -1, -1):
        if acc + seg[i] >= r:
            need = r - acc                      # into segment i from its end
            a, b = g[i], g[i + 1]
            p = b + (a - b) * (need / seg[i])
            return np.vstack([g[:i + 1], p])
        acc += seg[i]
    return None


def _trim_start(g, r):
    t = _trim_end(g[::-1], r)
    return None if t is None else t[::-1]


def kiss_corners(runs, radius, min_turn=math.radians(35.0)):
    """Round every sharp turn so the nozzle never has to stop on one.

    Ivy: *"why don't we handle corners the way we handle the cubic infill?
    Instead of trying to crank around the corner and getting it wrong we kiss
    the corner."*

    The bulge at a corner is not a geometry error, it is a DECELERATION error.
    To turn 90 degrees the head must come to a near stop, and the extruder goes
    on pushing while it does -- so the corner gets a blob and the two walls
    either side get starved. Cranking around the corner IS the defect.

    So do to a corner what `swerve` does to a lattice junction: arc through it
    at a small radius and carry the speed. The part loses a corner radius it
    never physically had -- a 0.4 mm nozzle cannot lay a corner sharper than
    about 0.2 mm anyway -- and gains a corner the machine can actually print.

    Applied to every run, not just junctions: any turn past `min_turn` is one
    the planner would have braked for.
    """
    out = []
    for item in runs:
        g = np.asarray(item[0], float)
        rest = item[1:]
        if len(g) < 3:
            out.append((g,) + rest)
            continue
        pts = [g[0]]
        i = 1
        while i < len(g) - 1:
            a, b, c = pts[-1], g[i], g[i + 1]
            v1, v2 = b - a, c - b
            n1, n2 = np.hypot(*v1), np.hypot(*v2)
            if n1 < 1e-9 or n2 < 1e-9:
                i += 1
                continue
            cosang = float(np.clip((v1 @ v2) / (n1 * n2), -1, 1))
            turn = math.acos(cosang)
            # only round what the planner would brake for, and only when there
            # is room either side to take the radius out of
            r = min(radius, n1 * 0.45, n2 * 0.45)
            if turn < min_turn or r < 1e-3:
                pts.append(b)
                i += 1
                continue
            p_in = b - v1 / n1 * r
            p_out = b + v2 / n2 * r
            # quadratic through the corner: entry, apex, exit
            n = max(int(turn / 0.35) + 2, 3)
            for t in np.linspace(0, 1, n):
                q = ((1 - t) ** 2 * p_in + 2 * (1 - t) * t * b
                     + t ** 2 * p_out)
                pts.append(q)
            i += 1
        pts.append(g[-1])
        out.append((np.asarray(pts, float),) + rest)
    return out
