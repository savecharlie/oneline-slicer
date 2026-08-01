#!/usr/bin/env python3
"""Does the bead ever STOP? The one measurement this project is actually about.

Ivy stopped a print on its first layer and said: *"it's not cursive. make it
cursive"* — and then, exactly: *"i don't just want to avoid lifts, i want to
avoid stops in extrusion."*

Everything measured up to that point was about where plastic GOES — coverage,
line widths, filament reconciliation, nothing outside the layer region. All of
it passed. None of it can see the nozzle moving across the part laying nothing,
which is the entire claim the name makes. `verify_gcode` said PASS on a file
where 28% of the motion over the part was dry.

So this counts stops, and there are exactly three kinds:

    travel    lifted and retracted. The obvious one, and the rarest.
    retrace   an edge the Euler walk crosses a SECOND time, moved at zero flow.
              Invisible in every aggregate: no extra filament, no extra path,
              nothing outside the region. It is the nozzle dragging over what
              it just laid.
    stall     any other non-extruding move between two extruding ones.

CONTINUITY = extruding distance / total distance moved over the part. A perfect
cursive layer is 100%: the pen goes down at the start and comes up at the end.

Run it on any emitted file:

    python3 examples/continuity.py <file.gcode> [--per-layer]
"""
import pathlib
import re
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


def scan(path):
    """(per-layer dict, totals) of wet / retrace / travel distance."""
    layers = []
    cur = None
    x = y = None
    feat = None
    retracted = False

    for line in open(path):
        if line.startswith("; CHANGE_LAYER"):
            cur = dict(wet=0.0, retrace=0.0, travel=0.0, lifts=0,
                       dry_moves=0, blocks=[])
            layers.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("; FEATURE:"):
            feat = line.split(":", 1)[1].strip()
            cur["blocks"].append(feat)
            continue
        if not line.startswith("G1 "):
            continue

        me = re.search(r"E(-?[\d.]+)", line)
        mx = re.search(r"X([-\d.]+)", line)
        my = re.search(r"Y([-\d.]+)", line)
        px, py = x, y
        if mx:
            x = float(mx.group(1))
        if my:
            y = float(my.group(1))

        if me and float(me.group(1)) < 0:
            retracted = True
            continue
        if me and float(me.group(1)) > 0 and retracted:
            retracted = False
            cur["lifts"] += 1
            continue
        if px is None or py is None or not (mx or my):
            continue

        d = float(np.hypot(x - px, y - py))
        if me and float(me.group(1)) > 0:
            cur["wet"] += d
        elif retracted:
            cur["travel"] += d
            cur["dry_moves"] += 1
        else:
            # on the plate, no flow: a retrace, whatever it is tagged
            cur["retrace"] += d
            cur["dry_moves"] += 1

    tot = dict(wet=sum(l["wet"] for l in layers),
               retrace=sum(l["retrace"] for l in layers),
               travel=sum(l["travel"] for l in layers),
               lifts=sum(l["lifts"] for l in layers))
    return layers, tot


def report(path, per_layer=True):
    layers, tot = scan(path)
    moved = tot["wet"] + tot["retrace"] + tot["travel"]
    if not moved:
        print("no motion found")
        return 0.0

    if per_layer:
        print(f"{'lyr':>4} {'wet mm':>9} {'retrace':>9} {'travel':>8} "
              f"{'lifts':>6} {'continuity':>11}")
        for i, l in enumerate(layers):
            m = l["wet"] + l["retrace"] + l["travel"]
            print(f"{i:>4} {l['wet']:>9.1f} {l['retrace']:>9.1f} "
                  f"{l['travel']:>8.1f} {l['lifts']:>6} "
                  f"{100 * l['wet'] / m if m else 0:>10.1f}%")

    c = 100.0 * tot["wet"] / moved
    print(f"\n  extruding   {tot['wet']:>10.0f} mm")
    print(f"  retrace     {tot['retrace']:>10.0f} mm   "
          f"({100 * tot['retrace'] / moved:.1f}% -- on the plate, no flow)")
    print(f"  travel      {tot['travel']:>10.0f} mm   "
          f"({100 * tot['travel'] / moved:.1f}%)")
    print(f"  pen-lifts   {tot['lifts']:>10}")
    print(f"\n  CONTINUITY  {c:>9.1f}%   "
          f"of the nozzle's motion over the part is laying plastic")
    return c


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    report(args[0], per_layer="--per-layer" in sys.argv or len(args) == 1)
