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
 4. CONTINUITY -- does the bead ever stop. Checks 1-3 are all about where
    plastic GOES, and all three passed a file where 30% of the nozzle's motion
    over the part was dry. Ivy found that by stopping a print on its first
    layer and saying it was not cursive. A slicer named for unbroken
    handwriting has to measure its own breaks; see `continuity.py`.
 5. Render it and look.
"""
import re
import pathlib
import sys

import numpy as np
import trimesh
from shapely.geometry import LineString

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
# the repo directory is still named `oneline`; an absolute path to
# `projects/cursive` was hard-coded here and no example could run.
from cursive import path as P                    # noqa: E402
from cursive.emit import centre_on_bed           # noqa: E402


def parse(path):
    layers, cur = [], None
    x = y = z = None
    feats, wipe, e_total = {}, 0, 0.0
    f_now = None
    w_now = [None]
    # length of path per LINE WIDTH, because a part is not printed at one width
    per_w, iron_len = {}, [0.0]
    for l in open(path):
        if l.startswith("; CHANGE_LAYER"):
            cur = []
            layers.append(cur)
        elif l.startswith("; FEATURE:"):
            f = l.split(":", 1)[1].strip()
            f_now = f
            feats[f] = feats.get(f, 0) + 1
        elif l.startswith("; LINE_WIDTH:"):
            try:
                w_now[0] = float(l.split(":", 1)[1])
            except ValueError:
                pass
        elif l.startswith("; WIPE_START"):
            wipe += 1
        elif l.startswith("; WIPE_END"):
            wipe -= 1
        # G2/G3 are extruding ARCS -- the outer wall goes out that way now, so
        # a G1-only parser silently stops checking the entire visible surface:
        # no length, no filament, no outside-the-region test. An acceptance
        # test that cannot see the walls is worse than none.
        if not l.startswith(("G1 ", "G2 ", "G3 ")):
            continue
        mz = re.search(r"Z([-\d.]+)", l)
        if mz:
            z = float(mz.group(1))
        arc = None
        if l.startswith(("G2 ", "G3 ")):
            mi, mj = re.search(r"I([-\d.]+)", l), re.search(r"J([-\d.]+)", l)
            if mi and mj and x is not None:
                arc = (x + float(mi.group(1)), y + float(mj.group(1)),
                       l.startswith("G3 "))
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
                # An arc is not its chord. Sampling it into short segments gets
                # both things right at once: the LENGTH used for the filament
                # reconciliation becomes the real arc length, and the
                # outside-the-region test follows the bulge instead of cutting
                # across it -- which is exactly where a wrong arc would show.
                pieces = [((px, py), (x, y))]
                if arc is not None:
                    acx, acy, accw = arc
                    r = np.hypot(px - acx, py - acy)
                    a0 = np.arctan2(py - acy, px - acx)
                    a1 = np.arctan2(y - acy, x - acx)
                    da = a1 - a0
                    if accw and da <= 0:
                        da += 2 * np.pi
                    if (not accw) and da >= 0:
                        da -= 2 * np.pi
                    n = max(int(abs(da) * r / 0.4) + 1, 2)
                    ts = a0 + da * np.linspace(0, 1, n + 1)
                    pp = np.c_[acx + r * np.cos(ts), acy + r * np.sin(ts)]
                    pieces = [(tuple(pp[k]), tuple(pp[k + 1]))
                              for k in range(len(pp) - 1)]
                # a Skirt is OUTSIDE the part by definition, like a brim; it must
                # not be counted as extrusion over air
                for aa, bb in pieces:
                    cur.append((aa, bb, z, f_now == "Skirt"))
            # Ironing runs at a tenth of the flow over a tenth of the spacing,
            # so counting its moves at full width and layer height overstates
            # the expected filament by a mile -- it reported -25.66% on a file
            # that was correct. Track its path length separately.
            # An arc's path is its ARC LENGTH, not the straight line between
            # its ends. Measuring the chord under-counts the path, which makes
            # perfectly correct extrusion look like over-extrusion -- it
            # reported +4.81% on a file whose arcs were laying exactly
            # 0.061594 mm of filament per mm, the hand-computed value for a
            # 0.6 bead at 0.28. The gcode was right and the ruler was short.
            d = float(np.hypot(x - px, y - py))
            if arc is not None:
                acx, acy, accw = arc
                rr = float(np.hypot(px - acx, py - acy))
                b0 = np.arctan2(py - acy, px - acx)
                b1 = np.arctan2(y - acy, x - acx)
                dd = b1 - b0
                if accw and dd <= 0:
                    dd += 2 * np.pi
                if (not accw) and dd >= 0:
                    dd -= 2 * np.pi
                d = abs(dd) * rr
            if f_now == "Internal Bridge":
                # bridges run at 110% flow -- more mass so they hold their own
                # weight across the gap
                k = w_now[0] or 0.45
                per_w[k] = per_w.get(k, 0.0) + d * 1.10
            elif f_now == "Ironing":
                iron_len[0] += d
            else:
                k = w_now[0] or 0.6
                per_w[k] = per_w.get(k, 0.0) + d
    return layers, feats, wipe, e_total, per_w, iron_len[0]


def main(gcode, stl, layer_h, width, zoff=-0.05, flow=0.98, filament=1.75,
         step=4, brim=4, min_continuity=95.0):
    layers, feats, wipe, e_total, per_w, iron_len = parse(gcode)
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
        for a, b, _, is_skirt in segs:
            if is_skirt:
                continue
            checked += 1
            ln = LineString([a, b])
            if not grown.covers(ln):
                bad += 1
                worst = max(worst, ln.length)
    print(f"extrusion outside the layer region: {bad}/{checked} sampled"
          f"  (worst {worst:.2f} mm)")
    if bad:
        ok = False

    # Same bead cross-section the emitter uses: a rectangle with semicircular
    # ends, h*(w - h*(1-pi/4)), NOT w*h. Using w*h here would have this check
    # disagree with a correct file by 14%.
    area = np.pi * (filament / 2) ** 2

    def mm3_of(w):
        return layer_h * (w - layer_h * (1.0 - 0.25 * np.pi))

    expect = sum(L * mm3_of(w) for w, L in per_w.items()) * flow / area
    expect += iron_len * mm3_of(width) * flow * 0.10 / area
    widths = ", ".join(f"{w}mm x {L:.0f}mm" for w, L in sorted(per_w.items()))
    print(f"  path by line width: {widths}")
    if iron_len:
        print(f"  (of which {iron_len:.0f} mm is ironing at 10% flow)")
    err = e_total / expect - 1 if expect else 0
    print(f"filament: emitted {e_total:.0f} mm, expected {expect:.0f} mm"
          f"  ({err:+.2%})")

    # 5. Does the bead ever STOP? Checks 1-4 are all about where plastic goes,
    #    and every one of them passed a file in which 30% of the nozzle's
    #    motion over the part laid nothing. Ivy caught that by looking at the
    #    first layer of a print, which is the only reason it was ever found.
    #    A slicer named for unbroken handwriting has to measure the breaks.
    from continuity import report
    c = report(gcode, per_layer=False)
    if c < min_continuity:
        print(f"  FAIL  continuity {c:.1f}% is below {min_continuity:.0f}% -- "
              f"the bead is stopping")
        ok = False
    if abs(err) > 0.02:
        print("  FAIL  filament invariant outside +/-2%")
        ok = False

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], float(sys.argv[3]),
                  float(sys.argv[4]),
                  brim=int(sys.argv[5]) if len(sys.argv) > 5 else 4))
