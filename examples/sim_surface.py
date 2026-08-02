#!/usr/bin/env python3
"""Simulate the surface the first layer will actually have. Stop guessing.

    python3 examples/sim_surface.py out.gcode [layer]

Ivy: *"can you simulate the waves/bumps/scales I'm seeing? Because you're making
assumptions about them. you have no idea what they are or what causes them."*

She is right. Everything said about the fish scale up to now was a story told
over a photograph -- under-fill, then lateral fusion, then constant width -- and
each one was argued rather than modelled. This models it.

THE MODEL, and its one assumption stated plainly: **area is conserved.** A pass
lays a cross-section of area `A` and it has to go somewhere. Between its
neighbours it occupies a strip of width `s`, the local pass spacing, so the
height of material over that strip is

    h_eff = A / s

with Orca's own rounded-rectangle cross-section (`Flow.cpp:200`, the same model
`advance_widths` already uses):

    A = h*(w - h) + pi*h^2/4          spacing = w - h*(1 - pi/4)

If `h_eff` equals the layer height everywhere, the layer is flat. Where
`h_eff` exceeds it the bead has nowhere to go but up -- a ridge. Where it falls
short there is a valley. **The peak-to-valley of `h_eff` across the layer is
the scallop depth**, in millimetres, and it is a number we can look at instead
of a word we can argue about.

What this model does NOT include, so nobody trusts it further than it deserves:
surface tension (which rounds a ridge and would deepen the valley beside it),
die swell, and the plate pulling heat out of the first bead. It is a
first-order geometric prediction, not a fluid simulation. Its job is to say
WHERE the material is wrong and by how much, and to be falsifiable.
"""
import math
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, "/home/ivy/projects/oneline")
from examples.pass_spacing import layer_path                 # noqa: E402

WINDOW = 40


def cross_section(w, h):
    """Orca's rounded rectangle: a (w-h) x h slab plus a circle of diameter h."""
    return h * (w - h) + math.pi * h * h / 4.0


def main(path, layer=0, h=0.28):
    P = layer_path(path, layer)
    if len(P) < 100:
        print("no layer there")
        return
    xy, w = P[:, :2], P[:, 2]

    # local spacing: nearest point on a DIFFERENT pass
    tree = cKDTree(xy)
    d, idx = tree.query(xy, k=WINDOW * 2 + 6)
    n = len(xy)
    s = np.full(n, np.nan)
    for i in range(n):
        for dd, j in zip(d[i], idx[i]):
            if abs(int(j) - i) > WINDOW and (n - abs(int(j) - i)) > WINDOW:
                s[i] = dd
                break
    ok = ~np.isnan(s)
    s, w2, xy2 = s[ok], w[ok], xy[ok]

    A = np.array([cross_section(x, h) for x in w2])
    h_eff = A / s

    # keep the field fill: drop the wall band and the bore, where a pinned
    # width and an exact offset are doing something different on purpose
    cx, cy = (xy[:, 0].min() + xy[:, 0].max()) / 2, (xy[:, 1].min() + xy[:, 1].max()) / 2
    R = np.hypot(xy2[:, 0] - cx, xy2[:, 1] - cy)
    fill = (R > R.max() * 0.30) & (R < R.max() * 0.86)
    he = h_eff[fill]

    print(f"{path.split('/')[-1]}  layer {layer}   "
          f"nominal layer height {h:.3f} mm\n")
    print(f"  bead area   min {A[fill].min():.4f}  median {np.median(A[fill]):.4f}"
          f"  max {A[fill].max():.4f} mm^2")
    print(f"  spacing     min {s[fill].min():.3f}  median {np.median(s[fill]):.3f}"
          f"  max {s[fill].max():.3f} mm")
    print()
    print(f"  SIMULATED SURFACE HEIGHT  h_eff = A / s")
    print(f"    p5    {np.percentile(he, 5):.4f} mm")
    print(f"    median{np.median(he):.4f} mm")
    print(f"    p95   {np.percentile(he, 95):.4f} mm")
    pv = np.percentile(he, 95) - np.percentile(he, 5)
    print(f"\n    PEAK-TO-VALLEY (p5-p95)  {pv * 1000:.0f} microns")
    print(f"    against a {h * 1000:.0f} micron layer -> "
          f"{100 * pv / h:.1f}% of the layer height")
    over = 100 * (he > h * 1.02).mean()
    under = 100 * (he < h * 0.98).mean()
    print(f"    {over:.0f}% of the fill sits proud by >2%, "
          f"{under:.0f}% sits low by >2%")
    if pv > 0.02:
        print("\n  A 20+ micron ripple at this pitch is a texture a finger reads.")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0)
