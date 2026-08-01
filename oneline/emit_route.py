"""Gcode from a routed layer: walls, infill and anchors as one bead.

Sibling of `emit.py`, which drives the contour-only walk. That file printed a
real part and is not to be destabilised, so this one is separate -- but every
rule in its header was paid for by a failed print and applies here identically:

  * NOTHING is declared before the first layer marker. Re-issuing M83/G21/G90 --
    all already set by the header -- silently killed extrusion on a Bambu A1
    while leaving motion perfect, five prints running.
  * The z offset is applied to every Z.
  * Every path carries a role tag, or a viewer renders nothing.
  * NOTHING EXTRUDES unless the move is short AND lies over material that
    already exists.

What is new here is the third kind of move. The router returns runs tagged
`required`, `connector` and `retrace`, and the difference is not cosmetic:

    required   real geometry            -> extrude
    connector  a hop we added to join   -> extrude if legal, else travel
    retrace    an edge crossed a SECOND time by the parity fix
               -> move at ZERO flow. The plastic is already there. Extruding
                  again would silently double the material at that spot, and
                  nothing downstream would tell us.

On a maze layer that last case is 2 moves totalling 1.4 mm out of 4,912 mm.
"""
import numpy as np
from shapely.geometry import LineString

from . import path as P
from . import route as R
from .machine import render_preamble
from .fill.base import fill_boundary

MAX_CONNECT = 3.0


def _e_per_mm(width, layer, machine):
    area = np.pi * (machine.s["filament_diameter"] / 2) ** 2
    return width * layer * machine.s["flow"] / area


def layer_paths(reg, w, wall_loops=3, filler=None, density=0.15, z=0.0,
                layer_id=0, overlap=1.5, anchor=True):
    """Everything this layer must print, as polylines ready for the router.

    `overlap` is in line widths and it is not a free parameter -- it was swept.
    At 1.5 the layer came out in the fewest pieces; at 2.0, where the infill
    lands exactly on the innermost wall's centreline, it is an order of
    magnitude WORSE (88 flow stops against 2) because touching the wall turns
    pairable loose ends into T-junctions that anchoring can no longer pair.
    """
    walls = [r[1] if isinstance(r, tuple) else r
             for r in P.rings_of(reg, w, max_levels=wall_loops)]
    if filler is None:
        return walls, [], []

    inner = reg.buffer(-overlap * w)
    if inner.is_empty:
        return walls, [], []
    fill = filler.fill(inner, density=density, z=z, layer_id=layer_id)
    anchors = []
    if anchor and fill:
        bnd = fill_boundary(inner, w, 0.0)
        if bnd is not None and not bnd.is_empty:
            anchors = R.anchor_ends(fill, bnd)
    return walls, fill, anchors


def emit(mesh, machine, filler=None, preamble=(), width=None, density=0.15,
         wall_loops=3, brim=0, pause_layers=(), overlap=1.5, anchor=True):
    s = machine.s
    layer = s["layer_height"]
    w = width or s["outer_width"]
    epm = _e_per_mm(w, layer, machine)
    zoff = s["z_offset"]
    f_out = int(s["outer_speed"] * 60)
    f_first = int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    retract, hop = s["retract"], s["z_hop"]

    lo, hi = mesh.bounds[0], mesh.bounds[1]
    nlayers = int(np.floor((hi[2] - lo[2]) / layer))
    g = [f"; oneline -- routed continuous toolpath, {nlayers} layers"]
    st = dict(layers=nlayers, runs=0, travels=0, retrace_mm=0.0,
              retrace_moves=0, filament_mm=0.0, extruded_mm=0.0)
    pos = None

    for li in range(nlayers):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(mesh, z - layer * 0.5)
        if reg is None or reg.is_empty:
            continue

        walls, fill, anchors = layer_paths(
            reg, w, wall_loops, filler, density, z, li, overlap, anchor)
        paths = list(walls) + list(fill) + list(anchors)
        if brim and li == 0:
            # brim_rings returns (level, ring) tuples, like rings_of
            paths = [b[1] if isinstance(b, tuple) else b
                     for b in P.brim_rings(reg, w, brim)] + paths
        if not paths:
            continue

        # A connector may only be EXTRUDED if it is short and lies over
        # material that already exists. Without this the router happily draws
        # a straight line across the bore to reach the next component -- 25
        # moves did exactly that, the worst 12.53 mm of bead through open air.
        def legal(a, b, _reg=reg):
            d = float(np.hypot(b[0] - a[0], b[1] - a[1]))
            if d > MAX_CONNECT:
                return False
            if d < 1e-9:
                return True
            return bool(_reg.covers(LineString([a, b])))

        runs, _ = R.walk(paths, start=pos, legal=legal,
                         turn=True, swerve_r=w / 2)
        runs = R.stitch(runs)
        if not runs:
            continue

        feed = f_first if li == 0 else f_out
        if preamble:
            g.extend(render_preamble(preamble, li + 1, nlayers,
                                     z - lo[2], layer))
        else:
            g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                      f"; LAYER_HEIGHT: {layer}"])
        if (li + 1) in pause_layers:
            g.extend([f"; PAUSE -- layer {li + 1}", s["pause_gcode"]])
        g.append(f"G1 Z{z + zoff:.3f}")

        first = runs[0][0][0]
        if pos is None or float(np.hypot(*(np.asarray(first) - pos))) > MAX_CONNECT:
            st["travels"] += 1
            g.extend([f"G1 E-{retract:.3f} F1800",
                      f"G1 Z{z + zoff + hop:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}",
                      f"G1 Z{z + zoff:.3f}",
                      f"G1 E{retract:.3f} F1800"])
        pos = np.asarray(first, float)

        for pts, kind in runs:
            pts = np.asarray(pts, float)
            if len(pts) < 2:
                continue
            role = ("Sparse infill" if kind == "required" and len(pts) < 4
                    else "Outer wall")
            if kind == "travel":
                # too long, or it would cross air: lift and go
                st["travels"] += 1
                g.extend([f"G1 E-{retract:.3f} F1800",
                          f"G1 Z{z + zoff + hop:.3f}",
                          f"G1 X{pts[-1][0]:.3f} Y{pts[-1][1]:.3f} F{f_travel}",
                          f"G1 Z{z + zoff:.3f}",
                          f"G1 E{retract:.3f} F1800"])
                pos = pts[-1]
                continue

            if kind == "retrace":
                # already on the plate: move over it at zero flow
                d = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
                st["retrace_mm"] += d
                st["retrace_moves"] += 1
                g.append("; FEATURE: Custom")
                for x, y in pts[1:]:
                    g.append(f"G1 X{x:.3f} Y{y:.3f} F{f_travel}")
                pos = pts[-1]
                continue

            g.append(f"; FEATURE: {role}")
            g.append(f"; LINE_WIDTH: {w}")
            seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
            carry, cur_f = 0.0, None
            for (x, y), dd in zip(pts[1:], seg):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * epm
                st["filament_mm"] += e
                st["extruded_mm"] += carry
                carry = 0.0
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{feed}" if feed != cur_f else ""))
                cur_f = feed
            pos = pts[-1]
            st["runs"] += 1

    g.append(f"G1 E-{retract:.3f} F1800")
    head = list(machine.header)
    for i, l in enumerate(head):
        if l.startswith("; total layer number:"):
            head[i] = f"; total layer number: {nlayers}"
    return "\n".join(head + g + machine.footer), st
