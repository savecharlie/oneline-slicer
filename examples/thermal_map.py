#!/usr/bin/env python3
"""RETURN TIME: how old is the plastic you are landing against?

    python3 examples/thermal_map.py out.gcode

Cursive plans in space. The printbed does not. On the bed a bead is a liquid
that becomes a solid over about a second, and whether the pass you are laying
now is supported or displaced depends on ONE quantity that no existing check in
this repo measures: the AGE of the nearest already-laid material at the moment
you touch it. Call it the return time.

Ivy: *"planet printbed is a concept. we're evolving the slicer to suit physics
and fdm and cursive and such."* This is the first instrument for that planet.

Two return times, and they answer different questions:

  IN-LAYER   age of the nearest neighbouring PASS, excluding the bead you are
             currently trailing behind you. Answers "am I laying against a
             solid or displacing a liquid?" Short = the piping-bag bulge.
  CROSS-LAYER age of the material directly below. Answers "am I building on a
             floor or sinking into one?"

INSTRUMENT NOTES -- read before believing any number (see the cairn's
INSTRUMENTS LIE):

  * `cursive/motion.py:parse` reads only G0/G1 and SILENTLY DROPS G2/G3. On an
    arc-emitted file that discards 41.5% of layer 0's length. This module
    flattens arcs into chords of at most ARC_TOL mm and validates the arc
    fraction it recovers against that known 41.5%.
  * Time comes from the trapezoidal planner in `motion.simulate` (accel +
    junction deviation), NOT length/feedrate. Short segments are dominated by
    acceleration, and after arc flattening nearly every segment is short, so
    length/feedrate would understate time badly.
  * A point's own bead is trivially adjacent to it. Neighbours are excluded
    within SELF_MM of path arc length behind the current point -- otherwise
    every measurement returns "the material I laid 4 milliseconds ago", which
    is true and useless.
  * The nearest neighbour in SPACE is not the one that matters; the YOUNGEST
    one within reach is, because it is the softest. This takes the minimum age
    over the neighbourhood, not the age of the closest point.
"""
import math
import re
import sys

import numpy as np
from scipy.spatial import cKDTree

ARC_TOL = 0.05        # mm, max sagitta when flattening an arc
SAMPLE = 0.30         # mm, spacing of the sample points laid down along a bead
NEIGH_R = 0.90        # mm, "touching" radius -- 1.5 nominal beads
SELF_MM = 4.0         # mm of path behind me that is my own bead, not a neighbour
ACCEL = 10000.0       # mm/s^2, A1
JD = 0.05             # mm junction deviation


def flatten(path):
    """Every extruding move as straight chords: (x0,y0,x1,y1,len,feed,layer,width,was_arc).

    Arcs are subdivided so the chord error stays under ARC_TOL.
    """
    x = y = None
    feed = 100.0
    layer = -1
    width = None
    out = []
    for line in open(path):
        s = line.strip()
        if s.startswith("; CHANGE_LAYER"):
            layer += 1
        if s.startswith("; LINE_WIDTH:"):
            try:
                width = float(s.split(":")[1])
            except ValueError:
                pass
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        d = dict(re.findall(r"([XYZEFIJ])(-?[\d.]+)", s))
        if "F" in d:
            feed = float(d["F"]) / 60.0
        nx = float(d["X"]) if "X" in d else x
        ny = float(d["Y"]) if "Y" in d else y
        ext = "E" in d and float(d["E"]) > 0
        if None in (x, y, nx, ny):
            x, y = nx, ny
            continue

        if s.startswith(("G2 ", "G3 ")):
            i, j = float(d.get("I", 0.0)), float(d.get("J", 0.0))
            cx, cy = x + i, y + j
            r = math.hypot(i, j)
            a0 = math.atan2(y - cy, x - cx)
            a1 = math.atan2(ny - cy, nx - cx)
            da = a1 - a0
            if s.startswith("G2"):
                while da > 0:
                    da -= 2 * math.pi
            else:
                while da < 0:
                    da += 2 * math.pi
            # chord count from the sagitta tolerance
            if r > 1e-9:
                dmax = 2 * math.acos(max(min(1 - ARC_TOL / r, 1.0), -1.0))
                n = max(int(abs(da) / max(dmax, 1e-6)) + 1, 1)
            else:
                n = 1
            px, py = x, y
            for k in range(1, n + 1):
                a = a0 + da * k / n
                qx, qy = cx + r * math.cos(a), cy + r * math.sin(a)
                seg = math.hypot(qx - px, qy - py)
                if seg > 1e-9:
                    out.append((px, py, qx, qy, seg, feed, layer, width, ext, True))
                px, py = qx, qy
        else:
            seg = math.hypot(nx - x, ny - y)
            if seg > 1e-9:
                out.append((x, y, nx, ny, seg, feed, layer, width, ext, False))
        x, y = nx, ny
    return out


def segment_times(segs):
    """Cumulative time at the END of every segment, trapezoidal with lookahead-1.

    Same model as motion.simulate -- accel, junction deviation, entry/exit
    speeds -- but it keeps the running clock instead of only the total.
    """
    t = 0.0
    v = 0.0
    ends = np.empty(len(segs))
    for i, (ax, ay, bx, by, d, f, *_rest) in enumerate(segs):
        if i + 1 < len(segs):
            nx0, ny0, nx1, ny1 = segs[i + 1][:4]
            ux, uy = (bx - ax) / max(d, 1e-9), (by - ay) / max(d, 1e-9)
            nxv, nyv = nx1 - nx0, ny1 - ny0
            ln = math.hypot(nxv, nyv)
            if ln > 1e-9:
                cos = max(min(ux * nxv / ln + uy * nyv / ln, 1.0), -1.0)
                sin_half = math.sqrt(max((1 - cos) / 2, 0.0))
                if sin_half > 1e-6:
                    v_exit = min(math.sqrt(ACCEL * JD * (1 - sin_half) / sin_half), f)
                else:
                    v_exit = f
            else:
                v_exit = 0.0
        else:
            v_exit = 0.0
        v_peak = min(math.sqrt(max((2 * ACCEL * d + v * v + v_exit ** 2) / 2, 0)), f)
        d_acc = max((v_peak ** 2 - v * v) / (2 * ACCEL), 0)
        d_dec = max((v_peak ** 2 - v_exit ** 2) / (2 * ACCEL), 0)
        d_flat = max(d - d_acc - d_dec, 0)
        t += ((v_peak - v) / ACCEL + (v_peak - v_exit) / ACCEL
              + d_flat / max(v_peak, 1e-9))
        ends[i] = t
        v = v_exit
    return ends


def samples(segs, ends):
    """Point cloud along the EXTRUDING path: x, y, time, layer, arclen, width."""
    P = []
    arc = 0.0
    for k, (ax, ay, bx, by, d, f, layer, w, ext, _is_arc) in enumerate(segs):
        t0 = ends[k - 1] if k else 0.0
        t1 = ends[k]
        if ext:
            n = max(int(d / SAMPLE), 1)
            for m in range(n):
                u = (m + 0.5) / n
                P.append((ax + (bx - ax) * u, ay + (by - ay) * u,
                          t0 + (t1 - t0) * u, layer, arc + d * u, w if w else 0.0))
        arc += d
    return np.array(P) if P else np.empty((0, 6))


def return_times(P):
    """Per-point: age of the youngest OTHER material within NEIGH_R.

    In-layer excludes my own bead (within SELF_MM of arc length behind me).
    Cross-layer looks at the layer below, at any arc length.
    """
    inlayer = np.full(len(P), np.nan)
    gap = np.full(len(P), np.nan)      # arc length back to that youngest neighbour
    below = np.full(len(P), np.nan)
    layers = P[:, 3].astype(int)
    for L in np.unique(layers):
        m = layers == L
        idx = np.flatnonzero(m)
        pts = P[idx, :2]
        tree = cKDTree(pts)
        pairs = tree.query_ball_point(pts, NEIGH_R)
        t = P[idx, 2]
        arc = P[idx, 4]
        for a, nb in enumerate(pairs):
            best = np.inf
            best_gap = np.nan
            for b in nb:
                if t[b] >= t[a]:              # not laid yet
                    continue
                if arc[a] - arc[b] < SELF_MM:  # my own trailing bead
                    continue
                if t[a] - t[b] < best:
                    best = t[a] - t[b]
                    best_gap = arc[a] - arc[b]
            if np.isfinite(best):
                inlayer[idx[a]] = best
                gap[idx[a]] = best_gap

        if L - 1 in layers:
            mb = layers == L - 1
            ib = np.flatnonzero(mb)
            tb = cKDTree(P[ib, :2])
            dist, near = tb.query(pts, k=1)
            ok = dist < NEIGH_R
            below[idx[ok]] = P[idx[ok], 2] - P[ib[near[ok]], 2]
    return inlayer, below, gap


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else (
        "/home/ivy/Desktop/stargate/3D_Models/trilat/coin_g2.0.gcode")
    print(f"file: {path}\n")

    segs = flatten(path)
    ends = segment_times(segs)
    P = samples(segs, ends)

    # ---- validate the instrument before believing anything it says ----
    ext = [s for s in segs if s[8]]
    L0 = [s for s in ext if s[6] == 0]
    arc_frac = (sum(s[4] for s in L0 if s[9]) / max(sum(s[4] for s in L0), 1e-9))
    w0 = np.array([s[7] for s in L0 if s[7]])
    # Only claim to be validating when this IS the file the cairn's numbers
    # were measured on. Printing "cairn: 41.5%" beside a different part's
    # arc fraction invites reading a coincidence as a check.
    is_ref = "coin_g2.0" in path
    print("VALIDATION against the cairn's known answers for coin_g2.0"
          if is_ref else
          "SHAPE OF THE FILE (not a validation -- this is not coin_g2.0)")
    print(f"  layers seen               {len(set(s[6] for s in ext))}")
    print(f"  layer-0 arc fraction      {arc_frac*100:.1f}%"
          + ("   (cairn: 41.5%)" if is_ref else ""))
    print(f"  layer-0 commanded width   {w0.min():.3f}-{w0.max():.3f} mm"
          + ("   (cairn: 0.597-0.848 unclamped)" if is_ref else ""))
    print(f"  total path                {sum(s[4] for s in segs):.0f} mm")
    print(f"  modelled print time       {ends[-1]/60:.1f} min   "
          f"(header says 9.0 min model time)")
    print(f"  sample points             {len(P):,}\n")

    inl, bel, gap = return_times(P)
    layers = P[:, 3].astype(int)

    # Is the "youngest neighbour" a real adjacent PASS, or just my own bead
    # sneaking past the SELF_MM cut? If these gaps pile up at SELF_MM the
    # headline number is an artifact of my own exclusion rule, not physics.
    g = gap[np.isfinite(gap)]
    near_cut = (g < SELF_MM * 1.5).mean() * 100
    print(f"SELF-ADJACENCY CHECK   arc gap to the youngest neighbour: "
          f"p05 {np.percentile(g,5):.1f}  median {np.median(g):.1f}  mm")
    print(f"  within 1.5x the {SELF_MM:.0f} mm self-cut: {near_cut:.1f}%  "
          f"-> {'ARTIFACT, do not trust' if near_cut > 25 else 'real adjacent passes'}\n")

    print("IN-LAYER RETURN TIME  (age of the neighbouring pass you land against)")
    print("  `cover` is the share of the layer that HAS a neighbour within")
    print("  NEIGH_R at all. On sparse layers most points have none -- there is")
    print("  nothing to land against -- so their age stats describe a small")
    print("  near-wall population and are NOT comparable to a solid layer's.")
    print("  layer   n   cover    p05      p50      p95     min   frac under 1s")
    for L in sorted(set(layers)):
        sel = layers == L
        v = inl[sel & np.isfinite(inl)]
        if not len(v):
            continue
        cover = len(v) / max(sel.sum(), 1) * 100
        print(f"  {L:5d} {len(v):6d} {cover:5.0f}%  {np.percentile(v,5):7.2f}  "
              f"{np.percentile(v,50):7.2f}  {np.percentile(v,95):7.2f}  "
              f"{v.min():6.2f}   {(v<1.0).mean()*100:5.1f}%")

    print("\nBY LOOP LENGTH  (the law, stated without reference to the part)")
    print("  Return time is the length of path back to the neighbouring pass,")
    print("  divided by speed. On a disc that length is 2*pi*r, which makes it")
    print("  LOOK like a radius effect -- that is the coin talking, not physics.")
    print("  The general quantity is the local contour perimeter, measured here")
    print("  directly off the path as the arc gap. Works on any geometry.")
    ok = np.isfinite(inl)
    edges = np.percentile(gap[ok], np.linspace(0, 100, 9))
    print("\n   loop length (mm)      n     median age    frac under 1s")
    for a, b in zip(edges[:-1], edges[1:]):
        m = ok & (gap >= a) & (gap < b)
        if m.sum() < 20:
            continue
        print(f"  {a:6.1f} - {b:6.1f} {m.sum():7d}    {np.median(inl[m]):7.2f} s"
              f"      {(inl[m]<1.0).mean()*100:5.1f}%")
    print(f"\n  implied mean speed along the loop: "
          f"{np.median(gap[ok] / inl[ok]):.0f} mm/s")
    print("  So: any feature whose contour is shorter than "
          f"{np.median(gap[ok]/inl[ok]) * 1.0:.0f} mm is laid onto material")
    print("  under 1 s old -- a bore, a neck, a thin tower, or ANY small part.")

    print("\nCROSS-LAYER  (age of the floor under you)")
    v = bel[np.isfinite(bel)]
    if len(v):
        print(f"  p05 {np.percentile(v,5):.1f} s   median {np.median(v):.1f} s"
              f"   min {v.min():.1f} s")
        # A floor zero seconds old can only be the layer JOIN -- the first
        # point of a layer landing on the last point of the one below.
        young = np.isfinite(bel) & (bel < 1.0)
        print(f"  under 1 s: {young.sum()} points "
              f"({young.mean()*100:.2f}% of the part)")
        if young.any():
            # Where in its own layer does each young point sit? If they cluster
            # at the START of a layer they are the join -- the first bead of a
            # layer landing on the last bead of the one below. Part-independent:
            # no radius, no assumption that the part is round.
            frac = np.empty(young.sum())
            yl = layers[young]
            ya = P[young, 4]
            for L in np.unique(yl):
                m = layers == L
                a0, a1 = P[m, 4].min(), P[m, 4].max()
                sel = yl == L
                frac[sel] = (ya[sel] - a0) / max(a1 - a0, 1e-9)
            print(f"    position within their layer: median {np.median(frac)*100:.1f}% "
                  f"of the way through, {(frac < 0.02).mean()*100:.0f}% in the first 2%")
            print("    -> the layer join, landing on molten material")


if __name__ == "__main__":
    main()
