#!/usr/bin/env python3
"""The coupon becomes a coin: octagon on one face, circle on the other.

Ivy: *"make it into a coin. One side octagonal the other circular with a hole
in the middle and smooth faces."*

It is a better coupon than the slab was, and not only because it is nicer to
hold. The slab is a prism -- every layer identical -- so `classify`, which
derives surface kinds by differencing neighbouring layers, had almost nothing
to chew on and the only interesting regions came from dimensional compensation.
This part **changes cross-section on every single layer**: the octagon's
corners reach 21.65 mm where the circle reaches 20, so going up, the profile
retreats at the corners and stands still at the flats. That manufactures a thin
top-surface ribbon at each of the eight corners, on every layer, tapering to
nothing at the flats -- the exact geometry that broke the skin (a sliver
`classify` called a surface, a ribbon too thin for `rings_of`) and the exact
geometry `beading` and the centreline bead now exist for.

    octagon at the BOTTOM, circle at the TOP, deliberately. The profile then
    only ever shrinks going up, so no facet overhangs anything, and cursive
    has no supports.

The side is a ruled surface -- straight lines from each octagon vertex to the
circle point at the same angle -- so two rings describe it exactly and there is
no faceting in z to slice through.

Smooth faces are the whole point of the test: both caps are flat, both get the
diagonal cursive skin, and the top one gets a single wall around it.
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


def _octagon_r(theta, r_in):
    """Radius of a regular octagon at angle `theta`, inradius `r_in`.

    The radial function of a regular n-gon: measure the angle to the nearest
    flat's normal and divide by its cosine. At a flat's centre that is r_in; at
    a corner, r_in/cos(pi/8) = 1.0824 r_in.
    """
    step = 2.0 * np.pi / SIDES
    return r_in / np.cos(theta - step * np.round(theta / step))


def build():
    r_in = ACROSS_FLATS / 2.0
    th = np.linspace(0.0, 2.0 * np.pi, NTHETA, endpoint=False)
    r_bot = _octagon_r(th, r_in)                  # octagon
    r_top = np.full_like(th, r_in)                # circle
    bore = BORE / 2.0

    def ring(r, z):
        return np.column_stack([r * np.cos(th), r * np.sin(th),
                                np.full_like(th, z)])

    bot, top = ring(r_bot, 0.0), ring(r_top, HEIGHT)
    bore_b, bore_t = ring(np.full_like(th, bore), 0.0), ring(np.full_like(th, bore), HEIGHT)

    V = [bot, top, bore_b, bore_t]
    off = np.cumsum([0] + [len(v) for v in V])
    B, T, IB, IT = (np.arange(len(th)) + o for o in off[:4])
    F = []

    def tube(a, b, flip=False):
        """Quads between two same-length closed rings, as triangles."""
        n = len(a)
        for i in range(n):
            j = (i + 1) % n
            q = [(a[i], b[i], b[j]), (a[i], b[j], a[j])]
            F.extend([t[::-1] for t in q] if flip else q)

    tube(B, T)                    # outer wall, octagon -> circle (ruled)
    tube(IB, IT, flip=True)       # the bore, inward-facing

    # caps, triangulated as annuli so no boolean is needed anywhere
    for zring, bring, z, up in ((B, IB, 0.0, False), (T, IT, HEIGHT, True)):
        outer = np.column_stack([np.cos(th), np.sin(th)]) * (
            (r_bot if z == 0.0 else r_top)[:, None])
        poly = Polygon(outer, [np.column_stack([np.cos(th), np.sin(th)]) * bore])
        # no engine pinned: `triangle` is not installed here (and is not
        # FSF-approved anyway), `manifold` is. Let trimesh take the first one
        # it finds rather than hard-code a dependency this box does not have.
        vv, ff = trimesh.creation.triangulate_polygon(poly)
        base = off[-1] + sum(len(x) for x in V[4:])
        V.append(np.column_stack([vv, np.full(len(vv), z)]))
        ff = np.asarray(ff) + base
        F.extend(ff if up else [f[::-1] for f in ff])

    mesh = trimesh.Trimesh(vertices=np.vstack(V), faces=np.asarray(F),
                           process=True)
    mesh.merge_vertices()
    mesh.fix_normals()
    return mesh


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
