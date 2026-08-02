#!/usr/bin/env python3
"""Do they stack? Measured, not asserted.

Stacks a mixed column of the four chips at exactly one thickness of pitch and
checks the three things that could go wrong:

    interference   does any chip's rim bulge into the one above it? The widest
                   point of a chip is its equator (39.000), and its FACE is
                   narrower (38.000) because of the chamfer -- so each chip
                   sticks out 0.5 mm past its own contact face. That is fine
                   as long as neighbours never actually overlap, which is a
                   boolean question, not an opinion.
    contact        how much flat area actually touches. Face-to-face over the
                   whole chamfer-inset profile minus the holes.
    rocking        a stack rocks if the contact is not planar. Both faces are
                   single planes, so the test is whether every vertex of each
                   face lies at exactly one z.
"""
import itertools
import pathlib

import numpy as np
import trimesh
from shapely.geometry import Polygon

OUT = pathlib.Path("/home/ivy/Desktop/stargate/3D_Models/poker_chips")
THICK = 3.3


def load(n):
    return trimesh.load(OUT / f"chip_{n}hole.stl", process=True)


def face_planarity(mesh):
    """Max spread in z of the vertices sitting on each flat face."""
    z = mesh.vertices[:, 2]
    lo, hi = z.min(), z.max()
    bot = z[z < lo + 1e-6]
    top = z[z > hi - 1e-6]
    return float(np.ptp(bot)), float(np.ptp(top)), len(bot), len(top)


def face_polygon(mesh, z):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    planar, _ = sec.to_2D()
    return planar.polygons_full[0]


def main():
    order = [1, 2, 3, 5]
    meshes = {n: load(n) for n in order}

    print("flat faces (a stack rocks if these are not single planes)")
    for n in order:
        b, t, nb, nt = face_planarity(meshes[n])
        print(f"  chip_{n}hole   bottom spread {b:.3e} mm over {nb} verts   "
              f"top spread {t:.3e} mm over {nt} verts")

    print()
    print("widest point vs contact face")
    for n in order[:1]:
        m = meshes[n]
        r_eq = np.hypot(*face_polygon(m, THICK / 2).exterior.coords.xy).max()
        r_face = np.hypot(*face_polygon(m, 1e-4).exterior.coords.xy).max()
        print(f"  equator ø {2*r_eq:.3f}   face ø {2*r_face:.3f}   "
              f"the rim stands {r_eq - r_face:.3f} mm proud of its own face")

    # --- interference: every ordered pair, stacked at one thickness
    print()
    print("interference, every ordered pair at a 3.300 mm pitch")
    worst = 0.0
    for a, b in itertools.permutations(order, 2):
        lower = meshes[a]
        upper = meshes[b].copy()
        upper.apply_translation([0, 0, THICK])
        inter = lower.intersection(upper)
        v = float(inter.volume) if inter is not None and len(inter.faces) else 0.0
        worst = max(worst, abs(v))
    print(f"  worst overlap volume over 12 pairs: {worst:.6f} mm^3")

    # --- contact area: the two faces that meet
    print()
    print("contact area where two chips meet")
    for a, b in [(1, 1), (5, 5), (1, 5), (5, 1)]:
        top_of_lower = face_polygon(meshes[a], THICK - 1e-4)
        bot_of_upper = face_polygon(meshes[b], 1e-4)
        shared = top_of_lower.intersection(bot_of_upper)
        print(f"  chip_{b}hole on chip_{a}hole   {shared.area:>8.1f} mm^2   "
              f"({100*shared.area/Polygon(top_of_lower.exterior).area:.1f}% "
              f"of the face disc)")

    # --- a real column
    print()
    col = []
    for i, n in enumerate([1, 2, 3, 5, 5, 3, 2, 1]):
        m = meshes[n].copy()
        m.apply_translation([0, 0, i * THICK])
        col.append(m)
    stack = trimesh.util.concatenate(col)
    lo, hi = stack.bounds
    print(f"a column of 8 (1,2,3,5,5,3,2,1): height {hi[2]-lo[2]:.3f} mm, "
          f"nominal {8*THICK:.3f} mm")
    print(f"  footprint {hi[0]-lo[0]:.3f} x {hi[1]-lo[1]:.3f} mm  "
          f"(never wider than one chip)")


if __name__ == "__main__":
    main()
