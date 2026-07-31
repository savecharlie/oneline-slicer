"""Turn continuous paths into gcode for a machine we learned from its own output.

Every rule in here was paid for by a failed print. In order:

  * NOTHING is declared before the first layer marker. Re-issuing M83/G21/G90 --
    all of which the header already set -- silently killed extrusion on a Bambu
    A1 while leaving motion perfect, five prints in a row. The header is a
    contract about machine state; re-asserting a term of it is a second,
    unverified claim.
  * The z offset is applied to every Z. Nozzle gap equal to bead height means no
    squish, no bond, and thirty layers drawn in mid-air.
  * The travel goes XY first, THEN Z, and each layer opens with whatever
    scaffolding this machine's own gcode opens a layer with.
  * Layers hand off to each other. A tree walk returns to its root, so the next
    layer can be entered at the vertex nearest where the last one finished and
    climbed into while still extruding -- vase mode's trick, on arbitrary
    geometry. Measured hand-off gap on a real part: median 0.000 mm.
"""
import numpy as np

from . import path as P
from .machine import render_preamble

MAX_CONNECT = 3.0        # beyond this it is not a hand-off, it is a travel
# Full flow. The threads between support islands are NOT meant to break -- the
# whole point is the support coming away as one piece -- and on this test object
# they span up to 13 mm between columns, which is a real bridge, not a gap
# crossing. Thinning them would only make them sag or snap mid-air. They also
# cross-brace the columns, which a tall thin support tree wants anyway.
# (The thin, breakable connector belongs at a part-to-support joint -- which we
# deliberately never make.)
SUPPORT_FLOW = 1.0


def _chain_islands(paths, epm, flow, feed, out):
    """Emit several support islands as ONE run, threaded together.

    Support islands get connected AGGRESSIVELY and the part does not, and the
    asymmetry is the whole design. A tree support is 5-15 tiny circles per layer
    -- one start, one stop and one retraction each, in the worst-behaved
    geometry in the print -- and every surface involved is going in the bin.
    Threading them costs nothing and removes the most blob-prone starts there
    are. It also makes the support come away as ONE object instead of fifteen
    branches picked out with pliers.

    The part is never joined to this. One continuous extrusion through part and
    support is a weld, not a support: it would add an attachment nub per layer
    to a face that a normal support never touches at all, to recover about 1% of
    the remaining travels. Bad trade, so we do not make it.

    Connector threads cross open air on purpose, at reduced flow, so they snap.
    """
    order = [0]
    rest = list(range(1, len(paths)))
    while rest:
        tip = paths[order[-1]][-1]
        k = min(rest, key=lambda j: float(np.hypot(*(paths[j][0] - tip))))
        order.append(k)
        rest.remove(k)
    for n, idx in enumerate(order):
        q = paths[idx]
        if n:
            tip = paths[order[n - 1]][-1]
            d = float(np.hypot(*(q[0] - tip)))
            out.append(f"; support thread {d:.2f} mm at {flow*100:.0f}% flow")
            out.append(f"G1 X{q[0,0]:.3f} Y{q[0,1]:.3f} "
                       f"E{d * epm * flow:.5f} F{feed}")
        seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
        carry = 0.0
        for (x, y), dd in zip(q[1:], seg):
            carry += dd
            if carry * epm < 1e-5:
                continue
            out.append(f"G1 X{x:.3f} Y{y:.3f} E{carry * epm:.5f}")
            carry = 0.0
    return paths[order[-1]][-1]


def _e_per_mm(width, layer, machine):
    area = np.pi * (machine.s["filament_diameter"] / 2) ** 2
    return width * layer * machine.s["flow"] / area


def emit(mesh, machine, preamble=(), width=None, brim=0, pause_layers=(),
         connect=True, support=None, support_flow=SUPPORT_FLOW,
         wall_loops=None, infill_spacing=None):
    s = machine.s
    layer = s["layer_height"]
    w = width or s["outer_width"]
    epm = _e_per_mm(w, layer, machine)
    zoff = s["z_offset"]
    f_out = int(s["outer_speed"] * 60)
    f_in = int(s["inner_speed"] * 60)
    f_first = int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    retract, hop = s["retract"], s["z_hop"]

    lo, hi = mesh.bounds[0], mesh.bounds[1]
    nlayers = int(np.floor((hi[2] - lo[2]) / layer))
    g = [f"; oneline -- continuous toolpath, {nlayers} layers"]
    total_e = 0.0
    npaths = ntravel = nconnect = 0
    nislands = nthreads = 0
    last = None

    for li in range(nlayers):
        z = lo[2] + (li + 1) * layer
        reg = P.layer_region(mesh, z - layer * 0.5)
        if reg is None or reg.is_empty:
            continue
        paths = P.fill(reg, w, brim=brim if li == 0 else 0,
                       start=last if (connect and li > 0) else None,
                       wall_loops=wall_loops, infill_spacing=infill_spacing)
        if not paths:
            continue
        feed = f_first if li == 0 else f_out
        if preamble:
            g += render_preamble(preamble, li + 1, nlayers, z - lo[2], layer)
        else:
            g += ["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"]
        if (li + 1) in pause_layers:
            g += [f"; PAUSE -- layer {li+1}, z {z - lo[2]:.2f}", s["pause_gcode"]]

        for p in paths:
            pts, lev = p if isinstance(p, tuple) else (p, None)
            q = pts
            gap = None if last is None else float(np.hypot(*(q[0] - last)))
            if connect and gap is not None and gap <= MAX_CONNECT:
                d3 = float(np.hypot(gap, layer))
                g.append(f"; hand-off {gap:.2f} mm")
                g.append(f"G1 X{q[0,0]:.3f} Y{q[0,1]:.3f} Z{z + zoff:.3f} "
                         f"E{d3 * epm:.5f} F{feed}")
                nconnect += 1
            else:
                g.append(f"G1 E-{retract:.3f} F1800")
                g.append(f"G1 X{q[0,0]:.3f} Y{q[0,1]:.3f} F{f_travel}")
                g.append(f"G1 Z{z + zoff + hop:.3f}")
                g.append(f"G1 Z{z + zoff:.3f}")
                g.append(f"G1 E{retract:.3f} F1800")
                ntravel += 1

            seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
            if li == 0 or lev is None:
                feeds = np.full(len(q) - 1, feed)
            else:
                feeds = np.where(lev[1:] >= 1, f_in, f_out)
            cur_f, carry = None, 0.0
            for (x, y), d, fr in zip(q[1:], seg, feeds):
                carry += d
                if carry * epm < 1e-5:
                    continue
                e = carry * epm
                carry = 0.0
                total_e += e
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{int(fr)}" if fr != cur_f else ""))
                cur_f = fr
            npaths += 1
            last = q[-1]

        # --- supports: their own single threaded run, never joined to the part
        if support is not None:
            sreg = P.layer_region(support, z - layer * 0.5)
            if sreg is not None and not sreg.is_empty:
                sp = [pp[0] if isinstance(pp, tuple) else pp
                      for pp in P.fill(sreg, w)]
                if sp:
                    g.append(f"G1 E-{retract:.3f} F1800")
                    g.append(f"G1 X{sp[0][0,0]:.3f} Y{sp[0][0,1]:.3f} "
                             f"F{f_travel}")
                    g.append(f"G1 Z{z + zoff + hop:.3f}")
                    g.append(f"G1 Z{z + zoff:.3f}")
                    g.append(f"G1 E{retract:.3f} F1800")
                    g.append("; SUPPORT")
                    g.append(f"G1 F{feed}")
                    ntravel += 1
                    nislands += len(sp)
                    nthreads += max(0, len(sp) - 1)
                    _chain_islands(sp, epm, support_flow, feed, g)

    g.append(f"G1 E-{retract:.3f} F1800")
    out = "\n".join(machine.header + g + machine.footer)
    return out, {"layers": nlayers, "paths": npaths, "travels": ntravel,
                 "handoffs": nconnect, "filament_mm": total_e,
                 "support_islands": nislands, "support_threads": nthreads}


def centre_on_bed(mesh, x=128.0, y=128.0, also=()):
    """Move the mesh to (x, y) resting on z=0, and shift `also` IDENTICALLY.

    The support has to move with the part, not be centred on its own -- they
    are different shapes and centring each would slide them apart.
    """
    lo, hi = mesh.bounds
    ctr = (lo + hi) / 2
    t = [x - ctr[0], y - ctr[1], -lo[2]]
    mesh.apply_translation(t)
    for m in also:
        m.apply_translation(t)
    return mesh
