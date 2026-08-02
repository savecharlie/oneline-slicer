#!/usr/bin/env python3
"""The whole part as ONE stroke. Walls exact, interior Hamiltonian, layers joined.

    layer 0:  interior cycle -> wall 3 -> wall 2 -> outer wall
    layer 1:  outer wall -> wall 2 -> wall 3 -> interior cycle
    layer 2:  interior cycle -> ...

Alternating means consecutive layers meet interior-to-interior or wall-to-wall
at whichever end is closest, so the Z step lands within about a bead of where
the last one finished, buried inside the part. No retraction, no travel, no
seam stacked up the visible face.

Everything is measured on the emitted G-code afterwards, not asserted here.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402

from cursive import machine, path as P                      # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
from cursive.emit_route import _e_per_mm, _simplify         # noqa: E402
from cursive.fill import chain as CH, hcycle as HC          # noqa: E402
from cursive.fill.base import bead_spacing                  # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_hcycle.gcode"
WALLS = 3


def layer_stroke(reg, w, sp, outward, pos, weight="contour"):
    """One layer as a single polyline. Returns (points, stats)."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    loops = []
    for k in range(WALLS):                        # exact walls, outermost first
        g = reg.buffer(-(w * 0.5 + k * sp), join_style=2, mitre_limit=4.0)
        if g.is_empty:
            break
        loops.extend(_simplify(r, 0.0) for r in CH.rings(g))
    inner = reg.buffer(-(w * 0.5 + WALLS * sp), join_style=2, mitre_limit=4.0)
    cyc, st = HC.cycle(inner, sp, weight=weight) if not inner.is_empty else (None, {})
    if cyc is not None and len(cyc) > 2:
        loops.append(_simplify(np.vstack([cyc, cyc[:1]]), 0.0))
    if not loops:
        return None, {}

    # whatever the walls and the grid both missed
    laid = unary_union([LineString(L).buffer(w * 0.5, cap_style=2, join_style=2)
                        for L in loops if len(L) >= 2])
    residual = reg.difference(laid)
    fill = CH.gapfill(residual, w, sp)
    loops.extend(fill)
    st = dict(st)
    st["gapfill"] = len(fill)

    # ONE closed loop for the whole layer -- walls and interior fused, not
    # chained. Then cut it wherever the last layer finished, so the Z step is
    # a bead's width and lands buried inside the part.
    loop, bridges, forced = CH.merge_all(loops)
    if len(loop) < 3:
        return None, {}
    curve = CH.cut_at(loop, pos)
    st = dict(st)
    st["splices"] = bridges
    st["forced"] = forced
    return curve, st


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

    g = [f"; cursive hcycle -- ONE STROKE, {n} layers, walls exact"]
    st = dict(layers=0, filament_mm=0.0, points=0, travels=0,
              layer_joins=[], worst_splice=0.0, big_splices=0)
    pos = None

    for li in range(n):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(m, lo[2] + (li + 0.5) * layer)
        if reg is None or reg.is_empty:
            continue
        curve, lst = layer_stroke(reg, w, sp, outward=bool(li % 2), pos=pos)
        if curve is None or len(curve) < 2:
            continue

        for v in lst.get("splices", []):
            st["worst_splice"] = max(st["worst_splice"], v)
            if v > w * 2.0:
                st["big_splices"] += 1

        g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"])
        first = curve[0]
        if pos is None:
            g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}"])
            st["travels"] += 1
        else:
            d = float(np.hypot(*(first - pos)))
            st["layer_joins"].append(d)
            if d > w * 3.0:                       # honest: this is a jump
                st["travels"] += 1
                g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                          f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}"])
        g.append(f"G1 Z{z + zoff:.3f}")
        g.append("M204 S2500")
        g.append("; FEATURE: Outer wall")
        g.append(f"; LINE_WIDTH: {w}")

        feed = f_first if li == 0 else f_out
        cur = None
        seg = np.linalg.norm(np.diff(curve, axis=0), axis=1)
        for (x, y), d in zip(curve[1:], seg):
            if d < 1e-6:
                continue
            e = d * epm
            st["filament_mm"] += e
            g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                     + (f" F{feed}" if feed != cur else ""))
            cur = feed
        pos = curve[-1]
        st["layers"] += 1
        st["points"] += len(curve)

    open(OUT, "w").write("\n".join(list(M.header) + g + M.footer))

    j = st.pop("layer_joins")
    print(f"  layers        {st['layers']}")
    print(f"  points        {st['points']}")
    print(f"  filament      {st['filament_mm']:.1f} mm")
    print(f"  travels       {st['travels']}   <- lifts. 1 == one stroke")
    print(f"  worst splice  {st['worst_splice']:.2f} mm  (bead is {w})")
    print(f"  big splices   {st['big_splices']}")
    if j:
        print(f"  layer joins   max {max(j):.2f} mm  mean {sum(j)/len(j):.2f} mm")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
