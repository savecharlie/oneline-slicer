#!/usr/bin/env python3
"""What speed does the nozzle ACTUALLY reach? Arcs executed as arcs.

    python3 examples/plan_velocity.py out.gcode [layer]

Ivy, watching the machine instead of the numbers: *"I'm watching the bead get
squish stretch over and over again"*, then *"the squish stretch IS the scale"*.
E is linear in DISTANCE, so wherever the carriage cannot hold its commanded
speed the volumetric rate falls while melt pressure does not -- over-extrude,
squish -- and on the way back up, stretch. So the quantity that matters is the
velocity the planner can actually achieve, not the one in the F word.

**THE INSTRUMENT LIE THIS EXISTS TO AVOID.** The first version flattened every
G2/G3 into 0.05 mm chords and ran a junction-deviation planner over them. It
reported a 25% ripple and a nozzle pinned at 11.2 mm/s. That was an artefact of
the flattening. The printer does not chop arcs into chords -- it executes G2/G3
natively and holds speed through them, limited only by centripetal
acceleration. Chopping them and then punishing the pieces for being short
measures the chopper, not the file.

The tell was that the answer came back EXACTLY 11.2 mm/s for three very
different simplification tolerances. A number that will not move when its input
moves a lot is measuring something other than its input.

So here an arc is ONE move with a curvature limit `v <= sqrt(a*R)`, and only
real corners get the junction-deviation limit. Reported length-weighted,
because a 4 mm move matters more than a 0.05 mm one.
"""
import math
import re
import sys

import numpy as np

ACCEL = 2500.0      # mm/s^2, first-layer class
JD = 0.08           # junction deviation, mm


def moves(path, want=0):
    """[(tangent_in, tangent_out, length, v_cmd, radius or None)]."""
    x = y = None
    layer = -1
    f = 1500.0
    out = []
    for s in open(path):
        s = s.strip()
        if s.startswith("; CHANGE_LAYER"):
            layer += 1
        if not s.startswith(("G0", "G1", "G2", "G3")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        if "F" in d:
            f = float(d["F"])
        nx = float(d["X"]) if "X" in d else x
        ny = float(d["Y"]) if "Y" in d else y
        if ("E" in d and float(d["E"]) > 0 and None not in (x, y, nx, ny)
                and layer == want):
            if s.startswith(("G2", "G3")):
                i, j = float(d.get("I", 0.0)), float(d.get("J", 0.0))
                r = math.hypot(i, j)
                cx, cy = x + i, y + j
                a0 = math.atan2(y - cy, x - cx)
                a1 = math.atan2(ny - cy, nx - cx)
                da = a1 - a0
                if s.startswith("G2"):
                    while da > 0:
                        da -= 2 * math.pi
                else:
                    while da < 0:
                        da += 2 * math.pi
                sgn = 1.0 if da > 0 else -1.0
                t0 = (-sgn * math.sin(a0), sgn * math.cos(a0))
                t1 = (-sgn * math.sin(a1), sgn * math.cos(a1))
                out.append((t0, t1, abs(da) * r, f / 60.0, r))
            else:
                dx, dy = nx - x, ny - y
                L = math.hypot(dx, dy)
                t = (dx / L, dy / L) if L > 1e-12 else (0.0, 0.0)
                out.append((t, t, L, f / 60.0, None))
        if nx is not None:
            x = nx
        if ny is not None:
            y = ny
    return out


def plan(mv, accel=ACCEL, jd=JD):
    n = len(mv)
    L = np.array([m[2] for m in mv])
    V = np.array([m[3] for m in mv])
    for i, m in enumerate(mv):
        if m[4]:                                   # curvature limit on an arc
            V[i] = min(V[i], math.sqrt(accel * m[4]))
    jv = np.zeros(n + 1)
    for i in range(1, n):
        ti, to = mv[i - 1][1], mv[i][0]
        c = max(-1.0, min(1.0, ti[0] * to[0] + ti[1] * to[1]))
        th = math.acos(c)
        if th < 1e-4:
            jv[i] = min(V[i - 1], V[i])
            continue
        sh = math.sin(th / 2)
        R = jd * sh / max(1e-9, 1 - sh)
        jv[i] = min(V[i - 1], V[i], math.sqrt(accel * R))
    for i in range(n):
        jv[i + 1] = min(jv[i + 1], math.sqrt(jv[i] ** 2 + 2 * accel * L[i]), V[i])
    for i in range(n - 1, -1, -1):
        jv[i] = min(jv[i], math.sqrt(jv[i + 1] ** 2 + 2 * accel * L[i]))
    peak = np.array([min(V[i], math.sqrt((jv[i] ** 2 + jv[i + 1] ** 2) / 2
                                         + accel * L[i])) for i in range(n)])
    return L, V, peak


def report(path, layer=0):
    mv = moves(path, layer)
    if len(mv) < 20:
        print(f"{path.split('/')[-1]}: no data on layer {layer}")
        return
    L, V, peak = plan(mv)
    m = L > 1e-9
    w = L[m]
    pk, vc = peak[m], V[m]

    def wq(a, q):
        o = np.argsort(a)
        cw = np.cumsum(w[o]) / w.sum()
        return a[o][min(np.searchsorted(cw, q), len(a) - 1)]

    narc = sum(1 for x in mv if x[4])
    arclen = sum(x[2] for x in mv if x[4])
    slow = w[pk < 0.9 * vc].sum() / w.sum()
    rip = wq(pk, .95) - wq(pk, .05)
    print(f"{path.split('/')[-1]}  layer {layer}")
    print(f"   {m.sum()} moves, {narc} arcs = {100 * arclen / L.sum():.0f}% of length, "
          f"median segment {np.median(L[m]):.3f} mm")
    print(f"   commanded {np.median(vc):.1f} mm/s   ACHIEVED "
          f"p5 {wq(pk, .05):.1f}  med {wq(pk, .5):.1f}  p95 {wq(pk, .95):.1f}")
    print(f"   {100 * slow:.1f}% of the LENGTH laid below 90% of commanded"
          f"   ripple {rip:.1f} mm/s = {100 * rip / max(np.median(vc), 1e-9):.0f}%\n")


if __name__ == "__main__":
    report(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0)
