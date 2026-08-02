#!/usr/bin/env python3
"""Draw the curve so I can LOOK at it before claiming anything about it."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
from PIL import Image, ImageDraw                            # noqa: E402
from shapely.geometry import Point, Polygon                 # noqa: E402

from cursive.fill import hcycle as HC                       # noqa: E402

OUT = pathlib.Path("/home/ivy/Downloads")


def draw(name, region, spacing, px=1100, weight=None):
    pts, st = HC.cycle(region, spacing, weight=weight)
    if pts is None:
        print(f"{name}: nothing")
        return
    minx, miny, maxx, maxy = region.bounds
    pad = 3.0
    span = max(maxx - minx, maxy - miny) + 2 * pad
    s = px / span

    def T(p):
        return ((p[0] - minx + pad) * s, px - (p[1] - miny + pad) * s)

    im = Image.new("RGB", (px, px), (14, 14, 18))
    dr = ImageDraw.Draw(im)

    # the region outline, faint
    for ring in [region.exterior, *region.interiors]:
        dr.line([T(p) for p in ring.coords], fill=(60, 60, 72), width=2)

    # the curve, coloured along its length so you can see it is ONE stroke
    n = len(pts)
    xy = [T(p) for p in pts] + [T(pts[0])]
    for i in range(n):
        t = i / n
        c = (int(40 + 215 * t), int(220 - 120 * t), int(255 - 180 * t))
        dr.line([xy[i], xy[i + 1]], fill=c, width=2)

    dr.ellipse([*[v - 7 for v in xy[0]], *[v + 7 for v in xy[0]]],
               outline=(255, 255, 255), width=3)

    f = OUT / f"hcycle_{name}.png"
    im.save(f)
    print(f"{name:12s} {st['visited']}/{st['subcells']} sub-cells  ->  {f}")
    return f


if __name__ == "__main__":
    sp = 0.42
    disc = Point(0, 0).buffer(20.0, quad_segs=128)
    annulus = disc.difference(Point(0, 0).buffer(5.0, quad_segs=64))
    two = (disc.difference(Point(-8, 0).buffer(4.0, quad_segs=64))
               .difference(Point(8, 3).buffer(3.0, quad_segs=64)))
    ell = Polygon([(0, 0), (30, 0), (30, 10), (10, 10), (10, 30), (0, 30)])

    draw("annulus", annulus, sp)
    draw("two_holes", two, sp)
    draw("L", ell, sp)
