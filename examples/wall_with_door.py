#!/usr/bin/env python3
"""Does a door break the stroke? Ivy: *"a helix doesn't survive the door unless
we print half as wide?"*

Measured, not argued. A storey is a plan-view REGION at every height, and the
question is how many closed curves that region's beads decompose into. One
curve means one stroke means a helix. Two means a travel.

The claim under test is that the door breaks the wall's CENTRELINE but not its
BOUNDARY, so a wall two beads thick is still one cycle when a wall one bead
thick is not. Out along the outer bead, round the jamb, back along the inner.

Run:  python3 examples/wall_with_door.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                              # noqa: E402
from shapely.geometry import LineString, Polygon, box           # noqa: E402
from shapely.ops import unary_union                             # noqa: E402

from cursive import path as P                                   # noqa: E402

# Building scale. A construction nozzle lays a fat bead; 50 mm is in the range
# the earth printers actually run (UNM used a 20 mm nozzle for a 610 mm dome,
# Riga a 38 mm nozzle making a 60 mm bead, so 50 mm is a plausible house bead).
W = 50.0
SPACING = W          # no rounding model at this scale; step by the width
ROOM = (6000.0, 4000.0)
DOOR = 900.0         # clear opening
WINDOW = 1200.0
HEADER = 2100.0      # door head height
SILL = 900.0         # window sill


def storey_region(thickness, openings):
    """Plan-view footprint of the wall at one height.

    `openings` is a list of (wall_index, centre_offset, width). Wall 0 is the
    south wall, then west, north, east.
    """
    ox, oy = ROOM
    outer = box(0, 0, ox, oy)
    inner = box(thickness, thickness, ox - thickness, oy - thickness)
    walls = outer.difference(inner)
    cuts = []
    for idx, centre, width in openings:
        if idx == 0:      # south
            cuts.append(box(centre - width / 2, -10, centre + width / 2,
                            thickness + 10))
        elif idx == 1:    # west
            cuts.append(box(-10, centre - width / 2, thickness + 10,
                            centre + width / 2))
        elif idx == 2:    # north
            cuts.append(box(centre - width / 2, oy - thickness - 10,
                            centre + width / 2, oy + 10))
        elif idx == 3:    # east
            cuts.append(box(ox - thickness - 10, centre - width / 2,
                            ox + 10, centre + width / 2))
    if cuts:
        walls = walls.difference(unary_union(cuts))
    return walls


def centreline(thickness, openings):
    """The single-bead answer: the wall's centreline, with the openings cut."""
    ox, oy = ROOM
    t = thickness / 2
    ring = LineString([(t, t), (ox - t, t), (ox - t, oy - t), (t, oy - t),
                       (t, t)])
    cuts = []
    for idx, centre, width in openings:
        if idx == 0:
            cuts.append(box(centre - width / 2, -10, centre + width / 2, 10 + t))
        elif idx == 1:
            cuts.append(box(-10, centre - width / 2, 10 + t, centre + width / 2))
        elif idx == 2:
            cuts.append(box(centre - width / 2, oy - t - 10,
                            centre + width / 2, oy + 10))
        elif idx == 3:
            cuts.append(box(ox - t - 10, centre - width / 2, ox + 10,
                            centre + width / 2))
    if cuts:
        ring = ring.difference(unary_union(cuts))
    return ring


def curves(region, w=W, spacing=SPACING):
    """How many closed beads does this region decompose into, and how long."""
    rings = P.rings_of(region, w, max_levels=64, spacing=spacing)
    total = 0.0
    for _, r in rings:
        d = np.diff(np.asarray(r, float), axis=0)
        total += float(np.hypot(d[:, 0], d[:, 1]).sum())
    return len(rings), total


def report(name, thickness, openings):
    region = storey_region(thickness, openings)
    n_parts = 1 if region.geom_type == "Polygon" else len(region.geoms)
    n_rings, length = curves(region)

    line = centreline(thickness, openings)
    n_line = 1 if line.geom_type == "LineString" else len(line.geoms)
    closed = (line.geom_type == "LineString" and line.is_closed)

    beads = round(thickness / W)
    print(f"  {name:<34} {beads} bead(s) wide")
    print(f"     region parts . . . . . . . {n_parts}")
    print(f"     closed bead curves . . . . {n_rings}"
          f"   ({length / 1000:.1f} m of bead)")
    print(f"     centreline pieces  . . . . {n_line}"
          f"   {'CLOSED CYCLE' if closed else 'OPEN ARC — cannot spiral'}")
    print()
    return n_rings, n_parts


def main():
    door = [(0, 3000.0, DOOR)]
    door_and_windows = door + [(1, 2000.0, WINDOW), (3, 2000.0, WINDOW)]

    print(f"\nBuilding-scale bead: {W:.0f} mm.  Room {ROOM[0]:.0f} x "
          f"{ROOM[1]:.0f} mm.\n")

    print("BELOW THE SILL (z < %.0f) — only the door is open" % SILL)
    report("solid wall, no openings", 2 * W, [])
    report("one bead thick, door", 1 * W, door)
    report("two beads thick, door", 2 * W, door)
    report("four beads thick, door", 4 * W, door)

    print("BETWEEN SILL AND HEADER (%.0f < z < %.0f) — door + two windows"
          % (SILL, HEADER))
    report("two beads thick, 3 openings", 2 * W, door_and_windows)
    report("four beads thick, 3 openings", 4 * W, door_and_windows)

    print("ABOVE THE HEADER (z > %.0f) — everything closes again" % HEADER)
    report("two beads thick, no openings", 2 * W, [])


if __name__ == "__main__":
    main()
