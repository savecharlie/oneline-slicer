#!/usr/bin/env python3
"""Does a layer extrude exactly as much plastic as the layer HOLDS?

    python3 examples/layer_volume.py out.gcode [part.stl]

Ivy, after the bottom layer came right: *"maybe we need to take what we learned
from the bottom layer and apply it to every layer..."*

What the bottom layer taught is one sentence: **we were putting in more plastic
than the space could hold.** On glass that showed up as fish scale, because the
excess had nowhere to go but up into ridges. On every layer above it, the excess
has somewhere to go -- sideways, into the walls -- and that is a thing you feel
rather than see, which is exactly why it survived this long.

This is the check that would have caught it anywhere. It needs no bead model and
no assumption about how beads pack, only conservation:

    volume commanded  =  sum of E over the layer  x  filament cross-section
    volume available  =  area of the layer's polygon  x  layer height

If those differ, the difference is real plastic that has to go somewhere. A
layer 2% over is a layer squashed 2% harder than intended, and after eighteen of
them the nozzle is riding a part that is half a layer taller than it thinks.

Deliberately independent of everything else in this repo. `sim_surface.py` uses
Orca's rounded-rectangle cross-section and a nearest-neighbour spacing, so it
shares assumptions with the code it is checking -- if the bead model is wrong,
it is wrong in both places at once and agrees with itself. This reads E from the
file and area from the mesh, and the two never meet until the ratio.

The skirt is excluded by feature tag; it is not over the part.
"""
import math
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402

FIL = math.pi * (1.75 / 2.0) ** 2      # mm^2, the filament we are pushing


def commanded(path):
    """-> {layer: mm^3 of filament pushed}, skirt excluded."""
    lay = -1
    feat = None
    e = 0.0
    rel = False
    out = {}
    for s in open(path):
        s = s.strip()
        if s.startswith("; CHANGE_LAYER"):
            lay += 1
        if s.startswith("; FEATURE:"):
            feat = s.split(":", 1)[1].strip()
        if s.startswith("M83"):
            rel = True
        if s.startswith("M82"):
            rel = False
        if s.startswith("G92") and "E0" in s:
            e = 0.0
        if not s.startswith(("G0", "G1", "G2", "G3")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        if "E" not in d:
            continue
        v = float(d["E"])
        de = v if rel else v - e
        if not rel:
            e = v
        if de > 0 and lay >= 0 and feat != "Skirt":
            out[lay] = out.get(lay, 0.0) + de * FIL
    return out


def main(gcode, stl):
    m = trimesh.load(stl)
    M = machine.learn_from_file(gcode) if hasattr(machine, "learn_from_file") \
        else machine.learn(gcode)
    centre_on_bed(m)
    h = M.s["layer_height"]
    lo = m.bounds[0][2]

    cmd = commanded(gcode)
    print(f"{pathlib.Path(gcode).name}   layer height {h:.2f} mm")
    print("  layer   commanded mm^3   available mm^3    over")
    rs = []
    for li in sorted(cmd):
        reg = P.layer_region(m, lo + (li + 0.5) * h)
        if reg is None or reg.is_empty:
            continue
        avail = reg.area * h
        r = cmd[li] / avail
        rs.append(r)
        flag = "   <--" if abs(r - 1) > 0.03 else ""
        print(f"  {li:5d}   {cmd[li]:12.2f}   {avail:12.2f}   "
              f"{100 * (r - 1):+6.1f}%{flag}")
    if rs:
        a = np.array(rs)
        print(f"\n  MEDIAN {100 * (np.median(a) - 1):+.1f}%   "
              f"worst {100 * (a.max() - 1):+.1f}%   "
              f"layers over 3%: {int((a > 1.03).sum())}/{len(a)}")
        print("\n  Sparse layers are SUPPOSED to be under -- they are mostly "
              "air by design.\n  It is the SOLID layers whose ratio should sit "
              "at 1.00, and the first\n  layer especially, where there is "
              "nowhere for a surplus to go but up.")


if __name__ == "__main__":
    g = sys.argv[1]
    s = sys.argv[2] if len(sys.argv) > 2 else \
        "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
    main(g, s)
