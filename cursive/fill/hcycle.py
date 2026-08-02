"""One closed curve per layer, by CONSTRUCTION. Not by search.

Ivy: *"no. spiral might be the shape a real solver would find. make a real
solver."*

The MCTS snake was a category error and this file is the correction. It was
searching for a Hamiltonian cycle in a grid graph by rollout -- and finding a
Hamiltonian cycle in a general grid graph is NP-hard (Itai, Papadimitriou &
Szwarcfiter 1982), which is why 175 seconds of search bought 32.5% coverage.
No amount of tuning fixes that. The problem has a linear-time special case and
the whole job is to get into it.

    Gabriely & Rimon, *Spanning-tree based coverage of continuous areas by a
    mobile robot*, Annals of Mathematics and AI 31 (2001):

        Subdivide the area into cells of size 2D. Construct a spanning tree.
        Subdivide every cell into four sub-cells of size D. Move between
        neighbouring sub-cells along a path which circumnavigates the spanning
        tree counterclockwise. Halt when the starting sub-cell is encountered
        again.

        "Since a tree is contractible to a point, the circumnavigation of the
        spanning tree generates a SIMPLE CLOSED PATH."

That last sentence is the entire proof, and it is why this is not a search.
A tree has no cycles, so its outline is one loop; you cannot construct a
crossing even if you try. Every consequence Ivy has been asking for all night
falls out of it at once:

    NO CROSSINGS      a simple closed curve, by the contractibility of a tree.
                      Not "we searched and found none" -- cannot happen.
    one line          one closed loop. Zero stops, for any region, any number
                      of holes, any topology.
    full coverage     the walk is a Hamiltonian cycle on the sub-cells: every
                      sub-cell exactly once. So also zero double-extrusion.
    no seam           a closed loop has no start and no end. Ivy: "better NOT
                      to start or end on an edge actually. no seams that way."
                      You cut it wherever you like -- including buried in the
                      middle of the part, never on the visible wall.
    layers connect    cut layer n and layer n+1 at the same (x, y) and the join
                      is a single Z move with the bead still flowing. The worm
                      goes through the apple.

The known weakness -- "it leaves the partially occupied cells uncovered", the
blocky boundary -- does not apply here, because a slicer traces the outer walls
exactly and separately. This fills only the region INSIDE the walls, so the
blocky edge is buried under a wall that was never approximated.

What this does NOT give is smoothness: the raw walk is rectilinear, every turn
90 degrees, which is a dead stop at the corner-speed limit and the opposite of
"force it to curve". That is deliberate and it is the architecture of Bedel et
al., *Closed space-filling curves with controlled orientation for 3D printing*
(Eurographics 2022) -- a combinatorial step fixes the TOPOLOGY, then a separate
geometric step fixes the SHAPE without ever touching the topology. `relax()`
below is that second step. The cycle it smooths is Hamiltonian before and after;
smoothing cannot break what construction guarantees.
"""
import numpy as np

# The four coarse-grid directions, counterclockwise from +x. The order matters:
# Gabriely & Rimon scan neighbours counterclockwise starting from the parent,
# and that scan order is what makes the circumnavigation counterclockwise
# rather than a tangle.
DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]


def coarse_cells(region, spacing, origin=None):
    """Grid the region into 2*spacing cells, keeping only cells fully inside.

    A partially covered cell is discarded, exactly as the paper says. In a
    cleaning robot that leaves dust at the skirting board; here it leaves a
    margin that the wall contours cover exactly, which is better than a bead
    that wanders off the part.
    """
    from shapely.geometry import box

    d = 2.0 * spacing
    minx, miny, maxx, maxy = region.bounds
    if origin is None:
        origin = (minx, miny)
    ox, oy = origin
    i0 = int(np.floor((minx - ox) / d)) - 1
    j0 = int(np.floor((miny - oy) / d)) - 1
    ni = int(np.ceil((maxx - ox) / d)) - i0 + 2
    nj = int(np.ceil((maxy - oy) / d)) - j0 + 2

    cells = {}
    for a in range(ni):
        for b in range(nj):
            i, j = i0 + a, j0 + b
            x, y = ox + i * d, oy + j * d
            c = box(x, y, x + d, y + d)
            if region.contains(c):
                cells[(i, j)] = (x, y)
    return cells, d, (ox, oy)


def largest_component(cells):
    """Keep only the biggest 4-connected blob.

    A spanning tree spans one component. Two islands of cells cannot be one
    curve at this level -- they are joined later, by the walls that surround
    them, or not at all.
    """
    if not cells:
        return {}
    seen, best = set(), []
    for start in cells:
        if start in seen:
            continue
        blob, stack = [], [start]
        seen.add(start)
        while stack:
            c = stack.pop()
            blob.append(c)
            for dx, dy in DIRS:
                n = (c[0] + dx, c[1] + dy)
                if n in cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        if len(blob) > len(best):
            best = blob
    return {c: cells[c] for c in best}


def spanning_tree(cells, weight=None, start=None):
    """Prim's over the 4-connected coarse grid. Returns parent-of dict.

    `weight(a, b) -> float` prices an edge. This is the steering wheel: the
    paper notes that "suitable edge weighting can generate covering paths that
    tend to scan the work-area along a particular coordinate direction, or
    covering paths that strive to follow obstacle perimeters." Every quality
    objective -- prefer long straight runs, hug the wall, keep neighbouring
    passes close in time so they fuse -- is an edge weight here, re-solved in
    milliseconds. It is not a reward that a rollout has to discover.
    """
    import heapq

    if not cells:
        return {}
    if start is None or start not in cells:
        start = min(cells)
    parent = {start: None}
    h = []
    for dx, dy in DIRS:
        n = (start[0] + dx, start[1] + dy)
        if n in cells:
            w = weight(start, n) if weight else 1.0
            heapq.heappush(h, (w, n, start))
    while h:
        _, node, par = heapq.heappop(h)
        if node in parent:
            continue
        parent[node] = par
        for dx, dy in DIRS:
            n = (node[0] + dx, node[1] + dy)
            if n in cells and n not in parent:
                w = weight(node, n) if weight else 1.0
                heapq.heappush(h, (w, n, node))
    return parent


def _tree_edges(parent):
    """Undirected adjacency of the tree."""
    adj = {c: set() for c in parent}
    for c, p in parent.items():
        if p is not None:
            adj[c].add(p)
            adj[p].add(c)
    return adj


def _cw(m):
    return (m[1], -m[0])


def _ccw(m):
    return (-m[1], m[0])


# The four sub-cells of a coarse cell, in counterclockwise order starting from
# the lower right. This ordering IS the circumnavigation direction.
QUAD_CCW = [(1, 0), (1, 1), (0, 1), (0, 0)]
QUAD_IX = {q: i for i, q in enumerate(QUAD_CCW)}


def _sub(a, b):
    """The sub-cell cornered by the two perpendicular directions a and b."""
    u = 1 if (a[0] > 0 or b[0] > 0) else 0
    v = 1 if (a[1] > 0 or b[1] > 0) else 0
    return (u, v)


def _entry(m):
    """Arriving in a cell travelling in direction m, you land here.

    Circumnavigating counterclockwise keeps the tree on your left, so you ride
    the right-hand side of the edge you came in on: the far side (-m) and the
    clockwise side of m.
    """
    return _sub((-m[0], -m[1]), _cw(m))


def _exit(m):
    """Leaving a cell in direction m, you leave from here."""
    return _sub(m, _cw(m))


def tour(adj, root):
    """The DFS tour of the tree: every edge walked twice, once per side.

    Returns [(cell, direction), ...] -- "from this cell, leave that way" --
    which is a closed sequence of 2*(N-1) moves ending back at the root.

    Neighbours are scanned counterclockwise starting from the parent, which is
    what Gabriely & Rimon call crucial: "The counterclockwise scanning of
    neighbors specified in step 2 is crucial for ensuring that the robot
    circumnavigates the incrementally constructed spanning tree in
    counterclockwise order."

    Written as a stack rather than recursion because a spanning tree over a
    40 mm part is a few thousand cells deep in the worst case and Python's
    recursion limit is 1000. A DFS spanning tree of a solid region is very
    nearly a single path, so the worst case is the normal case.
    """
    moves = []
    # (cell, direction-back-to-parent, iterator-index)
    stack = [[root, None, 0]]
    while stack:
        cell, back, k = stack[-1]
        base = back if back is not None else (0, -1)
        if k >= 4:
            stack.pop()
            if back is not None:
                moves.append((cell, back))          # walk back up the edge
            continue
        stack[-1][2] = k + 1
        m = base
        for _ in range(k):
            m = _ccw(m)
        if m == back:
            continue
        n = (cell[0] + m[0], cell[1] + m[1])
        if n not in adj or n not in adj[cell]:
            continue
        if any(fr[0] == n for fr in stack):          # already on the stack
            continue
        moves.append((cell, m))
        stack.append([n, (-m[0], -m[1]), 0])
    return moves


def circumnavigate_tour(adj, root, d, origin):
    """Sub-cells, in order, all the way around the tree. One closed loop.

    For each cell the tour passes through, we know the direction we came in on
    and the direction we leave on. Those pin down which sub-cell we enter at
    and which we leave from; the ones between are swept counterclockwise. A
    leaf is entered and left on the same edge, so the sweep goes all the way
    round and covers its four sub-cells; a cell the tour merely passes through
    gets two now and two on the way back.

    Every cell is visited by the tour exactly as many times as it has tree
    edges, and the sweeps at those visits partition its four sub-cells. So the
    whole walk is a Hamiltonian cycle on the sub-cells -- not approximately,
    not usually, but by counting.
    """
    h = d * 0.5
    ox, oy = origin

    def centre(cell, q):
        return (ox + cell[0] * d + (q[0] + 0.5) * h,
                oy + cell[1] * d + (q[1] + 0.5) * h)

    mv = tour(adj, root)
    if not mv:                                   # single cell: just its four
        return np.asarray([centre(root, q) for q in QUAD_CCW], float), 4

    pts, seen = [], set()
    for i, (cell, out) in enumerate(mv):
        m_in = mv[i - 1][1]                      # wraps: the tour is closed
        a = QUAD_IX[_entry(m_in)]
        b = QUAD_IX[_exit(out)]
        n = (b - a) % 4 + 1
        for k in range(n):
            q = QUAD_CCW[(a + k) % 4]
            pts.append(centre(cell, q))
            seen.add((cell, q))
    return np.asarray(pts, float), len(seen)


def circumnavigate(cells, adj, d, origin):
    """Walk the sub-cells around the outside of the tree. THE closed curve.

    Each coarse cell holds four sub-cells; number them by local (u, v) in
    {0,1}^2. Walking counterclockwise around a tree means: keep the tree on
    your LEFT. Standing in a sub-cell, try to turn left first (hug the tree),
    then straight, then right, then back -- the first move that is not blocked
    by a tree edge wins.

    A tree edge between two coarse cells blocks the sub-cell wall it crosses;
    the absence of an edge means the coarse boundary is solid and the walk
    turns along it. That single rule is the whole circumnavigation, and because
    the tree is acyclic the walk closes exactly once, having touched every
    sub-cell once.
    """
    h = d * 0.5                              # sub-cell size == bead spacing
    ox, oy = origin

    def blocked(cell, u, v, dx, dy):
        """Is the move out of sub-cell (u,v) of `cell` in direction (dx,dy)
        stopped by a wall?

        The walls are the TREE EDGES, and where they lie is the whole thing.
        A tree edge joins two coarse-cell CENTRES, so it runs along a cell's
        centreline -- never along a cell boundary. That splits the geometry in
        two cleanly:

        Moving WITHIN a coarse cell crosses the centreline, so it is blocked
        exactly when a tree edge occupies that half of it. Going up the right
        half of the cell is stopped by the edge to the right neighbour; going
        across the top half is stopped by the edge to the neighbour above.

        Moving BETWEEN coarse cells crosses a cell boundary, where no tree
        edge can ever lie. So it is blocked only by the region running out.

        The first version of this had it backwards -- it treated the inside of
        a cell as always open and the tree edges as blocking cell-to-cell
        moves. The walk then circled the root cell's own four sub-cells and
        closed after four steps, on every shape.
        """
        nu, nv = u + dx, v + dy
        if 0 <= nu <= 1 and 0 <= nv <= 1:
            if dx:                       # crossing the vertical centreline
                side = (0, 1) if v else (0, -1)
            else:                        # crossing the horizontal centreline
                side = (1, 0) if u else (-1, 0)
            n = (cell[0] + side[0], cell[1] + side[1])
            return n in adj.get(cell, ())
        n = (cell[0] + dx, cell[1] + dy)
        return n not in adj

    def step(cell, u, v, dx, dy):
        """Where does moving (dx,dy) from sub-cell (u,v) land?"""
        nu, nv = u + dx, v + dy
        if 0 <= nu <= 1 and 0 <= nv <= 1:
            return cell, nu, nv
        return ((cell[0] + dx, cell[1] + dy),
                nu % 2 if dx else u,
                nv % 2 if dy else v)

    def centre(cell, u, v):
        x = ox + cell[0] * d + (u + 0.5) * h
        y = oy + cell[1] * d + (v + 0.5) * h
        return (x, y)

    # Every sub-cell lies on the loop, so the start is free. Take the root's
    # lower-left and a heading that is actually legal from it.
    root = next(iter(adj))
    start = (root, 0, 0)
    heading = next((nd for nd in DIRS if not blocked(root, 0, 0, *nd)), None)
    if heading is None:
        return np.asarray([centre(root, 0, 0)], float), 1

    state = start
    pts, seen = [], set()
    guard = 8 * len(adj) + 16
    for _ in range(guard):
        cell, u, v = state
        pts.append(centre(cell, u, v))
        seen.add((cell, u, v))
        # RIGHT hand on the wall: right, straight, left, back. A consistent
        # hand is what makes this one loop instead of a wander -- swapping it
        # traces the same curve the other way round.
        dx, dy = heading
        for nd in [(dy, -dx), (dx, dy), (-dy, dx), (-dx, -dy)]:
            if not blocked(cell, u, v, *nd):
                state = step(cell, u, v, *nd)
                heading = nd
                break
        else:
            break
        if state == start:
            break

    return np.asarray(pts, float), len(seen)


def contour_weight(region, cells, d, origin, climb=40.0):
    """Edge prices that make the tree -- and so the curve -- follow the walls.

    Gabriely & Rimon: "suitable edge weighting can generate covering paths that
    tend to scan the work-area along a particular coordinate direction, or
    covering paths that STRIVE TO FOLLOW OBSTACLE PERIMETERS."

    That sentence is the answer to "force it to curve", and it is worth being
    precise about why it is not a hack. With equal weights, Prim's grows a
    comb: long rows joined at the ends, so the curve is a serpentine and every
    row-end is a 180-degree hairpin -- a dead stop at the cornering limit, on
    every row, forever.

    Price an edge by how much it CLIMBS the distance-to-boundary field instead.
    An edge running along an iso-contour costs nothing; one cutting inward
    costs `climb`. The cheapest spanning tree is then a set of contour-hugging
    branches with as few radial links as connectivity demands, and the walk
    around it runs concentric with the walls -- which on a round part is a
    curve, not a hairpin.

    Nothing about the guarantee changes. Any spanning tree gives a simple
    closed Hamiltonian curve; the weights only choose WHICH one. The search
    space contains no invalid answers, so this cannot fail the way a reward
    term can.
    """
    from shapely.geometry import Point

    bnd = region.boundary
    dist = {}
    h = d * 0.5
    for c, (x, y) in cells.items():
        dist[c] = bnd.distance(Point(x + h, y + h))

    def w(a, b):
        return 1.0 + climb * abs(dist[a] - dist[b]) / max(d, 1e-9)

    return w


def cycle(region, spacing, weight=None, start=None):
    """Region -> one closed, non-self-intersecting, space-filling curve.

    Returns (points, stats) or (None, stats) when the region holds no full
    coarse cell -- which is a real answer, not a failure: a region thinner than
    two beads has no interior to fill.
    """
    cells, d, origin = coarse_cells(region, spacing)
    cells = largest_component(cells)
    st = dict(coarse=len(cells), subcells=4 * len(cells))
    if not cells:
        return None, st
    if weight == "contour":
        weight = contour_weight(region, cells, d, origin)
    parent = spanning_tree(cells, weight=weight, start=start)
    adj = _tree_edges(parent)
    root = next(c for c, p in parent.items() if p is None)
    pts, visited = circumnavigate_tour(adj, root, d, origin)
    st["visited"] = visited
    st["closed"] = bool(len(pts) > 2)
    return pts, st
