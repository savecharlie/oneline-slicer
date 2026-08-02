#!/usr/bin/env python3
"""Measure the poker chips off the STL FILES, not off the builder's variables.

Everything `poker_chip.py` printed was measured on the mesh still sitting in
the process that made it. This opens the four files from disk -- after the
float32 round-trip that an STL is -- and measures the numbers that actually
decide whether the part works:

    the crest and root diameters of the fluted rim
    the diameter of the FACE, which is the footprint on the bed
    the hole at its waist and at its mouth, because the mouth is what a
        fingertip finds
    the thinnest wall anywhere, rim-to-hole and hole-to-hole, taken as a real
        distance between boundaries rather than from my arithmetic
    self-intersections

Sections are cut with trimesh and measured with shapely. Nothing in here shares
a line of code with the offset routine that built them.
"""
import pathlib

import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely.ops import nearest_points

OUT = pathlib.Path("/home/ivy/Desktop/stargate/3D_Models/poker_chips")
NOMINAL = dict(dia=39.0, thick=3.3, hole=6.0, chamfer=0.5, flute=0.0, ring=11.0,
               flutes=0)
FACE_Z = 0.02          # where the "face" section is cut, off the bed


def region(mesh, z):
    """The solid cross-section at height z, as a shapely polygon."""
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    planar, _ = sec.to_2D()
    polys = planar.polygons_full
    assert len(polys) == 1, f"z={z}: {len(polys)} regions, expected 1"
    return polys[0]


def radii(ring):
    r = np.hypot(*np.asarray(ring.coords).T[:2])
    return r.min(), r.max()


def dia_from_area(ring):
    """Equivalent diameter of a hole, from its area -- robust to where the
    faceting happens to land, unlike a min/max radius."""
    return 2.0 * np.sqrt(Polygon(ring).area / np.pi)


def min_gap(a, b):
    p, q = nearest_points(a, b)
    return float(np.hypot(p.x - q.x, p.y - q.y))


def check(path):
    # process=True is not optional here. An STL stores three unshared vertices
    # per triangle, so a file loaded without merging has no shared edges at
    # all and reports not-watertight, genus -3455, no matter how sound it is.
    # That is a property of the format, not of the part.
    mesh = trimesh.load(path, process=True)
    lo, hi = mesh.bounds
    r = {"file": path.name}
    r["tris"] = len(mesh.faces)
    r["watertight"] = bool(mesh.is_watertight)
    r["winding"] = bool(mesh.is_winding_consistent)
    r["genus"] = (2 - int(mesh.euler_number)) // 2
    r["degenerate"] = int((mesh.area_faces <= 0).sum())
    r["thick"] = float(hi[2] - lo[2])
    r["z0"] = float(lo[2])

    # --- waist: mid-height, the straight band between the two chamfers
    waist = region(mesh, NOMINAL["thick"] / 2.0)
    rmin, rmax = radii(waist.exterior)
    r["crest_dia"] = 2.0 * rmax
    r["root_dia"] = 2.0 * rmin
    r["flute_depth"] = rmax - rmin
    r["n_holes"] = len(waist.interiors)
    r["hole_waist"] = [dia_from_area(h) for h in waist.interiors]
    r["centres"] = [(Polygon(h).centroid.x, Polygon(h).centroid.y)
                    for h in waist.interiors]

    # --- flute count, straight off the waist boundary: how many times the
    # radius turns over. Confirms the rim is the wave it was asked for and not
    # a wave at some other frequency.
    rr = np.hypot(*np.asarray(waist.exterior.coords).T[:2])[:-1]
    if np.ptp(rr) < 1e-3:
        # plain round: the only radius variation left is the faceting of the
        # 768-gon, and this is now the number that matters most -- Ivy has to
        # be able to read a print's roundness off the wall, so the MODEL must
        # not be contributing any of the error she sees.
        r["flutes"] = 0
    else:
        turns = np.diff(np.sign(np.diff(np.r_[rr, rr[0], rr[1]])))
        r["flutes"] = int((turns < 0).sum())
    r["roundness_um"] = float(np.ptp(rr) * 1000.0)

    # --- face: FACE_Z off the bed, inside the chamfer
    face = region(mesh, FACE_Z)
    fr_min, fr_max = radii(face.exterior)
    r["face_crest_dia"] = 2.0 * fr_max
    r["hole_mouth"] = [dia_from_area(h) for h in face.interiors]

    # --- walls, measured as distances between the actual boundaries
    holes = [Polygon(h) for h in waist.interiors]
    r["wall_rim"] = min(min_gap(waist.exterior, h.exterior) for h in holes)
    r["wall_hole"] = (min(min_gap(a.exterior, b.exterior)
                          for i, a in enumerate(holes) for b in holes[i + 1:])
                      if len(holes) > 1 else None)

    # --- the offset could only have gone wrong by folding over itself at a
    # flute crest, and a fold shows up as a section that is not a simple
    # polygon. Check every height where the profile is being offset, not just
    # the two ends.
    zs = list(np.linspace(0.0, NOMINAL["chamfer"], 6)[1:])
    zs += [NOMINAL["thick"] / 2.0]
    zs += list(NOMINAL["thick"] - np.linspace(0.0, NOMINAL["chamfer"], 6)[1:])
    r["sections_simple"] = all(p.is_valid and p.is_simple
                               for p in (region(mesh, z) for z in zs))
    r["n_sections"] = len(zs)
    return r


def main():
    rows = [check(p) for p in sorted(OUT.glob("chip_*hole.stl"))]

    print("read back from disk:", OUT)
    print()
    h = (f"{'file':>16} {'tris':>6} {'wtr':>4} {'gen':>4} {'deg':>4} "
         f"{'crest ø':>8} {'root ø':>8} {'round µm':>9} {'thick':>6} "
         f"{'face ø':>7} {'hole waist':>11} {'hole mouth':>11} "
         f"{'wall rim':>9} {'wall hole':>10} {'simple':>7}")
    print(h)
    print("-" * len(h))
    for r in rows:
        wh = f"{r['wall_hole']:.3f}" if r["wall_hole"] is not None else "  -  "
        print(f"{r['file']:>16} {r['tris']:>6} {str(r['watertight'])[0]:>4} "
              f"{r['genus']:>4} {r['degenerate']:>4} "
              f"{r['crest_dia']:>8.3f} {r['root_dia']:>8.3f} "
              f"{r['roundness_um']:>9.3f} {r['thick']:>6.3f} "
              f"{r['face_crest_dia']:>7.3f} "
              f"{min(r['hole_waist']):>11.3f} {max(r['hole_mouth']):>11.3f} "
              f"{r['wall_rim']:>9.3f} {wh:>10} {str(r['sections_simple'])[0]:>7}")

    # nominals derived here, at the height each section was actually cut, so
    # the comparison is like for like. FLUTE_DEPTH is RADIAL, so it is worth
    # 2x on a diameter -- getting that wrong is what made the first run of this
    # script report a root diameter 0.7 mm off.
    c, fz = NOMINAL["chamfer"], FACE_Z
    print()
    print(f"nominal  crest ø {NOMINAL['dia']:.3f}   "
          f"root ø {NOMINAL['dia'] - 2 * NOMINAL['flute']:.3f}   "
          f"flute {NOMINAL['flute']:.3f} radial   thick {NOMINAL['thick']:.3f}")
    print(f"         face ø at z={fz} {NOMINAL['dia'] - 2 * (c - fz):.3f}   "
          f"hole waist {NOMINAL['hole']:.3f}   "
          f"hole mouth at z={fz} {NOMINAL['hole'] + 2 * (c - fz):.3f}")
    print("         (hole diameters are equivalent-area on a 96-gon, so they "
          "read 0.002 mm under a true circle)")
    print()
    for r in rows:
        pts = "  ".join(f"({x:+6.2f},{y:+6.2f})" for x, y in
                        sorted(r["centres"], key=lambda t: (round(t[1], 2),
                                                            round(t[0], 2))))
        radii_ = [np.hypot(x, y) for x, y in r["centres"]]
        print(f"{r['file']:>16}  {r['n_holes']} holes at {pts}"
              f"   |r| = {', '.join(f'{v:.3f}' for v in sorted(radii_))}")

    # the numbers that would sink the part, asserted rather than eyeballed
    bad = []
    for r in rows:
        if not r["watertight"]:
            bad.append(f"{r['file']}: not watertight")
        if r["degenerate"]:
            bad.append(f"{r['file']}: {r['degenerate']} degenerate faces")
        if not r["sections_simple"]:
            bad.append(f"{r['file']}: a section self-intersects")
        if abs(r["thick"] - NOMINAL["thick"]) > 1e-3:
            bad.append(f"{r['file']}: thickness {r['thick']:.4f}")
        if abs(r["crest_dia"] - NOMINAL["dia"]) > 1e-3:
            bad.append(f"{r['file']}: crest ø {r['crest_dia']:.4f}")
        if abs(r["root_dia"] - (NOMINAL["dia"] - 2 * NOMINAL["flute"])) > 1e-3:
            bad.append(f"{r['file']}: root ø {r['root_dia']:.4f}")
        if abs(r["face_crest_dia"]
               - (NOMINAL["dia"] - 2 * (NOMINAL["chamfer"] - FACE_Z))) > 2e-3:
            bad.append(f"{r['file']}: face ø {r['face_crest_dia']:.4f}")
        if r["flutes"] != NOMINAL["flutes"]:
            bad.append(f"{r['file']}: {r['flutes']} flutes")
        if not r["watertight"] or not r["winding"]:
            bad.append(f"{r['file']}: winding {r['winding']}")
        if r["genus"] != int(r["file"].split("_")[1].rstrip("hole.stl")):
            bad.append(f"{r['file']}: genus {r['genus']}")
        if abs(r["z0"]) > 1e-6:
            bad.append(f"{r['file']}: sits at z={r['z0']:.5f}, not on the bed")
        if r["wall_rim"] < 3.0:
            bad.append(f"{r['file']}: rim wall {r['wall_rim']:.3f} < 3 mm")
        if r["wall_hole"] is not None and r["wall_hole"] < 3.0:
            bad.append(f"{r['file']}: hole wall {r['wall_hole']:.3f} < 3 mm")
        if min(r["hole_waist"]) < 5.9:
            bad.append(f"{r['file']}: hole {min(r['hole_waist']):.3f}")
    print()
    print("FAIL: " + "; ".join(bad) if bad else "all checks pass")


if __name__ == "__main__":
    main()
