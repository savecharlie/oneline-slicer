#!/usr/bin/env python3
"""The slicer. Skirt, shells, sparse infill, exact walls -- one bead throughout.

Ivy: *"this is cursive. i see you've thrown out the rest of the program though.
my skirt. The infill"*

Both true of `coin_field.py`, which was an example and not a program: no skirt
at all, and every layer 100% solid concentric, which is not infill -- it is a
solid part. This is the program.

    skirt      P.skirt_lead_in -- already Ivy's design: the skirt IS the start
               of the part's bead, and it begins at the FRONT so it stands
               between the purge line and the part and catches the strings
    shells     top and bottom layers solid, the rest sparse
    infill     the same field, with the level schedule thinned: the first few
               levels one bead apart (the walls, exact), the rest at
               bead/density. Same single curve; only the interior thins.
    walls      exact polygon offsets at both ends of the curve, never rasterised
    beads      width set per point from the local field width, so where the
               passes spread the bead widens to meet them

Everything is measured on the emitted G-code by `continuity.py` and
`wall_complete.py` rather than asserted here.

KNOWN GAP, stated rather than buried: the solid/sparse choice is made per
LAYER, not per region. A layer that is partly a top surface and partly interior
-- a step, a shelf, the underside of an overhang -- gets treated as solid
throughout. `fill/dispatch.py` already tags regions properly (top, bottom,
internal solid, sparse); joining differently-filled REGIONS inside one layer
without breaking the stroke is the next piece, and it is not done.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np                                          # noqa: E402
import trimesh                                              # noqa: E402

from cursive import jingle, machine, path as P              # noqa: E402
from cursive.emit import centre_on_bed                      # noqa: E402
import math                                                 # noqa: E402

from cursive.emit_route import (ACCEL, ARC_TOL, _arcs,        # noqa: E402
                                _e_per_mm, _simplify)
from cursive.fill import field as F                         # noqa: E402
from cursive.fill.base import bead_spacing                  # noqa: E402

REF = "/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
TOL = 0.05
#: Moves shorter than this are folded into the next one.
#:
#: Ivy off the print: *"it stops extruding in stutters because of how we sliced
#: it. Only the bottom does this."* Measured, and only the bottom does: layer 0
#: carried 181 moves under 0.05 mm where every other layer carried exactly 1.
#: They come from the skirt, which was emitted straight off a buffered polygon
#: with no simplification. At the first layer's 15 mm/s a 0.05 mm move is three
#: milliseconds; a run of them is a command rate no planner will keep up with,
#: and what comes out is a stutter in the bead.
MIN_SEG = 0.02
#: filament cross-section, mm^2 -- E is in mm of 1.75 filament, not mm^3
_FIL_A = math.pi * (1.75 / 2.0) ** 2
#: Subtract the doubled end-cap at interior vertices. **MEASURED WORSE, OFF.**
#: Ivy's diagnosis is right -- both segments lay a cap at the shared vertex --
#: but charging a full disc of volume per vertex is the wrong correction:
#:
#:     arc-free layer 0     filament 157.8 -> 127.9 mm   (-19%, far too much)
#:     height at a VERTEX   0.4465 -> 0.3125
#:     height MID-SEGMENT   0.3320 -> 0.1609
#:     excess at vertices   +34.5% -> +94.2%   WORSE
#:
#: It starves the straights instead of trimming the joins. The reason: with a
#: vertex every 0.77 mm and a 0.6 mm bead, segments are barely longer than they
#: are wide, so consecutive capsules overlap along most of their length, not
#: only at the caps. A per-vertex constant cannot express that. The correction
#: has to come from the UNION of the footprints -- solve E so that total
#: deposited volume equals union_area x layer_height -- which is a global
#: solve, not a term you can subtract in the emit loop.
CAP_FIX = False


def simplify_off_walls(curve, walls, keep, tol):
    """Simplify the interior; leave anything touching a wall exact.

    Douglas-Peucker is what introduces crossings -- it pulls two nearly-tangent
    passes into each other -- and `trim` is what removes them. But trim must
    not cut near a wall (it deleted one), so a crossing made by simplification
    ON a wall has nothing to clean it up: 5 of them survived. The answer is not
    to make them and then defend the wall from the repair. Simplify at zero
    tolerance wherever the curve is within a bead of a surface, and at the
    working tolerance everywhere else.
    """
    from shapely.geometry import Point

    c = np.asarray(curve, float)
    if len(c) < 4:
        return c
    near = np.array([walls.distance(Point(*p)) < keep for p in c])
    out, i = [], 0
    n = len(c)
    while i < n:
        j = i
        while j < n and near[j] == near[i]:
            j += 1
        run = c[i:min(j + 1, n)]
        if len(run) >= 2:
            piece = _simplify(run, 0.0 if near[i] else tol)
            out.append(piece if not out else piece[1:])
        i = j
    return np.vstack(out) if out else c


def classify(curve, walls, w, sp, wall_loops, is_solid, is_top):
    """Tag every point of the stroke with the feature it belongs to.

    The stroke is one curve, but it is not one FEATURE: it starts on the outer
    wall, passes through the inner walls, and spends the rest of its length in
    fill. Emitting `; FEATURE: Outer wall` over the lot -- which is what this
    did -- means the preview lies, and worse, everything runs at the outer
    wall's speed and acceleration. A coin's sparse infill was printing at
    40 mm/s because that is what an outer wall wants.

    Distance to the exact wall contours is the whole classifier: the first bead
    IS the wall, the next `wall_loops - 1` are inner walls, past that it is
    fill, and which kind of fill the layer already knows.
    """
    from shapely.geometry import Point

    d = np.array([walls.distance(Point(*p)) for p in curve])
    fill = ("Top surface" if is_top else
            "Internal solid infill" if is_solid else "Sparse infill")
    out = np.where(d < sp * 0.5, "Outer wall",
                   np.where(d < sp * (wall_loops - 0.5), "Inner wall", fill))
    return list(out)


#: speed (mm/s) and acceleration per feature, taken from the machine profile
#: and Orca's own accelerations rather than one number for everything
def feature_speed(name, s):
    return {"Outer wall": s["outer_speed"],
            "Inner wall": s.get("inner_speed") or s["outer_speed"],
            "Top surface": s.get("top_speed") or s["outer_speed"],
            "Internal solid infill": s.get("solid_speed") or s["outer_speed"],
            "Sparse infill": s.get("sparse_speed") or s["outer_speed"],
            "Skirt": s["outer_speed"]}.get(name, s["outer_speed"])


def feature_accel(name):
    return {"Outer wall": ACCEL["wall"], "Inner wall": ACCEL["inner"],
            "Top surface": ACCEL["top"],
            "Internal solid infill": ACCEL["solid"],
            "Sparse infill": ACCEL["infill"],
            "Skirt": ACCEL["skirt"]}.get(name, ACCEL["wall"])


def surface_run(curve, walls, w):
    """Which points are the wall you SEE, as opposed to a pass lying on it.

    Ivy, tracing it with her finger before any instrument found it: *"you do it
    with ends of lines where they meet too. it's why the bore and walls get
    proud."* And: *"you're using the center of the end point and then starting
    another bead right there. that's NOT CURSIVE."*

    The stroke walks the outer wall as a COMPLETE closed ring, and then the
    first blended revolution starts from that same ring and only reaches the
    next pass a whole turn later. So for that turn it lays a second bead on
    ground it has just covered, with the spacing opening from zero to one bead.
    Averaged over the revolution that is half spacing at full width -- twice the
    plastic the space can hold. The bore has the mirror image, because the final
    ring is walked complete after the last blend has already arrived on it.

    Measured with `sim_surface.py` on layer 15, simulated height against a
    0.280 mm layer:

        outer 19.5-21.3 mm    h_eff median 0.546 mm    87% proud
        bore   3.6- 5.3 mm    h_eff median 0.607 mm    97% proud
        the fill between            0.284-0.288 mm     40-68%

    That is the proud wall, and it is a whole revolution wide at each end.

    `advance_widths` already computes the right answer for it -- it measures the
    real gap to the neighbouring pass and tapers to the 0.45*w floor where the
    ground is taken. The pinning line downstream throws that answer away,
    because a lapped point is tagged "Outer wall" exactly like the wall itself.
    A note left in this file earlier today said so: *separating them needs
    something other than the label -- which REVOLUTION of the spiral a point
    belongs to, or its arc-length position between wall passes. Not attempted.*

    This is that. Position along the stroke separates them exactly, with no
    tolerance to tune, because the stroke genuinely BEGINS on the outer wall and
    genuinely ENDS on the bore wall: the true surface is the maximal RUN of
    wall-adjacent points at each end of the curve, and every other point near a
    wall arrived there later, on top of something. Taken from both ends because
    alternating layers reverse the stroke.

    What it is worth, coin layer 15, and what it costs:

        outer band h_eff median   0.545 -> 0.378 mm   (+95% over -> +35%)
        filament                  1683.9 -> 1650.8 mm
        visible wall bead         0.600 mm, unchanged, both ends

    **THE RUN IS TOO LONG AT THE BORE, AND THE REASON GENERALISES.** The
    protected run is 62 mm against a 33.3 mm bore contour -- nearly two
    revolutions, where the outer end protects 162 mm against 127.2 mm, about
    1.3. The tolerance is a fixed distance (`w*0.25`) while the drift per
    revolution is a fixed distance too, so the FRACTION of a turn spent inside
    it goes up as the ring gets shorter. On a small enough hole the run would
    swallow the entire lap and this would do nothing at all. The honest version
    ends the run at one revolution of the contour it is hugging, measured in arc
    length, rather than at a distance threshold.

    It still tapers a real part of the bore lap today -- 15% of the beads
    between r 4.8 and 6.4 mm drop below 0.5 mm, against 0% before -- so this is
    an incomplete fix, not an absent one. My first reading said the bore was
    untouched; that came from sampling r < 5.3 mm, which is almost entirely the
    pinned ring itself. Picking a band that excludes the effect is the same
    mistake as picking a window that includes too much, twice over on this one
    change.
    """
    from shapely.geometry import Point

    pts = [Point(*p) for p in curve]
    d = np.array([walls.distance(q) for q in pts])
    near = d < w * 0.25
    step = np.r_[0.0, np.linalg.norm(np.diff(curve, axis=0), axis=1)]

    def ring_at(q):
        """Arc length of the wall contour this end of the stroke is walking."""
        g = min(walls.geoms, key=lambda r: r.distance(q))
        return g.length * 1.02          # a little slack for simplification

    keep = np.zeros(len(curve), bool)
    if len(curve) > 2:
        # ONE REVOLUTION, IN ARC LENGTH -- not "however long it stays close".
        # A distance threshold cannot bound a run, because the drift per
        # revolution is also a distance: the FRACTION of a turn spent inside
        # `w*0.25` grows as the contour gets shorter, so a small hole protects
        # proportionally more of its own lap. Measured before this cap: 162 mm
        # protected against a 127.2 mm outer contour (1.3 turns) but 62 mm
        # against a 33.3 mm bore (1.9 turns), and on a small enough hole the
        # run would swallow the lap entirely and this whole function would do
        # nothing. The ring is walked exactly once, so its own length is the
        # bound, and it needs no tuning.
        lim, run, i = ring_at(pts[0]), 0.0, 0
        while i < len(near) and near[i] and run <= lim:
            keep[i] = True
            run += step[i]
            i += 1
        lim, run, j = ring_at(pts[-1]), 0.0, len(near) - 1
        while j >= 0 and near[j] and run <= lim:
            keep[j] = True
            run += step[j]
            j -= 1
    return keep


def _wall_rings(reg, w):
    """The exact wall contours -- the surfaces `trim` must never cut."""
    off = reg.buffer(-w * 0.5, join_style=2, mitre_limit=4.0)
    gs = ([off] if off.geom_type == "Polygon"
          else [q for q in getattr(off, "geoms", [])
                if q.geom_type == "Polygon"])
    out = []
    for q in gs:
        out.append(q.exterior)
        out.extend(q.interiors)
    return out


def solid_layer(regions, li, top_shell, bottom_shell):
    """Is this layer a shell? Air within the shell distance above or below."""
    n = len(regions)
    if li < bottom_shell or li >= n - top_shell:
        return True
    here = regions[li]
    if here is None or here.is_empty:
        return True
    for k in range(1, top_shell + 1):
        j = li + k
        if j >= n or regions[j] is None or regions[j].is_empty:
            return True
        if not regions[j].buffer(1e-6).contains(here):
            return True
    for k in range(1, bottom_shell + 1):
        j = li - k
        if j < 0 or regions[j] is None or regions[j].is_empty:
            return True
        if not regions[j].buffer(1e-6).contains(here):
            return True
    return False


def layer_progress(body):
    """Insert the progress markers the printer actually reads.

    The cairn blamed the 3MF wrapper for `layer_num = 0`,
    `mc_print_line_number = 0` and a garbage time estimate. **That was wrong and
    the stone has been corrected.** Measured against the reference Orca file:

        reference   83 `M73` lines, and `; layer num/total_layer_count: N/77`
                    on every single layer
        ours         6 `M73` lines -- all of them inherited verbatim in the
                    copied header, describing a different print -- and not one
                    layer marker anywhere

    The printer does not read our 3MF for any of this. It reads the G-code. At
    every layer Orca emits exactly:

        ; layer num/total_layer_count: <n>/<total>
        ; update layer progress
        M73 L<n>
        M991 S0 P<n-1> ;notify layer change

    and sprinkles `M73 P<percent> R<minutes-remaining>` through the body. `M73 L`
    is what sets `layer_num`; `M73 P/R` is what drives the percentage and the
    time. With none of them present the printer has nothing to report, so it
    reports zero -- which is exactly what we saw.

    Two passes, because the totals are not known until the end: count the
    layers and sum the time first, then walk again and insert. Time comes from
    the same feedrate sum `retime` uses, so the two agree by construction; it
    ignores acceleration and therefore reads a little short on a cornered part.
    Stated, not dressed up as exact.
    """
    import re

    def sum_time(lines):
        x = y = None
        f = 3600.0
        secs = 0.0
        marks = []
        for i, ln in enumerate(lines):
            if ln.startswith("; CHANGE_LAYER"):
                marks.append((i, secs))
                continue
            if not ln.startswith("G1"):
                continue
            m = re.search(r"F([\d.]+)", ln)
            if m:
                f = float(m.group(1))
            mx = re.search(r"X(-?[\d.]+)", ln)
            my = re.search(r"Y(-?[\d.]+)", ln)
            if mx and my:
                nx, ny = float(mx.group(1)), float(my.group(1))
                if x is not None:
                    secs += float(np.hypot(nx - x, ny - y)) / max(f / 60.0, 1e-6)
                x, y = nx, ny
        return secs, marks

    total_s, marks = sum_time(body)
    total = len(marks)
    if not total:
        return body

    at = {i: (k + 1, s) for k, (i, s) in enumerate(marks)}
    out = []
    pending = None
    for i, ln in enumerate(body):
        out.append(ln)
        if i in at:
            pending = at[i]
            continue
        # Orca's order is CHANGE_LAYER -> Z_HEIGHT -> LAYER_HEIGHT -> the
        # markers, so wait for the height line rather than firing on the
        # CHANGE_LAYER itself.
        if pending and ln.startswith("; LAYER_HEIGHT:"):
            n, elapsed = pending
            pending = None
            pct = int(round(100.0 * elapsed / total_s)) if total_s else 0
            rem = int(round(max(total_s - elapsed, 0.0) / 60.0))
            out.append(f"; layer num/total_layer_count: {n}/{total}")
            out.append("; update layer progress")
            out.append(f"M73 L{n}")
            out.append(f"M73 P{min(pct, 100)} R{rem}")
            out.append(f"M991 S0 P{n - 1} ;notify layer change")
    return out


def retime(header, body, st, layer_h, height):
    """Rewrite the header's time and size lines to describe THIS print.

    `machine.learn` lifts the header off a reference file so the machine gets
    its own start-up sequence back verbatim -- which is right for the G-code and
    wrong for the metadata, because the reference's

        ; model printing time: 9h 15m 3s

    comes along with it. The printer believes that line. It is why a coin that
    holds 39 metres of motion reported 555 minutes remaining and sat at 1%: the
    progress bar was reporting a different print entirely, from a different day.

    Time is summed straight off the emitted moves at their own feedrates. It
    ignores acceleration, so it reads a little short on a part with many
    corners -- stated here rather than dressed up as exact.
    """
    import re

    x = y = None
    f = 3600.0
    secs = 0.0
    first = 0.0
    layers = 0
    for ln in body:
        if ln.startswith("; CHANGE_LAYER"):
            layers += 1
            if layers == 2:
                first = secs
            continue
        if not ln.startswith("G1"):
            continue
        m = re.search(r"F([\d.]+)", ln)
        if m:
            f = float(m.group(1))
        mx = re.search(r"X(-?[\d.]+)", ln)
        my = re.search(r"Y(-?[\d.]+)", ln)
        if mx and my:
            nx, ny = float(mx.group(1)), float(my.group(1))
            if x is not None:
                secs += float(np.hypot(nx - x, ny - y)) / max(f / 60.0, 1e-6)
            x, y = nx, ny
    if not first:
        first = secs

    def hms(t):
        t = int(round(t))
        h, r = divmod(t, 3600)
        mn, sc = divmod(r, 60)
        return (f"{h}h {mn}m {sc}s" if h else
                (f"{mn}m {sc}s" if mn else f"{sc}s"))

    out = []
    for ln in header:
        if ln.startswith("; model printing time:"):
            ln = (f"; model printing time: {hms(secs)}; "
                  f"total estimated time: {hms(secs * 1.05)}")
        elif ln.startswith("; estimated first layer printing time"):
            ln = ("; estimated first layer printing time (normal mode) = "
                  + hms(first))
        elif ln.startswith("; total layer number:"):
            ln = f"; total layer number: {st['layers']}"
        elif ln.startswith("; max_z_height:"):
            ln = f"; max_z_height: {height:.2f}"
        out.append(ln)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stl")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--density", type=float, default=0.15)
    ap.add_argument("--walls", type=int, default=3)
    ap.add_argument("--top", type=int, default=4)
    #: Ivy: "Printing a layer is free and it's what we're doing until it's
    #: smooth." A whole coin is nine minutes; layer 0 alone is under one. Every
    #: first-layer question should be asked with this.
    ap.add_argument("--layers", type=int, default=0,
                    help="slice only the first N layers (0 = all)")
    ap.add_argument("--bottom", type=int, default=3)
    ap.add_argument("--skirt", type=int, default=2)
    ap.add_argument("--skirt-gap", type=float, default=2.0)
    ap.add_argument("--max-vol", type=float, default=12.0,
                    help="mm^3/s the hotend can melt; speeds are capped to it")
    ap.add_argument("--gradual-step", type=float, default=2.0,
                    help="density multiplier per gradual layer (2.0 doubles; "
                         "1.5 is gentler, so a new pass lands nearer the one "
                         "already beside it and bridges less)")
    ap.add_argument("--gradual", type=int, default=2,
                    help="sparse layers below a solid one that get denser")
    ap.add_argument("--fan", type=int, default=204,
                    help="part cooling fan 0-255 for normal layers")
    ap.add_argument("--fan-first", type=int, default=0,
                    help="fan on layer 1 (adhesion)")
    ap.add_argument("--fan-bridge", type=int, default=255,
                    help="fan on the first solid layer over sparse infill")
    ap.add_argument("--no-first-arcs", dest="first_arcs",
                    action="store_false", default=True,
                    help="emit layer 0 as straight moves only, like Orca does")
    ap.add_argument("--first-flow", type=float, default=1.0,
                    help="flow multiplier on layer 1")
    # Uniform wall diameters are ON. The escape hatch exists to reproduce the
    # old void behind the outer wall, not because anyone should want it.
    ap.add_argument("--fermat", action="store_true",
                    help="Fermat traversal: in on every other ring, U-turn in "
                         "the fill, back out between them. Both ends on the "
                         "outer boundary, so layers need not alternate.")
    ap.add_argument("--z-ramp", dest="z_ramp", type=float, default=0.0,
                    help="spread the layer's Z rise over this many mm of path "
                         "(0 = climb it inside one move, a 35 degree ascent)")
    ap.add_argument("--no-volume-balance", dest="volume_balance",
                    action="store_false",
                    help="let solid layers run 2-4%% over, as they did before "
                         "Aug 2 2026")
    ap.add_argument("--alt-outward", dest="alt_outward", action="store_true",
                    help="alternate layers spiral bore-outward instead of "
                         "walking the same curve backwards — no direction "
                         "reversal at the layer join")
    ap.add_argument("--mirror", action="store_true",
                    help="reflect the part in X — reverses which way the "
                         "nozzle circles it, with the geometry unchanged")
    ap.add_argument("--rotate", type=float, default=0.0,
                    help="turn the part by DEG about Z before slicing")
    ap.add_argument("--no-taper-lap", dest="taper_lap", action="store_false",
                    help="pin every wall-tagged bead to full width, laps too")
    ap.add_argument("--no-uniform-walls", dest="uniform_walls",
                    action="store_false",
                    help="one exact wall and a field behind it (the old void)")
    ap.add_argument("--offset-field", dest="offset_field",
                    action="store_true",
                    help="field is offset-like near the wall, ratio deeper in")
    ap.add_argument("--ref", default=REF)
    a = ap.parse_args()

    m = trimesh.load(a.stl)
    # TURN THE PART UNDER THE NOZZLE, TO SEE WHETHER THE DEFECT TURNS WITH IT.
    #
    # Ivy, off the third coin: *"is what I'm seeing coming from direction
    # changes? Flip the code and coin 180 degrees. Mirror it so i can see the
    # problem areas better."*
    #
    # This is the control the project has never run. Every mark on the part so
    # far has been argued about as if it belonged to the GEOMETRY -- this face
    # of the octagon, that side of the bore. Nobody checked. Rotating the model
    # separates the two possible owners cleanly, because the part turns and the
    # machine does not:
    #
    #   the mark turns with the part  ->  it is ours: the field, the levels,
    #                                     the seam angle, the toolpath
    #   the mark stays on the plate   ->  it is the machine: an axis, a belt,
    #                                     the fan, the direction of travel
    #
    # `--mirror` is the sharper one for her actual hypothesis. Reflection
    # reverses HANDEDNESS, so the nozzle circles the part the other way round
    # while the geometry is otherwise identical -- if the marks are made by
    # which way the bead is being dragged, they swap sides and nothing else
    # changes. Rotation cannot tell you that; only a mirror can.
    if a.mirror:
        m.apply_transform(np.diag([-1.0, 1.0, 1.0, 1.0]))
        m.invert()                       # keep the winding outward-facing
    if a.rotate:
        t = math.radians(a.rotate)
        m.apply_transform(np.array([[math.cos(t), -math.sin(t), 0, 0],
                                    [math.sin(t), math.cos(t), 0, 0],
                                    [0, 0, 1, 0], [0, 0, 0, 1]]))
    M = machine.learn(a.ref)
    centre_on_bed(m)
    s = M.s
    layer, w = s["layer_height"], s["outer_width"]
    sp = bead_spacing(w, layer)
    # FIRST-LAYER SPACING MATCHES ORCA'S, WHICH IS THE WIDTH.
    #
    # The one parameter never matched to a first layer that prints clean.
    # Measured off the reference: Orca lays layer 0 at 0.601 mm spacing under a
    # 0.600 mm bead -- spacing == width, beads just touching. We lay it at
    # 0.535, because bead_spacing() applies the rounded-rectangle interlock,
    # spacing = w - h(1 - pi/4). That model says neighbours nest into each
    # other's rounded sides, which is true when a bead can also spread DOWNWARD
    # into the layer below. On glass it cannot: the plate is flat and rigid, the
    # sides have nowhere to nest, and 12% tighter packing at the same flow is
    # simply 12% more plastic per unit area than the space can hold.
    sp0 = w if True else sp
    zoff = s["z_offset"]
    f_out, f_first = int(s["outer_speed"] * 60), int(s["first_speed"] * 60)
    f_travel = int(s["travel_speed"] * 60)
    lo, hi = m.bounds[0], m.bounds[1]
    nl = int(np.ceil((hi[2] - lo[2]) / layer))

    regions = [P.layer_region(m, lo[2] + (i + 0.5) * layer) for i in range(nl)]
    if a.layers:
        regions = regions[:a.layers]

    g = [f"; cursive -- one bead, {nl} layers, density {a.density}"]
    st = dict(layers=0, solid=0, sparse=0, filament=0.0, points=0, travels=0,
              worst_layer=0.0, wmin=9.9, wmax=0.0, skirt_mm=0.0)
    pos = None
    flip = False
    fan = None
    prev_ts = None

    for li, reg in enumerate(regions):
        if reg is None or reg.is_empty:
            continue
        z = lo[2] + (li + 1) * layer
        is_solid = solid_layer(regions, li, a.top, a.bottom)

        # GRADUAL INFILL. A solid layer sitting on 15% infill has to bridge the
        # gap between infill passes -- 3 mm on the coin -- and it dips. Doubling
        # the density for each of the last couple of sparse layers halves that
        # span twice over, so the skin bridges under a millimetre. Costs almost
        # no plastic, because it is two layers.
        #
        # Free here in a way it is not elsewhere: density is just how many
        # levels of the field to take, so a denser layer is the same curve with
        # more turns -- no pattern change, no new joins, no crossing risk.
        steps_up = 0
        if not is_solid and a.gradual > 0:
            for k in range(1, a.gradual + 1):
                j = li + k
                if j < len(regions) and solid_layer(regions, j, a.top,
                                                    a.bottom):
                    steps_up = a.gradual + 1 - k
                    break
        nxt = regions[li + 1] if li + 1 < len(regions) else None
        # THE BOTTOM IS A SURFACE TOO. Ivy, twice, looking at the fish-scale on
        # the plate side: *"Why can't we just treat the bottom like the top?"*
        #
        # No reason, and it was never a decision -- `is_top` only ever looked
        # UPWARD, so layer 0 was tagged `Internal solid infill` and printed with
        # buried-infill speed and acceleration. It is not buried. It is the face
        # you put your thumb on, the only one printed against a mirror, and the
        # one she has been reading defects off all day. The top surface gets its
        # own speed and its own acceleration precisely because it is looked at;
        # the bottom has exactly the same claim.
        is_top = is_solid and (nxt is None or nxt.is_empty
                               or li >= len(regions) - a.top
                               or li == 0)
        dens = 1.0 if is_solid else min(
            1.0, a.density * (a.gradual_step ** steps_up))
        if steps_up:
            st["gradual_layers"] = st.get("gradual_layers", 0) + 1
        # The start angle must FOLLOW the nozzle, not a schedule. Rotating it
        # by the golden angle per layer scattered the seam beautifully and
        # broke the part: moving the start angle moves BOTH ends of the curve,
        # so consecutive layers stopped meeting -- 1 travel became 18 and the
        # worst layer join went from 0.00 mm to 39.48 mm.
        #
        # And it was the wrong diagnosis. With 0.00 mm joins the bead never
        # stops, so the seam is not a start/stop artifact at all: it is the
        # bare `G1 Z` dwelling over one spot with pressure still in the melt,
        # once a layer, always at the same place. That is fixed below by
        # ramping Z inside the first extruding move instead.
        ang = 0.0
        if pos is not None:
            cen = reg.centroid
            ang = float(np.arctan2(pos[1] - cen.y, pos[0] - cen.x))
            # WALK THE JOIN ROUND THE PART, ONE BEAD AT A TIME.
            #
            # Ivy: *"the seam is less pronounced, but still there."* Measured on
            # the file: 15 of 18 layer transitions landed within 20 degrees of
            # each other, because the start angle follows the previous layer's
            # end and so converges on one ray. Stacked transitions are a seam
            # whatever else is fixed.
            #
            # Scattering them by the golden angle was the obvious move and it
            # was wrong -- it moves BOTH ends of the curve, so consecutive
            # layers stopped meeting and the worst join went to 39.48 mm. The
            # join does not need to be scattered, only not to REPEAT: shifting
            # it by less than one bead each layer walks it steadily round the
            # part while keeping every join inside a bead's width.
            r = float(np.hypot(pos[0] - cen.x, pos[1] - cen.y))
            ang += (w * 0.6) / max(r, w)
        # STACKING AND NO REVERSAL, BOTH. Ivy: *"the only thing wrong with
        # spirals is you aren't stacking them"*, then *"no. fix both"*.
        #
        # She was right that stacking is non-negotiable, and it turned out they
        # already were. Alternating by LEVEL order does not move the rings at
        # all -- measured, inward and outward layers put their beads at exactly
        # the same radii (4.75-5.5, 7.75-8.25, 11.25-11.75, 15-15.5, 18.5-20).
        #
        # What said otherwise was my own instrument. Reconstructing a layer from
        # G-code X/Y endpoints turns every G2/G3 arc into the CHORD across it,
        # which cuts through the part, so the layer below appeared to be
        # somewhere it was not: "worst offset 5.23 mm", all of it mine. Sampling
        # the arcs properly shows layers 1-11 at 96-100% supported.
        #
        # So reversing POINT order was fixing a phantom, and it cost 17 direction
        # reversals at the layer joins -- the seam. Level order it is: stacked
        # AND no reversal.
        # BACKTRACK, DO NOT MIRROR. Reversing the LEVEL order builds the
        # mirror-image spiral, which sits in the gaps of the layer below at
        # sparse density. Reversing the POINT order is the same curve walked
        # backwards, so it stacks exactly -- "follow the spiral all the way up".
        #
        # *** AND IT PUTS A 140 DEGREE REVERSAL ON THE EXPOSED WALL, EVERY
        # OTHER LAYER, AT THE SAME POINT. ***
        #
        # Ivy, off the fourth coin: *"is what I'm seeing coming from direction
        # changes? we should never reverse direction on an exposed wall."*
        #
        # Measured on the emitted file, the angle between the last tangent of
        # one layer and the first tangent of the next, XY gap 0.000 mm at every
        # one of them:
        #
        #     L1->2  137.6    L3->4  138.6    L5->6  142.4    L7->8  144.3
        #     L9->10 145.9    L11->12 147.9   L13->14 150.1   L15->16 151.8
        #     (the layers between: 53-60 degrees, which is not small either)
        #
        # The nozzle decelerates to a near stop, turns back on itself, and
        # accelerates away with pressure still in the melt -- on the wall you
        # look at, stacked in one place up the whole part. `--alt-outward`
        # walks alternate layers from the bore outward instead, which reverses
        # the LEVEL order and leaves the winding alone, so the nozzle keeps
        # circling the same way and merely drifts the other direction. The
        # objection above (sparse layers landing in the gaps) is real but was
        # never measured; `outward` has been in `one_line` the whole time.
        raw, ls = F.one_line(reg, w, sp0 if li == 0 else sp,
                             wall_loops=a.walls, density=dens,
                             angle=ang,
                             outward=(a.alt_outward and flip),
                             inherited=prev_ts,
                             uniform_walls=a.uniform_walls,
                             offset_field=a.offset_field,
                             fermat=a.fermat)
        if raw is None:
            continue
        from shapely.geometry import MultiLineString
        walls_ls = MultiLineString([np.asarray(r.coords, float)
                                    for r in _wall_rings(reg, w)])
        # Exact only where the curve IS a wall. A wider band kept raster
        # staircase from the field rings at zero tolerance, which is noise, not
        # fidelity: 4950 points a layer against 4483 for the same 100.00% wall.
        c = F.trim(simplify_off_walls(raw, walls_ls, 0.15, TOL),
                   protect=walls_ls, keep=w * 1.2)
        if flip and not a.alt_outward:
            c = c[::-1]
        if len(c) < 2:
            continue
        flip = not flip
        # Widen the bead to meet the gap ONLY where the gap is meant to be
        # filled. On a sparse layer the passes are deliberately far apart, so
        # chasing that gap just spends plastic -- it clamped to 0.870 mm, more
        # than twice the nozzle, to fill space that is supposed to be empty.
        #
        # AND THE FIRST LAYER IS CLAMPED TOO, whether or not it is solid.
        # Ivy, reading the breaks off the plastic: *"a piping bag that's... not
        # going back on itself, but slowing maybe? And then speeding up. Causing
        # beads that go from small at both ends to fat in the middle of the
        # bead. Perhaps we're squeezing harder there?"* Right about the squeeze;
        # the cause is sharper than the guess. Measured on coin_g2.0: layer 0
        # has ONE F change in 2565 extruding segments -- the speed never varies
        # at all -- while commanded width swings 0.597 to 0.848 mm, 2.12x the
        # 0.4 nozzle. Constant tip speed, 42% more plastic per millimetre, so it
        # has nowhere to go but up: fat in the middle of a bead, thin at both
        # ends, which is exactly what she was looking at.
        #
        # Share of bead length over 0.62 mm was 16 / 18 / 19% on the three solid
        # layers against 0% on every sparse one, because `wmax` was clamping
        # sparse only. The layer stuck to the plate was the least protected.
        #
        # *** REVERSED, 15:20, AND THE MEASUREMENT THAT DID IT. ***
        #
        # Clamping layer 0 flat was WRONG, and the surface that works proves it.
        # Ivy asked the question that settles it -- does the top's line vary as
        # much as the bottom's? Measured on the same file:
        #
        #     BOTTOM layer 0     2 distinct widths   changes once in 2572 mm
        #     TOP    layer 17   89 distinct widths   changes 236 times,
        #                                            once every 9.8 mm, 0.593-0.770
        #
        # The top varies CONSTANTLY and comes out a mirror. The clamp turned the
        # bottom into a step function and it scaled. Pass spacing on layer 0 is
        # not constant either -- 0.532 to 0.576, a 0.044 mm spread -- so a fixed
        # width over-fills wherever the spacing is tight and under-fills
        # wherever it is loose. On a top surface the excess escapes downward
        # into the layer below. On glass it has nowhere to go, so it stands up
        # as a lens, and the deficit beside it is the valley. That is a scale.
        #
        # *** AND REVERSED AGAIN, 15:40, BY IVY'S EYE AND THE FILE. ***
        #
        # She watched the nozzle: *"I'm watching the bead get squish stretch
        # over and over again."* Counted in the G-code, flow changes over 1%
        # on layer 0:
        #
        #     ours, width tracking the gap   644 changes, one every 4.0 mm,
        #                                    every 0.27 s, E/mm spread 11.6%
        #     ours, one constant width         0 changes, spread 0.8%
        #     ORCA's own first layer          54 changes, one every 153 mm,
        #                                    every 10.2 s, spread 0.4%, ONE width
        #
        # Twelve times more often, across a range twenty-nine times wider. Every
        # one of those is the extruder asked to change rate while melt pressure
        # lags behind it, at about 4 Hz -- which is the rhythm she is watching.
        #
        # The top layer gets away with varying because it welds into plastic
        # that absorbs the error. Layer 0 is cast against a mirror and every
        # correction shows. So layer 0 gets ONE width, like Orca, and the
        # variation lives where it is invisible.
        #
        # Honest limit: `coin_clamp0` already had 1 width and 0 flow changes and
        # Ivy still called the scale "softer but very much still there". So this
        # removes the 4 Hz modulation she can see and is not proven to remove
        # the scale. Do not promise her it will.
        ws = F.advance_widths(c, w, layer, nominal=sp,
                              wmax=None if (is_solid and li > 0) else w,
                              walls=walls_ls)
        # A WALL IS ONE WIDTH. `advance_widths` sets every bead from the real
        # gap to its neighbour, which is right in the fill -- it closes gaps
        # nobody sees -- and wrong on a surface, where the width IS what you
        # see. Measured on the emitted file, the outer wall was breathing from
        # 0.270 to 0.870 mm, and Ivy read it straight off the part: "Wavy lines
        # from extrusion thickness on walls especially the walls on the octagon
        # side". Worst on the flats because that is where the field's contours
        # are morphing octagon into circle, so the distance to the next pass in
        # varies most.
        roles = classify(c, walls_ls, w, sp, a.walls, is_solid, is_top)
        # ...but pin only where the stroke IS the surface, not where it has
        # drifted back on top of it. `surface_run` separates those by position
        # along the stroke; see its docstring for why the label cannot.
        surf = surface_run(c, walls_ls, w) if a.taper_lap \
            else np.ones(len(c), bool)
        ws = np.array([w if ("wall" in roles[min(k, len(roles) - 1)].lower()
                             and surf[min(k, len(surf) - 1)])
                       else ws[k] for k in range(len(ws))], float)
        # A SOLID LAYER EXTRUDES WHAT THE LAYER HOLDS. NOT A PERCENT MORE.
        #
        # Ivy, once the bottom came right: *"maybe we need to take what we
        # learned from the bottom layer and apply it to every layer..."*
        #
        # What the bottom layer taught is one sentence -- we were putting in
        # more plastic than the space could hold. On glass that had nowhere to
        # go but up, and it read as fish scale. On every layer above, the
        # surplus has somewhere to go: SIDEWAYS, into the walls. Z is commanded
        # absolutely, so a layer that carries 1.5% too much plastic cannot get
        # taller; it gets wider. That is the proud wall, and it is why it
        # survived every check -- nothing here ever weighed a layer.
        #
        # `layer_volume.py` weighs it, with no bead model at all: sum of E times
        # the filament cross-section, against the layer polygon's area times the
        # layer height. Measured on the coin she printed at 19:00:
        #
        #     layer  0   -12.5%     <- correct, and NOT a target to copy
        #     layer  1    +2.5%
        #     layer  2    +1.6%
        #     layer 14    +0.8%
        #     layer 15    +1.6%
        #     layer 16    +1.2%
        #     layer 17    +1.5%
        #
        # Layer 0 belongs under, because on glass a bead cannot nest into its
        # neighbours and needs spacing equal to its full width. Everywhere above
        # it welds downward and genuinely does nest, so 1.00 is the right ratio
        # and +1.5% is real surplus. It comes from `advance_widths`: emitted
        # median width 0.608 against a 0.600 nominal, because it widens freely
        # where the gap is large but floors at 0.45*w where the gap is small, so
        # the clipping is asymmetric and nets positive on every layer. (Not the
        # slew limiter -- suspected, measured, 0.4449 vs 0.4468 with it off.)
        #
        # So balance the books, and take it out of the FILL. Ivy's own rule,
        # said three times today about geometry and now true of volume:
        # remainders go in infill not walls. The walls keep their width exactly;
        # the fill absorbs the whole correction. No tuned constant -- the target
        # is the polygon.
        #
        # WHAT THE TARGET IS, SETTLED BY MEASUREMENT AND NOT BY ARGUMENT. The
        # balance works in the slicer's own mm^3, before `machine.s["flow"]`
        # (0.98 here) is applied -- so the EMITTED file measures about -2%, and
        # the obvious worry is that this is now 2% under rather than balanced.
        # It is not, and the way to know is to run the same instrument over
        # Orca's own reference slice:
        #
        #     Orca reference     median -2.5%
        #     cursive, before    +2.5% to +3.9%
        #     cursive, after            -2.0%
        #
        # Orca commands geometrically exact volume and lets the flow ratio
        # scale it, which is the right separation: the slicer owes correct
        # geometry, and the flow ratio is Ivy's machine calibration sitting on
        # top of it. Before this, cursive put down five to six percentage
        # points more plastic per solid layer than Orca does, on every layer,
        # and there was nowhere for it to go but out into the walls.
        if a.volume_balance and is_solid and li > 0 and len(ws):
            segl = np.linalg.norm(np.diff(c, axis=0), axis=1)[:len(ws)]
            k_area = layer * (1.0 - math.pi / 4.0)      # A = h*(w-h) + pi h^2/4
            area = layer * (ws - layer) + math.pi * layer * layer / 4.0
            iswall = np.array([("wall" in roles[min(i, len(roles) - 1)].lower())
                               for i in range(len(ws))])
            vw = float((area * segl)[iswall].sum())
            vf = float((area * segl)[~iswall].sum())
            want = reg.area * layer
            if vf > 1e-9 and want > vw:
                kf = (want - vw) / vf
                # Do not let the books be balanced by starving the fill into
                # holes: the same 0.45*w floor the widths already respect.
                newa = np.clip(area * kf, layer * (w * 0.45 - layer)
                               + math.pi * layer * layer / 4.0, None)
                ws = np.where(iswall, ws, newa / layer + k_area)
                st["vol_scaled"] = st.get("vol_scaled", 0) + 1
                st["vol_k"] = kf
        # THE LAP AND THE WALL SHARE A LABEL, SO ROLE CANNOT SEPARATE THEM.
        #
        # Tried Aug 2 2026 and it BROKE THE VISIBLE SURFACE. The stroke laps
        # onto the outer wall it just laid -- measured, a fill centreline 0.100
        # mm from a wall centreline, two 0.6 beads with 0.5 mm of overlap, at
        # full width. `advance_widths` computes the taper for it correctly
        # (1948 points under 0.55 in isolation, floor 0.270); the pinning line
        # above throws it away because `classify` calls everything within
        # sp*(wall_loops-0.5) = 1.34 mm a wall.
        #
        # The attempted fix -- pin only the outer wall, cap everything else by
        # its real clearance -- did the exact opposite of what it was for:
        # outer wall width came out 0.337-0.600 where it must be 0.600, and the
        # lap was untouched at 7.1%. Because the lapped points ARE TAGGED
        # "Outer wall". Same string, so no role test can tell the surface you
        # look at from the pass that has drifted on top of it.
        #
        # Separating them needs something other than the label: which
        # REVOLUTION of the spiral a point belongs to, or its arc-length
        # position between wall passes. Not attempted.
        if li == 0 and a.first_flow != 1.0:
            # WELD SIDEWAYS, BECAUSE SIDEWAYS IS ALL THERE IS.
            #
            # Ivy: *"Why can't we just print like we're welding sideways instead
            # of acting like we're not?"* That is the whole bug, named.
            #
            # `advance_widths` targets `gap + layer*(1 - pi/4)` -- the width at
            # which a rounded bead just TOUCHES its neighbour. That model is
            # correct everywhere the bead also welds DOWNWARD into the layer
            # below, which is most of a part and is why the top surface comes out
            # a clean spiral. On layer 0 there is no downward. It is laid on
            # glass, the only bond it can make is lateral, and we were still
            # sizing it with a formula that budgets for a bond it cannot make.
            #
            # Measured, and this is what makes it certain the path is not at
            # fault: layer 0 and the top layer have the SAME toolpath --
            # spacing 0.535 vs 0.534 mm, three decimals apart -- and the top
            # comes out a mirror while the bottom scales. Same geometry, one
            # substrate, no substrate.
            #
            # At nominal the first layer gets 0.600 mm of bead on 0.535 mm of
            # spacing: 0.065 mm of overlap, 11%, which is a kiss, not a weld.
            # 1.14 puts it at 0.684 mm -- 0.149 mm of overlap, 22% -- so
            # adjacent beads are pressed into each other hard enough to fuse
            # into a sheet instead of sitting side by side as separate lenses.
            # That IS the fish scale: beads that never merged.
            #
            # Volumetric stays cheap: 0.684 x 0.28 x 15 mm/s = 2.9 mm3/s against
            # a 12 cap. The constraint here was never flow, it is geometry.
            ws = ws * a.first_flow

        g.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z - lo[2]:.2f}",
                  f"; LAYER_HEIGHT: {layer}"])

        # COOLING. Ivy: *"did you put cooling on above the top sparse layer?"*
        # No -- and checking turned up worse: the machine header ends with
        # `M106 S0` and nothing here ever turned the fan back on, so every part
        # tonight printed with NO part cooling at all. Orca's own reference file
        # brings it to S204 partway through layer 1 and leaves it there.
        #
        # The layer she asked about is the one that matters most: the first
        # SOLID layer sitting on sparse infill is bridging across the gaps
        # between the infill lines, and an uncooled bridge droops into them.
        # That layer gets everything the fan has.
        bridging = is_solid and li > 0 and not solid_layer(
            regions, li - 1, a.top, a.bottom)
        want_fan = (a.fan_first if li == 0
                    else a.fan_bridge if bridging else a.fan)
        if want_fan != fan:
            g.append(f"M106 S{int(want_fan)}"
                     + ("   ; bridging over sparse infill" if bridging else ""))
            fan = want_fan
        if bridging:
            st["bridge_layers"] = st.get("bridge_layers", 0) + 1

        lead = None
        if li == 0 and a.skirt:
            # the skirt IS the start of the bead -- it primes the nozzle and
            # runs straight into the wall, so nothing retracts before the part
            lead = P.skirt_lead_in(reg, w, loops=a.skirt, gap=a.skirt_gap,
                                   target_pt=c[0])
        first = lead[0] if lead is not None and len(lead) else c[0]

        if pos is None:
            g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                      f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}",
                      f"G1 Z{z + zoff:.3f}"])
            st["travels"] += 1
        else:
            d = float(np.hypot(*(first - pos)))
            st["worst_layer"] = max(st["worst_layer"], d)
            if d > w * 3.0:
                st["travels"] += 1
                g.extend([f"G1 Z{z + zoff + 0.4:.3f}",
                          f"G1 X{first[0]:.3f} Y{first[1]:.3f} F{f_travel}",
                          f"G1 Z{z + zoff:.3f}"])
            else:
                # RAISE Z WHILE MOVING, not while parked. A bare `G1 Z` with
                # the nozzle stationary is a dwell over one spot with pressure
                # still in the melt, so it oozes a blob there -- once per layer,
                # and until now always at the same place on the outer wall.
                # Folding Z into the first extruding move removes the dwell.
                g.append(f"; LAYER_Z_RAMP")
        cur = curw = curfeat = curacc = None

        def lay(pts, widths, roles=None, tag=None, force=None,
                arcs=True, region=None):
            """Emit a run, changing FEATURE / speed / acceleration as it goes.

            The stroke is one curve but it is not one feature, and tagging the
            whole of it `Outer wall` -- which is what this did -- made the
            preview lie and, worse, ran everything at the outer wall's 40 mm/s
            and 2500 mm/s^2. Sparse infill wants 140 mm/s and 6000.
            """
            nonlocal cur, curw, curfeat, curacc

            def head(role, lw):
                """FEATURE / accel / width bookkeeping. Returns the feedrate."""
                nonlocal curfeat, curacc, curw
                if role != curfeat:
                    g.append(f"; FEATURE: {role}")
                    acc = feature_accel(role)
                    if acc != curacc:
                        g.append(f"M204 S{acc}")
                        curacc = acc
                    curfeat = role
                if curw is None or abs(lw - curw) > 0.02:
                    g.append(f"; LINE_WIDTH: {lw:.3f}")
                    curw = lw
                # layer one runs at the machine's first-layer speed whatever
                # the feature is: adhesion beats throughput on the first layer
                f = f_first if li == 0 else int(feature_speed(role, s) * 60)
                # ...AND NEVER FASTER THAN THE HOTEND CAN MELT.
                #
                # Two clogs on the same file. Measured: median 14.1 mm^3/s,
                # peak 32.0 (a 0.82 mm bead at 140 mm/s), 70% of the bead above
                # 12 -- against `filament_max_volumetric_speed = 12` declared in
                # the machine's own profile. Orca's reference file for this
                # printer never exceeds 16.8 and is flat, because it caps every
                # move; I took its 140 mm/s infill speed and left the limiter
                # behind.
                #
                # This defect could not have existed before this session. Fixed
                # 0.6 mm beads at one speed sat inside the limit. Widening the
                # bead to fill the gap AND raising per-feature speeds multiply,
                # and nothing was watching the product.
                if a.max_vol > 0 and lw > 0:
                    f = min(f, int(60.0 * a.max_vol / (lw * layer)))
                return max(f, 300)

            steps = _arcs(pts, ARC_TOL) if arcs and len(pts) > 8 else None
            if steps is None:
                seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
                held = 0.0
                for k, ((x, y), d) in enumerate(zip(pts[1:], seg)):
                    d += held
                    if d < MIN_SEG:
                        held = d          # fold this hop into the next move
                        continue
                    held = 0.0
                    role = force or (roles[min(k + 1, len(roles) - 1)]
                                     if roles is not None else "Outer wall")
                    lw = float(widths[min(k, len(widths) - 1)])
                    fps = head(role, lw)
                    # THE CAP IS LAID TWICE AT EVERY INTERIOR VERTEX.
                    #
                    # Ivy found this: *"you're laying down lines and the ends
                    # are overlapping. you're using the center of the end point
                    # and then starting another bead right there. A that's NOT
                    # CURSIVE."* Each segment is a capsule with a round cap at
                    # both ends; two consecutive segments share a vertex, so
                    # both lay a cap there, while E is area x chord and knows
                    # nothing about it. Measured on layer 0: +13.1% coverage at
                    # a vertex against mid-segment, at a 1.037 mm pitch.
                    #
                    # A continuous stroke should carry caps only at its two
                    # TRUE ends. Every interior junction double-counts one disc
                    # of plan area, pi*(w/2)^2, and the volume that occupies is
                    # that area times the layer height. Charge half of it to
                    # each of the two segments that meet there, so a run of n
                    # segments pays (n-1) discs less than it does today.
                    e = d * _e_per_mm(lw, layer, M)
                    if CAP_FIX and k > 0:
                        e -= 0.5 * math.pi * (lw * 0.5) ** 2 * layer \
                             / max(_FIL_A, 1e-9)
                        e = max(e, 0.0)
                    st["filament"] += e
                    if tag is not None:
                        st[tag] = st.get(tag, 0.0) + d
                    g.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}"
                             + (f" F{fps}" if fps != cur else ""))
                    cur = fps
                return

            here = np.asarray(pts[0], float)
            idx = 0
            for step in steps:
                p = np.asarray(step[1], float)
                # find which original points this step consumed, so role and
                # width can come from the run rather than from one endpoint
                k = idx + 1
                while k < len(pts) - 1 and not np.allclose(pts[k], p):
                    k += 1
                lo_i, hi_i = idx, k
                role = force or (roles[min(hi_i, len(roles) - 1)]
                                 if roles is not None else "Outer wall")
                wr = widths[min(lo_i, len(widths) - 1):
                             max(min(hi_i, len(widths)), lo_i + 1)]
                lw = float(np.mean(wr)) if len(wr) else float(widths[-1])
                idx = k

                if step[0] == "arc" and float(np.ptp(wr)) < 0.05:
                    _, _p, cx, cy, ccw = step
                    ex, ey = round(float(p[0]), 3), round(float(p[1]), 3)
                    sx, sy = round(float(here[0]), 3), round(float(here[1]), 3)
                    ri, rj = round(cx - sx, 3), round(cy - sy, 3)
                    ccx, ccy = sx + ri, sy + rj
                    q0 = math.hypot(sx - ccx, sy - ccy)
                    q1 = math.hypot(ex - ccx, ey - ccy)
                    b0 = math.atan2(sy - ccy, sx - ccx)
                    b1 = math.atan2(ey - ccy, ex - ccx)
                    db = b1 - b0
                    if ccw and db <= 0:
                        db += 2 * math.pi
                    if (not ccw) and db >= 0:
                        db -= 2 * math.pi
                    off_part = False
                    if region is not None:
                        ts = np.linspace(0.0, 1.0, 9)
                        ang = b0 + db * ts
                        samp = np.c_[ccx + q0 * np.cos(ang),
                                     ccy + q0 * np.sin(ang)]
                        from shapely.geometry import LineString as _LS
                        off_part = not region.buffer(w * 0.5).covers(
                            _LS(samp))
                    # every guard from the routed emitter, re-derived from the
                    # ROUNDED numbers the printer will actually receive
                    if not (abs(q0 - q1) > 0.01 or abs(db) > math.pi
                            or q0 < 1e-6 or off_part):
                        arc_len = abs(db) * q0
                        if arc_len > 1e-6:
                            fps = head(role, lw)
                            e = arc_len * _e_per_mm(lw, layer, M)
                            st["filament"] += e
                            st["arcs"] = st.get("arcs", 0) + 1
                            if tag is not None:
                                st[tag] = st.get(tag, 0.0) + arc_len
                            g.append(f"{'G3' if ccw else 'G2'} X{ex:.3f} "
                                     f"Y{ey:.3f} I{ri:.3f} J{rj:.3f} "
                                     f"E{e:.5f}"
                                     + (f" F{fps}" if fps != cur else ""))
                            cur = fps
                            here = np.array([ex, ey], float)
                            continue
                    st["arc_rejected"] = st.get("arc_rejected", 0) + 1

                # FALL BACK TO THE RUN'S OWN POINTS, NOT A CHORD.
                #
                # An arc step spans many original points. Declining to emit it
                # as an arc -- because a guard rejected it, or because the bead
                # width varies too much across it for one E rate -- must put
                # those points back, one G1 each. Emitting a single straight
                # move to the arc's far endpoint instead cuts the corner off
                # the part: measured, 11 samples up to 10.60 mm outside the
                # region, while the identical file without arcs was 0/14656.
                # My own arc check found nothing wrong with the arcs, because
                # the arcs were never the problem -- the fallback was.
                run = (pts[lo_i + 1:hi_i + 1] if hi_i > lo_i
                       else np.asarray([p], float))
                for t_i, q_pt in enumerate(run):
                    d = float(np.hypot(*(np.asarray(q_pt, float) - here)))
                    # FOLD DEGENERATE MOVES ALWAYS, INCLUDING THE LAST OF A RUN.
                    # "always emit the last point" leaked 8 moves under 0.02 mm
                    # into the file, the smallest 5 microns -- and a 5 micron
                    # stub where the bore ring closes registers as a crossing.
                    # Dropping it moves the endpoint by 5 microns, which is a
                    # twentieth of the printer's own 0.1 mm coordinate
                    # resolution; the crossing it removes is real.
                    if d < MIN_SEG:
                        continue
                    lwi = float(widths[min(lo_i + t_i, len(widths) - 1)])
                    fps = head(role, lwi)
                    e = d * _e_per_mm(lwi, layer, M)
                    st["filament"] += e
                    if tag is not None:
                        st[tag] = st.get(tag, 0.0) + d
                    g.append(f"G1 X{q_pt[0]:.3f} Y{q_pt[1]:.3f} E{e:.5f}"
                             + (f" F{fps}" if fps != cur else ""))
                    cur = fps
                    here = np.array([round(float(q_pt[0]), 3),
                                     round(float(q_pt[1]), 3)], float)

        zramp = (pos is not None
                 and float(np.hypot(*(first - pos))) <= w * 3.0)
        if zramp:
            # first extruding move of the layer carries the Z change with it
            e0 = float(np.hypot(*(c[0] - pos))) * _e_per_mm(float(ws[0]),
                                                            layer, M)
            # CLIMB THE LAYER OVER A DISTANCE, NOT INSIDE ONE MOVE.
            #
            # Folding Z into the first extruding move removed the DWELL, which
            # was the blob. It did not remove the ramp: measured on the emitted
            # file, every layer sits at exactly ONE Z (1 distinct value over
            # 1316 moves on layer 1), so the whole 0.28 mm is climbed inside a
            # single ~0.4 mm move -- a **35 degree** ascent, laid as a bead,
            # at the join, in the same place as the direction change.
            #
            # Wang et al., Linear Helical Printing (Engineering Structures
            # 2025), do the opposite and measure it: *"extrusion and movement
            # speeds are held constant while the nozzle ascends continuously,
            # so the helix pitch matches the layer height."* Their four-point
            # bending numbers are +24.9% and +40.4% -- though note their win is
            # INTERLOCKING, not continuity, which we already have.
            #
            # Which we do have, and it is worth writing down because APPLY.md
            # says otherwise: measured over the whole coin, non-extruding
            # motions between the part's first and last extrusion = ZERO. Every
            # layer change already extrudes. `continuity.py` hides this by
            # bucketing layer changes into its "excluded" line, so our own
            # instrument under-reports our own product.
            #
            # Full helical Z is the real prize and it is NOT done here, because
            # 41% of a layer's length is G2/G3 and whether this firmware
            # interpolates Z through an arc is not something to assume on a
            # print. This spreads the rise over the first `--z-ramp` mm using
            # G1 only: 0.28 mm over 30 mm is 0.53 degrees instead of 35, for
            # about 5% of the layer emitted without arcs.
            zprev = z - layer
            run = float(a.z_ramp)
            seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
            if run > 0 and len(seg) and seg.sum() > run:
                cum = np.r_[0.0, np.cumsum(seg)]
                n_r = int(np.searchsorted(cum, run))
                g.append(f"G1 X{c[0][0]:.3f} Y{c[0][1]:.3f} "
                         f"Z{zprev + zoff:.3f} E{max(e0, 0.0):.5f} F{f_out}")
                st["filament"] += max(e0, 0.0)
                for i in range(1, n_r + 1):
                    frac = min(1.0, cum[i] / run)
                    ei = float(seg[i - 1]) * _e_per_mm(float(ws[i - 1]),
                                                       layer, M)
                    g.append(f"G1 X{c[i][0]:.3f} Y{c[i][1]:.3f} "
                             f"Z{zprev + layer * frac + zoff:.3f} "
                             f"E{max(ei, 0.0):.5f} F{f_out}")
                    st["filament"] += max(ei, 0.0)
                st["z_ramped"] = st.get("z_ramped", 0) + 1
                c = c[n_r:]
                ws = ws[n_r:]
                roles = roles[n_r:]
                pos = None if len(c) < 2 else c[0]
            else:
                g.append(f"G1 X{c[0][0]:.3f} Y{c[0][1]:.3f} Z{z + zoff:.3f} "
                         f"E{max(e0, 0.0):.5f} F{f_out}")
                st["filament"] += max(e0, 0.0)

        if lead is not None and len(lead) > 1:
            lead = _simplify(np.asarray(lead, float), TOL)
            lay(lead, np.full(len(lead), w),
                tag="skirt_mm", force="Skirt", arcs=False)
            # the lead-in lands ON the wall, so the part simply continues
            c = np.vstack([lead[-1:], c])
            ws = np.concatenate([ws[:1], ws])
        st.setdefault("feat", set()).update(roles)
        # ARCS OFF ON LAYER 0, as a single-variable test. The one hard
        # difference left between our first layer and Orca's, after velocity
        # and width and spacing and flow all came back identical: ours is 60%
        # G2/G3 by length, Orca's first layer contains NOT ONE ARC.
        lay(c, ws, roles=roles, region=reg,
            arcs=(a.first_arcs if li == 0 else True))

        st["wmin"] = min(st["wmin"], float(ws.min()))
        st["wmax"] = max(st["wmax"], float(ws.max()))
        prev_ts = ls.get("ts")
        pos = c[-1]
        st["layers"] += 1
        st["solid" if is_solid else "sparse"] += 1
        st["points"] += len(c)

    # progress markers BEFORE retime, so retime's layer count still sees the
    # same `; CHANGE_LAYER` lines it always did
    g = layer_progress(g)
    head = retime(list(M.header), g, st, layer, hi[2] - lo[2])
    text = "\n".join(head + g + M.footer)
    # Our own gcode should play our own song. Ivy: *"when you send your gcode
    # for cursive it does the normal song."* The header we learned off the
    # reference Orca file carries Bambu's sound markers with it, so this is the
    # same swap `a1_jukebox/orca_post.py` does. Silent no-op if the jukebox is
    # down -- a print never breaks for the music.
    text, song = jingle.apply(text)
    open(a.out, "w").write(text)
    print(f"  layers        {st['layers']}   ({st['solid']} solid, "
          f"{st['sparse']} sparse @ {a.density})")
    print(f"  points        {st['points']}")
    print(f"  filament      {st['filament']:.1f} mm")
    print(f"  skirt         {st['skirt_mm']:.1f} mm")
    print(f"  gradual       {st.get('gradual_layers', 0)} layer(s) densified "
          f"under a skin")
    print(f"  fan           {a.fan_first} first / {a.fan} normal / "
          f"{a.fan_bridge} on {st.get('bridge_layers', 0)} bridging layer(s)")
    print(f"  travels       {st['travels']}")
    print(f"  arcs          {st.get('arcs', 0)} emitted, "
          f"{st.get('arc_rejected', 0)} rejected by the guards")
    if st.get("feat"):
        print(f"  features      {', '.join(sorted(st['feat']))}")
    print(f"  worst layer join {st['worst_layer']:.2f} mm")
    print(f"  bead width    {st['wmin']:.3f} .. {st['wmax']:.3f} mm "
          f"(nominal {w})")
    print(f"  jingle        {song}" if song else
          "  jingle        stock Bambu (jukebox unreachable)")
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
