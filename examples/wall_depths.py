#!/usr/bin/env python3
"""How far is each wall pass from the boundary, and does it WANDER?

    python3 examples/wall_depths.py out.gcode [part.stl] [layer]

Ivy, off the third printed coin: *"can we make wall loop dia be uniform? Not
change the width at all and make the infill take it."* And earlier the same
day, twice: *"remainders go in infill not walls."*

This is the instrument that says whether that landed. Only the FIRST wall was
ever a true polygon offset; every pass behind it was a level set of `t`, and `t`
is a RATIO, so its physical depth rides on the LOCAL width of the part. A pass
at a constant t is at a constant FRACTION of the width, not a constant distance
-- so where the part gets wider, the pass drifts outward. That drift is the
wavy wall, and it is on the surface she looks at.

**What is measured, and why it is measured this way.** For every extruding move
in the emitted file, distance from the point to the layer's true boundary
(`region.boundary`, so the bore counts too). Then each nominal wall depth
`w/2 + k*spacing` collects the points within half a spacing of it, and the
report is the SPREAD of that collection: max depth minus min depth. A perfect
offset has spread 0. A level set has whatever the geometry gives it.

Three ways this could lie, all closed:

  * arcs. 41% of a coin layer's length is G2/G3, and treating an arc as its
    chord invents offsets of several mm. `layers_from_gcode` samples them as
    arcs. This has produced false conclusions twice in this repo already.
  * the fill contaminating a wall band. The anchored ladder puts the first
    field ring 1.5 spacings past the last wall, so it cannot fall inside a
    band -- but the point COUNT per band is printed anyway, because a band that
    suddenly holds twice the points is a band that has swallowed something.
  * mitred corners. `buffer(join_style=2)` puts a corner vertex equidistant
    from both adjacent edges, so its distance to the boundary is exactly the
    offset. Corners do not inflate the spread; a real drift does.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402
from shapely.geometry import Point                          # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
from wall_from_gcode import layers_from_gcode               # noqa: E402


def depths(pts, reg):
    b = reg.boundary
    return np.array([b.distance(Point(*q)) for q in pts])


def report(gcode, stl, want=None, walls=3):
    m = trimesh.load(stl)
    M = machine.learn_from_file(gcode) if hasattr(machine, "learn_from_file") \
        else machine.learn(gcode)
    centre_on_bed(m)
    lh, w = M.s["layer_height"], M.s["outer_width"]
    sp = M.s.get("spacing") or w          # nominal; only used to place bands
    lo = m.bounds[0][2]

    emitted = layers_from_gcode(gcode)
    lis = [want] if want is not None else sorted(emitted)
    print(f"{pathlib.Path(gcode).name}   wall {w:.3f} mm, band step {sp:.3f} mm")
    print("   layer  pass   depth mm            SPREAD    n")
    worst = 0.0
    for li in lis:
        if li not in emitted:
            continue
        reg = P.layer_region(m, lo + (li + 0.5) * lh)
        if reg is None or reg.is_empty:
            continue
        d = depths(emitted[li], reg)
        for k in range(walls):
            nom = w * 0.5 + k * sp
            sel = d[np.abs(d - nom) < sp * 0.5]
            if len(sel) < 8:
                continue
            spread = float(sel.max() - sel.min())
            worst = max(worst, spread)
            print(f"   {li:5d}  {k:4d}   {sel.min():.3f}..{sel.max():.3f}"
                  f"  (nom {nom:.3f})   {spread:.3f}  {len(sel):5d}")
    print(f"\nWORST wall wander {worst:.3f} mm")
    return worst


if __name__ == "__main__":
    g = sys.argv[1]
    s = sys.argv[2] if len(sys.argv) > 2 else \
        "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
    report(g, s, int(sys.argv[3]) if len(sys.argv) > 3 else None)
