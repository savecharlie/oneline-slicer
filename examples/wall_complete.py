#!/usr/bin/env python3
"""Is the outer wall actually complete? Measure it, don't look at it.

Ivy: *"no. walls must be complete"* -- looking at the rendered layer and seeing
breaks in the outer contour.

She is right, and the cause is structural rather than cosmetic. `chain.merge`
fuses two closed loops by the 2-opt move: delete one edge from each, reconnect
crosswise. On buried infill a deleted edge is nothing. On a wall it is a hole --
and because the wall rings are simplified at zero tolerance, a single edge can
be an entire 16 mm octagon flat. Deleting one of those removes 16 mm of the
visible surface.

The test: walk the TRUE wall contour, sample it densely, and ask what fraction
of those samples lie under the emitted bead. Anything below 100% is a hole in
the surface of the part, and the biggest continuous run of misses is how long
that hole is.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402
from shapely.geometry import LineString, Point              # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
from cursive.fill.base import bead_spacing                  # noqa: E402
from examples.coin_hcycle import layer_stroke, REF, STL      # noqa: E402


def wall_gaps(curve, reg, w, step=0.05):
    """(covered fraction, longest run of uncovered wall in mm)."""
    ring = reg.buffer(-w * 0.5, join_style=2, mitre_limit=4.0)
    ring = ring.exterior if hasattr(ring, "exterior") else None
    if ring is None:
        return 1.0, 0.0
    n = max(64, int(ring.length / step))
    ts = np.linspace(0, ring.length, n, endpoint=False)
    pts = [ring.interpolate(t) for t in ts]
    path = LineString(curve)
    # a sample counts as walled if the emitted path passes within a tenth of a
    # bead of it -- generous, so a failure here is a real failure
    ok = np.array([path.distance(q) < w * 0.1 for q in pts])
    run = best = 0
    for v in np.concatenate([ok, ok]):
        run = 0 if v else run + 1
        best = max(best, run)
    return float(ok.mean()), best * ring.length / n


def main():
    m = trimesh.load(STL)
    M = machine.learn(REF)
    centre_on_bed(m)
    s = M.s
    layer, w = s["layer_height"], s["outer_width"]
    sp = bead_spacing(w, layer)
    lo = m.bounds[0][2]
    n = int(np.ceil((m.bounds[1][2] - lo) / layer))

    worst_cov, worst_run = 1.0, 0.0
    for li in range(n):
        reg = P.layer_region(m, lo + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        c, st = layer_stroke(reg, w, sp, outward=bool(li % 2), pos=None)
        if c is None:
            continue
        cov, run = wall_gaps(c, reg, w)
        worst_cov = min(worst_cov, cov)
        worst_run = max(worst_run, run)
        flag = "" if cov > 0.9999 else "   <-- HOLE"
        print(f"  layer {li:2d}  outer wall {100*cov:6.2f}%  "
              f"longest break {run:5.2f} mm{flag}")
    print(f"\nWORST outer wall {100*worst_cov:.2f}%   longest break "
          f"{worst_run:.2f} mm")


if __name__ == "__main__":
    main()
