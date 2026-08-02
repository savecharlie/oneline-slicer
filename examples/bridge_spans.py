#!/usr/bin/env python3
"""How far does an unsupported bead actually have to reach?

    python3 examples/bridge_spans.py out.gcode

`verify_emitted` reports a "supported %" -- the fraction of a layer whose
midpoints sit within half a bead of the layer below. On this part it reads
100.0% everywhere except layers 11, 12 and 13, which come in at 52-72%, and
that number was carried in the cairn as an open problem ("sparse layer support
100%" claimed, 51.6% measured).

It is not a defect and the fraction is the wrong question. Measured Aug 2 2026:
the low layers are EXACTLY the three gradual densification layers
(`--gradual 3`). Densifying means inserting new rings BETWEEN the existing ones,
so a new ring has nothing directly beneath it by construction. Genuinely sparse
layers stack perfectly -- backtracking walks the same curve as the layer below,
so they measure 100.0%.

What decides whether that is fine is not what fraction is unsupported but how
FAR each unsupported run has to reach before it lands on something. A bead
crossing 0.5 mm of air is a bridge nobody sees; the same bead crossing 3 mm
sags into the layer below. So measure the runs, not the ratio.

Arcs are sampled rather than chorded -- 41-52% of a layer's length here is
G2/G3, and treating those as chords has produced false conclusions twice in
this repo already.
"""
import sys

import numpy as np
from shapely.geometry import LineString, Point

sys.path.insert(0, "/home/ivy/projects/oneline")
from examples.pass_spacing import layer_path                 # noqa: E402


def spans(path, w=0.6, step=3):
    out = []
    i = 0
    prev = None
    while True:
        P = layer_path(path, i)
        if len(P) < 50:
            if i > 2:
                break
            i += 1
            prev = None
            continue
        xy = P[:, :2]
        if prev is not None:
            below = LineString(prev)
            seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
            mid = 0.5 * (xy[:-1] + xy[1:])
            ok = seg > 1e-9
            m, s = mid[ok][::step], seg[ok][::step]
            d = np.array([below.distance(Point(*q)) for q in m])
            unsup = d >= w * 0.5
            # walk the run lengths, in millimetres of bead
            runs, cur = [], 0.0
            for u, ln in zip(unsup, s * step):
                if u:
                    cur += ln
                elif cur:
                    runs.append(cur)
                    cur = 0.0
            if cur:
                runs.append(cur)
            frac = 100 * s[unsup].sum() / s.sum() if s.sum() else 0.0
            out.append((i, frac, runs))
        prev = xy
        i += 1
    return out


def main(path):
    print(f"{path.split('/')[-1]}\n")
    print(f"  {'layer':>5} {'unsupported':>12} {'runs':>6} {'median':>8} "
          f"{'p95':>7} {'longest':>8}")
    for i, frac, runs in spans(path):
        if not runs:
            print(f"  {i:>5} {frac:11.1f}% {0:>6} {'-':>8} {'-':>7} {'-':>8}")
            continue
        r = np.array(runs)
        flag = "   <-- reaches far" if r.max() > 2.0 else ""
        print(f"  {i:>5} {frac:11.1f}% {len(r):>6} {np.median(r):8.2f} "
              f"{np.percentile(r, 95):7.2f} {r.max():8.2f}{flag}")
    print("\n  runs are millimetres of bead laid before it lands on something.")
    print("  a nozzle bridges its own width easily; metres of it is a different")
    print("  animal. The fraction alone cannot tell those apart.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1
         else "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_anchor.gcode")
