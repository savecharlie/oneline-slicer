#!/usr/bin/env python3
"""Count extrusion runs and travel, identically, on any two G-code files.

This exists because the README's headline table was not on a defensible
footing. DISCUSSION.md carried a `TO VERIFY BEFORE POSTING` note saying the
OrcaSlicer column and the cursive column might be measured over different
things. They were: the file on disk called `orca_truncated.gcode` is a **two
layer** slice, and the config embedded in it has **wall_loops = 111**, which is
nobody's normal print. The cursive column was the full 77-layer part.

So: one parser, one definition, three files, whole print each.

A RUN is a maximal contiguous stretch of extruding motion. It ends the moment
the nozzle moves without pushing filament. That is the thing the whole project
is about -- every run boundary is a stop, a retraction and a restart -- so it
is the number that has to be honest.

Counted over the MODEL ONLY (from the first `; CHANGE_LAYER` to the end),
because the Bambu start macro's purge line is identical on both sides and
including it flatters nobody. Whole-file totals are printed too.

Handles: G2/G3 arcs (cursive puts the outer wall out as arcs, and a G1-only
parser silently drops them), absolute vs relative E (M82/M83), and G0 vs G1.
"""
import math
import pathlib
import re
import sys

NUM = r"([-+]?[0-9]*\.?[0-9]+)"


def scan(path, model_only=True):
    x = y = z = None
    e_abs = 0.0
    rel_e = False
    runs = []            # length in mm of each contiguous extruding stretch
    cur = 0.0            # length of the run being built
    travel = 0.0         # non-extruding XY motion, mm
    seen_layer = False
    retracts = 0

    for line in open(path, errors="ignore"):
        s = line.strip()
        if s.startswith("; CHANGE_LAYER") or s.startswith(";LAYER_CHANGE"):
            seen_layer = True
        if s.startswith("M83"):
            rel_e = True
            continue
        if s.startswith("M82"):
            rel_e = False
            continue
        if s.startswith("G92"):
            m = re.search(r"E" + NUM, s)
            if m:
                e_abs = float(m.group(1))
            continue
        if not re.match(r"^G[0123]\b", s):
            continue

        mx = re.search(r"X" + NUM, s)
        my = re.search(r"Y" + NUM, s)
        mz = re.search(r"Z" + NUM, s)
        me = re.search(r"E" + NUM, s)
        px, py = x, y

        if mz:
            z = float(mz.group(1))
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y

        # how much filament this move pushes
        de = 0.0
        if me:
            v = float(me.group(1))
            if rel_e:
                de = v
            else:
                de = v - e_abs
                e_abs = v

        # planar distance travelled, arcs measured along the arc
        d = 0.0
        if px is not None and py is not None and (mx or my):
            if s.startswith(("G2", "G3")):
                mi, mj = re.search(r"I" + NUM, s), re.search(r"J" + NUM, s)
                if mi and mj:
                    cx, cy = px + float(mi.group(1)), py + float(mj.group(1))
                    r = math.hypot(px - cx, py - cy)
                    a0 = math.atan2(py - cy, px - cx)
                    a1 = math.atan2(ny - cy, nx - cx)
                    da = a1 - a0
                    ccw = s.startswith("G3")
                    if ccw and da <= 0:
                        da += 2 * math.pi
                    if (not ccw) and da >= 0:
                        da -= 2 * math.pi
                    d = abs(da) * r
                else:
                    d = math.hypot(nx - px, ny - py)
            else:
                d = math.hypot(nx - px, ny - py)

        x, y = nx, ny

        counting = seen_layer or not model_only
        if de < -1e-9:
            retracts += 1
        if not counting:
            continue

        if de > 1e-9 and d > 1e-9:
            cur += d
        else:
            if cur > 0:
                runs.append(cur)
                cur = 0.0
            travel += d

    if cur > 0:
        runs.append(cur)
    return runs, travel, retracts


def report(label, path):
    runs, travel, retracts = scan(path)
    runs_all, travel_all, _ = scan(path, model_only=False)
    total = sum(runs)
    runs_sorted = sorted(runs)
    med = runs_sorted[len(runs_sorted) // 2] if runs else 0.0
    tiny = sum(1 for r in runs if r < 2.0)
    print(f"\n== {label}")
    print(f"   file                {pathlib.Path(path).name}")
    print(f"   separate runs       {len(runs):,}")
    print(f"   median run          {med:,.1f} mm")
    print(f"   longest run         {max(runs) if runs else 0:,.1f} mm")
    print(f"   extruded length     {total/1000:,.1f} m")
    print(f"   travel (no extrude) {travel:,.0f} mm")
    print(f"   runs under 2 mm     {tiny:,}")
    print(f"   retractions         {retracts:,}")
    print(f"   [whole file: {len(runs_all):,} runs, {travel_all:,.0f} mm travel]")
    return dict(runs=len(runs), travel=travel, median=med, tiny=tiny,
                total=total, retracts=retracts)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) % 2:
        sys.exit("usage: compare_runs.py LABEL FILE [LABEL FILE ...]")
    for i in range(0, len(args), 2):
        report(args[i], args[i + 1])
