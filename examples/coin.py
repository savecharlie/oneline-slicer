#!/usr/bin/env python3
"""The coupon becomes a coin: octagon down one side, circle down the other.

Ivy: *"i wanted half octagon left right not faces. so we can judge walls"* --
and, off the printed part, *"Walls are shitty btw"*.

The first version split octagon and circle between the two FACES, so the two
wall types never existed at the same height and could not be compared: you saw
a taper, not two walls. This is a straight prism whose OUTLINE is half octagon
(left, -x) and half circle (right, +x). Every layer has both, side by side, at
the same z, printed by the same bead seconds apart -- so a difference between
them is a difference in how we handle straight walls versus curved ones, and
nothing else.

That makes it a wall coupon rather than a skin coupon:

    left  -- four flats and three corners. Mitre offsets, sharp direction
             changes, and the seam behaviour on a straight run.
    right -- a semicircle. Faceting, simplification error, and whether the
             tolerance we emit at is visible on a curve. It is: the wall was
             being run through Douglas-Peucker at 0.05 mm along with everything
             else, which lays 50-micron flats on exactly this half.

Both faces are still flat and still get the skin, and the bore is still there
to keep the layer genuinely two pieces.
"""
import pathlib
import sys
# the repo directory is still named `oneline`; an absolute path to
# `projects/cursive` was hard-coded here and no example could run.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import trimesh
from shapely.geometry import Polygon

from cursive import machine, emit_route          # noqa: E402
from cursive.emit import centre_on_bed           # noqa: E402
from cursive.fill.adaptive import FillAdaptive   # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
OUT = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.gcode"
STL = "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl"

ACROSS_FLATS = 40.0        # octagon face, and the circle's diameter
HEIGHT = 5.0
BORE = 10.0
SIDES = 8
NTHETA = SIDES * 24        # multiple of 8: every flat and corner lands exactly


def _half_outline(r_in, n=SIDES, nseg=192):
    """Octagon on the -x side, circle on the +x side, one closed ring.

    Both halves are generated at the same radius about the same centre, so they
    meet exactly on the y axis and the part is symmetric about it -- any
    difference between the two walls on a print is ours, not the model's.
    """
    step = 2.0 * np.pi / n
    pts = []
    # right half: semicircle, +x, from -90 to +90 degrees
    for t in np.linspace(-np.pi / 2, np.pi / 2, nseg // 2 + 1):
        pts.append((r_in * np.cos(t), r_in * np.sin(t)))
    # left half: octagon, +90 to +270 degrees, with its true corners
    for t in np.linspace(np.pi / 2, 3 * np.pi / 2, nseg // 2 + 1)[1:-1]:
        r = r_in / np.cos(t - step * np.round(t / step))
        pts.append((r * np.cos(t), r * np.sin(t)))
    return np.asarray(pts, float)


def build():
    r_in = ACROSS_FLATS / 2.0
    bore = BORE / 2.0
    ring = _half_outline(r_in)
    th = np.linspace(0.0, 2.0 * np.pi, len(ring), endpoint=False)
    inner = np.column_stack([bore * np.cos(th), bore * np.sin(th)])

    poly = Polygon(ring, [inner])
    if not poly.is_valid:
        poly = poly.buffer(0)
    m = trimesh.creation.extrude_polygon(poly, HEIGHT)
    m.merge_vertices()
    m.fix_normals()
    return m


def main():
    m = build()
    print(f"coin: {m.extents.round(2)} mm, watertight={m.is_watertight}, "
          f"volume={m.volume / 1000:.2f} cm3, faces={len(m.faces)}")
    if not m.is_watertight:
        raise SystemExit("mesh is not watertight -- fix the mesh, do not slice it")
    m.export(STL)

    M = machine.learn(REF)
    centre_on_bed(m)
    f = FillAdaptive.for_mesh(m, M.s["outer_width"], 0.15)
    gc, st = emit_route.emit(m, M, filler=f, density=0.15, wall_loops=3,
                             brim=0, skirt=2)
    open(OUT, "w").write(gc)
    for k, v in st.items():
        print(f"  {k:15s} {v if not isinstance(v, float) else round(v, 1)}")
    print(f"\nwrote {OUT}\n      {STL}")


if __name__ == "__main__":
    main()
