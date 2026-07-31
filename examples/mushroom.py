#!/usr/bin/env python3
"""A test object that genuinely needs supports, plus a support tree for it.

The point of this piece is the topology, not the shape. A mushroom cap is a
full annular overhang -- there is no way to print the underside without holding
it up -- and the support beneath it is deliberately branched: six columns under
the rim, separate high up, merged into one pad at the plate.

That gives the toolpath the thing worth testing:

    high layers  ->  six islands, each a tiny circle, which is the geometry
                     that produces the most start-stops and the worst blobs
    low  layers  ->  one merged island

A tree support IS a tree, and the path chaining is a spanning tree, so the two
should agree without being told to.

Part and support are written as SEPARATE meshes on purpose. They must never
share a line -- one continuous extrusion through both is a weld, not a support.
"""
import numpy as np
import trimesh

CAP_R = 17.0
STEM_R = 3.2
STEM_TOP = 13.0
CAP_TOP = 23.0
SUPPORT_R = 13.0          # where the columns meet the cap underside
GAP = 0.30                # z gap between support top and the overhang
N_COLUMNS = 6


def mushroom():
    """Solid of revolution: straight stem, flared cap, domed top."""
    prof = [(0.0, 0.0), (STEM_R, 0.0), (STEM_R, STEM_TOP)]
    # the flare -- this underside is the overhang
    for t in np.linspace(0, 1, 14)[1:]:
        prof.append((STEM_R + (CAP_R - STEM_R) * t ** 0.55,
                     STEM_TOP + 4.2 * t))
    # domed top back to the axis
    for t in np.linspace(0, 1, 18)[1:]:
        prof.append((CAP_R * np.cos(t * np.pi / 2) ** 0.7,
                     STEM_TOP + 4.2 + (CAP_TOP - STEM_TOP - 4.2)
                     * np.sin(t * np.pi / 2) ** 0.9))
    m = trimesh.creation.revolve(np.array(prof), sections=96)
    m.rezero()
    return m


def support_tree():
    """Six tapered columns under the rim, merged into one pad at the plate."""
    parts = []
    pad_h = 1.6
    parts.append(trimesh.creation.cylinder(radius=SUPPORT_R * 0.62, height=pad_h,
                                           sections=64,
                                           transform=trimesh.transformations
                                           .translation_matrix([0, 0, pad_h / 2])))
    top_z = STEM_TOP + 0.4 - GAP        # stop just under the flare
    for k in range(N_COLUMNS):
        a = 2 * np.pi * k / N_COLUMNS
        top = np.array([SUPPORT_R * np.cos(a), SUPPORT_R * np.sin(a), top_z])
        base = np.array([SUPPORT_R * 0.42 * np.cos(a),
                         SUPPORT_R * 0.42 * np.sin(a), pad_h * 0.5])
        seg = trimesh.creation.cone(radius=2.4, height=1.0, sections=28)
        # build a leaning tapered column by lofting a cone onto the segment
        h = float(np.linalg.norm(top - base))
        col = trimesh.creation.cone(radius=2.4, height=h, sections=28)
        # taper: cone points up, we want thick at the bottom -> that is a cone
        T = trimesh.geometry.align_vectors([0, 0, 1], (top - base) / h)
        T[:3, 3] = base
        col.apply_transform(T)
        parts.append(col)
    return trimesh.util.concatenate(parts)


if __name__ == "__main__":
    import os
    out = os.path.dirname(os.path.abspath(__file__))
    part = mushroom()
    sup = support_tree()
    part.export(os.path.join(out, "mushroom.stl"))
    sup.export(os.path.join(out, "mushroom_support.stl"))
    for name, m in (("part", part), ("support", sup)):
        e = m.extents
        print(f"{name:8} {e[0]:6.2f} x {e[1]:6.2f} x {e[2]:6.2f} mm   "
              f"watertight={m.is_watertight}  vol={m.volume/1000:.2f} cm3")
    print(f"\noverhang: the cap underside, {STEM_R:.1f} -> {CAP_R:.1f} mm radius")
    print(f"support tops at z={STEM_TOP + 0.4 - GAP:.2f}, "
          f"{GAP:.2f} mm under the flare")
