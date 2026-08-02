"""A snake that eats the layer. Fixed walls, searched interior.

Ivy: *"can we just make an evolving snake? we give it black and white slides of
what we would like each layer to look like and it tries all kinds of paths to
fill in each layer. Starts in the middle layer like a worm in an apple and has
to eat as much of the layer as it can without crossing its body... it MUST
trace the outer walls 3 times per level, tracing the outer wall exactly. mcts
might be the ticket."*

This is better posed than anything I built by hand tonight, for three reasons
worth writing down:

1. **The constraint is the objective.** "Eat as much as you can without
   crossing your body" is coverage and no-double-lay -- the two things I had
   been trading off with weights I invented -- as a reward plus a hard rule. A
   cell eaten twice IS plastic laid twice. Nothing to tune.

2. **A raster makes it searchable.** Everything else here is exact polygon
   geometry, which is why each construction needed offsets, families, tails and
   pockets. On a grid at bead spacing the question "have I been here" is one
   array lookup, and a search becomes possible at all.

3. **The walls come OUT of the search.** The three outer contours are laid as
   exact polygon geometry, outside the grid, and the snake only eats the
   interior. So the visible surface keeps the exactness the arc work bought it,
   and grid quantisation is confined to where nobody looks. That separation is
   the best idea in the proposal and I would not have found it.

Sequencing, honestly: the learned value function (Ivy's "live lora") is the
right accelerator for MCTS eventually -- it predicts how much is still eatable
from a state so the search need not roll out -- but it cannot be trained before
there is a reward to train against or evaluated before there is a baseline to
beat. So this file is the reward, the board, and a greedy eater. MCTS goes on
top of exactly this interface; the value function goes on top of that.

The "worm in an apple" curriculum -- start at the middle layer and work out --
is not implemented here either, but it is the cheapest win available once the
per-layer search works, because adjacent layers are nearly identical and a
solved layer is a near-solution for its neighbour.
"""
import math

import numpy as np


class Board:
    """A layer as cells to eat, at one bead spacing.

    `mask[i, j]` is True where the layer needs plastic and no wall has already
    covered it. The snake may occupy each True cell once.
    """

    def __init__(self, region, spacing, walls=(), pad=1):
        from shapely.geometry import LineString, Point
        from shapely.ops import unary_union

        self.spacing = float(spacing)
        minx, miny, maxx, maxy = region.bounds
        self.x0 = minx - pad * spacing
        self.y0 = miny - pad * spacing
        self.nx = int(np.ceil((maxx - minx) / spacing)) + 2 * pad
        self.ny = int(np.ceil((maxy - miny) / spacing)) + 2 * pad

        # what the walls already cover comes off the board -- the snake is only
        # ever asked about the interior
        laid = None
        if walls:
            laid = unary_union([
                LineString(np.asarray(p, float)).buffer(spacing * 0.5,
                                                        cap_style=2,
                                                        join_style=2)
                for p in walls if len(np.asarray(p)) >= 2])

        m = np.zeros((self.ny, self.nx), bool)
        for j in range(self.ny):
            for i in range(self.nx):
                p = Point(self.x0 + (i + 0.5) * spacing,
                          self.y0 + (j + 0.5) * spacing)
                if not region.contains(p):
                    continue
                if laid is not None and laid.contains(p):
                    continue
                m[j, i] = True
        self.mask = m
        self.total = int(m.sum())

    def xy(self, i, j):
        return (self.x0 + (i + 0.5) * self.spacing,
                self.y0 + (j + 0.5) * self.spacing)


#: 8-connected: a snake that can only go NSEW turns 90 degrees at every corner,
#: which is the worst thing for a bead. Diagonals let it turn 45.
STEPS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def anywhere(board, tries=400, seed=0):
    """Let the snake start where it likes and turn how it likes.

    Ivy: *"don't dictate anything. Let it start and stop where it wants. Let it
    turn any direction."*

    Both of those were mine, not the problem's. I picked the start (the cell
    nearest the middle of the largest blob) and I biased the turns (prefer
    going straight). Neither is a fact about filling a layer -- they are two
    more hand-made choices of exactly the kind that have been losing to
    measurements all night. So they become part of the search: try starts all
    over the board, with and without the straightness bias, and keep whatever
    eats the most.

    The end is already free -- the snake stops when it has nowhere left to go,
    wherever that turns out to be.
    """
    rng = np.random.default_rng(seed)
    idx = np.argwhere(board.mask)
    if not len(idx):
        return [], 0, {}
    pick = idx if len(idx) <= tries else idx[
        rng.choice(len(idx), size=tries, replace=False)]
    best = ([], 0, {})
    for j, i in pick:
        for ps in (False, True):
            path, ate = eat(board, start=(int(j), int(i)), prefer_straight=ps)
            if ate > best[1]:
                best = (path, ate, dict(start=(int(j), int(i)),
                                        prefer_straight=ps))
    return best


def eat(board, start=None, prefer_straight=True):
    """Greedy self-avoiding eater. The baseline any search has to beat.

    Rule at each step: never re-enter a cell, and of the legal moves take the
    one that keeps the heading if possible (a straight bead beats a turn), then
    the one with the FEWEST remaining free neighbours -- the standard
    Warnsdorff heuristic, which is what stops a greedy walk sealing food into
    pockets it can never reach again.
    """
    m = board.mask.copy()
    ny, nx = m.shape
    if start is None:
        idx = np.argwhere(m)
        if not len(idx):
            return [], 0
        # START INSIDE THE FOOD, not merely near the middle of the bounding
        # box. On an annulus the centroid is in the BORE -- no food there at
        # all -- and "nearest cell to the centroid" landed on one of fifteen
        # isolated single cells left over where the wall subtraction clipped a
        # corner. The snake had no legal move and ate one cell out of 3,276.
        #
        # So: find the connected blobs, take the biggest, and start at the cell
        # of THAT blob nearest its own middle. The strays are unreachable by
        # construction -- surrounded by wall -- and are reported rather than
        # silently counted against the score.
        from scipy import ndimage
        lab, n = ndimage.label(m, structure=np.ones((3, 3)))
        if n > 1:
            sizes = np.bincount(lab.ravel())
            sizes[0] = 0
            keep = int(np.argmax(sizes))
            m = m & (lab == keep)
            idx = np.argwhere(m)
            if not len(idx):
                return [], 0
        c = idx.mean(axis=0)
        start = tuple(idx[np.argmin(((idx - c) ** 2).sum(1))])
    j, i = start
    if not m[j, i]:
        return [], 0
    m[j, i] = False
    path = [(i, j)]
    heading = None
    # DIAGONALS CAN CROSS EVEN WHEN THE CELLS ARE DISTINCT.
    #
    # Ivy, watching the 3D viewer: "it's crossing itself." She is right, and
    # the grid rule was never enough. On an 8-connected board a move from
    # (i,j) to (i+1,j+1) and a later move from (i+1,j) to (i,j+1) touch four
    # DIFFERENT cells -- so "never re-enter a cell" is satisfied -- and the two
    # segments cross in the middle of the square anyway. That is the snake
    # going through its own body, which is the one rule it has, and the bead
    # laid on top of a bead.
    #
    # So the occupancy has to be edges, not just cells: record the diagonal of
    # each square that has been used, and refuse the one that would cut it.
    diag = set()

    def free(i, j):
        n = 0
        for di, dj in STEPS:
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < ny and m[b, a]:
                n += 1
        return n

    while True:
        best = None
        for di, dj in STEPS:
            a, b = i + di, j + dj
            if not (0 <= a < nx and 0 <= b < ny) or not m[b, a]:
                continue
            if di and dj:
                # the square this diagonal cuts across, and the other diagonal
                # of that same square -- if it is taken, these two cross
                sq = (min(i, a), min(j, b))
                if (sq, -di * dj) in diag:
                    continue
            straight = (heading == (di, dj))
            # Warnsdorff: go where the fewest options remain, so the snake
            # eats the edges of the food and never walls itself off
            # WARNSDORFF FIRST, straightness only as a tiebreak. With those
            # the other way round the snake barrelled straight until it hit
            # something and sealed itself in after 183 of 3,276 cells -- 6%.
            # A straight bead is nicer to print, but not at the price of the
            # snake walling off its own food; the whole reward is how much it
            # eats.
            key = (free(a, b), 0 if (prefer_straight and straight) else 1)
            if best is None or key < best[0]:
                best = (key, (a, b), (di, dj))
        if best is None:
            break
        _, (na, nb), heading = best
        if heading[0] and heading[1]:
            diag.add(((min(i, na), min(j, nb)), heading[0] * heading[1]))
        i, j = na, nb
        m[j, i] = False
        path.append((i, j))

    return path, int(board.mask.sum() - m.sum())


def to_xy(board, path):
    return np.array([board.xy(i, j) for i, j in path], float)


# ---------------------------------------------------------------------------
# BONDING: when two beads touch matters as much as whether they touch
# ---------------------------------------------------------------------------
#
# Ivy: *"now add your rules about bonding. Have them touch sooner or later as
# needed by put a must touch timer on parts that need to be molten together and
# parts that are off limits until they cool. make it prefer to move in arcs."*
#
# This is the term that decides whether the part is STRONG, and none of the
# geometry above knows anything about it. Two beads side by side weld only if
# the first is still above its glass transition when the second lands on it.
# Leave it too long and they are two beads touching, not one solid.
#
# It cuts directly against the spiral, which is worth saying because I have
# spent all night chasing spirals:
#
# I wrote here, confidently and without computing it, that a spiral's
# neighbouring turns are "most of a minute" apart and so must bond worse than a
# zigzag. That is FALSE. A revolution at r = 15 mm is 94 mm of path; at
# 100 mm/s it is 0.94 s -- well inside any weld window. Measured on the two
# candidates:
#
#     zigzag (99.5% eaten)   worst neighbour gap 9.6 s, mean turn 24.4 deg
#     spiral (72.9% eaten)   worst neighbour gap 3.8 s, mean turn 15.6 deg
#
# The spiral bonds BETTER and turns gentler. The intuition was backwards and
# the measurement caught it inside a minute -- which is the argument for the
# term existing at all rather than living in my head.
#
# Where the intuition WOULD hold is scale: revolution time grows with radius,
# so on a 200 mm part a spiral turn is ~6 s and the concern becomes real. That
# is a reason to keep the term and let it bite on big parts, not a reason to
# prefer either pattern by default.
#
# THE NUMBERS BELOW ARE NOT MEASURED AND MUST NOT BE TRUSTED. How long a bead
# stays weldable depends on material, layer height, part temperature and the
# fan, and the honest way to get it is a bond-strength coupon printed at known
# delays, not a plausible-looking constant typed in here. They are parameters
# so the model can be calibrated; they are not knowledge yet.

BOND_WINDOW_S = 2.0      # PLACEHOLDER -- calibrate against printed coupons
COOL_WINDOW_S = 8.0      # PLACEHOLDER -- for regions that must set first


def timeline(xy, speed_mm_s):
    """Seconds at which each point of the path is laid."""
    a = np.asarray(xy, float)
    d = np.linalg.norm(np.diff(a, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(d) / max(speed_mm_s, 1e-6)])


def bonding(xy, spacing, speed_mm_s=100.0, bond_s=BOND_WINDOW_S,
            cool_mask=None, cool_s=COOL_WINDOW_S):
    """Score how well the path welds to itself.

    For every pair of points that end up ADJACENT on the plate (within a bead
    spacing) but are far apart along the PATH, ask how long the gap was:

        late   they touch, but the first had cooled -- a weak seam
        early  they touch while both are molten -- one solid

    `cool_mask` marks points that must NOT be revisited hot (a bridge anchor,
    a surface that has to set before anything lands beside it); those want the
    opposite -- a gap LONGER than `cool_s`.
    """
    from scipy.spatial import cKDTree

    a = np.asarray(xy, float)
    if len(a) < 3:
        return dict(late=0, early=0, violations=0, worst_s=0.0)
    t = timeline(a, speed_mm_s)
    tree = cKDTree(a)
    pairs = tree.query_pairs(r=spacing * 1.05, output_type="ndarray")
    if not len(pairs):
        return dict(late=0, early=0, violations=0, worst_s=0.0)
    dt = np.abs(t[pairs[:, 0]] - t[pairs[:, 1]])
    # ignore neighbours that are simply consecutive along the path
    far = np.abs(pairs[:, 0] - pairs[:, 1]) > 2
    dt = dt[far]
    if not len(dt):
        return dict(late=0, early=0, violations=0, worst_s=0.0)
    late = int((dt > bond_s).sum())
    early = int((dt <= bond_s).sum())
    viol = 0
    if cool_mask is not None:
        idx = pairs[far]
        hot = cool_mask[idx[:, 0]] | cool_mask[idx[:, 1]]
        viol = int(((dt < cool_s) & hot).sum())
    return dict(late=late, early=early, violations=viol,
                worst_s=float(dt.max()))


def arcness(xy):
    """How arc-like is the motion: penalise CHANGE in turn, not turn itself.

    Ivy: "make it prefer to move in arcs." A constant turn rate IS an arc --
    the nozzle holds one steady curvature and never has to change what it is
    doing. What costs speed is not curving, it is curving by a DIFFERENT amount
    from one segment to the next, because every change is an acceleration the
    planner has to absorb. So the measure is the variation of the turn angle
    along the path, not its magnitude: a circle scores perfectly, a straight
    line scores perfectly, and a zigzag scores badly.
    """
    a = np.asarray(xy, float)
    d = np.diff(a, axis=0)
    n = np.linalg.norm(d, axis=1)
    ok = n > 1e-9
    d, n = d[ok], n[ok]
    if len(d) < 3:
        return dict(mean_turn=0.0, jerk=0.0)
    c = np.clip((d[:-1] * d[1:]).sum(1) / (n[:-1] * n[1:]), -1, 1)
    ang = np.degrees(np.arccos(c))
    return dict(mean_turn=float(ang.mean()),
                jerk=float(np.abs(np.diff(ang)).mean()))


# ---------------------------------------------------------------------------
# CURVE SNAKE: no angles at all, only arcs
# ---------------------------------------------------------------------------
#
# Ivy: *"what happens if you don't let them turn at angles and have to use
# circles or other curves to move?"*
#
# This is the physically honest version. A nozzle cannot corner -- every
# "angle" in a grid path is a fiction the motion planner pays for by braking to
# a near stop. Give the snake a HEADING instead of a set of neighbours, and let
# each move be an arc of bounded curvature, and the corner cost stops being a
# penalty term and becomes a CONSTRAINT: every point of the resulting path is
# drivable at full speed by construction.
#
# It also removes boustrophedon from the search space entirely. A zigzag needs
# a 180-degree reversal at the end of every row and a minimum turning radius
# forbids it, so whatever this finds, it will not be that.

def curve_eat(board, r_min, step=None, start=None, headings=64, kappas=5,
              lookahead=True):
    """Eat the board using only arcs of radius >= `r_min`.

    State is (x, y, heading). Each move is an arc of length `step` whose
    curvature is one of `kappas` values in [-1/r_min, +1/r_min] -- straight in
    the middle, hardest legal turn at the ends. A move is refused if it leaves
    the region or crosses the path already laid, which is the same body rule as
    the grid snake but enforced on real geometry rather than cells.
    """
    from shapely.geometry import LineString, Point
    from shapely.strtree import STRtree

    sp = board.spacing
    step = step or sp
    m = board.mask.copy()
    ny, nx = m.shape

    def cell(x, y):
        i = int((x - board.x0) / sp)
        j = int((y - board.y0) / sp)
        return i, j

    if start is None:
        idx = np.argwhere(m)
        if not len(idx):
            return [], 0
        c = idx.mean(axis=0)
        j, i = idx[np.argmin(((idx - c) ** 2).sum(1))]
    else:
        j, i = start
    x, y = board.xy(int(i), int(j))
    th = 0.0

    ks = np.linspace(-1.0 / r_min, 1.0 / r_min, kappas)
    pts = [(x, y)]
    laid = []
    eaten = 0
    if 0 <= i < nx and 0 <= j < ny and m[j, i]:
        m[j, i] = False
        eaten += 1

    while True:
        best = None
        for k in ks:
            # integrate the arc
            n = max(3, int(step / (sp * 0.5)))
            xs, ys, tt = [], [], th
            cx, cy = x, y
            for _ in range(n):
                tt += k * (step / n)
                cx += math.cos(tt) * (step / n)
                cy += math.sin(tt) * (step / n)
                xs.append(cx)
                ys.append(cy)
            seg = LineString(list(zip([x] + xs, [y] + ys)))
            # off the board?
            ci, cj = cell(xs[-1], ys[-1])
            if not (0 <= ci < nx and 0 <= cj < ny):
                continue
            # would it cross the body? ignore the last little bit we just laid
            if len(laid) > 3 and any(seg.crosses(s) for s in laid[:-3]):
                continue
            gain = 0
            for px, py in zip(xs, ys):
                a, b = cell(px, py)
                if 0 <= a < nx and 0 <= b < ny and m[b, a]:
                    gain += 1
            if gain == 0 and not lookahead:
                continue
            # prefer the arc that eats most, then the gentlest curvature
            key = (-gain, abs(k))
            if best is None or key < best[0]:
                best = (key, xs, ys, tt, k)
        if best is None or best[0][0] == 0:
            break
        _, xs, ys, tt, _k = best
        for px, py in zip(xs, ys):
            a, b = cell(px, py)
            if 0 <= a < nx and 0 <= b < ny and m[b, a]:
                m[b, a] = False
                eaten += 1
        laid.append(LineString([(x, y)] + list(zip(xs, ys))))
        pts.extend(zip(xs, ys))
        x, y, th = xs[-1], ys[-1], tt
        if len(pts) > 60000:
            break

    return np.array(pts, float), eaten


# ---------------------------------------------------------------------------
# MCTS
# ---------------------------------------------------------------------------
#
# Ivy, twice: *"mcts might be the ticket"*, then *"Use mcts like i said"*.
#
# She was right and I spent eleven greedy patches proving it. Every one traded
# a defect for another: fix the handover and coverage collapses, fix coverage
# and it crosses, mark the seam off the board and it strands a third of the
# layer. Greedy commits and cannot back up, and every constraint that matters
# here -- end beside the other wall, end where the next layer starts, never
# cross -- is a constraint on the WHOLE path, which a one-step rule cannot see.
#
# So: search. At each step, try every legal move and play the game out from it
# several times with a cheap policy; keep the move whose playouts ate most.
# That is rollout-based MCTS, and for self-avoiding path problems it is the
# method that works (the same family that holds the records on Morpion
# Solitaire and snake-in-the-box). A tree with UCT can go on top of exactly
# this; the value network Ivy wants replaces the rollout when it is trained.
#
# The reward is not just cells. A path that eats everything and finishes on the
# wrong side of the part is useless, because the next thing has to get there.
# So reaching the goal is worth real cells, and the search will happily give up
# a few to arrive in the right place.

def _legal_moves(m, diag, i, j, nx, ny, heading=None, max_bend=1):
    """Legal moves, and by default the snake may only CURVE.

    Ivy: *"and force it to curve dammit."*

    `max_bend` is how many 45-degree steps the heading may change in one move.
    At 1 the snake can go straight or bend 45 and nothing else -- no right
    angles, no 135-degree flicks, no reversals. That is not a preference term
    it can trade away, it is the move set: a path built from these is drivable
    without ever braking for a corner.

    I tried this as a soft preference earlier and it cost a quarter of the
    layer, which is why it is a CONSTRAINT here and the search is what finds a
    way to live with it.
    """
    out = []
    hi = STEPS.index(heading) if heading in STEPS else None
    for k, (di, dj) in enumerate(STEPS):
        if hi is not None and max_bend is not None:
            turn = min((k - hi) % 8, (hi - k) % 8)
            if turn > max_bend:
                continue
        a, b = i + di, j + dj
        if not (0 <= a < nx and 0 <= b < ny) or not m[b, a]:
            continue
        if di and dj and ((min(i, a), min(j, b)), -di * dj) in diag:
            continue
        out.append((di, dj, a, b))
    return out


def _rollout(m, diag, i, j, nx, ny, rng, goal, limit, heading=None,
             max_bend=1):
    """Cheap playout: Warnsdorff with noise, curving only.

    It does NOT steer toward the goal. A first version added a distance-to-goal
    term to every step and the snake simply beelined there and stopped -- 8.8%
    of the layer. Where it finishes is scored ONCE, at the end; how it walks is
    about eating. Aiming at every step is not the same as arriving.
    """
    m = m.copy()
    diag = set(diag)
    ate = 0
    for _ in range(limit):
        mv = _legal_moves(m, diag, i, j, nx, ny, heading, max_bend)
        if not mv:
            break
        if len(mv) > 1:
            deg = [len(_legal_moves(m, diag, a, b, nx, ny, (di, dj), max_bend))
                   for di, dj, a, b in mv]
            k = int(np.argmin(deg)) if rng.random() > 0.15 else int(rng.integers(len(mv)))
        else:
            k = 0
        di, dj, a, b = mv[k]
        if di and dj:
            diag.add(((min(i, a), min(j, b)), di * dj))
        i, j, heading = a, b, (di, dj)
        m[b, a] = False
        ate += 1
    return ate, (j, i)


def mcts_eat(board, start, goal=None, sims=6, seed=0, goal_bonus=None,
             goal_tol=2.0, max_bend=1):
    """Self-avoiding eater with lookahead. Start fixed, goal preferred.

    `goal` is a (j, i) cell the path should FINISH on or beside -- the handover
    to the next wall family, or the point the next layer begins at. It is worth
    `goal_bonus` cells to the search, so it will trade a little coverage to
    arrive in the right place, which is exactly the trade greedy could not make.
    """
    rng = np.random.default_rng(seed)
    m = board.mask.copy()
    ny, nx = m.shape
    j, i = start
    if not m[j, i]:
        return [], 0
    m[j, i] = False
    diag = set()
    path = [(i, j)]
    budget = int(m.sum()) + 8
    heading = None
    # arriving is worth a slice of the layer, not the whole layer. At 400 the
    # bonus dwarfed every cell and the search just walked to the goal.
    if goal_bonus is None:
        goal_bonus = 0.15 * board.total

    while True:
        mv = _legal_moves(m, diag, i, j, nx, ny, heading, max_bend)
        if not mv:
            break
        if len(mv) == 1:
            di, dj, a, b = mv[0]
        else:
            best, bk = None, 0
            for k, (di, dj, a, b) in enumerate(mv):
                m2 = m.copy()
                m2[b, a] = False
                d2 = set(diag)
                if di and dj:
                    d2.add(((min(i, a), min(j, b)), di * dj))
                tot = 0.0
                for s in range(sims):
                    ate, end = _rollout(m2, d2, a, b, nx, ny, rng, goal, budget,
                                        (di, dj), max_bend)
                    sc = ate + 1
                    if goal is not None:
                        dist = abs(end[0] - goal[0]) + abs(end[1] - goal[1])
                        if dist <= goal_tol:
                            sc += goal_bonus
                        else:
                            sc -= min(dist, 60)
                    tot += sc
                if best is None or tot > best:
                    best, bk = tot, k
            di, dj, a, b = mv[bk]
        if di and dj:
            diag.add(((min(i, a), min(j, b)), di * dj))
        i, j, heading = a, b, (di, dj)
        m[b, a] = False
        path.append((i, j))

    return path, int(board.mask.sum() - m.sum())
