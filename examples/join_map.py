#!/usr/bin/env python3
"""Where does every layer join actually land? Angle and radius, off the G-code.

Written Aug 2 2026 because the seam's stated cause -- "the layer join walks by a
constant angular step per layer, and a constant step per layer is a helix" --
did not survive being measured. It is not a helix. See the JOINS section of
CAIRN.md for what it is instead.

    python3 examples/join_map.py out.gcode

The centre is the bbox of ALL extrusion, NOT the centroid of the points: a
spiral has far more points near the bore, so the centroid gets dragged in there.
That lie is already in the cairn -- do not reintroduce it. The first run of this
script used the bbox of the JOINS alone, which is nearly as bad. It put the
centre 10 mm off and scrambled every angle, reporting two clusters ~90 degrees
apart that do not exist. Use the whole part or nothing.
"""
import math
import re
import sys


def joins(path):
    x = y = None
    layer = -1
    starts, ends, allpts = {}, {}, []
    for s in open(path):
        s = s.strip()
        if s.startswith("; CHANGE_LAYER"):
            layer += 1
        if not s.startswith(("G0", "G1", "G2", "G3")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        nx = float(d["X"]) if "X" in d else x
        ny = float(d["Y"]) if "Y" in d else y
        if "E" in d and float(d["E"]) > 0 and None not in (nx, ny) and layer >= 0:
            starts.setdefault(layer, (nx, ny))
            ends[layer] = (nx, ny)
            allpts.append((nx, ny))
        if nx is not None:
            x = nx
        if ny is not None:
            y = ny
    return starts, ends, allpts


def main(path):
    starts, ends, allpts = joins(path)
    xs = [p[0] for p in allpts]
    ys = [p[1] for p in allpts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    R = (max(xs) - min(xs)) / 2
    print(f"part centre ({cx:.2f},{cy:.2f})   outer radius {R:.2f} mm\n")
    print(f"{'layer':>5} {'ang':>8} {'r':>7} {'join_mm':>8}  where")
    odd, even, worst = [], [], 0.0
    for k in sorted(starts):
        sx, sy = starts[k]
        a = math.degrees(math.atan2(sy - cy, sx - cx)) % 360
        r = math.hypot(sx - cx, sy - cy)
        j = 0.0
        if k - 1 in ends:
            j = math.hypot(sx - ends[k - 1][0], sy - ends[k - 1][1])
            worst = max(worst, j)
        # layer 0 has no layer below it, so its start is where the print BEGINS,
        # not a join. Counting it turned a 33.7 degree wedge into 268.7.
        if k > 0:
            (odd if k % 2 else even).append((a, r))
        print(f"{k:>5} {a:8.2f} {r:7.2f} {j:8.3f}  "
              f"{'first move' if k == 0 else 'bore end' if r < R * 0.4 else 'outward end'}")
    for nm, g in (("odd ", odd), ("even", even)):
        if not g:
            continue
        A = [a for a, _ in g]
        Rr = [r for _, r in g]
        print(f"\n{nm}: angle {min(A):6.1f}-{max(A):6.1f} "
              f"(spread {max(A) - min(A):5.1f} deg)   "
              f"radius {min(Rr):5.2f}-{max(Rr):5.2f} mm")
    allA = [a for a, _ in odd + even]
    print(f"\nevery join lies in a {max(allA) - min(allA):.1f} degree wedge")
    print(f"worst join {worst:.3f} mm")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1
         else "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_g2.0.gcode")
