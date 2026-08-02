#!/usr/bin/env python3
"""Poker chips whose VALUE is the number of holes through them.

Ivy's idea, and the reason it is the right coupon: you count the holes with a
finger. No inlay, no second colour, no printed pip to read -- the denomination
survives bad light, a dark table, and not being able to see the chip at all.

It was ALSO meant to be Cursive's difficulty ladder, on this argument: every
hole is another boundary; a nest of concentric wall rings can only be ENTERED
once, since going in and back out has to cross the rings you came through; so
each hole's walls must be an END of the stroke and a stroke has two ends. On
that reasoning 1 was solved, 2 was the case that broke everything overnight,
and 3 and 5 were supposed to FAIL, needing a leapfrog -- layer n takes holes
A and B, layer n+1 takes B and C.

**All four came out at 100.0% continuity with one pen-lift for the whole part.**
The ladder has no rungs, and the reasoning above was already obsolete when this
file was written. `282a26b` (read Connected Fermat Spirals) settles it: a
connected region OF ANY GENUS can be filled by one curve. Genus is hole count.
Then `b214eb6` threw out hand-assembled ring nests for a solver -- "my
hand-reasoning kept losing to the measurements" -- and `71a6940`/`b1890dd` let
a snake find the whole layer, walls included, by search. There are no rings to
enter once, so there is no parity to repair.

Keep the set anyway. It is still the right coupon, and the number that DOES
move with hole count is coverage: 97.10 / 95.95 / 95.60 / 94.84% on a mid
layer, 34.0 -> 54.4 mm^2 of void, because more boundaries mean more corners a
0.589 mm bead cannot reach. That is the open problem now, not the bead
stopping. See the poker_chips README for the full measurement.

The rim is FLUTED rather than notched -- r(theta) = R0 + A*cos(24*theta), 0.7 mm
peak to valley. Two reasons, one for the hand and one for the slicer. The hand
gets a rim it can grip and riffle. The slicer gets 24 curvature reversals per
layer on an EXACT wall, which is the defect the coin already exposed: the outer
wall was going through Douglas-Peucker at 0.05 mm and laying 50-micron flats on
the curved half. A flute is that test with nowhere to hide, and it adds no new
boundary -- the outer ring is still one closed curve, so it does not move the
part up the ladder. It only makes the rung harder.

Built without a single boolean. Four cross-sections (0, c, T-c, T), the outer
two offset inward by the chamfer along each vertex's own miter bisector, all
four sharing one vertex ordering by construction. Stitch quad bands between
them, earcut the two caps. Watertight because there was never a chance for it
not to be, rather than because a repair pass said so.
"""
import pathlib
import sys

import numpy as np
import trimesh
from shapely.geometry import Polygon

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

OUT = pathlib.Path("/home/ivy/Desktop/stargate/3D_Models/poker_chips")

# ---------------------------------------------------------------- parameters
DIAMETER = 39.0          # casino standard, across the flute crests
THICKNESS = 3.3          # casino standard
CHAMFER = 0.5            # 45 deg, top and bottom, on the rim AND the holes
HOLE_DIA = 6.0           # a fingertip drops into this; a 5 mm one it rides over
RING_RADIUS = 11.0       # one ring radius for the whole family, so it is a set

# The rim is PLAIN ROUND, and that is the whole point of it.
#
# It was fluted for one draft, on the argument that 24 curvature reversals per
# layer is a harder exact-wall test. Ivy killed it: "they should be round not
# bumpy to show the flaws." She is right, and on this project's own terms --
# every real defect here has come off the plastic, found by her looking at a
# part while every number said fine. A scalloped rim hides precisely what she
# would be looking for: the seam, wall wobble, z-banding, and the 50-micron
# Douglas-Peucker flats the coin already exposed. A smooth constant curve is
# where a 0.05 mm simplification tolerance has nowhere to hide; on a bumpy one
# the flats disappear into the bumps. Harder for the slicer, unreadable for
# the human, and the human is the check that has caught everything.
#
# Left parametric, because a fluted rim is a good torture test LATER, once the
# plain wall is trusted and there is something to grip. Set FLUTES > 0 and
# FLUTE_DEPTH > 0 to get it back; N_RIM must stay a multiple of FLUTES.
FLUTES = 0
FLUTE_DEPTH = 0.0        # radial, so it is worth 2x on a diameter

N_RIM = 768              # 0.16 mm chords on a 39 mm circle: 0.16 micron sagitta
N_HOLE = 96

# Value -> hole centres. 5 is the die face, because a die face is the one
# arrangement everybody can already count without being taught it.
LAYOUTS = {
    1: [(0.0, 0.0)],
    2: [(a, 0.0) for a in (-RING_RADIUS, RING_RADIUS)],
    3: [(RING_RADIUS * np.cos(np.radians(t)), RING_RADIUS * np.sin(np.radians(t)))
        for t in (90.0, 210.0, 330.0)],
    5: [(0.0, 0.0)] + [(RING_RADIUS * np.cos(np.radians(t)),
                        RING_RADIUS * np.sin(np.radians(t)))
                       for t in (45.0, 135.0, 225.0, 315.0)],
}


# ------------------------------------------------------------------- profile
def rim_ring(n=N_RIM):
    """The outer boundary, CCW, open (no repeated last point).

    Plain circle at FLUTES = 0. Otherwise r(theta) = R0 + A cos(N theta) with
    R0 + A = DIAMETER/2, so the crests are exactly on the nominal diameter and
    the roots are FLUTE_DEPTH inside it.
    """
    assert FLUTES == 0 or n % FLUTES == 0, "N_RIM must be a multiple of FLUTES"
    amp = FLUTE_DEPTH / 2.0
    r0 = DIAMETER / 2.0 - amp
    th = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    r = r0 + amp * np.cos(FLUTES * th)
    return np.column_stack([r * np.cos(th), r * np.sin(th)])


def hole_ring(cx, cy, n=N_HOLE):
    """A hole boundary, CW, so that material stays on the LEFT of travel --
    the same convention as the CCW rim, which is what lets one offset routine
    and one winding rule serve both."""
    th = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    r = HOLE_DIA / 2.0
    return np.column_stack([cx + r * np.cos(-th), cy + r * np.sin(-th)])


def offset_into_material(pts, d):
    """Move every vertex `d` into the material, along its own miter bisector.

    With material-on-the-left, the inward normal of an edge is its direction
    rotated +90 deg. At a vertex the two edge normals are averaged into a
    bisector and the step is lengthened by 1/cos(half-angle) so the offset
    curve is a true parallel rather than a chord -- which matters at the flute
    crests and nowhere else.

    Correctness precondition, checked in `main`: `d` must be smaller than the
    tightest radius of curvature on the convex-from-material side, or the
    offset self-intersects. For this rim that radius is 1.72 mm against a
    0.5 mm chamfer.
    """
    p = np.asarray(pts, dtype=float)
    nxt = np.roll(p, -1, axis=0)
    e = nxt - p
    e /= np.linalg.norm(e, axis=1)[:, None]
    n = np.column_stack([-e[:, 1], e[:, 0]])      # left normal of each edge
    n_prev = np.roll(n, 1, axis=0)
    b = n + n_prev
    b /= np.linalg.norm(b, axis=1)[:, None]
    cos_half = np.einsum("ij,ij->i", b, n)
    return p + b * (d / cos_half)[:, None]


def profile(centres):
    """The layer, as (rim, [holes...]) with the orientation convention held."""
    return rim_ring(), [hole_ring(cx, cy) for cx, cy in centres]


def shapely_profile(rings):
    outer, holes = rings
    return Polygon(outer, holes)


# ---------------------------------------------------------------------- mesh
def _cap_faces(rings):
    """Triangulate one flat face. Returns faces indexing the concatenated ring
    vertices, wound CCW seen from +z."""
    import mapbox_earcut

    outer, holes = rings
    verts = np.vstack([outer] + holes)
    ends = np.cumsum([len(outer)] + [len(h) for h in holes])
    idx = mapbox_earcut.triangulate_float64(verts, ends)
    f = idx.reshape(-1, 3)
    # earcut follows the input winding; assert the face normals came out +z
    # rather than trusting it.
    a, b, c = verts[f[:, 0]], verts[f[:, 1]], verts[f[:, 2]]
    u, v = b - a, c - a
    z = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    if z.sum() < 0:
        f = f[:, ::-1]
    return f


def build(centres):
    """Four cross-sections, three quad bands, two caps."""
    c, T = CHAMFER, THICKNESS
    full = profile(centres)
    inset = (offset_into_material(full[0], c),
             [offset_into_material(h, c) for h in full[1]])

    levels = [(inset, 0.0), (full, c), (full, T - c), (inset, T)]
    counts = [len(full[0])] + [len(h) for h in full[1]]
    m = sum(counts)

    verts = []
    for rings, z in levels:
        flat = np.vstack([rings[0]] + rings[1])
        verts.append(np.column_stack([flat, np.full(len(flat), z)]))
    verts = np.vstack(verts)

    faces = []
    # side bands
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    for lv in range(3):
        lo, hi = lv * m, (lv + 1) * m
        for s, n in zip(starts, counts):
            i = np.arange(n)
            j = (i + 1) % n
            ai, aj = lo + s + i, lo + s + j
            bi, bj = hi + s + i, hi + s + j
            faces.append(np.column_stack([ai, aj, bi]))
            faces.append(np.column_stack([aj, bj, bi]))
    # caps
    cap = _cap_faces(inset)
    faces.append(cap[:, ::-1])            # bottom, level 0, normal -z
    faces.append(cap + 3 * m)             # top, level 3, normal +z

    mesh = trimesh.Trimesh(vertices=verts, faces=np.vstack(faces), process=False)
    return mesh


# ------------------------------------------------- the independent check
def expected_volume(centres, steps=400):
    """Volume by integrating cross-sectional area, with the areas coming from
    shapely's buffer rather than from the miter offset the mesh was built with.

    This is the whole point of the check: two sides from two different places.
    A volume computed off the same offset routine that placed the vertices
    could agree perfectly with a wrong premise -- that has bitten this project
    four times.
    """
    poly = shapely_profile(profile(centres))
    c, T = CHAMFER, THICKNESS
    full = poly.area

    def area_at(z):
        if z < c:
            d = c - z
        elif z > T - c:
            d = z - (T - c)
        else:
            return full
        if d <= 1e-12:
            return full
        return poly.buffer(-d, join_style="mitre", mitre_limit=64.0).area

    zs = np.linspace(0.0, T, steps + 1)          # Simpson, steps even
    a = np.array([area_at(z) for z in zs])
    w = np.ones(steps + 1)
    w[1:-1:2], w[2:-1:2] = 4.0, 2.0
    return (T / steps) / 3.0 * float(w @ a)


def measure(mesh, n, centres):
    """Report numbers taken off the BUILT mesh, not off the parameters."""
    lo, hi = mesh.bounds
    ext = hi - lo
    out = {
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "euler": int(mesh.euler_number),
        "genus": (2 - int(mesh.euler_number)) // 2,
        "volume_mm3": float(mesh.volume),
        "bbox_x": float(ext[0]),
        "bbox_y": float(ext[1]),
        "bbox_z": float(ext[2]),
        "z_min": float(lo[2]),
    }
    # holes, found by cutting the part in half and looking at what is there
    sec = mesh.section(plane_origin=[0, 0, THICKNESS / 2.0],
                       plane_normal=[0, 0, 1])
    planar, _ = sec.to_2D()
    polys = planar.polygons_full
    assert len(polys) == 1, f"expected one solid region, got {len(polys)}"
    interiors = list(polys[0].interiors)
    out["holes_found"] = len(interiors)
    out["outer_area_mm2"] = float(Polygon(polys[0].exterior).area)
    found = []
    for ring in interiors:
        p = Polygon(ring)
        found.append((p.centroid.x, p.centroid.y,
                      2.0 * np.sqrt(p.area / np.pi)))
    found.sort(key=lambda t: (round(t[1], 3), round(t[0], 3)))
    out["holes"] = found
    want = sorted(centres, key=lambda t: (round(t[1], 3), round(t[0], 3)))
    out["max_centre_error_mm"] = max(
        float(np.hypot(f[0] - w[0], f[1] - w[1])) for f, w in zip(found, want))
    out["min_hole_dia_mm"] = min(f[2] for f in found)
    out["max_hole_dia_mm"] = max(f[2] for f in found)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # the precondition the offset routine depends on, computed not assumed:
    # curvature of r = R0 + A cos(N t) at a crest, kappa = (r^2 + 2r'^2 - r r'')
    # / (r^2 + r'^2)^1.5, where r' = 0 and r'' = -A N^2.
    amp = FLUTE_DEPTH / 2.0
    r_crest = DIAMETER / 2.0
    kappa = (r_crest + amp * FLUTES ** 2) / r_crest ** 2
    r_curv = 1.0 / kappa
    rim = "plain round" if FLUTES == 0 else f"{FLUTES} flutes"
    print(f"rim: {rim}   tightest convex radius {r_curv:.3f} mm "
          f"vs chamfer {CHAMFER} mm  -> margin {r_curv / CHAMFER:.2f}x")
    assert r_curv > CHAMFER * 2.0, "chamfer would pinch the rim"

    rows = []
    for n in sorted(LAYOUTS):
        centres = LAYOUTS[n]
        mesh = build(centres)
        stl = OUT / f"chip_{n}hole.stl"
        mesh.export(stl)
        m = measure(mesh, n, centres)
        m["expected_volume_mm3"] = expected_volume(centres)
        m["volume_error_pct"] = 100.0 * (m["volume_mm3"] / m["expected_volume_mm3"] - 1.0)
        m["mass_pla_g"] = m["volume_mm3"] * 1.24e-3
        m["n"] = n
        m["file"] = stl.name
        m["tris"] = len(mesh.faces)
        rows.append(m)

    hdr = (f"{'chip':>6} {'tris':>7} {'water':>6} {'genus':>6} {'holes':>6} "
           f"{'dia x':>8} {'dia y':>8} {'thick':>7} {'vol mm3':>10} "
           f"{'vs shapely':>11} {'hole dia':>9} {'centre err':>11} {'PLA g':>7}")
    print()
    print(hdr)
    print("-" * len(hdr))
    for m in rows:
        print(f"{m['n']:>6} {m['tris']:>7} {str(m['watertight']):>6} "
              f"{m['genus']:>6} {m['holes_found']:>6} "
              f"{m['bbox_x']:>8.3f} {m['bbox_y']:>8.3f} {m['bbox_z']:>7.3f} "
              f"{m['volume_mm3']:>10.1f} {m['volume_error_pct']:>10.3f}% "
              f"{m['min_hole_dia_mm']:>9.3f} {m['max_centre_error_mm']:>11.5f} "
              f"{m['mass_pla_g']:>7.2f}")
    print()
    for m in rows:
        pts = "  ".join(f"({x:+.2f},{y:+.2f})" for x, y, _ in m["holes"])
        print(f"chip_{m['n']}hole  holes at {pts}")
    print()
    print(f"wrote {len(rows)} STLs to {OUT}")


if __name__ == "__main__":
    main()
