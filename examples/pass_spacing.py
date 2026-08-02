#!/usr/bin/env python3
"""How far apart are neighbouring passes, and does the bead cover it?

    python3 examples/pass_spacing.py out.gcode [layer]

Written Aug 2 2026 off two photographs. Ivy peeled the first layer and flipped
it: the octagon half and the band around the bore came out as a **fish-scale**
texture -- individual beads readable as separate lenses instead of fusing into a
sheet -- while the circular outer edge was smooth and properly fused. Scaling
like that means one thing: the gap to the neighbouring pass is wider than the
bead laid to fill it.

That is a claim about SPACING, and spacing is measurable. For every sample on
the layer's path, find the nearest point on the path that belongs to a DIFFERENT
pass, and compare it to the bead width actually commanded there.

The trap this walks around: the nearest point to any sample is its own
neighbour, two sampling steps away. Reject anything within `WINDOW` indices
along the path, or you measure the sampling step and conclude the passes are
0.2 mm apart everywhere. If every reported spacing comes back near ARC_STEP,
the window is too small and the number is fiction.

Why it matters: `t = d_wall / (d_wall + d_other)` is a RATIO, so one step of `t`
is a different physical distance depending on how wide the part is locally --
and the octagon-to-circle morph is exactly where that varies most. Constant
width cannot fill a varying gap.
"""
import math
import re
import sys

import numpy as np
from scipy.spatial import cKDTree

ARC_STEP = 0.15     # mm between samples along an arc
WINDOW = 40         # indices along the path that count as "the same pass"


def layer_path(path, want):
    """[(x, y, width)] of extruding moves on one layer, arcs sampled."""
    x = y = None
    layer = -1
    w = 0.6
    out = []
    for s in open(path):
        s = s.strip()
        if s.startswith("; CHANGE_LAYER"):
            layer += 1
        if s.startswith("; LINE_WIDTH:"):
            w = float(s.split(":")[1])
        if not s.startswith(("G0", "G1", "G2", "G3")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        nx = float(d["X"]) if "X" in d else x
        ny = float(d["Y"]) if "Y" in d else y
        if ("E" in d and float(d["E"]) > 0 and None not in (x, y, nx, ny)
                and layer == want):
            if s.startswith(("G2", "G3")):
                i, j = float(d.get("I", 0.0)), float(d.get("J", 0.0))
                cx, cy = x + i, y + j
                r = math.hypot(i, j)
                a0 = math.atan2(y - cy, x - cx)
                a1 = math.atan2(ny - cy, nx - cx)
                da = a1 - a0
                if s.startswith("G2"):
                    while da > 0:
                        da -= 2 * math.pi
                else:
                    while da < 0:
                        da += 2 * math.pi
                n = max(2, int(abs(da) * r / ARC_STEP))
                for k in range(1, n + 1):
                    a = a0 + da * k / n
                    out.append((cx + r * math.cos(a), cy + r * math.sin(a), w))
            else:
                seg = math.hypot(nx - x, ny - y)
                n = max(1, int(seg / ARC_STEP))
                for k in range(1, n + 1):
                    out.append((x + (nx - x) * k / n,
                                y + (ny - y) * k / n, w))
        if nx is not None:
            x = nx
        if ny is not None:
            y = ny
    return np.array(out, float)


def main(gcode, want=0):
    P = layer_path(gcode, want)
    if len(P) < 100:
        print("not enough path on that layer")
        return
    xy, wid = P[:, :2], P[:, 2]
    cx, cy = (xy[:, 0].min() + xy[:, 0].max()) / 2, \
             (xy[:, 1].min() + xy[:, 1].max()) / 2

    tree = cKDTree(xy)
    # k big enough that, after throwing away everything on my own pass, at
    # least one genuine neighbour survives
    dist, idx = tree.query(xy, k=WINDOW * 2 + 6)
    n = len(xy)
    spacing = np.full(n, np.nan)
    for i in range(n):
        for d, j in zip(dist[i], idx[i]):
            if abs(int(j) - i) > WINDOW and (n - abs(int(j) - i)) > WINDOW:
                spacing[i] = d
                break
    ok = ~np.isnan(spacing)
    sp, wd, pt = spacing[ok], wid[ok], xy[ok]

    print(f"{gcode.split('/')[-1]}  layer {want}: {n} samples, "
          f"{ok.sum()} with a neighbouring pass\n")
    if np.median(sp) < ARC_STEP * 2:
        print("!! spacings are at the sampling step -- WINDOW too small, "
              "these numbers are fiction")
        return

    print(f"  pass spacing   min {sp.min():.3f}  median {np.median(sp):.3f}  "
          f"max {sp.max():.3f} mm")
    print(f"  bead width     min {wd.min():.3f}  median {np.median(wd):.3f}  "
          f"max {wd.max():.3f} mm")
    short = sp > wd
    print(f"  gap wider than the bead: {100 * short.mean():.1f}% of the layer"
          f"   (worst shortfall {np.max(sp - wd):+.3f} mm)")

    ang = (np.degrees(np.arctan2(pt[:, 1] - cy, pt[:, 0] - cx))) % 360
    print(f"\n  by angle around the part:")
    print(f"  {'sector':>12} {'spacing':>9} {'bead':>7} {'uncovered':>10}")
    for lo in range(0, 360, 45):
        m = (ang >= lo) & (ang < lo + 45)
        if m.sum() < 20:
            continue
        print(f"  {lo:>4}-{lo + 45:<3} deg {np.median(sp[m]):9.3f} "
              f"{np.median(wd[m]):7.3f} {100 * short[m].mean():9.1f}%")

    # ...and by RADIUS, which is what the photograph actually showed: the fish
    # scale was a BAND around the bore, not a half of the part. Angle came back
    # flat to three decimals, so the variation has to live somewhere else.
    rad = np.hypot(pt[:, 0] - cx, pt[:, 1] - cy)
    print(f"\n  by radius from the centre:")
    print(f"  {'band':>12} {'spacing':>9} {'bead':>7} {'uncovered':>10}")
    edges = np.linspace(rad.min(), rad.max(), 13)
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (rad >= lo) & (rad < hi)
        if m.sum() < 20:
            continue
        flag = "   <-- open" if short[m].mean() > 0.15 else ""
        print(f"  {lo:5.1f}-{hi:5.1f} mm {np.median(sp[m]):9.3f} "
              f"{np.median(wd[m]):7.3f} {100 * short[m].mean():9.1f}%{flag}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0)
