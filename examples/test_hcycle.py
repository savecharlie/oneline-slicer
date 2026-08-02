#!/usr/bin/env python3
"""Does the construction actually do what the theorem says?

Not "does it look right" -- three separate numbers, each of which can fail:

    visited == 4 * coarse    every sub-cell exactly once (Hamiltonian)
    closed                   last point adjacent to first (one loop)
    crossings == 0           measured on the real segments, not assumed

The third is measured even though the theorem forbids it, because I have been
burned four times tonight by instruments that agreed with me.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
from shapely.geometry import Polygon, Point                 # noqa: E402
from shapely.strtree import STRtree                         # noqa: E402
from shapely.geometry import LineString                     # noqa: E402

from cursive.fill import hcycle as HC                       # noqa: E402


def crossings(pts, closed=True):
    """Count segment pairs that properly cross. Non-adjacent only."""
    n = len(pts)
    segs = [LineString([pts[i], pts[(i + 1) % n]])
            for i in range(n if closed else n - 1)]
    tree = STRtree(segs)
    bad = 0
    m = len(segs)
    for i, s in enumerate(segs):
        for j in tree.query(s):
            j = int(j)
            if j <= i:
                continue
            if j == i + 1 or (i == 0 and j == m - 1):
                continue                       # neighbours share an endpoint
            if s.crosses(segs[j]):
                bad += 1
    return bad


def report(name, region, spacing):
    pts, st = HC.cycle(region, spacing)
    if pts is None:
        print(f"{name:14s} no full coarse cell ({st})")
        return
    want = st["subcells"]
    got = st["visited"]
    gap = float(np.hypot(*(pts[-1] - pts[0])))
    x = crossings(pts)
    ln = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
    hit = "OK " if got == want else "MISS"
    shut = "OK " if gap < spacing * 1.5 else "OPEN"
    cr = "OK " if x == 0 else "BAD"
    print(f"{name:14s} cells {st['coarse']:5d}  visited {got:6d}/{want:<6d} {hit}"
          f"   close {gap:5.2f} {shut}   crossings {x:4d} {cr}   len {ln:8.1f}")
    return pts


if __name__ == "__main__":
    sp = 0.42

    disc = Point(0, 0).buffer(20.0, quad_segs=128)
    annulus = disc.difference(Point(0, 0).buffer(5.0, quad_segs=64))
    two_holes = (disc.difference(Point(-8, 0).buffer(4.0, quad_segs=64))
                     .difference(Point(8, 3).buffer(3.0, quad_segs=64)))
    square = Polygon([(0, 0), (30, 0), (30, 30), (0, 30)])
    ell = Polygon([(0, 0), (30, 0), (30, 10), (10, 10), (10, 30), (0, 30)])

    report("disc", disc, sp)
    report("annulus", annulus, sp)
    report("two holes", two_holes, sp)
    report("square", square, sp)
    report("L", ell, sp)
