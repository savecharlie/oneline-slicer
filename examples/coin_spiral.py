#!/usr/bin/env python3
"""The coin as ONE curve, wall to wall. No merges, no splices, no breaks.

    exact outer wall  ->  spiral inward  ->  meet in the middle
                      ->  spiral outward ->  exact bore wall

Both walls are traced exactly and completely, because each spiral's FIRST
revolution is the offset contour itself with no drift. Everything after is the
fill, arrived at by continuing rather than by joining. There is no merge in this
file, which is the point: the merge is what was nicking the walls.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
from cursive.emit_route import _e_per_mm, _simplify         # noqa: E402
from cursive.fill import spiralize as SP                    # noqa: E402
from cursive.fill.base import bead_spacing                  # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_spiral.gcode"


def layer_curve(reg, w, sp, pos=None):
    """One open curve for the layer. Returns (points, stats)."""
    c = reg.centroid
    centre = (c.x, c.y)
    ang = 0.0
    if pos is not None:
        ang = float(np.arctan2(pos[1] - centre[1], pos[0] - centre[0]))
    out, no = SP.spiral_from(reg, w, sp, side="out", angle=ang, centre=centre)
    hol, nh = SP.spiral_from(reg, w, sp, side="hole", angle=ang, centre=centre)
    if out is None:
        return None, {}
    if hol is None:
        return out, dict(outer=no, hole=0, join=0.0)

    # the hole's spiral runs bore -> middle, so reversed it runs middle -> bore
    hol = hol[::-1]

    # THE MEDIAL SEAM. Each spiral stops where its offsets stop nesting, and
    # the two stopping radii do not quite touch: measured, one gap piece of
    # 39.32 mm^2 in a thin ring at r=12.12, which is the whole of the missing
    # 3.25% coverage. It sits exactly between the two spiral ends, so it goes
    # in at the join -- traversed as a complete ring, no break, and the join
    # that was one 0.36 mm step becomes two smaller ones.
    from shapely.geometry import LineString
    from cursive.fill import chain as CH

    laid = LineString(np.vstack([out, hol])).buffer(w * 0.5, cap_style=2,
                                                    join_style=2)
    mid = CH.gapfill(reg.difference(laid), w, sp)
    parts, pos = [out], out[-1]
    for r in mid:
        parts.append(CH.cut_at(r, pos))
        pos = parts[-1][-1]
    parts.append(hol)
    curve = np.vstack(parts)
    joins = [float(np.hypot(*(parts[i + 1][0] - parts[i][-1])))
             for i in range(len(parts) - 1)]
    return curve, dict(outer=no, hole=nh, join=max(joins) if joins else 0.0,
                       medial=len(mid))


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

    g = [f"; cursive spiral -- walls spiralled into the fill, {n} layers"]
    st = dict(layers=0, filament=0.0, points=0, travels=0,
              worst_join=0.0, worst_layer_join=0.0)
    pos = None
    flip = False

    for li in range(n):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(m, lo[2] + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        c, ls = layer_curve(reg, w, sp, pos=pos)
        if c is None or len(c) < 2:
            continue
        # alternate direction so consecutive layers end and start together --
        # the layer join then lands a bead away and needs no travel
        if flip:
            c = c[::-1]
        flip = not flip
        st["worst_join"] = max(st["worst_join"], ls.get("join", 0.0))

        c = _simplify(c, 0.01)
        g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"])
        first = c[0]
        if pos is None:
            g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}"])
            st["travels"] += 1
        else:
            d = float(np.hypot(*(first - pos)))
            st["worst_layer_join"] = max(st["worst_layer_join"], d)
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
        seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
        for (x, y), d in zip(c[1:], seg):
            if d < 1e-6:
                continue
            e = d * epm
            st["filament"] += e
            g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                     + (f" F{feed}" if feed != cur else ""))
            cur = feed
        pos = c[-1]
        st["layers"] += 1
        st["points"] += len(c)

    open(OUT, "w").write("\n".join(list(M.header) + g + M.footer))
    print(f"  layers        {st['layers']}")
    print(f"  points        {st['points']}")
    print(f"  filament      {st['filament']:.1f} mm")
    print(f"  travels       {st['travels']}")
    print(f"  worst mid join   {st['worst_join']:.2f} mm  (bead {w})")
    print(f"  worst layer join {st['worst_layer_join']:.2f} mm")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
