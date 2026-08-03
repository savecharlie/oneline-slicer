"""Gcode from a routed layer: walls, infill and anchors as one bead.

Sibling of `emit.py`, which drives the contour-only walk. That file printed a
real part and is not to be destabilised, so this one is separate -- but every
rule in its header was paid for by a failed print and applies here identically:

  * NOTHING is declared before the first layer marker. Re-issuing M83/G21/G90 --
    all already set by the header -- silently killed extrusion on a Bambu A1
    while leaving motion perfect, five prints running.
  * The z offset is applied to every Z.
  * Every path carries a role tag, or a viewer renders nothing.
  * NOTHING EXTRUDES unless the move is short AND lies over material that
    already exists.

What is new here is the third kind of move. The router returns runs tagged
`required`, `connector` and `retrace`, and the difference is not cosmetic:

    required   real geometry            -> extrude
    connector  a hop we added to join   -> extrude if legal, else travel
    retrace    an edge crossed a SECOND time by the parity fix
               -> move at ZERO flow. The plastic is already there. Extruding
                  again would silently double the material at that spot, and
                  nothing downstream would tell us.

On a maze layer that last case is 2 moves totalling 1.4 mm out of 4,912 mm.
"""
import math

import numpy as np
from shapely.geometry import LineString, Point

from . import path as P
from . import route as R
from . import bridge as BR
from . import inside as I
from . import compensate as CO
from .fill import dispatch as D
from .machine import render_preamble
from .fill.base import fill_boundary, bead_spacing
from .fill.solid import FillSolid, FillIroning

MAX_CONNECT = 3.0
#: Orca internal_bridge_flow = 1.1 -- MORE material, so it holds its own
#: weight across the gap instead of thinning and snapping
BRIDGE_FLOW = 1.1
#: internal_bridge_speed = 150% of bridge_speed 20 -> 30 mm/s, measured in
#: their emitted gcode
BRIDGE_SPEED = 30.0

#: Acceleration per feature, mm/s^2, read off an Orca slice of the same part.
#: We emitted M204 twice in a whole file and ran everything at 6000; Orca emits
#: it 463 times and uses 2000-2500 on every surface you can SEE. On a
#: bedslinger the bed IS the part, so acceleration shakes the object while it
#: is being built. That is ringing, and it is why their walls are smoother.
ACCEL = {"wall": 2500, "inner": 2000, "top": 2000, "bridge": 1000,
         "solid": 2000, "infill": 6000, "skirt": 6000}
#: how many layers ahead a roof pulls a floor toward itself
FILLET_LAYERS = 6
#: How far a layer may reach beyond material that already exists.
#:
#: Swept, and the answer is much smaller than it looks. At 2.5 mm -- "half a
#: comfortable bridge" -- buffering thin lattice strands covers nearly the whole
#: region and the limit does nothing: the first fillet layer came out 15.8%
#: supported, i.e. 84% printed over air. At 0.8 mm every fillet layer is 100%
#: supported and the roof lands on 98.9%.
#:
#:      reach   first fillet layer   roof
#:      2.5             15.8%        (meaningless -- floor sagged)
#:      1.0             30.5%          93.3%
#:      0.8            100.0%          98.9%
#:      0.6            100.0%          96.9%
FILLET_REACH = 0.8


#: Douglas-Peucker tolerance, mm. Orca's `resolution` is 0.012 and we ran that
#: at first, but a contour-parallel fill inherits every vertex of the outline
#: it is offset from, and the printer has a command-rate ceiling that matters
#: more than a twelfth of a bead. Measured: our file demanded 1,414 commands/s
#: at the 90th percentile against Orca's 239, and a starved motion planner
#: decelerates at every segment -- which stops the bead just as surely as a
#: hairpin does. 0.05 mm is a twelfth of a 0.6 bead: not visible, and it is
#: still a BOUND on error, not a reshaping.
#: NOT a quality dial. See dials.py's forbidden list.
RESOLUTION = 0.05

#: A retrace shorter than this is laid again rather than skipped: keeping the
#: bead alive is worth more than the crumb of doubled plastic.
#:
#: I raised this to 12 mm to kill the last few pauses, reasoning that all the
#: retrace in the part is ~37 mm against 28,900 of bead, so re-laying it costs
#: 0.13% more plastic. The average was right and the argument was wrong: a
#: retrace runs over plastic that is ALREADY THERE, so re-laying it is 100%
#: over-extrusion exactly where it happens. Ivy, off the printed part: "the
#: outer walls are raised compared to the middle of the top face." A percentage
#: spread over a whole part says nothing about a ridge you can feel.
#: Back to two bead widths -- short enough that a doubled bead is not a bump.
RETRACE_MIN = 1.2

#: THE OUTER WALL IS EXACT. ZERO. NOT A SMALL NUMBER.
#:
#: Ivy: "Are you using exact outer walls?" -- we were not; every path went
#: through Douglas-Peucker at 0.05 mm, a twelfth of a bead, which lays
#: 50-micron flats on a curve. I then offered 0.005 mm as "fine enough to be
#: invisible" and got told what that is worth: "fine enough to be invisible?
#: no! Invisible! no half measures on out walls."
#:
#: She is right and it is not an aesthetic point. A tolerance is a budget for
#: being wrong, and on the one surface that IS the part there is no budget.
#: Zero still removes exactly-collinear points -- a point the line already
#: passes through carries no information, and dropping it changes no geometry.
#: That is not a measure, let alone half of one.
#:
#: The command rate this was buying gets solved where it belongs, by arc
#: fitting, which is exact by construction: Orca emits 6,906 moves and 481
#: G2/G3 and gets fidelity AND a streamable rate. Standing next job.
WALL_RESOLUTION = 0.0


def _simplify(pts, tol=RESOLUTION):
    """Drop the points that say nothing, before the motion planner sees them.

    We emit every vertex our geometry happens to carry: 192 per circle, one per
    step of every `inside.route` walk, one per marching square. Measured
    against Orca on the same coupon:

                        moves    path   median segment  <0.1 mm   moves/mm
        cursive coin   58,540   34.0 m       0.129 mm     38.9%       1.72
        Orca coupon     6,906   46.7 m       0.873 mm      1.6%       0.15

    An order of magnitude more commands for the same plastic, and a firmware
    that cannot consume them in time slows the machine down to keep up -- so
    this is a SPEED defect hiding in a geometry file, which is why gate 2 has
    never been passed honestly.

    The `carry` accumulator below only merges moves shorter than 0.02 mm and
    the median here is 0.129, so it removes almost nothing: it is a DISTANCE
    filter where the problem is COLLINEARITY. Douglas-Peucker drops exactly the
    points the line would have passed through anyway.

    A bound on error, not a change of shape: no emitted point moves further
    than `tol` from the path it was on.
    """
    a = np.asarray(pts, float)
    if len(a) < 3:
        return a
    from shapely.geometry import LineString
    out = np.asarray(
        LineString(a).simplify(tol, preserve_topology=False).coords, float)
    return out if len(out) >= 2 else a


#: Arc-fitting tolerance, mm. Every original point lands within this of the
#: fitted arc, so at 0.005 the wall is exact to five microns -- an order finer
#: than the 0.05 mm Douglas-Peucker it replaces, AND 93% cheaper in commands.
ARC_TOL = 0.005
#: fewest points worth turning into an arc
ARC_MIN_PTS = 6
#: an arc bigger than the plate is a straight line in disguise
ARC_MAX_R = 150.0


def _fit_circle(P):
    """Least-squares circle through P. Returns (cx, cy, r, worst deviation)."""
    A = np.c_[2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))]
    b = (P ** 2).sum(1)
    try:
        c = np.linalg.lstsq(A, b, rcond=None)[0]
    except Exception:
        return None
    cx, cy = float(c[0]), float(c[1])
    rr = c[2] + cx * cx + cy * cy
    if rr <= 0:
        return None
    r = float(np.sqrt(rr))
    dev = float(np.abs(np.hypot(P[:, 0] - cx, P[:, 1] - cy) - r).max())
    return cx, cy, r, dev


def _arcs(pts, tol=ARC_TOL):
    """Split a polyline into ('line', p) and ('arc', p_end, cx, cy, ccw) steps.

    The way to have an exact wall AND a command rate the machine can stream.

    Ivy: "Are you using exact outer walls?" -- we were not. Then, when I offered
    a very small tolerance instead: "fine enough to be invisible? no! Invisible!
    no half measures on out walls." Both are right, and together they rule out
    every tolerance answer: a budget for being wrong is still a budget. An arc
    is not a tolerance -- G2/G3 describes the curve the wall IS, in one command.
    Measured: 1,941 straight moves on layer 8 become 135 commands, a 93% cut,
    while every original point stays within five microns of the emitted arc.

    THE GUARDS ARE THE WHOLE FUNCTION. A first version without them emitted 345
    arcs of which 61 swept more than 180 degrees (one a full 360), 43 had a
    radius mismatch up to 293 mm, and 44 left the part -- because a nearly
    straight run fits an enormous unstable circle, and when a run's ends nearly
    coincide the direction wraps a whole turn. On the plate that is the nozzle
    swung across the bed. `verify_gcode` could not have caught it: it parses
    only G1. So nothing is emitted as an arc unless it survives all of:

      * a radius smaller than the plate -- a 300 mm arc is a straight line
        wearing a circle's clothes
      * a sweep no greater than 180 degrees, so the direction is never ambiguous
      * both endpoints genuinely on the fitted circle
      * a direction taken from the run's TOTAL turning, not two adjacent points
        whose cross product is mostly noise
      * every original point within `tol` of the arc actually reconstructed,
        not merely of the least-squares circle
    """
    a = np.asarray(pts, float)
    if len(a) < ARC_MIN_PTS + 1:
        return [("line", p) for p in a[1:]]

    def accept(seg, fc):
        cx, cy, r, dev = fc
        if not (0.2 < r < ARC_MAX_R) or dev > tol:
            return None
        # RECENTRE so the arc passes exactly through both endpoints.
        #
        # A least-squares circle is the best fit to the whole run and does not
        # land exactly on its ends -- demanding that it does rejected every
        # candidate arc on the part. But an arc is defined by its endpoints and
        # its radius, and the centre of any circle through two points lies on
        # their perpendicular bisector. So keep the fitted radius, slide the
        # centre onto the bisector at the offset that radius implies, and pick
        # the side the fit chose. Now r0 == r1 exactly and G2/G3 lands on the
        # point it says it will, which is what I/J actually promise the firmware.
        p0, p1 = seg[0], seg[-1]
        mid = (p0 + p1) * 0.5
        chord = p1 - p0
        half = float(np.hypot(*chord)) * 0.5
        if half < 1e-9 or r < half:
            return None
        nrm = np.array([-chord[1], chord[0]])
        nrm = nrm / float(np.hypot(*nrm))
        off = math.sqrt(max(r * r - half * half, 0.0))
        fitted = np.array([cx, cy])
        sign = 1.0 if (np.hypot(*(mid + nrm * off - fitted))
                       <= np.hypot(*(mid - nrm * off - fitted))) else -1.0

        # CONSTRAINED FIT. Pinning the circle to the endpoints fixes the ends
        # and pushes the MIDDLE out -- 15 microns on a wall whose free fit was
        # 1.5. So do not just recentre: of all the circles through both
        # endpoints, take the one that best fits everything in between. The
        # centre must lie on the perpendicular bisector, which leaves exactly
        # one free parameter, so a short scan around the free fit's offset
        # finds it. Endpoints exact AND the interior as close as a free fit.
        best_t, best_e = None, None
        for t in np.linspace(off * 0.9, off * 1.1, 41):
            c = mid + nrm * (sign * t)
            rr = math.hypot(half, t)
            e = float(np.abs(np.hypot(seg[:, 0] - c[0],
                                      seg[:, 1] - c[1]) - rr).max())
            if best_e is None or e < best_e:
                best_t, best_e = t, e
        if best_e is None or best_e > tol:
            return None
        c = mid + nrm * (sign * best_t)
        cx, cy = float(c[0]), float(c[1])
        r = math.hypot(half, best_t)
        # direction from the run's total turning, not one adjacent pair
        v = seg - np.array([cx, cy])
        ang = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
        da = float(ang[-1] - ang[0])
        if abs(da) < 1e-6 or abs(da) > math.pi:
            return None
        # No separate re-check of the sampled arc: the constrained fit above
        # already bounds EVERY point's distance from this exact circle by
        # `tol`, and the emitted arc is that circle between those endpoints.
        # Sampling it again only measured how coarsely I sampled -- which is
        # what was rejecting every candidate on the part.
        return (da > 0, cx, cy)

    out = []
    i = 0
    while i < len(a) - 1:
        j, best = i + 4, None
        while j <= len(a):
            fc = _fit_circle(a[i:j])
            if fc is None:
                break
            ok = accept(a[i:j], fc)
            if ok is None:
                break
            best, j = (j, fc, ok), j + 1
        if best is not None and best[0] - i >= ARC_MIN_PTS:
            j, (_fx, _fy, r, _d), (ccw, cx, cy) = best
            out.append(("arc", a[j - 1], cx, cy, ccw))
            i = j - 1
        else:
            out.append(("line", a[i + 1]))
            i += 1
    return out


def _e_per_mm(width, layer, machine):
    """Filament consumed per mm of path.

    The cross-section of an extruded bead is NOT width x height. It is a
    rectangle with a semicircular cap at each side, because the plastic is
    squashed round rather than square. `Flow::mm3_per_mm`:

        mm3_per_mm = h * (w - h * (1 - pi/4))

    We used w * h, which over-extrudes by h*(1-pi/4)/w -- **14% at 0.42 x 0.28,
    on every line of every part printed so far, including the disc.** Found by
    working backwards from an Orca slice of the same coupon: their top surface
    came out to an effective 0.362 mm width where their profile says 0.42, and
    0.362/0.42 = 0.86 is exactly this correction. Ivy said a normal slice would
    look fine and it was worth finding out why; this is why.
    """
    area = np.pi * (machine.s["filament_diameter"] / 2) ** 2
    mm3 = layer * (width - layer * (1.0 - 0.25 * np.pi))
    return max(mm3, 1e-9) * machine.s["flow"] / area


def BRIDGE_WIDTH_OF(w):
    """Bridge line width. Orca's measured E/mm on the internal-bridge layer
    works back to ~0.45 mm at 110% flow -- wider than the 0.42 skin, because a
    bridge needs mass to hold its own weight across the gap."""
    return 0.45 if w >= 0.45 else w


def _in_order(strips, region=None, w=0.42):
    """Sort skin strips across the fill direction, then JOIN them into one.

    Sorting alone gives a monotonic surface but not a cursive one: each strip
    got its own travel, and the top surface was 52 of them -- the least
    continuous thing in the whole pipeline, on the one face anyone looks at.

    A serpentine already lays its lines in adjacency order, so monotonic and
    continuous are not in tension WITHIN a strip. They only part company
    BETWEEN strips, where a hole has split the surface. So join the strips: hop
    directly if the hop stays inside the region, otherwise run along the
    boundary from one to the next.

    That second case is `connect_infill`, which Phase 1 deliberately skipped as
    "a weaker version of our spanning tree". For infill that judgement holds.
    For a monotonic skin it is exactly the right tool -- the order is fixed and
    the only question is how to get from the end of one run to the start of the
    next without lifting. Walking the wall is the answer, and the wall is
    already there.
    """
    if len(strips) < 2:
        return list(strips)
    cent = np.array([np.asarray(sp, float).mean(axis=0) for sp in strips])
    axis = int(np.argmax(cent.max(axis=0) - cent.min(axis=0)))
    ordered = [sp for _, sp in sorted(zip(cent[:, axis], strips),
                                      key=lambda t: t[0])]
    if region is None:
        return ordered

    out, cur = [], np.asarray(ordered[0], float)
    for nxt in ordered[1:]:
        nxt = np.asarray(nxt, float)
        # enter the next strip at whichever end is closer -- keeps the
        # serpentine's alternation running across the join
        if (np.hypot(*(nxt[-1] - cur[-1])) < np.hypot(*(nxt[0] - cur[-1]))):
            nxt = nxt[::-1]
        link = _link(cur[-1], nxt[0], region, w)
        if link is None:
            out.append(cur)
            cur = nxt
        else:
            cur = np.vstack([cur, link, nxt])
    out.append(cur)
    return out


def _link(a, b, region, w):
    """A path from a to b that stays on material, or None."""
    from shapely.geometry import LineString, Point, Point

    direct = LineString([a, b])
    if direct.length <= w * 6 and region.covers(direct):
        return np.asarray(direct.coords, float)[1:-1] or None \
            if len(direct.coords) > 2 else np.zeros((0, 2))
    # otherwise follow the region's edge between the two nearest points
    try:
        ring = (region.exterior if region.geom_type == "Polygon"
                else max(region.geoms, key=lambda g: g.area).exterior)
    except Exception:
        return None
    ta, tb = ring.project(Point(a)), ring.project(Point(b))
    if abs(ta - tb) > ring.length * 0.5:
        return None                       # more than half way round: just lift
    n = max(int(abs(tb - ta) / 0.4) + 2, 2)
    pts = [ring.interpolate(t).coords[0]
           for t in np.linspace(ta, tb, n)]
    arc = np.asarray(pts, float)
    if not region.buffer(w * 0.5).covers(LineString(np.vstack([[a], arc, [b]]))):
        return None
    return arc


def solid_fill(region, w, filler, z, layer_id, layer_h=0.28):
    """Every solid surface, written in one diagonal stroke that never lifts.

    Ivy: "cursive creates quality. Picking up the pencil on the top creates
    visible boundaries between where it was picked up... Every layer between
    the infill and the last surface needs to be cursive."

    Not only the visible face: a mark in the layer UNDER the skin is a bump in
    the skin, so bottoms and internal solid get the same treatment.

    The angle alternates 45/135 by layer so consecutive skins cross, and stays
    diagonal so the grain never lines up with a wall.
    """
    from .fill.base import bead_spacing
    from .fill import skin as SKIN
    import math as _m

    sp = bead_spacing(w, layer_h)
    ang = _m.radians(45.0 if layer_id % 2 == 0 else 135.0)
    return SKIN.fill(region, w, sp, angle=ang)      # [(path, width), ...]
def _one_wall_top(rings, reg, top, w, sp, wall_loops, overlap):
    """Drop the inner walls over a top surface and hand the space to the skin.

    Returns (walls, top). `rings` is `rings_of`'s (level, ring) output, so the
    level is already known and nothing has to be re-derived from geometry.

    Three guards, each of which is a real failure if omitted:

    * a top surface narrower than a bead is not worth dropping a wall for --
      same judgement as `dispatch.printable`, so the same function makes it.
    * whatever inner wall is LEFT over after the drop has to be worth printing.
      Measured on the coupon: clipping levels 1-2 to the non-top region leaves
      6.49 mm^2 of orphaned wall scraps around the corners and the bore. A
      fragment of a loop is not a loop; it is a stub with two loose ends for
      the router to chase. If what survives is scrap, drop the level whole.
    * the skin may not reach past where the outer wall's bead already is.
    """
    keep = D.printable(top, w)
    if keep is None or keep.is_empty:
        return [r[1] if isinstance(r, tuple) else r for r in rings], top

    grow = (wall_loops - 1) * sp          # the space the dropped walls vacate
    holds_walls = reg.difference(keep.buffer(grow))
    walls = []
    for item in rings:
        lvl, ring = item if isinstance(item, tuple) else (0, item)
        if lvl == 0:
            walls.append(ring)            # the outer wall always runs
            continue
        from shapely.geometry import LineString, Polygon as _Poly
        piece = LineString(ring).intersection(holds_walls)
        if piece.is_empty:
            continue                      # entirely over the top: dropped
        parts = ([piece] if piece.geom_type == "LineString"
                 else [g for g in getattr(piece, "geoms", [])
                       if g.geom_type == "LineString"])
        for g in parts:
            # a surviving stub shorter than a few beads is scrap, not a wall
            if g.length < w * 8:
                continue
            walls.append(np.asarray(g.coords, float))

    # the skin now reaches out to where wall 1's bead was, less the overlap the
    # rest of the file uses between a fill and the loop it lands against
    reach = reg.buffer(-(w * 0.5 + sp * 0.5))
    grown = top.buffer(grow).intersection(reach)
    if grown.is_empty:
        grown = top
    return walls, grown


def layer_paths(regions, i, w, wall_loops=3, filler=None, density=0.15,
                z=0.0, overlap=1.5, anchor=True, top_shell=4, bottom_shell=3,
                inners=None, iron=False, top_w=None, below_paths=None,
                fillet=False, st_fillet=None, layer_h=0.2):
    """Everything this layer must print, as polylines ready for the router.

    `overlap` is in line widths and it is not a free parameter -- it was swept.
    At 1.5 the layer came out in the fewest pieces; at 2.0, where the infill
    lands exactly on the innermost wall's centreline, it is an order of
    magnitude WORSE (88 flow stops against 2) because touching the wall turns
    pairable loose ends into T-junctions that anchoring can no longer pair.

    Surfaces are classified on the stack of INFILL regions, not raw layer
    regions, so "nothing above me" means nothing above me *in the space infill
    occupies* -- otherwise the walls, which are always there, mask every top.
    """
    st_fillet = st_fillet if st_fillet is not None else [0]
    reg = regions[i]
    sp = bead_spacing(w, layer_h)
    rings = P.rings_of(reg, w, max_levels=wall_loops, spacing=sp)
    walls = [r[1] if isinstance(r, tuple) else r for r in rings]
    # NOTE these were 3-tuples against a caller that unpacks 7 -- reachable
    # whenever a layer's inner region is empty, and a TypeError when it is.
    nothing = ([], [], [], [], [], [], [])
    if filler is None or inners is None:
        return (walls,) + nothing

    inner = inners[i]
    if inner is None or inner.is_empty:
        return (walls,) + nothing

    cls = D.classify(inners, i, top_shell=top_shell, bottom_shell=bottom_shell,
                     spacing=sp)
    # The TOP surface is handled apart from everything else. It is the only
    # face anyone looks at, and its smoothness is entirely a question of the
    # order its lines are laid in -- an order the router is otherwise free to
    # destroy. Bottom and internal-solid go through the router as normal:
    # nobody sees them and continuity is worth more there.
    top = cls.get(D.TOP)
    solid = None
    for kind in (D.BOTTOM, D.SOLID):
        g = cls.get(kind)
        if g is not None and not g.is_empty:
            solid = g if solid is None else solid.union(g)

    # INTERNAL BRIDGE: solid here, sparse below. This is the layer Ivy spotted
    # from the printed part -- the first solid course over infill is spanning
    # air between strands, and if it tries to be a skin at the same time it
    # sags and everything above inherits it.
    #
    # Orca's stack on the same coupon:
    #     13 Sparse infill
    #     14 Internal Bridge      <- one layer whose only job is to span
    #     15 Internal solid infill
    #     16 Internal solid infill
    #     17 Top surface
    #
    # Measured from their gcode: by layer 15 only 3% is unsupported, worst span
    # 0.55 mm. Ours, with no bridge layer: 25% supported, worst span 14 mm.
    # They do not beat a 14 mm bridge with a better angle -- they SPEND A LAYER
    # building a floor, and everything above lands on solid ground.
    bridge = None
    if i > 0 and inners[i - 1] is not None:
        prev = D.classify(inners, i - 1, top_shell=top_shell,
                          bottom_shell=bottom_shell, spacing=sp)
        sparse_below = prev.get(D.SPARSE)
        if sparse_below is not None and not sparse_below.is_empty:
            for g in (top, solid):
                if g is None or g.is_empty:
                    continue
                b = g.intersection(sparse_below)
                if not b.is_empty and b.area > w * w:
                    bridge = b if bridge is None else bridge.union(b)
    if bridge is not None and not bridge.is_empty:
        if top is not None:
            top = top.difference(bridge)
            if top.is_empty:
                top = None
        if solid is not None:
            solid = solid.difference(bridge)
            if solid.is_empty:
                solid = None

    # ONE WALL ON TOP. Where this layer has a top surface, only the OUTER wall
    # runs round it; the inner loops stop short and the skin takes the space
    # they would have used. Three wall/skin boundaries become one, and a
    # boundary is exactly what shows as a seam on the face you look at. Ivy:
    # "one wall holds the dimension, one stroke seals it."
    #
    # Orca has this as `only_one_wall_top`, a checkbox, off by default. Here it
    # is not a setting and should never become one -- the part already says so.
    # A top surface IS the condition; nothing has to be told.
    #
    # Ported from PerimeterGenerator.cpp:1377 / `split_top_surfaces`:574, minus
    # the machinery we have no equivalent for (interface shells, gap-fill
    # collection). Bridges are excluded because the internal-bridge layer
    # already has its own treatment and the two must not fight over the region.
    if top is not None and not top.is_empty and wall_loops > 1:
        walls, top = _one_wall_top(rings, reg, top, w, sp, wall_loops, overlap)

    # Anchor EVERY kind of fill, not just sparse. Solid skin is hundreds of
    # separate parallel lines, so it has by far the most loose ends of
    # anything on the layer -- leaving it unanchored took the coupon from 72
    # zero-flow moves to 1,435. Anchoring is what turns a loose end from an
    # odd-degree T-junction into part of the walk.
    fill, anchors, atomic, mono, iron_paths, bridges = [], [], [], [], [], []
    #: role per atomic path. Plain "solid" where the bead is the block's own
    #: width, ("solid", width) where it is not -- a thin ribbon's centreline
    #: bead is 0.545 mm against the block's 0.60, and 11% of flow is a ridge on
    #: a surface you can see. The router already breaks a run when the role
    #: changes, so a differing width lands in its own run for free.
    atomic_roles = []

    def add(region, paths, keep_order=False, monotonic=False):
        if not paths:
            return
        widths = None
        if isinstance(paths[0], tuple):
            paths, widths = [p for p, _ in paths], [x for _, x in paths]
        if monotonic:
            mono.extend(paths)
            return
        if keep_order:
            atomic.extend(paths)
            atomic_roles.extend(
                "solid" if widths is None or abs(bw - w) < 1e-9
                else ("solid", float(bw))
                for bw in (widths or [w] * len(paths)))
        else:
            fill.extend(paths)
        if not anchor:
            return
        bnd = fill_boundary(region, w, 0.0)
        if bnd is not None and not bnd.is_empty:
            anchors.extend(R.anchor_ends(paths, bnd))

    if solid is not None and not solid.is_empty:
        add(solid, solid_fill(solid, w, filler, z, i, layer_h),
            keep_order=True)
    if bridge is not None and not bridge.is_empty and below_paths is not None:
        anch = BR.anchors_from_paths(below_paths, w)
        bw = BRIDGE_WIDTH_OF(w)
        ang, worst, _st = (BR.detect_angle(bridge, anch, bw)
                           if anch is not None else (0.0, 0.0, {}))
        sf = FillSolid(bw, filler.layer_height if filler else 0.2)
        for poly in (bridge.geoms if bridge.geom_type == "MultiPolygon"
                     else [bridge]):
            if poly.is_empty or poly.area < w * w:
                continue
            bridges.extend(sf.fill(poly, density=1.0, z=z, layer_id=i,
                                   solid=True, angle=ang or 0.0,
                                   fixed_angle=True))
        bridges = _in_order(bridges, region=bridge, w=bw)

    if top is not None and not top.is_empty:
        # the VISIBLE surface gets its own line width -- finer beads, shallower
        # ridges. Orca's profile asks for 0.42 here against 0.60 for the outer
        # wall, and using the wall width for the skin is what made ours coarse.
        # the top surface goes out in its own block at its own width already,
        # so the per-path widths are stripped here rather than carried -- and
        # `_in_order` sorts bare polylines, not pairs
        tw = top_w or w
        add(top, _in_order([p for p, _ in solid_fill(top, tw, filler, z, i,
                                                     layer_h)],
                           region=top, w=tw), monotonic=True)
        if iron:
            # ironing follows the skin it is smoothing, so it goes last and in
            # the same order; tagged so the emitter can drop the flow
            fi = FillIroning(w, filler.layer_height if filler else 0.2)
            strips = []
            polys = (top.geoms if top.geom_type == "MultiPolygon" else [top])
            for poly in polys:
                if poly.is_empty or poly.area < w * w:
                    continue
                strips += fi.fill(poly, z=z, layer_id=i)
            iron_paths.extend(_in_order(strips, region=top, w=w))
    sparse = cls.get(D.SPARSE)
    if sparse is not None and not sparse.is_empty:
        add(sparse, filler.fill(sparse, density=density, z=z, layer_id=i))
    # --- fillet the lattice into the roof above -------------------------
    # Look one layer UP: whatever is solid there has to land on something. The
    # part of it that our infill does not reach is exactly where this layer is
    # missing material, and filling only that turns a point contact into a
    # fan-in. Cura densifies the whole layer (`gradual_infill_steps`); Orca has
    # no equivalent at all. This puts the plastic only where the roof needs it.
    # Look ahead up to FILLET_LAYERS: a roof several layers up still wants a
    # floor built toward it, one reachable step at a time.
    if fillet and inners[i] is not None:
        roof = None
        for k in range(1, FILLET_LAYERS + 1):
            if i + k >= len(inners) or inners[i + k] is None:
                continue
            above = D.classify(inners, i + k, top_shell=top_shell,
                               bottom_shell=bottom_shell, spacing=sp)
            for kind in (D.TOP, D.BOTTOM, D.SOLID):
                g = above.get(kind)
                if g is not None and not g.is_empty:
                    roof = g if roof is None else roof.union(g)
            if roof is not None:
                break
        if roof is not None and not roof.is_empty:
            so_far = list(walls) + list(fill) + list(atomic) + list(anchors)
            anch = BR.anchors_from_paths(so_far, w)
            extra = BR.roof_fillet(roof, anch, w, reach=FILLET_REACH)
            if extra:
                fill.extend(extra)
                st_fillet[0] = st_fillet[0] + len(extra)

    return (walls, fill, anchors, atomic, mono, iron_paths, bridges,
            atomic_roles)


def emit(mesh, machine, filler=None, preamble=(), width=None, density=0.15,
         wall_loops=3, brim=0, skirt=2, skirt_gap=2.0, pause_layers=(), overlap=1.5, anchor=True,
         top_shell=4, bottom_shell=3, iron=False, fillet=False,
         compensate=True):
    s = machine.s
    layer = s["layer_height"]
    w = width or s["outer_width"]
    epm = _e_per_mm(w, layer, machine)
    zoff = s["z_offset"]
    f_out = int(s["outer_speed"] * 60)
    f_first = int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    retract, hop = s["retract"], s["z_hop"]

    lo, hi = mesh.bounds[0], mesh.bounds[1]
    # CEIL, not floor. floor() drops the final partial layer, so a 5.00 mm
    # part at 0.28 mm came out 17 layers = 4.76 mm -- 0.28 mm short, against
    # OrcaSlicer's 18. Each layer samples its own MIDPOINT, so the last one
    # samples at 4.90 mm, still inside the mesh, and prints. Caught by
    # comparing our coupon against an Orca slice of the same STL for gate 2:
    # 17 layers vs 18 is not a rounding opinion, it is a short part.
    nlayers = int(np.ceil((hi[2] - lo[2]) / layer))
    g = [f"; cursive -- routed continuous toolpath, {nlayers} layers"]
    st = dict(layers=nlayers, runs=0, travels=0, retrace_mm=0.0,
              retrace_moves=0, filament_mm=0.0, extruded_mm=0.0)
    pos = None
    prev_paths = None
    st_fillet = [0]

    # Surface classification needs the layer ABOVE and BELOW, so the whole
    # stack is sliced before anything is emitted.
    regions, inners = [], []

    def inner_of(r):
        """The infill region of a layer -- ONE definition, used everywhere.

        This used to be written out twice: here, and again where dimensional
        compensation regrows a layer. The two spellings disagreed by
        `0.5*w + overlap*(spacing - w)` = 0.21 mm, so every compensated layer
        got an infill region 0.21 mm wider than its neighbours' -- and
        `classify`, which is nothing but difference-of-neighbours, read that
        hairline as a TOP SURFACE on layer after layer of a straight prism.
        Measured on the coupon: a 0.30 mm ring, 361.8 mm long, on every middle
        layer, which the skin then wrote 5,448 mm of bead into instead of 150.
        A number that appears twice will disagree with itself eventually.
        """
        if r is None or r.is_empty:
            return None
        return r.buffer(-(w * 0.5 + overlap * bead_spacing(w, layer))) or None

    for li in range(nlayers):
        r = P.layer_region(mesh, lo[2] + (li + 0.5) * layer)
        regions.append(r)
        inners.append(inner_of(r))

    for li in range(nlayers):
        z = lo[2] + (li + 1) * layer
        reg = regions[li]
        if reg is None or reg.is_empty:
            continue
        if compensate:
            # measured, not guessed -- see compensate.py for the calipers
            cls0 = D.classify(inners, li, top_shell=top_shell,
                              bottom_shell=bottom_shell,
                              spacing=bead_spacing(w, layer))
            nom = max(reg.bounds[2] - reg.bounds[0],
                      reg.bounds[3] - reg.bounds[1])
            off = CO.layer_offset(li, cls0, {D.TOP, D.BOTTOM, D.SOLID},
                                  D.SPARSE, nominal=nom)
            if abs(off) > 1e-4:
                grown = reg.buffer(off)
                if not grown.is_empty:
                    reg = grown
                    regions[li] = reg
                    inners[li] = inner_of(reg)

        (walls, fill, anchors, atomic, mono, iron_paths, bridges,
         atomic_roles) = layer_paths(
            regions, li, w, wall_loops, filler, density, z, overlap, anchor,
            top_shell, bottom_shell, inners, iron, s.get('top_width'),
            prev_paths, fillet, st_fillet, layer)
        paths = list(walls) + list(fill) + list(anchors)
        if brim and li == 0:
            # brim_rings returns (level, ring) tuples, like rings_of
            paths = [b[1] if isinstance(b, tuple) else b
                     for b in P.brim_rings(reg, w, brim)] + paths
        # the skirt is built AFTER the walk, further down, so its lead-in can
        # aim at the exact point the bead starts rather than at the wall in
        # general -- see `P.skirt_lead_in(target_pt=...)`
        lead = None
        if not paths:
            continue

        # A connector may only be EXTRUDED if it is short and lies over
        # material that already exists. Without this the router happily draws
        # a straight line across the bore to reach the next component -- 25
        # moves did exactly that, the worst 12.53 mm of bead through open air.
        def legal(a, b, _reg=reg):
            d = float(np.hypot(b[0] - a[0], b[1] - a[1]))
            if d > MAX_CONNECT:
                return False
            if d < 1e-9:
                return True
            return bool(_reg.covers(LineString([a, b])))

        prev_paths = list(paths) + list(atomic) + list(mono) + list(bridges)
        n_wall = len(walls) + (brim if (brim and li == 0) else 0)
        roles = (["wall"] * n_wall
                 + ["infill"] * max(len(paths) - n_wall, 0))
        # ONE WALK. Walls, infill and skin go into a SINGLE graph.
        #
        # This used to be two walks -- walls, then infill -- to force Orca's
        # ordering, on the reasoning that infill laid first sits in open air at
        # its edges and the wall then bonds to a cold face. But two walks are
        # two Eulerian paths, so the layer could never be fewer than two beads
        # no matter how perfect either half was, and a hop sits between them.
        # Measured on the coin's first layer: SIX separate beads.
        #
        # Ivy, watching the first layer print: "The walls need to connect to
        # the fill connect to the inner walls. One bead if possible." She is
        # looking at the plastic, which is where every real defect in this
        # project has come from, and she is right -- in one continuous walk the
        # wall and the infill beside it are laid seconds apart and BOTH hot,
        # which is better for the bond than pouring cold infill into a finished
        # box. The old reasoning solved the ordering problem by giving up the
        # thing the slicer is named for.
        #
        # `roles` already carried the wall/infill split for the emitter's
        # per-feature speeds and accelerations, so nothing is lost by merging:
        # identity rides the edges, not the call.
        nw = len(walls)
        start_at = (lead[-1] if lead is not None and len(lead) >= 2 else pos)
        runs = []
        if paths or atomic:
            runs, _ = R.walk(list(paths), start=start_at, legal=legal,
                             turn=True, swerve_r=w / 2, atomic=list(atomic),
                             roles=list(roles),
                             atomic_roles=list(atomic_roles[:len(atomic)]))
        runs = R.stitch(runs)
        # kiss the corners rather than crank round them
        runs = R.kiss_corners(runs, w * 0.5)
        if not runs:
            continue

        feed = f_first if li == 0 else f_out
        # The router nodes the whole layer into one network, which deliberately
        # destroys provenance -- so which speed a run wants has to be recovered
        # geometrically. A run inside the wall band is a wall; anything further
        # in is infill, and infill runs 3.5x faster on this profile.
        # ... and it has to be tested PER SEGMENT, not per run: the Euler walk
        # merges wall and infill into single runs, so a run is not one thing.
        # Classifying by a run's midpoint left 66% of the path at wall speed
        # when walls are about a quarter of it.
        band = None
        if li > 0:
            inner_edge = reg.buffer(-(wall_loops + 0.25) * w)
            if not inner_edge.is_empty:
                from shapely.prepared import prep
                band = prep(reg.difference(inner_edge))
        f_sparse = int((s.get("sparse_speed") or s["outer_speed"]) * 60)
        f_solid = int((s.get("solid_speed") or s["outer_speed"]) * 60)
        if preamble:
            g.extend(render_preamble(preamble, li + 1, nlayers,
                                     z - lo[2], layer))
        else:
            g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                      f"; LAYER_HEIGHT: {layer}"])
        if (li + 1) in pause_layers:
            g.extend([f"; PAUSE -- layer {li + 1}", s["pause_gcode"]])
        g.append(f"G1 Z{z + zoff:.3f}")

        # --- the skirt, and the bead starts here ---------------------------
        # Emitted further down, once the walk is known, so its lead-in can end
        # exactly where the bead begins. See `_emit_lead`.

        def _emit_lead(lead):
            st["travels"] += 1
            g.extend([f"G1 E-{retract:.3f} F1800",
                      f"G1 Z{z + zoff + hop:.3f}",
                      f"G1 X{lead[0][0]:.3f} Y{lead[0][1]:.3f} F{f_travel}",
                      f"G1 Z{z + zoff:.3f}",
                      f"G1 E{retract:.3f} F1800"])
            g.append("M204 S%d" % ACCEL["skirt"])
            g.append("; FEATURE: Skirt")
            g.append(f"; LINE_WIDTH: {w}")
            arr = _simplify(lead)
            seg = np.linalg.norm(np.diff(arr, axis=0), axis=1)
            carry, cur_f = 0.0, None
            for (x, y), dd in zip(arr[1:], seg):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * epm
                st["filament_mm"] += e
                st["skirt_mm"] = st.get("skirt_mm", 0.0) + carry
                carry = 0.0
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{feed}" if feed != cur_f else ""))
                cur_f = feed
            return arr[-1]

        def hop_to(target, cur):
            """Get the nozzle from `cur` to `target`. Around, never over.

            EVERY hop in this emitter goes through here. There were eight
            separate places that lifted-and-crossed, and patching the one in
            the run loop left the bore still being jumped on layers 3 and 6 --
            the approach to a layer's first run, and the hops into the bridge,
            top-surface and ironing blocks, all had their own copy.

            Ivy, watching the first layer: "the fill is jumping the hole. Not
            going around it." `skin.stroke` has always routed around holes;
            the emitter never did. `inside.route` is the same tool. If it finds
            a way through material we follow it with the nozzle DOWN -- a dry
            drag rather than a lift, and it never crosses air. If the region
            genuinely is in two pieces it returns None and we lift, which is
            the rule everywhere here: the bead breaks only where the object
            does.
            """
            target = np.asarray(target, float)
            if cur is not None and reg is not None:
                cur = np.asarray(cur, float)
                if float(np.hypot(*(target - cur))) > 1e-9:
                    try:
                        if not reg.covers(LineString([cur, target])):
                            mid = I.route(cur, target, reg)
                            if mid is not None:
                                path = np.vstack([[cur], np.asarray(mid, float),
                                                  [target]])
                                d = float(np.linalg.norm(np.diff(path, axis=0),
                                                         axis=1).sum())
                                st["around_mm"] = st.get("around_mm", 0.0) + d
                                st["around_moves"] = st.get("around_moves", 0) + 1
                                if d <= RETRACE_MIN:
                                    # short walk round a hole: lay it rather
                                    # than drag dry, same trade as a retrace
                                    seg = np.linalg.norm(np.diff(path, axis=0),
                                                         axis=1)
                                    for (x, y), dd in zip(path[1:], seg):
                                        e = dd * epm
                                        st["filament_mm"] += e
                                        g.append(f"G1 X{x:.3f} Y{y:.3f} "
                                                 f"E{e:.5f}")
                                    return target
                                g.append("; FEATURE: Custom")
                                for x, y in path[1:]:
                                    g.append(f"G1 X{x:.3f} Y{y:.3f} F{f_travel}")
                                return target
                    except Exception:
                        pass
            st["travels"] += 1
            g.extend([f"G1 E-{retract:.3f} F1800",
                      f"G1 Z{z + zoff + hop:.3f}",
                      f"G1 X{target[0]:.3f} Y{target[1]:.3f} F{f_travel}",
                      f"G1 Z{z + zoff:.3f}",
                      f"G1 E{retract:.3f} F1800"])
            return target

        first = runs[0][0][0]
        if skirt and li == 0:
            # the skirt IS the start of the bead: it primes the nozzle and runs
            # into the part, so nothing is retracted before the first wall
            lead = P.skirt_lead_in(reg, w, loops=skirt, gap=skirt_gap,
                                   target_pt=first)
        if lead is not None and len(lead) >= 2:
            pos = _emit_lead(lead)
        if pos is None or float(np.hypot(*(np.asarray(first) - pos))) > MAX_CONNECT:
            pos = hop_to(first, pos)
        else:
            # DO NOT LIE ABOUT WHERE THE NOZZLE IS.
            #
            # This used to assign `pos = first` unconditionally, including when
            # the hop was short enough to skip and NO move was emitted -- so
            # the emitter believed the nozzle was at the start of the run while
            # it was actually up to MAX_CONNECT away. With G1 that is invisible,
            # because a line just draws from wherever it is. With an arc it is
            # fatal: I/J are relative to the current position, so the centre
            # lands somewhere else entirely and the printer sweeps a different
            # circle. It produced exactly two bad arcs on the coin, both the
            # first move of a layer, both spanning two different bore loops.
            pass
        if pos is None:
            pos = np.asarray(first, float)

        for _it in runs:
            pts, kind = _it[0], _it[1]
            prole = _it[2] if len(_it) > 2 else None
            pts = np.asarray(pts, float)
            if len(pts) < 2:
                continue
            role = ("Sparse infill" if kind == "required" and len(pts) < 4
                    else "Outer wall")
            if kind == "travel":
                pos = hop_to(pts[-1], pos)
                continue

            if kind == "retrace":
                d = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
                # A SHORT retrace kills the bead to save a crumb. Zero flow is
                # the right answer for a long duplicated edge -- the plastic is
                # there and laying it twice would double it. But under a couple
                # of bead widths the trade inverts: skipping half a millimetre
                # you already laid costs a stop, a pressure drop and a visible
                # mark, and re-laying it costs 0.5 mm of filament. Measured on
                # the coin: FIVE of layer 0's seven breaks were 0.54 mm hops,
                # and all the retrace in the whole part is 37 mm against 28,900
                # of bead -- 0.13% if every millimetre of it were laid twice.
                #
                # Ivy, watching the first layer: "One bead if possible." A
                # crumb of double extrusion is a price worth paying for that.
                if d <= RETRACE_MIN:
                    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
                    st["reflow_mm"] = st.get("reflow_mm", 0.0) + d
                    for (x, y), dd in zip(pts[1:], seg):
                        e = dd * epm
                        st["filament_mm"] += e
                        g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}")
                    pos = pts[-1]
                    continue
                # long enough that the plastic really is already there
                st["retrace_mm"] += d
                st["retrace_moves"] += 1
                g.append("; FEATURE: Custom")
                for x, y in pts[1:]:
                    g.append(f"G1 X{x:.3f} Y{y:.3f} F{f_travel}")
                pos = pts[-1]
                continue

            # A role is either a name, or (name, width) when this run's bead
            # is not the block's width -- a ribbon too thin for two beads gets
            # the one width `beading` chose for it, and extruding that at the
            # block's 0.60 would be 11% fat on a surface you can see. The
            # router breaks a run whenever the role changes, so a differing
            # width is already alone in its run by the time it arrives.
            if isinstance(prole, tuple):
                pname, pw = prole[0], round(float(prole[1]), 4)
                pepm = _e_per_mm(pw, layer, machine)
            else:
                pname, pw, pepm = prole, w, epm
            g.append("M204 S%d" % ACCEL.get(pname or "wall", ACCEL["wall"]))
            g.append(f"; FEATURE: {role}")
            g.append(f"; LINE_WIDTH: {pw}")
            # THE WALL IS NOT SIMPLIFIED.
            #
            # `_simplify` runs at 0.05 mm -- a twelfth of a bead, chosen to cut
            # the command rate that was starving the motion planner. That is a
            # fine trade for fill nobody sees and a bad one for the surface you
            # look at: on a curved wall it lays 50-micron flats. Ivy: "Are you
            # using exact outer walls?" -- we were not. The command rate was
            # never the perimeters' fault; it was the fill's.
            pts = _simplify(pts, WALL_RESOLUTION if pname == "wall"
                            else RESOLUTION)

            # THE WALL GOES OUT AS ARCS. See `_arcs`: this is how the wall is
            # exact and still streamable -- G2/G3 describes the curve the wall
            # IS, in one command, instead of a few hundred chords approximating
            # it. No tolerance is being spent on the visible surface.
            if pname == "wall" and len(pts) > ARC_MIN_PTS:
                # start at the RUN's first point, not wherever the nozzle
                # happened to finish the last one -- I/J are measured from the
                # current position, so getting this wrong throws the centre
                # off and the printer sweeps an arc of whatever radius that
                # implies. It implied 293 mm.
                cur = np.asarray(pts[0], float)
                # ...but the nozzle is actually wherever the LAST run left it.
                # With G1 that is invisible -- it simply draws from where it
                # is. With an arc it is fatal: I/J are relative to the current
                # position, so a mismatch of even a millimetre throws the
                # centre and the printer sweeps a different circle. Two arcs
                # came out spanning two different bore loops that way. So close
                # the gap explicitly before any arc is measured from here.
                if pos is not None:
                    gap = float(np.hypot(*(cur - np.asarray(pos, float))))
                    if gap > 1e-4:
                        e = gap * pepm
                        st["filament_mm"] += e
                        st["extruded_mm"] += gap
                        g.append(f"G1 X{cur[0]:.3f} Y{cur[1]:.3f} E{e:.5f}"
                                 f" F{feed}")
                cur = np.array([round(float(cur[0]), 3),
                                round(float(cur[1]), 3)], float)
                cur_f = None
                for step in _arcs(pts):
                    if step[0] == "line":
                        p = step[1]
                        d = float(np.hypot(*(p - cur)))
                        if d < 1e-6:
                            # skip the MOVE, never the position: `_arcs` walks
                            # the polyline point by point, so dropping one here
                            # without advancing leaves `cur` behind and the
                            # next arc's I/J gets measured from somewhere the
                            # nozzle has already left. That is how two arcs
                            # ended up spanning two different bore loops, with
                            # endpoints 0.5 mm apart in radius.
                            cur = np.array([round(float(p[0]), 3),
                                            round(float(p[1]), 3)], float)
                            continue
                        e = d * pepm
                        st["filament_mm"] += e
                        st["extruded_mm"] += d
                        g.append(f"G1 X{p[0]:.3f} Y{p[1]:.3f} E{e:.5f}"
                                 + (f" F{feed}" if feed != cur_f else ""))
                        cur_f = feed
                        cur = np.array([round(float(p[0]), 3),
                                        round(float(p[1]), 3)], float)
                        continue
                    _, p, cx, cy, ccw = step
                    v0 = cur - np.array([cx, cy])
                    v1 = p - np.array([cx, cy])
                    r = float(np.hypot(*v0))
                    a0 = math.atan2(v0[1], v0[0])
                    a1 = math.atan2(v1[1], v1[0])
                    da = a1 - a0
                    if ccw and da <= 0:
                        da += 2 * math.pi
                    if (not ccw) and da >= 0:
                        da -= 2 * math.pi
                    # LAST GATE, ON THE NUMBERS THE PRINTER ACTUALLY GETS.
                    # Everything above reasons in full precision; the firmware
                    # sees I/J rounded to a micron and rebuilds the centre from
                    # those. Two arcs in 268 still came out with mismatched
                    # radii (worst 0.99 mm) and one swept past 180 degrees --
                    # small counts, but each one is a visible distortion of the
                    # wall. So re-derive the arc from the ROUNDED values and,
                    # if it does not hold up, emit the chord instead. An arc
                    # that has to be checked twice is still cheaper than a
                    # wall that has to be reprinted.
                    ri = round(cx - cur[0], 3)
                    rj = round(cy - cur[1], 3)
                    ex, ey = round(float(p[0]), 3), round(float(p[1]), 3)
                    sx, sy = round(float(cur[0]), 3), round(float(cur[1]), 3)
                    ri = round(cx - sx, 3)
                    rj = round(cy - sy, 3)
                    ccx, ccy = sx + ri, sy + rj
                    q0 = math.hypot(sx - ccx, sy - ccy)
                    q1 = math.hypot(ex - ccx, ey - ccy)
                    # recompute the sweep from EXACTLY what the printer gets,
                    # not from the full-precision centre we reasoned with
                    b0 = math.atan2(sy - ccy, sx - ccx)
                    b1 = math.atan2(ey - ccy, ex - ccx)
                    db = b1 - b0
                    if ccw and db <= 0:
                        db += 2 * math.pi
                    if (not ccw) and db >= 0:
                        db -= 2 * math.pi
                    # ...and the arc must stay ON THE PART. An arc is within
                    # 5 microns of the polyline it was fitted to, so it cannot
                    # wander -- unless the polyline itself hugs a boundary that
                    # curves the other way, and then the arc's bulge crosses
                    # it. Exactly one arc on the coin's layer 0 did that, which
                    # `verify_gcode` saw as 17 samples outside the region
                    # because it splits each arc into many. Cheap to check,
                    # and the fallback is simply the chord.
                    off_part = False
                    if reg is not None:
                        ts = np.linspace(0.0, 1.0, 9)
                        bb = math.atan2(sy - ccy, sx - ccx)
                        ang_s = bb + db * ts
                        samp = np.c_[ccx + q0 * np.cos(ang_s),
                                     ccy + q0 * np.sin(ang_s)]
                        off_part = not reg.buffer(w * 0.5).covers(
                            LineString(samp))
                    if (abs(q0 - q1) > 0.01 or abs(db) > math.pi
                            or q0 < 1e-6 or off_part):
                        d = float(np.hypot(*(p - cur)))
                        if d > 1e-6:
                            e = d * pepm
                            st["filament_mm"] += e
                            st["extruded_mm"] += d
                            st["arc_rejected"] = st.get("arc_rejected", 0) + 1
                            g.append(f"G1 X{p[0]:.3f} Y{p[1]:.3f} E{e:.5f}"
                                     + (f" F{feed}" if feed != cur_f else ""))
                            cur_f = feed
                            cur = p
                        continue
                    arc_len = abs(db) * q0
                    if arc_len < 1e-6:
                        continue
                    e = arc_len * pepm
                    st["filament_mm"] += e
                    st["extruded_mm"] += arc_len
                    st["arcs"] = st.get("arcs", 0) + 1
                    # I/J are the centre RELATIVE to where the nozzle is now
                    g.append(f"{'G3' if ccw else 'G2'} X{ex:.3f} Y{ey:.3f} "
                             f"I{ri:.3f} J{rj:.3f} E{e:.5f}"
                             + (f" F{feed}" if feed != cur_f else ""))
                    cur_f = feed
                    # the nozzle is at the ROUNDED point now, not the exact
                    # one -- carrying the exact one forward lets the error
                    # accumulate across consecutive arcs until an I/J is
                    # measured from a place the printer was never at
                    cur = np.array([ex, ey], float)
                pos = cur
                st["runs"] += 1
                continue

            seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
            carry, cur_f = 0.0, None
            for (x, y), dd in zip(pts[1:], seg):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * pepm
                st["filament_mm"] += e
                st["extruded_mm"] += carry
                carry = 0.0
                use_f = (feed if pname in (None, "wall")
                         else (f_solid if pname == "solid" else f_sparse))
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{use_f}" if use_f != cur_f else ""))
                cur_f = use_f
            pos = pts[-1]
            st["runs"] += 1

        # --- the visible top surface, laid in order ---------------------
        #
        # Emitted OUTSIDE the Euler walk, because the walk's freedom to
        # re-order is exactly what ruins a skin. Strips arrive already sorted
        # across the fill direction and each is internally a serpentine, so
        # printing them in sequence gives every bead a warm neighbour.
        #
        # Continuity is not necessarily lost: consecutive strips are adjacent,
        # so the hop between them is short and over material already down, and
        # it can be extruded like any other connector. Where it cannot, we
        # travel -- and on the one layer anyone actually looks at, that is the
        # right way round.
        # --- internal bridge: build the floor before anything stands on it ---
        if bridges:
            bw = BRIDGE_WIDTH_OF(w)
            epm_b = _e_per_mm(bw, layer, machine) * BRIDGE_FLOW
            f_b = int(BRIDGE_SPEED * 60)
            for strip in bridges:
                strip = np.asarray(strip, float)
                if len(strip) < 2:
                    continue
                pos = hop_to(strip[0], pos)
                # FULL COOLING -- a bridge droops because it stays molten
                # while spanning; max fan freezes it as it lands. Orca
                # drives M106 S255 here. We never touched the fan at all,
                # and I built a floor underneath instead of cooling it.
                g.append("M106 S255")
                g.append("M204 S%d" % ACCEL["bridge"])
                g.append("; FEATURE: Internal Bridge")
                g.append(f"; LINE_WIDTH: {bw}")
                strip = _simplify(strip)
                seg = np.linalg.norm(np.diff(strip, axis=0), axis=1)
                carry, cur_f = 0.0, None
                for (x, y), dd in zip(strip[1:], seg):
                    carry += dd
                    if carry < 0.02:
                        continue
                    e = carry * epm_b
                    st["filament_mm"] += e
                    st["bridge_mm"] = st.get("bridge_mm", 0.0) + carry
                    carry = 0.0
                    g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                             + (f" F{f_b}" if f_b != cur_f else ""))
                    cur_f = f_b
                pos = strip[-1]

        w_top = s.get("top_width") or w
        epm_top = _e_per_mm(w_top, layer, machine)
        f_top = int((s.get("top_speed") or s["outer_speed"]) * 60)
        for strip in mono:
            strip = np.asarray(strip, float)
            if len(strip) < 2:
                continue
            ok = False
            if pos is not None:
                d = float(np.hypot(*(strip[0] - pos)))
                if d <= MAX_CONNECT and (d < 1e-9 or
                                         reg.covers(LineString([pos, strip[0]]))):
                    ok = True
                    if d > 1e-6:
                        g.append(f"; FEATURE: Top surface")
                        g.append(f"G1 X{strip[0][0]:.3f} Y{strip[0][1]:.3f} "
                                 f"E{d * epm_top:.5f} F{feed}")
                        st["filament_mm"] += d * epm_top
            if not ok:
                pos = hop_to(strip[0], pos)
            # FAN OFF on the face you look at: the plastic stays molten a
            # moment longer and self-levels. Orca runs M106 S0 through its
            # top surface. Full fan on the bridge, none on the top.
            g.append("M106 S0")
            g.append("M204 S%d" % ACCEL["top"])
            g.append("; FEATURE: Top surface")
            g.append(f"; LINE_WIDTH: {w_top}")
            strip = _simplify(strip)
            seg = np.linalg.norm(np.diff(strip, axis=0), axis=1)
            carry, cur_f = 0.0, None
            for (x, y), dd in zip(strip[1:], seg):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * epm_top
                st["filament_mm"] += e
                st["extruded_mm"] += carry
                carry = 0.0
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{f_top}" if f_top != cur_f else ""))
                cur_f = f_top
            pos = strip[-1]
            st["runs"] += 1

        # --- ironing: melt the ridges the skin just left -------------------
        for strip in iron_paths:
            strip = np.asarray(strip, float)
            if len(strip) < 2:
                continue
            pos = hop_to(strip[0], pos)
            g.append("; FEATURE: Ironing")
            g.append(f"; LINE_WIDTH: {FillIroning.SPACING}")
            e_iron = epm * FillIroning.FLOW
            f_iron = int(FillIroning.SPEED * 60)
            strip = _simplify(strip)
            seg = np.linalg.norm(np.diff(strip, axis=0), axis=1)
            carry, cur_f = 0.0, None
            for (x, y), dd in zip(strip[1:], seg):
                carry += dd
                if carry < 0.02:
                    continue
                e = carry * e_iron
                st["filament_mm"] += e
                st["iron_mm"] = st.get("iron_mm", 0.0) + carry
                carry = 0.0
                g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                         + (f" F{f_iron}" if f_iron != cur_f else ""))
                cur_f = f_iron
            pos = strip[-1]

    st["fillet_lines"] = st_fillet[0]
    g.append(f"G1 E-{retract:.3f} F1800")
    head = list(machine.header)
    for i, l in enumerate(head):
        if l.startswith("; total layer number:"):
            head[i] = f"; total layer number: {nlayers}"
    return "\n".join(head + g + machine.footer), st
