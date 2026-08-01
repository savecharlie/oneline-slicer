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
    # NO rezero(). It shifts the min corner to the origin, and the support is
    # authored about the axis -- rezeroing one and not the other put them in
    # different frames and stood the support 15 mm to the side of the part it
    # was meant to hold up. Both are built centred on the axis with z=0 at the
    # plate; placement is centre_on_bed's job, and it must move both by the
    # SAME vector.
    return trimesh.creation.revolve(np.array(prof), sections=96)


def frustum(r_bot, r_top, height, sections=28):
    """A truncated cone. NOT a cone.

    A cone tapers to a point, and a point supports nothing: by the time the
    branch is under one bead wide the slicer stops emitting it, so the top few
    millimetres of every column silently vanish and the overhang has nothing
    under it. Real tree supports keep a usable diameter and flare into a contact
    tip. Found by rendering the toolpath in elevation and seeing the support
    stop 3 mm short of the cap.
    """
    prof = np.array([(0.0, 0.0), (r_bot, 0.0), (r_top, height), (0.0, height)])
    return trimesh.creation.revolve(prof, sections=sections)


def support_tree():
    """Six tapered columns under the rim, merged into one pad at the plate."""
    parts = []
    pad_h = 1.6
    parts.append(trimesh.creation.cylinder(radius=SUPPORT_R * 0.62, height=pad_h,
                                           sections=64,
                                           transform=trimesh.transformations
                                           .translation_matrix([0, 0, pad_h / 2])))
    # Solve the flare for the height of the cap underside AT the support radius.
    # Hardcoding it off STEM_TOP left the columns 1.4 mm short of the overhang,
    # because the flare rises as it goes out: r(t)=STEM_R+(CAP_R-STEM_R)*t**0.55,
    # z(t)=STEM_TOP+4.2*t.
    t_at_r = ((SUPPORT_R - STEM_R) / (CAP_R - STEM_R)) ** (1 / 0.55)
    top_z = STEM_TOP + 4.2 * t_at_r - GAP
    for k in range(N_COLUMNS):
        a = 2 * np.pi * k / N_COLUMNS
        top = np.array([SUPPORT_R * np.cos(a), SUPPORT_R * np.sin(a), top_z])
        base = np.array([SUPPORT_R * 0.42 * np.cos(a),
                         SUPPORT_R * 0.42 * np.sin(a), pad_h * 0.5])
        h = float(np.linalg.norm(top - base))
        col = frustum(2.4, 1.3, h)      # 2.6 mm tip -- printable, and it holds
        T = trimesh.geometry.align_vectors([0, 0, 1], (top - base) / h)
        T[:3, 3] = base
        col.apply_transform(T)
        parts.append(col)
    sup = trimesh.util.concatenate(parts)
    # The leaning cones tip below the plate. Anything under z=0 is unprintable,
    # and centre_on_bed rests the PART on zero, not the support -- so clip it.
    sup = sup.slice_plane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1],
                          cap=True)
    return sup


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
