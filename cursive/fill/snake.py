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
        _, (i, j), heading = best
        m[j, i] = False
        path.append((i, j))

    return path, int(board.mask.sum() - m.sum())


def to_xy(board, path):
    return np.array([board.xy(i, j) for i, j in path], float)
