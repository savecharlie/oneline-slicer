#!/usr/bin/env python3
"""The coin as ONE line, through the field between the walls.

Ivy's design, end to end:

    "make the median shape of the inner and outer walls. Trace a line that
     stays equidistant from the wall, and then subdivide. that gives us our
     field"                                                    -> field.build
    "spiral the walls into the infill"                         -> field.one_line
    "Those crossings are your signal of where the ends should be" -> field.trim

Order matters and is not obvious: simplify FIRST, then trim. The raw curve has
zero crossings; Douglas-Peucker is what introduces them, by pulling two
nearly-tangent passes into each other. Trimming before simplifying therefore
finds nothing, which is exactly what it did.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
from cursive.emit_route import _e_per_mm, _simplify         # noqa: E402
from cursive.fill import field as F                         # noqa: E402
from cursive.fill.base import bead_spacing                  # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_field.gcode"
TOL = 0.01


def layer_curve(reg, w, sp, layer, angle=0.0):
    """The curve, plus a bead width for every point of it.

    Ivy: *"can we extrude more to fill more when the lines are further apart?"*
    Measured on shapes whose width actually varies -- wedge 95.54% -> 99.92%,
    teardrop 94.06% -> 99.75%, two-hole disc 94.05% -> 99.84%. Fifty times less
    missing plastic, and no gap fill needed anywhere, because the bead absorbs
    the variation instead of leaving it behind.
    """
    raw, st = F.one_line(reg, w, sp, angle=angle)
    if raw is None:
        return None, None, {}
    c = F.trim(_simplify(raw, TOL))
    ws, wst = F.bead_widths(c, reg, st["levels"], w, layer)
    st.update(wst)
    return c, ws, st


def main():
    m = trimesh.load(STL)
    M = machine.learn(REF)
    centre_on_bed(m)
    s = M.s
    layer, w = s["layer_height"], s["outer_width"]
    sp = bead_spacing(w, layer)
    epm = _e_per_mm(w, layer, M)
    zoff = s["z_offset"]
    f_out, f_first = int(s["outer_speed"] * 60), int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    lo, hi = m.bounds[0], m.bounds[1]
    n = int(np.ceil((hi[2] - lo[2]) / layer))

    g = [f"; cursive field -- one line per layer, {n} layers"]
    st = dict(layers=0, filament=0.0, points=0, travels=0, worst_layer=0.0)
    pos = None
    flip = False

    for li in range(n):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(m, lo[2] + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        c, ws, _ls = layer_curve(reg, w, sp, layer)
        if c is None or len(c) < 2:
            continue
        # alternate direction: consecutive layers then finish and begin at the
        # same wall, so the Z step lands within a bead and needs no travel
        if flip:
            c, ws = c[::-1], ws[::-1]
        flip = not flip

        g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"])
        first = c[0]
        if pos is None:
            g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}"])
            st["travels"] += 1
        else:
            d = float(np.hypot(*(first - pos)))
            st["worst_layer"] = max(st["worst_layer"], d)
            if d > w * 3.0:
                st["travels"] += 1
                g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                          f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}"])
        g.append(f"G1 Z{z + zoff:.3f}")
        g.append("M204 S2500")
        g.append("; FEATURE: Outer wall")
        g.append(f"; LINE_WIDTH: {w}")
        feed = f_first if li == 0 else f_out
        cur = None
        curw = None
        seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
        for k, ((x, y), d) in enumerate(zip(c[1:], seg)):
            if d < 1e-6:
                continue
            lw = float(ws[k])
            # E per mm for THIS bead's width, not a global one
            e = d * _e_per_mm(lw, layer, M)
            st["filament"] += e
            if curw is None or abs(lw - curw) > 0.02:
                g.append(f"; LINE_WIDTH: {lw:.3f}")
                curw = lw
            g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                     + (f" F{feed}" if feed != cur else ""))
            cur = feed
        st["wmin"] = min(st.get("wmin", 9.9), float(ws.min()))
        st["wmax"] = max(st.get("wmax", 0.0), float(ws.max()))
        pos = c[-1]
        st["layers"] += 1
        st["points"] += len(c)

    open(OUT, "w").write("\n".join(list(M.header) + g + M.footer))
    print(f"  layers        {st['layers']}")
    print(f"  points        {st['points']}")
    print(f"  filament      {st['filament']:.1f} mm")
    print(f"  travels       {st['travels']}")
    print(f"  worst layer join {st['worst_layer']:.2f} mm")
    print(f"  bead width    {st.get('wmin', w):.3f} .. {st.get('wmax', w):.3f} mm"
          f"  (nominal {w})")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
