"""Score a toolpath, then search for a better one instead of guessing.

Ivy: *"why don't you make a solver for this? Have it run a bunch of tries? Also
you don't have to start and stop on an edge necessarily."*

Both are corrections of how I was working. I made about eight hand-reasoned
choices in a row -- blend or step between contours, where the frayed tail goes,
whether to close the outer ring, which family runs first -- and got most of them
wrong until a picture showed me. Every one of those is a parameter, and the
thing that tells you whether a parameter is right is a NUMBER, not my opinion.
So: define what a good toolpath is, generate candidates, score them, keep the
best.

And the second one is a constraint I invented and never questioned. Nothing
requires the curve to begin or end on the boundary. Letting it start anywhere
is a whole axis of the search space I had closed off by assumption.

WHAT MAKES A TOOLPATH GOOD, in the order the plastic cares:

    stops       how many times extrusion stops. The whole claim. One curve is
                zero. This dominates everything else.
    coverage    fraction of the region actually under a bead. Holes are the one
                defect no amount of smoothness excuses.
    overlap     plastic planned twice. Beads deliberately overlap by
                (w - spacing) to fuse, so the baseline is not zero -- what is
                penalised is excess over that.
    corners     weighted by the speed each one forces. A 180-degree reversal is
                a dead stop even when the path is connected; a gentle curve
                costs nothing. Scored by cornering speed, not by angle count.
    length      tie-breaker only. A shorter path is faster, but not at the
                price of any of the above.

The weights are deliberately steep rather than balanced: this is a lexicographic
preference wearing a scalar's clothes, because "slightly fewer corners" must
never buy "a hole in the part".
"""
import math

import numpy as np


def score(paths, region, w, spacing, accel=2000.0, jd=0.08):
    """Grade a candidate. Lower is better; the breakdown is the useful part."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    paths = [np.asarray(p, float) for p in paths if len(np.asarray(p)) >= 2]
    if not paths:
        return dict(total=float("inf"), stops=999, coverage=0.0, overlap=1.0,
                    slow=999, length=0.0)

    length = sum(float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
                 for p in paths)
    beads = unary_union([LineString(p).buffer(w * 0.5, cap_style=2,
                                              join_style=2) for p in paths])
    covered = beads.intersection(region).area
    coverage = covered / region.area if region.area else 0.0

    # excess overlap: beads are MEANT to overlap by (w - spacing) to fuse, so
    # a perfectly packed fill already lays length*spacing of new area
    ideal = length * spacing
    overlap = max(0.0, (ideal - beads.area) / ideal) if ideal else 0.0

    # corners, priced by the speed each one forces
    slow = 0
    for p in paths:
        d = np.diff(p, axis=0)
        n = np.linalg.norm(d, axis=1)
        ok = n > 1e-9
        d, n = d[ok], n[ok]
        if len(d) < 2:
            continue
        c = np.clip((d[:-1] * d[1:]).sum(1) / (n[:-1] * n[1:]), -1, 1)
        a = np.arccos(c)
        ca = np.cos(a / 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            v = np.sqrt(np.maximum(accel * jd * ca / (1 - ca), 0.0))
        v = np.nan_to_num(v, posinf=1e9)
        slow += int((v < 50.0).sum())

    # SEAMS. Ivy: "better NOT to start or end on an edge actually. no seams
    # that way." A curve that begins or ends ON the outer contour puts a
    # start/stop on the visible surface, and that IS the seam -- pressure
    # drops at one and builds at the other, in the same place on every layer,
    # so it stacks into a line up the side of the part.
    #
    # This was not in the objective until she said it, which meant the solver
    # ranked a construction with two seams ABOVE one with none and I could not
    # see why. A criterion that lives only in my head cannot be optimised. If
    # it matters, it is a term.
    edge = region.exterior if hasattr(region, "exterior") else None
    seam = 0
    if edge is not None:
        from shapely.geometry import Point
        for p in paths:
            for end in (p[0], p[-1]):
                if edge.distance(Point(end)) < w:
                    seam += 1

    stops = len(paths) - 1        # one curve == zero stops
    total = (1000.0 * stops
             + 500.0 * max(0.0, 0.999 - coverage) * 100.0
             + 120.0 * seam
             + 50.0 * overlap * 100.0
             + 0.10 * slow
             + 0.001 * length)
    return dict(total=total, stops=stops, coverage=coverage, overlap=overlap,
                seam=seam, slow=slow, length=length)


def search(region, w, spacing, build, variants, verbose=True):
    """Run every variant through `build`, score it, return them ranked.

    `build(region, w, spacing, **variant) -> list of paths`.
    """
    rows = []
    for v in variants:
        try:
            paths = build(region, w, spacing, **v)
        except Exception as e:                       # a variant may not apply
            rows.append((dict(total=float("inf"), error=str(e)[:60]), v))
            continue
        if paths is None:
            rows.append((dict(total=float("inf"), error="None"), v))
            continue
        if isinstance(paths, np.ndarray):
            paths = [paths]
        rows.append((score(paths, region, w, spacing), v))
    rows.sort(key=lambda r: r[0]["total"])
    if verbose:
        print(f"{'total':>9} {'stops':>6} {'cover':>7} {'seam':>5} "
              f"{'ovlap':>7} {'slow':>6} {'len':>8}   variant")
        for sc, v in rows:
            if sc["total"] == float("inf"):
                print(f"{'--':>9} {'':>6} {'':>7} {'':>7} {'':>6} {'':>8}   "
                      f"{v}  [{sc.get('error', '')}]")
                continue
            print(f"{sc['total']:9.1f} {sc['stops']:6d} "
                  f"{100 * sc['coverage']:6.2f}% {sc['seam']:5d} "
                  f"{100 * sc['overlap']:6.2f}% "
                  f"{sc['slow']:6d} {sc['length']:8.1f}   {v}")
    return rows
