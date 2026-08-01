#!/usr/bin/env python3
"""Coupon for the routed pipeline: walls + adaptive cubic + anchors, one bead.

Deliberately open-topped. Everything the router does that is new happens where
you cannot normally see it, so this leaves the lattice exposed: the adaptive
cells, the anchor arcs hugging the inside of the wall, and whether the bead
really is continuous where infill meets perimeter.

The bore is there on purpose. A hole makes the layer genuinely two pieces, and
a bridge between two pieces must be crossed twice -- so the bore is where the
only zero-flow moves in the whole coupon should appear, and nowhere else.

No brim: they work and this part does not need one. Instead a two-loop SKIRT
that runs straight into the part through a single line-wide lead-in -- so the
nozzle is primed and the flow steady before the first wall, with no retraction
in between, and the skirt plucks off at the one point it touches.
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
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/routed_coupon_v1.gcode"
W, D, H, BORE = 44.0, 30.0, 5.0, 11.0


def build():
    slab = trimesh.creation.box((W, D, H))
    bore = trimesh.creation.cylinder(radius=BORE / 2, height=H * 3, sections=96)
    return trimesh.boolean.difference([slab, bore])


def main():
    m = build()
    M = machine.learn(REF)
    centre_on_bed(m)
    print(M)
    f = FillAdaptive.for_mesh(m, M.s["outer_width"], 0.15)
    gc, st = emit_route.emit(m, M, filler=f, density=0.15, wall_loops=3,
                             brim=0, skirt=2)
    open(OUT, "w").write(gc)
    for k, v in st.items():
        print(f"  {k:15s} {v if not isinstance(v, float) else round(v, 1)}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
