#!/usr/bin/env python3
"""Check the G-CODE, not the polyline it came from. Arcs sampled.

Ivy, looking at the coin in Orca's preview: *"this showed me your sparse layers
cross."* They did -- 1,344 times -- and every check I had said zero.

Both instruments were wrong in the same way and it is worth naming, because it
is the third time tonight:

  * the crossing check ran on the polyline BEFORE arcs were emitted, so
    anything introduced by arc emission was invisible to it;
  * the support check reconstructed layers from G-code X/Y endpoints, which
    turns every G2/G3 into the CHORD across it -- inventing 5 mm offsets that
    were mine, not the slicer's.

So this file measures the emitted file with arcs SAMPLED BACK into points, which
is the only thing the printer will actually do. Two numbers:

    crossings   passes that cross, with the depth they overlap by. A graze of
                a few hundredths at a ring's closing point is the curve
                returning to where it began; a whole ring laid twice is not.
                Reporting the depth is what tells them apart, so the number is
                not just "9" with no way to know if that is fine.
    support     how much of each layer lands on the one below.
"""
import math
import pathlib
import re
import sys

import numpy as np
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


def layers(path, arc_step=0.2):
    """Per-layer point arrays. Extruding moves only; arcs sampled, not chorded."""
    out, cur, x, y, started = [], [], None, None, False
    for ln in open(path):
        if ln.startswith("; CHANGE_LAYER"):
            if cur:
                out.append(np.array(cur))
            cur, started = [], True
            continue
        if not started:
            continue
        m = re.match(r"^(G[123]) X(-?[\d.]+) Y(-?[\d.]+)"
                     r"(?: Z-?[\d.]+)?(?: I(-?[\d.]+) J(-?[\d.]+))?", ln)
        if not m:
            continue
        nx, ny = float(m.group(2)), float(m.group(3))
        if " E" not in ln:              # travels and the end-of-print park
            x, y = nx, ny
            continue
        if m.group(1) in ("G2", "G3") and m.group(4) is not None and x is not None:
            cx, cy = x + float(m.group(4)), y + float(m.group(5))
            r = math.hypot(x - cx, y - cy)
            b0 = math.atan2(y - cy, x - cx)
            b1 = math.atan2(ny - cy, nx - cx)
            db = b1 - b0
            if m.group(1) == "G3" and db <= 0:
                db += 2 * math.pi
            if m.group(1) == "G2" and db >= 0:
                db -= 2 * math.pi
            for t in np.linspace(0, 1, max(2, int(abs(db) * r / arc_step)))[1:]:
                a = b0 + db * t
                cur.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        else:
            cur.append((nx, ny))
        x, y = nx, ny
    if cur:
        out.append(np.array(cur))
    return out


def crossings(p, w):
    """(count, worst overlap depth in mm). Depth is what makes it meaningful."""
    n = len(p)
    segs, keep = [], []
    for k in range(n - 1):
        if np.hypot(*(p[k + 1] - p[k])) > 1e-9:
            segs.append(LineString([p[k], p[k + 1]]))
            keep.append(k)
    if not segs:
        return 0, 0.0
    tree = STRtree(segs)
    cnt, worst = 0, 0.0
    for i, a in enumerate(segs):
        for t in tree.query(a):
            j = int(t)
            if j <= i + 1:
                continue
            if not a.crosses(segs[j]):
                continue
            x = a.intersection(segs[j])
            try:
                d = min(a.project(x), a.length - a.project(x))
            except Exception:
                d = 0.0
            cnt += 1
            worst = max(worst, float(d))
    return cnt, worst


def main(path, w=0.6, graze=0.25):
    L = layers(path)
    print(f"{len(L)} layers, arcs sampled")
    tot, deep, worst_sup = 0, 0, 100.0
    for i, p in enumerate(L):
        c, d = crossings(p, w)
        tot += c
        real = c if d > graze else 0
        deep += real
        sup = ""
        if i:
            below = LineString(L[i - 1])
            seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
            mid = 0.5 * (p[:-1] + p[1:])
            ok = seg > 1e-9
            dd = np.array([below.distance(Point(*q)) for q in mid[ok][::3]])
            sg = seg[ok][::3]
            pc = 100 * sg[dd < w * 0.5].sum() / sg.sum()
            worst_sup = min(worst_sup, pc)
            sup = f"  supported {pc:5.1f}%"
        flag = "   <-- REAL CROSSING" if d > graze else ""
        if c or sup:
            print(f"  L{i:2d}  crossings {c:4d} (worst overlap {d:.3f} mm)"
                  f"{sup}{flag}")
    print(f"\ncrossings {tot} total, {deep} deeper than {graze} mm "
          f"(a bead is {w})")
    print(f"worst layer support {worst_sup:.1f}%")
    return 0 if deep == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1],
                  float(sys.argv[2]) if len(sys.argv) > 2 else 0.6))
