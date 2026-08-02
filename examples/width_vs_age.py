#!/usr/bin/env python3
"""Are the FAT beads the same population as the YOUNG neighbours?

    python3 examples/width_vs_age.py [out.gcode]

Iris A, in the cairn's live notes: *"it may be that we are widening a bead
precisely where the material cannot hold the extra."*

`advance_widths` widens a bead to close the measured gap to its neighbouring
pass. It does not know how OLD that neighbour is. If the neighbour is still
above Tg it will not receive the extra plastic, it will move -- so the widening
would not be filling a gap, it would be pushing a liquid. That is the
piping-bag bulge arriving by a route that has nothing to do with the first
layer's unclamped width.

This is the falsifiable form. Two ways to be wrong and one to be right:

  * If width and age are UNCORRELATED, the hunch is dead. Say so and move on.
  * If width RISES as age FALLS, the compensation needs an age term.
  * If width rises as age RISES, something else drives both and neither of us
    understands it yet.

Reported as a per-decile table rather than a single r, because a correlation
coefficient hides a threshold and the whole point of the planet is that the
material changes state at one.
"""
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from examples.thermal_map import flatten, return_times, samples, segment_times  # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_g2.0.gcode"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else REF
    segs = flatten(path)
    P = samples(segs, segment_times(segs))
    inl, _bel, _gap = return_times(P)

    layers = P[:, 3].astype(int)
    width = P[:, 5]
    ok = np.isfinite(inl) & (width > 0)

    # solid layers only: sparse layers mostly have no neighbour within a bead,
    # so their age is a different population (see the `cover` column in
    # thermal_map). Solid = the layers where nearly every point has one.
    solid = []
    for L in np.unique(layers):
        m = layers == L
        if m.sum() and (np.isfinite(inl[m]).mean() > 0.9):
            solid.append(L)
    sel = ok & np.isin(layers, solid)
    print(f"file: {path}")
    print(f"solid layers used: {solid}")
    print(f"points: {sel.sum():,}\n")

    a, w = inl[sel], width[sel]
    edges = np.percentile(a, np.linspace(0, 100, 11))
    print("  age decile (s)        n     mean width   frac over 0.65 mm")
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (a >= lo) & (a < hi)
        if m.sum() < 20:
            continue
        print(f"  {lo:5.2f} - {hi:5.2f} {m.sum():8d}     {w[m].mean():.4f} mm"
              f"      {(w[m] > 0.65).mean()*100:5.1f}%")

    r = float(np.corrcoef(a, w)[0, 1])
    young, old = w[a < 1.0], w[a >= 1.0]
    print(f"\n  Pearson r(age, width) = {r:+.3f}")
    if len(young) and len(old):
        print(f"  mean width, neighbour under 1 s: {young.mean():.4f} mm "
              f"(n={len(young):,})")
        print(f"  mean width, neighbour over  1 s: {old.mean():.4f} mm "
              f"(n={len(old):,})")
        print(f"  difference: {young.mean()-old.mean():+.4f} mm")
    verdict = ("width RISES as the neighbour gets YOUNGER -- the compensation "
               "needs an age term" if r < -0.15 else
               "width RISES as the neighbour gets OLDER -- something else "
               "drives both" if r > 0.15 else
               "UNCORRELATED -- the hunch is dead, write it down as dead")
    print(f"\n  VERDICT: {verdict}")


if __name__ == "__main__":
    main()
