#!/usr/bin/env python3
"""The acceptance test, run before any claim about emitted gcode.

Four checks, in the order that catches the most for the least work. Every one
of them exists because something got past the others:

 1. Nothing extrudes outside the layer region. A connector flying across a bore
    looks perfect in every aggregate number.
 2. Tags intact -- ; FEATURE: on every path, no unmatched ; WIPE_START. Bugs of
    this class are invisible in coordinates and only show up in a viewer.
 3. Filament arithmetic self-consistent: sum of E vs path length x width x
    layer height. Catches a silent shredder, where a guard bins most of the
    model and every other metric improves.
 4. Render it and look.
"""
import re
import sys

import numpy as np
import trimesh
from shapely.geometry import LineString

sys.path.insert(0, "/home/ivy/projects/oneline")
from oneline import path as P                    # noqa: E402
from oneline.emit import centre_on_bed           # noqa: E402


def parse(path):
    layers, cur = [], None
    x = y = z = None
    feats, wipe, e_total = {}, 0, 0.0
    for l in open(path):
        if l.startswith("; CHANGE_LAYER"):
            cur = []
            layers.append(cur)
        elif l.startswith("; FEATURE:"):
            f = l.split(":", 1)[1].strip()
            feats[f] = feats.get(f, 0) + 1
        elif l.startswith("; WIPE_START"):
            wipe += 1
        elif l.startswith("; WIPE_END"):
            wipe -= 1
        if not l.startswith("G1 "):
            continue
        mz = re.search(r"Z([-\d.]+)", l)
        if mz:
            z = float(mz.group(1))
        px, py = x, y
        mx, my = re.search(r"X([-\d.]+)", l), re.search(r"Y([-\d.]+)", l)
        if mx:
            x = float(mx.group(1))
        if my:
            y = float(my.group(1))
        me = re.search(r"E([-\d.]+)", l)
        if me and float(me.group(1)) > 0 and (mx or my) and px is not None:
            e_total += float(me.group(1))
            if cur is not None:
                cur.append(((px, py), (x, y), z))
    return layers, feats, wipe, e_total


def main(gcode, stl, layer_h, width, zoff=-0.05, flow=0.98, filament=1.75,
         step=4, brim=4):
    layers, feats, wipe, e_total = parse(gcode)
    m = trimesh.load(stl)
    centre_on_bed(m)
    moves = sum(len(l) for l in layers)
    print(f"{len(layers)} layers, {moves} extruding moves")
    print(f"; FEATURE tags: {feats}")

    ok = True
    if wipe:
        print(f"  FAIL  unmatched ; WIPE_START: {wipe}")
        ok = False
    if not feats:
        print("  FAIL  no ; FEATURE tags at all -- a viewer will render nothing")
        ok = False

    bad = worst = 0
    checked = 0
    for i, segs in enumerate(layers):
        if not segs or i % step:
            continue
        reg = P.layer_region(m, segs[0][2] - layer_h * 0.5 - zoff)
        if reg is None:
            continue
        # layer 0 legitimately prints a brim OUTSIDE the part, so its
        # allowance has to include it -- otherwise the check reports the
        # brim as extrusion in mid-air and fails a perfectly good file
        grown = reg.buffer(width + (brim * width if i == 0 else 0.0))
        for a, b, _ in segs:
            checked += 1
            ln = LineString([a, b])
            if not grown.covers(ln):
                bad += 1
                worst = max(worst, ln.length)
    print(f"extrusion outside the layer region: {bad}/{checked} sampled"
          f"  (worst {worst:.2f} mm)")
    if bad:
        ok = False

    path_len = 0.0
    for segs in layers:
        for a, b, _ in segs:
            path_len += float(np.hypot(b[0] - a[0], b[1] - a[1]))
    area = np.pi * (filament / 2) ** 2
    expect = path_len * width * layer_h * flow / area
    err = e_total / expect - 1 if expect else 0
    print(f"filament: emitted {e_total:.0f} mm, expected {expect:.0f} mm"
          f"  ({err:+.2%})")
    if abs(err) > 0.02:
        print("  FAIL  filament invariant outside +/-2%")
        ok = False

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], float(sys.argv[3]),
                  float(sys.argv[4]),
                  brim=int(sys.argv[5]) if len(sys.argv) > 5 else 4))
