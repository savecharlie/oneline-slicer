"""Turn continuous paths into gcode for a machine learned from its own output.

Every rule here was paid for by a failed print, or by a measurement that
contradicted something I had already claimed:

  * NOTHING is declared before the first layer marker. Re-issuing M83/G21/G90 --
    all already set by the header -- silently killed extrusion on a Bambu A1
    while leaving motion perfect, five prints running.
  * The z offset is applied to every Z. A nozzle gap equal to the bead height is
    no squish, no bond, and thirty layers drawn in mid-air.
  * Every path carries a role tag. They used to be emitted only in the travel
    branch, so once layers began handing off, layers 2..n had no role at all and
    a viewer rendered nothing above the first.
  * NOTHING EXTRUDES unless the segment is short AND lies over material that
    already exists. Without that test, connectors ran up to 30.8 mm straight
    through the model and across open air, and "one continuous line" was an
    artifact of never checking.
  * LEAPFROG: alternate whether the part or the support goes first, so a layer
    ends on whatever the next layer starts on. The layer change then costs
    nothing and one travel per layer remains instead of two -- and the part is
    never welded to its support to achieve it.
"""
import numpy as np

from . import path as P
from .machine import render_preamble

MAX_CONNECT = 3.0        # past this it is not a hand-off, it is a travel


def _e_per_mm(width, layer, machine):
    """Filament consumed per mm of path.

    The cross-section of an extruded bead is NOT width x height. It is a
    rectangle with a semicircular cap at each side, because the plastic is
    squashed round rather than square. `Flow::mm3_per_mm`:

        mm3_per_mm = h * (w - h * (1 - pi/4))

    We used w * h, which over-extrudes by h*(1-pi/4)/w -- **14% at 0.42 x 0.28,
    on every line of every part printed so far, including the disc.** Found by
    working backwards from an Orca slice of the same coupon: their top surface
    came out to an effective 0.362 mm width where their profile says 0.42, and
    0.362/0.42 = 0.86 is exactly this correction. Ivy said a normal slice would
    look fine and it was worth finding out why; this is why.
    """
    area = np.pi * (machine.s["filament_diameter"] / 2) ** 2
    mm3 = layer * (width - layer * (1.0 - 0.25 * np.pi))
    return max(mm3, 1e-9) * machine.s["flow"] / area


def _legal(a, b, region, limit):
    """May we EXTRUDE from a to b? Only if short AND over existing material."""
    from shapely.geometry import LineString
    if a is None or region is None:
        return False, 0.0
    d = float(np.hypot(*(np.asarray(b) - np.asarray(a))))
    if d > limit:
        return False, d
    if d < 1e-6:
        return True, d
    return bool(region.covers(LineString([a, b]))), d


def emit(mesh, machine, preamble=(), width=None, brim=0, pause_layers=(),
         connect=True, support=None, support_layers=None, support_flow=1.0,
         wall_loops=None, infill_spacing=None):
    s = machine.s
    layer = s["layer_height"]
    w = width or s["outer_width"]
    epm = _e_per_mm(w, layer, machine)
    zoff = s["z_offset"]
    f_out, f_in = int(s["outer_speed"] * 60), int(s["inner_speed"] * 60)
    f_first, f_travel = int(s["first_speed"] * 60), int(s["travel_speed"] * 60)
    retract, hop = s["retract"], s["z_hop"]

    lo, hi = mesh.bounds[0], mesh.bounds[1]
    nlayers = int(np.floor((hi[2] - lo[2]) / layer))
    g = [f"; cursive -- continuous toolpath, {nlayers} layers"]
    st = dict(layers=nlayers, paths=0, travels=0, handoffs=0,
              support_islands=0, filament_mm=0.0)
    state = {"pos": None}
    prev_reg = prev_sreg = None

    for li in range(nlayers):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(mesh, z - layer * 0.5)
        sreg = None
        if support_layers is not None:
            sreg = support_layers[li] if li < len(support_layers) else None
        elif support is not None:
            sreg = P.layer_region(support, z - layer * 0.5)
        empty_p = reg is None or reg.is_empty
        empty_s = sreg is None or sreg.is_empty
        if empty_p and empty_s:
            prev_reg, prev_sreg = reg, sreg
            continue

        feed = f_first if li == 0 else f_out
        if preamble:
            g.extend(render_preamble(preamble, li + 1, nlayers, z - lo[2], layer))
        else:
            g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                      f"; LAYER_HEIGHT: {layer}"])
        if (li + 1) in pause_layers:
            g.extend([f"; PAUSE -- layer {li + 1}", s["pause_gcode"]])
        g.append(f"G1 Z{z + zoff:.3f}")

        def travel_to(pt):
            st["travels"] += 1
            return [f"G1 E-{retract:.3f} F1800",
                    f"G1 Z{z + zoff + hop:.3f}",
                    f"G1 X{pt[0]:.3f} Y{pt[1]:.3f} F{f_travel}",
                    f"G1 Z{z + zoff:.3f}",
                    f"G1 E{retract:.3f} F1800"]

        def under(a, b):
            if a is None or b is None or a.is_empty or b.is_empty:
                return None
            u = a.intersection(b)
            return None if u.is_empty else u

        def run(q, role, lev, below):
            ok, d = (_legal(state["pos"], q[0], below, MAX_CONNECT)
                     if connect else (False, 0.0))
            if ok:
                g.append(f"; hand-off {d:.2f} mm")
                g.append(f"G1 X{q[0, 0]:.3f} Y{q[0, 1]:.3f} "
                         f"E{max(d, 0.001) * epm:.5f} F{feed}")
                st["handoffs"] += 1
            else:
                g.extend(travel_to(q[0]))
            g.append(f"; FEATURE: {role}")
            g.append(f"; LINE_WIDTH: {w}")
            seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
            if lev is None or li == 0:
                feeds = np.full(len(q) - 1, feed)
            else:
                feeds = np.where(lev[1:] >= 1, f_in, f_out)
            cur_f, carry = None, 0.0
            for (x, y), dd, fr in zip(q[1:], seg, feeds):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * epm
                carry = 0.0
                st["filament_mm"] += e
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{int(fr)}" if fr != cur_f else ""))
                cur_f = fr
            state["pos"] = q[-1]

        paths = []
        if not empty_p:
            paths = P.fill(reg, w, brim=brim if li == 0 else 0,
                           start=state["pos"], wall_loops=wall_loops,
                           infill_spacing=infill_spacing)
        sp = []
        if not empty_s:
            sp = [pp[0] if isinstance(pp, tuple) else pp
                  for pp in P.fill(sreg, w)]

        def do_part():
            below = under(prev_reg, reg)
            for p in paths:
                pts, lev = p if isinstance(p, tuple) else (p, None)
                run(pts, "Outer wall", lev, below)
                st["paths"] += 1

        def do_support():
            if not sp:
                return
            below = under(prev_sreg, sreg)
            order = list(sp)
            if state["pos"] is not None:
                k = min(range(len(order)),
                        key=lambda j: float(np.hypot(*(order[j][0]
                                                      - state["pos"]))))
                order = [order[k]] + [order[j] for j in range(len(order))
                                      if j != k]
            for q in order:
                run(q, "Support", None, below)
                st["support_islands"] += 1

        # LEAPFROG: end each layer on whatever the next one begins with.
        if li % 2 == 0:
            do_part()
            do_support()
        else:
            do_support()
            do_part()

        prev_reg, prev_sreg = reg, sreg

    g.append(f"G1 E-{retract:.3f} F1800")
    head = list(machine.header)
    for i, l in enumerate(head):
        if l.startswith("; total layer number:"):
            head[i] = f"; total layer number: {nlayers}"
    return "\n".join(head + g + machine.footer), st


def centre_on_bed(mesh, x=128.0, y=128.0, also=()):
    """Move the mesh to (x, y) resting on z=0, shifting `also` IDENTICALLY."""
    lo, hi = mesh.bounds
    ctr = (lo + hi) / 2
    t = [x - ctr[0], y - ctr[1], -lo[2]]
    mesh.apply_translation(t)
    for m in also:
        m.apply_translation(t)
    return mesh
