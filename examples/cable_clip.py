#!/usr/bin/env python3
"""A cable clip that is also the test coupon.

Ivy: *"we should make the coupon be something useful somehow."* Fair -- we have
printed four slabs tonight and thrown them all in a pile.

So: a screw-down cable clip. It holds a cord against a wall or a bench edge,
and it happens to exercise every part of the pipeline at once:

    the base plate          walls, sparse infill, top skin
    two countersunk holes   INTERNAL bridges over the cone, and holes that
                            split a layer into separate pieces
    the arch over the channel
                            an EXTERNAL bridge, ~14 mm of it, in plain sight --
                            the one defect you can judge with your eyes
    the whole thing         no supports needed, so it stays printable until
                            Phase 4 lands

The arch is the point. Internal bridges are buried and can only be measured;
this one you can look at. If the bridge angle detection and the 110% bridge
flow are doing their job, the underside of that arch is flat. If they are not,
it droops and everyone can see it.

No brim -- a two-loop skirt runs into the part instead, and plucks off.
"""
import pathlib
import sys

import numpy as np
import trimesh

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
# the repo directory is still named `oneline`; an absolute path to
# `projects/cursive` was hard-coded here and no example could run.
from cursive import machine, emit_route          # noqa: E402
from cursive.emit import centre_on_bed           # noqa: E402
from cursive.fill.adaptive import FillAdaptive   # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
OUT = "/home/ivy/Desktop/stargate/3D_Models/oneline_coupon/cable_clip_v1.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/oneline_coupon/cable_clip.stl"

L, W, BASE = 46.0, 26.0, 4.0        # base plate
CH_W, CH_H = 14.0, 9.0              # cable channel: span and headroom
ARCH = 3.0                          # thickness of the bridge over the channel
SCREW, HEAD = 4.4, 8.4              # M4 clearance and countersink head
BOSS = 13.0                         # width of the screw pads


def build():
    parts = []

    # the two screw pads, one at each end
    for sx in (-1, 1):
        pad = trimesh.creation.box((BOSS, W, BASE))
        pad.apply_translation([sx * (L / 2 - BOSS / 2), 0, BASE / 2])
        parts.append(pad)

    # the arch: two legs and a flat lintel over the cable channel
    leg_w = (L - 2 * BOSS - CH_W) / 2 + 0.01
    for sx in (-1, 1):
        leg = trimesh.creation.box((leg_w, W, BASE + CH_H))
        leg.apply_translation([sx * (CH_W / 2 + leg_w / 2), 0,
                               (BASE + CH_H) / 2])
        parts.append(leg)
    lintel = trimesh.creation.box((CH_W + 2 * leg_w, W, ARCH))
    lintel.apply_translation([0, 0, BASE + CH_H + ARCH / 2])
    parts.append(lintel)

    body = trimesh.boolean.union(parts)

    # countersunk screw holes through the pads
    cuts = []
    for sx in (-1, 1):
        x = sx * (L / 2 - BOSS / 2)
        shaft = trimesh.creation.cylinder(radius=SCREW / 2, height=BASE * 4,
                                          sections=64)
        shaft.apply_translation([x, 0, BASE / 2])
        cuts.append(shaft)
        # cone opening upward: its ceiling is what the layers above must bridge
        cone = trimesh.creation.cone(radius=HEAD / 2, height=HEAD / 2 - 0.2,
                                     sections=64)
        cone.apply_transform(trimesh.transformations.rotation_matrix(
            np.pi, [1, 0, 0]))
        cone.apply_translation([x, 0, BASE])
        cuts.append(cone)
    return trimesh.boolean.difference([body] + cuts)


def main():
    m = build()
    print(f"cable clip: {np.round(m.bounds[1] - m.bounds[0], 2)} mm, "
          f"watertight={m.is_watertight}, volume={m.volume / 1000:.2f} cm3")
    m.export(STL)
    M = machine.learn(REF)
    centre_on_bed(m)
    f = FillAdaptive.for_mesh(m, M.s["outer_width"], 0.15)
    gc, st = emit_route.emit(m, M, filler=f, density=0.15, wall_loops=3,
                             brim=0, skirt=2)
    open(OUT, "w").write(gc)
    for k, v in st.items():
        print(f"  {k:15s} {v if not isinstance(v, float) else round(v, 1)}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
