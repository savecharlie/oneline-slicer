#!/usr/bin/env python3
"""The coin, as ONE CURVE per layer. No walls, no fill, no joins.

Ivy: *"This was supposed to be what it was from the beginning and you've just
been taking apart orca and putting it back together badly instead. Porting
stuff is fine, but it NEEDS TO BE CURSIVE."* And then: *"fucking get me
something to print."*

`emit_route.emit` is the routed pipeline: walls, then fill, then skin, then a
router to sew them together. Every seam in that is a speed bump, and the seams
only exist because the decomposition was ported from Orca before anything was
asked about continuity. This does not decompose. It asks
`fill/contour_spiral.py` for the layer as a single curve -- contour 0 is what a
slicer calls the outer wall, and the curve simply keeps going inward from there
-- and writes it out.

That means the whole layer is one bead by CONSTRUCTION rather than by repair.
There is no router here, no connector, no parity fix, no retrace, because there
is nothing to connect.

Deliberately kept beside `coin.py` rather than replacing it: the routed
pipeline still handles things this does not (bridges, sparse infill, top-surface
ironing, any region that is not spirallable). This is the cursive spine, printed
for the first time.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import trimesh

from cursive import machine, path as P                    # noqa: E402
from cursive.emit import centre_on_bed                    # noqa: E402
from cursive.emit_route import _e_per_mm, _simplify       # noqa: E402
from cursive.fill import contour_spiral as CS             # noqa: E402
from cursive.fill.base import bead_spacing                # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_cursive.gcode"


def main():
    m = trimesh.load(STL)
    M = machine.learn(REF)
    centre_on_bed(m)

    s = M.s
    layer = s["layer_height"]
    w = s["outer_width"]
    sp = bead_spacing(w, layer)
    epm = _e_per_mm(w, layer, M)
    zoff = s["z_offset"]
    f_out = int(s["outer_speed"] * 60)
    f_first = int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    retract, hop = s["retract"], s["z_hop"]

    lo, hi = m.bounds[0], m.bounds[1]
    nlayers = int(np.ceil((hi[2] - lo[2]) / layer))

    g = [f"; cursive -- ONE CURVE per layer, {nlayers} layers"]
    st = dict(layers=0, filament_mm=0.0, extruded_mm=0.0, travels=0,
              skipped=0, points=0)
    pos = None

    for li in range(nlayers):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(m, lo[2] + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        curve = CS.spiral(reg, w, sp)
        if curve is None or len(curve) < 2:
            # not spirallable -- say so rather than print something else
            st["skipped"] += 1
            continue

        # The OUTER WALL stays exact; the interior does not have to. The curve
        # is built outermost-first, so the first contour is the visible surface
        # and everything after it is buried. Simplifying the lot at 0.05 mm
        # would put 50-micron flats on the one face you can see; simplifying
        # none of it leaves ~148,000 points, which starves the motion planner
        # and stutters. Split the difference where the difference actually is.
        curve = np.asarray(curve, float)
        n_wall = CS.first_ring_len(reg, w, sp)
        head = _simplify(curve[:n_wall], 0.0)
        tail = _simplify(curve[n_wall - 1:], 0.05) if n_wall < len(curve) else []
        curve = np.vstack([head, tail[1:]]) if len(tail) else head
        g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"])
        g.append(f"G1 Z{z + zoff:.3f}")

        first = curve[0]
        if pos is None or float(np.hypot(*(first - pos))) > 3.0:
            st["travels"] += 1
            g.extend([f"G1 E-{retract:.3f} F1800",
                      f"G1 Z{z + zoff + hop:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}",
                      f"G1 Z{z + zoff:.3f}",
                      f"G1 E{retract:.3f} F1800"])
        pos = np.asarray(first, float)

        feed = f_first if li == 0 else f_out
        g.append("M204 S2500")
        g.append("; FEATURE: Outer wall")
        g.append(f"; LINE_WIDTH: {w}")
        seg = np.linalg.norm(np.diff(curve, axis=0), axis=1)
        cur_f = None
        for (x, y), d in zip(curve[1:], seg):
            if d < 1e-6:
                continue
            e = d * epm
            st["filament_mm"] += e
            st["extruded_mm"] += d
            g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                     + (f" F{feed}" if feed != cur_f else ""))
            cur_f = feed
        pos = curve[-1]
        st["layers"] += 1
        st["points"] += len(curve)

    open(OUT, "w").write("\n".join(list(M.header) + g + M.footer))
    for k, v in st.items():
        print(f"  {k:12s} {v if not isinstance(v, float) else round(v, 1)}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
