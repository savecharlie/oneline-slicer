#!/usr/bin/env python3
"""Is the outer wall complete IN THE EMITTED FILE? Measure the G-code itself.

    python3 examples/wall_from_gcode.py out.gcode [part.stl]

Why this exists, and it is the whole point: **`wall_complete.py` never reads the
file you hand it.** Its `main()` ignores `sys.argv`, loads `STL`/`REF` out of
`examples.coin_hcycle`, and re-generates a stroke with `layer_stroke()`. So it
reports on a freshly-computed HCYCLE path every time, no matter which G-code you
name on the command line -- and it says nothing at all about the FIELD pipeline
that `slice_field.py` actually emits.

That cost a real conclusion on Aug 2 2026. Running it against two different
files gave byte-identical numbers (99.53%, 0.60 mm break on layer 17), which was
read as "the break is in both files, so it predates today and is not a
regression." The numbers matched because they were literally the same
computation. A verifier that silently ignores its argument is the worst kind of
lying instrument: every run looks like a measurement of whatever you passed it.

This one parses the emitted moves, samples G2/G3 as arcs rather than chords
(41% of a coin layer's length is arcs; treating them as chords has produced
false conclusions twice already), and tests the true wall contour against the
path that will actually be printed.
"""
import math
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402
from shapely.geometry import LineString                     # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402

ARC_STEP = 0.2   # mm along an arc between samples


def layers_from_gcode(path):
    """-> {layer_index: [(x, y), ...]} of EXTRUDING moves, arcs sampled."""
    x = y = None
    layer = -1
    out = {}
    for s in open(path):
        s = s.strip()
        if s.startswith("; CHANGE_LAYER"):
            layer += 1
        if not s.startswith(("G0", "G1", "G2", "G3")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        nx = float(d["X"]) if "X" in d else x
        ny = float(d["Y"]) if "Y" in d else y
        extruding = "E" in d and float(d["E"]) > 0
        if extruding and None not in (x, y, nx, ny) and layer >= 0:
            pts = out.setdefault(layer, [])
            if not pts:
                pts.append((x, y))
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
                    pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            else:
                pts.append((nx, ny))
        if nx is not None:
            x = nx
        if ny is not None:
            y = ny
    return out


def wall_gaps(curve, reg, w, step=0.05):
    """(covered fraction, longest uncovered run in mm) on the true contour."""
    ring = reg.buffer(-w * 0.5, join_style=2, mitre_limit=4.0)
    ring = ring.exterior if hasattr(ring, "exterior") else None
    if ring is None or len(curve) < 2:
        return 1.0, 0.0
    n = max(64, int(ring.length / step))
    ts = np.linspace(0, ring.length, n, endpoint=False)
    pts = [ring.interpolate(t) for t in ts]
    path = LineString(curve)
    # generous: within a tenth of a bead counts as walled, so a failure is real
    ok = np.array([path.distance(q) < w * 0.1 for q in pts])
    run = best = 0
    for v in np.concatenate([ok, ok]):
        run = 0 if v else run + 1
        best = max(best, run)
    return float(ok.mean()), best * ring.length / n


def main(gcode, stl):
    m = trimesh.load(stl)
    M = machine.learn_from_file(gcode) if hasattr(machine, "learn_from_file") \
        else machine.learn(gcode)
    centre_on_bed(m)
    layer, w = M.s["layer_height"], M.s["outer_width"]
    lo = m.bounds[0][2]

    emitted = layers_from_gcode(gcode)
    print(f"{pathlib.Path(gcode).name}: {len(emitted)} emitted layers, "
          f"wall {w:.3f} mm, layer {layer:.2f} mm\n")

    worst_cov, worst_run, worst_li = 1.0, 0.0, None
    for li in sorted(emitted):
        reg = P.layer_region(m, lo + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        cov, run = wall_gaps(emitted[li], reg, w)
        if cov < worst_cov:
            worst_cov, worst_li = cov, li
        worst_run = max(worst_run, run)
        flag = "" if cov > 0.9999 else "   <-- HOLE"
        print(f"  layer {li:2d}  outer wall {100 * cov:6.2f}%  "
              f"longest break {run:5.2f} mm{flag}")
    print(f"\nWORST outer wall {100 * worst_cov:.2f}% (layer {worst_li})   "
          f"longest break {worst_run:.2f} mm")


if __name__ == "__main__":
    g = sys.argv[1]
    s = sys.argv[2] if len(sys.argv) > 2 else \
        "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
    main(g, s)
