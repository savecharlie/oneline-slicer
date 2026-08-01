"""Reorder a slicer's finished gcode into continuous paths.

This is the sew point. Orca (or Prusa, or Cura) does everything it is good at --
Arachne variable-width walls, real infill patterns, real organic tree supports,
bridging, seam placement, cooling -- and then hands us the gcode. We do not
re-slice anything. We only change the ORDER the extrusions are drawn in, and
replace short in-material travels with extrusions.

Orca runs this for you: Print settings -> Others -> Post-processing Scripts.
The script is passed the gcode path as its first argument.

Why this beats reimplementing: the geometry is already right. Orca's own comment
on the function that orders extrusions says "Chain the paths hierarchically by a
greedy algorithm to minimize a travel distance" -- minimising is exactly the
thing we replace with eliminating.

The legality rule is the same one the generator uses, and it is not negotiable:
NOTHING is extruded unless the segment is short and lies over material that
already exists. Here we can compute that from the gcode itself -- the previous
layer's own extrusions, buffered by their width, ARE the material underneath.
"""
import re
import sys

import numpy as np
from shapely.geometry import LineString
from shapely.ops import unary_union

LAYER_MARKERS = ("; CHANGE_LAYER", ";LAYER_CHANGE", ";LAYER:")
MAX_CONNECT = 3.0          # mm; past this it is a travel, not a hand-off
_NUM = r"([-+]?[0-9]*\.?[0-9]+)"


class Run:
    """One continuous extrusion, with everything needed to re-emit it.

    A CLOSED run may be entered anywhere. Orca puts a seam wherever it likes,
    and treating that seam as the only entry point is what leaves the reorder
    chaining across the part: the nearest *start* is often on the far side of a
    loop whose nearest *point* is a bead away. Rolling the loop -- carrying each
    segment's own E with it, so the extrusion is unchanged -- turns most joins
    into one-bead hops.
    """
    __slots__ = ("pts", "es", "role", "width", "feed", "start", "end", "closed")

    def __init__(self, pts, es, role, width, feed=None):
        self.pts = np.asarray(pts, float)
        self.es = list(es)                    # E for each segment
        self.role = role
        self.width = width
        self.feed = feed
        self.closed = bool(len(self.pts) > 3 and
                           np.hypot(*(self.pts[0] - self.pts[-1])) < 0.05)
        self.start = self.pts[0]
        self.end = self.pts[-1]

    def rolled(self, near):
        """This run re-entered at the vertex nearest `near`."""
        if not self.closed or near is None:
            return self.pts, self.es
        p = self.pts[:-1]
        e = self.es
        k = int(np.argmin(((p - np.asarray(near)) ** 2).sum(1)))
        pts = np.vstack([np.roll(p, -k, axis=0), p[k:k + 1]])
        es = e[k:] + e[:k]
        return pts, es

    def emit(self, near, feed=None):
        pts, es = self.rolled(near)
        out = []
        for (x, y), e in zip(pts[1:], es):
            out.append(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f}")
        return pts[0], pts[-1], out


def _val(line, axis):
    m = re.search(axis + _NUM, line)
    return float(m.group(1)) if m else None


def parse_layers(text):
    """[(preamble_lines, [Run, ...], trailing_lines)] plus header and footer."""
    lines = text.split("\n")
    first = next((i for i, l in enumerate(lines)
                  if any(l.startswith(m) for m in LAYER_MARKERS)), None)
    if first is None:
        raise ValueError("no layer markers; is this sliced gcode?")
    header, layers = lines[:first], []
    cur_pre, runs, run_lines, run_pts = [], [], [], []
    role, width, feed = "Unknown", 0.42, None
    x = y = None
    prev_xy = None
    footer_at = len(lines)

    def close_run():
        nonlocal run_lines, run_pts
        if len(run_pts) > 1:
            assert len(run_lines) == len(run_pts) - 1, (
                f"点/E desync: {len(run_pts)} pts vs {len(run_lines)} E")
            runs.append(Run(run_pts, run_lines, role, width, feed))
        run_lines, run_pts = [], []

    for i in range(first, len(lines)):
        l = lines[i]
        if any(l.startswith(m) for m in LAYER_MARKERS):
            close_run()
            if runs or layers:
                layers.append((cur_pre, runs))
            cur_pre, runs = [l], []
            continue
        if l.startswith("; FEATURE:"):
            # a role change does NOT necessarily break the extrusion; only a
            # travel does. Record it and carry on.
            role = l.split(":", 1)[1].strip()
            continue
        if l.startswith("; WIPE_START") or l.startswith("; WIPE_END"):
            # NEVER carry these through. They bracket wipe moves, which we do
            # not reproduce -- but an unmatched WIPE_START tells the viewer
            # everything after it is a wipe, forever. That is how 92.5% of the
            # print came out classified as Wipe and hidden: the model was
            # entirely there and entirely invisible.
            continue
        if l.startswith("; LINE_WIDTH:"):
            try:
                width = float(l.split(":", 1)[1])
            except ValueError:
                pass
            continue
        if l.startswith("; filament end gcode") or l.startswith("; EXECUTABLE_BLOCK_END"):
            footer_at = i
            break
        # G2/G3 ARCS COUNT. Orca emits 43,000 of them on a single part; a
        # parser that only knows G0/G1 shreds every run into fragments -- 57,780
        # runs of ~0 mm, which is what the first version reported. We keep the
        # arc line verbatim and only need its endpoint for the geometry.
        m = re.match(r"G[0123]\s", l)
        if m:
            nx, ny = _val(l, "X"), _val(l, "Y")
            e = _val(l, "E")
            fm = re.search(r"\bF" + _NUM, l)
            if fm:
                nf = float(fm.group(1))
                # remember the printing feedrate, not the travel one
                if _val(l, "E") is not None or (nx is None and ny is None):
                    feed = nf
            prev_xy = None if x is None else (x, y)
            if nx is not None:
                x = nx
            if ny is not None:
                y = ny
            moved = nx is not None or ny is not None
            if (moved and (e is None or e <= 0)
                    and not run_pts and not runs):
                # A POSITIONING MOVE IN THE PRESERVED PREAMBLE IS POISON.
                # Orca's own travel to its first path stays in the layer header
                # when we keep it verbatim -- it teleports the nozzle, our
                # tracked position becomes fiction, and the next "0.03 mm
                # hand-off" draws a 124 mm line straight across the part. Those
                # were the diagonals through the maze corridors. Z moves must
                # survive (they set the layer); XY moves must not.
                if _val(l, "Z") is not None:
                    zpart = re.search(r"Z" + _NUM, l)
                    cur_pre.append(f"G1 Z{float(zpart.group(1)):.3f}")
                continue
            if not moved:
                # F-only, Z-only or a bare retract/unretract. NOT a travel --
                # closing the run here shredded 22,392 real runs into 59,588
                # fragments, because Orca emits "G1 F1628.571" constantly.
                # do NOT collect this into the E list -- it is not an E. The
                # run's moves are regenerated from (point, E) pairs, so a bare
                # F or Z line simply has no place in it. Appending the raw text
                # here desynchronised points from E values and the length guard
                # then silently binned most of the object: filament -54.7%.
                if not run_pts and not runs:
                    cur_pre.append(l)
                continue
            if e is not None and e > 0:
                if not run_pts and prev_xy is not None:
                    run_pts.append(list(prev_xy))
                run_pts.append([x, y])
                run_lines.append(e)          # keep the E, not the text
            else:
                close_run()
                if not runs:
                    cur_pre.append(l)
            continue
        if not runs:
            cur_pre.append(l)
    close_run()
    if runs or cur_pre:
        layers.append((cur_pre, runs))
    return header, layers, lines[footer_at:]


def material_of(runs):
    """The area a layer's runs actually cover -- what the next layer sits on."""
    if not runs:
        return None
    segs = [LineString(r.pts).buffer(max(r.width, 0.2) / 2, cap_style=2)
            for r in runs if len(r.pts) > 1]
    return unary_union(segs) if segs else None


def reorder(runs, start, below):
    """Greedy nearest-end order, then mark which joins may be extruded."""
    if not runs:
        return []
    # Greedy, entering each run at its NEAREST POINT. A depth-first walk of a
    # proximity graph was tried and is worse (travels 11,097 -> 12,755): it
    # dives deep and then backtracks to an earlier branch with the nozzle far
    # away, and every backtrack costs a travel. Greedy never backtracks.
    rest = list(range(len(runs)))
    pos = start
    order = []
    while rest:
        k = min(rest, key=lambda j: _nearest_on(runs[j], pos)[1])
        order.append(k)
        rest.remove(k)
        entry, _ = _nearest_on(runs[k], pos)
        pos = entry if runs[k].closed else runs[k].end
    return order


def _nearest_on(run, pos):
    if pos is None:
        return run.start, 0.0
    if run.closed:
        k = int(np.argmin(((run.pts - np.asarray(pos)) ** 2).sum(1)))
        p = run.pts[k]
    else:
        p = run.start
    return p, float(np.hypot(*(p - np.asarray(pos))))


def process(text, e_per_mm=None, retract=None, travel_f=9000):
    header, layers, footer = parse_layers(text)
    if retract is None:
        m = re.search(r"^;\s*retraction_length\s*=\s*([\d.]+)", text, re.M)
        retract = float(m.group(1)) if m else 0.8
    m = re.search(r"^;\s*retraction_minimum_travel\s*=\s*([\d.]+)", text, re.M)
    min_travel = float(m.group(1)) if m else 1.0
    out = list(header)
    pos = None
    below = None
    stats = {"layers": len(layers), "runs": 0, "handoffs": 0,
             "travels": 0, "retracts": 0}
    for pre, runs in layers:
        out.extend(pre)
        order = reorder(runs, pos, below)
        prev_run = None
        for idx in order:
            r = runs[idx]
            entry, d = _nearest_on(r, pos)
            ok = False
            if pos is not None and d <= MAX_CONNECT:
                seg = LineString([pos, entry])
                # Over material means over ANY material that exists at the
                # moment the nozzle crosses -- including the run we have just
                # laid down on THIS layer. Testing only the layer below
                # rejected 2,662 joins, most of them under 1 mm, because two
                # adjacent perimeters are one bead apart and the bead beneath
                # them belongs to this layer, not the last one.
                ok = bool(below is not None and below.covers(seg))
                if not ok and prev_run is not None:
                    near = unary_union([
                        LineString(prev_run.pts).buffer(
                            max(prev_run.width, 0.2) / 2, cap_style=2),
                        LineString(r.pts).buffer(
                            max(r.width, 0.2) / 2, cap_style=2)])
                    ok = bool(near.covers(seg))
            if ok and e_per_mm:
                out.append(f"; hand-off {d:.2f} mm")
                out.append(f"G1 X{entry[0]:.3f} Y{entry[1]:.3f} "
                           f"E{max(d, 0.001) * e_per_mm:.5f}")
                stats["handoffs"] += 1
            else:
                # a travel must RETRACT. Orca's retract/unretract lived in the
                # gaps between runs, which we discard when we reorder -- drop
                # them and every remaining travel oozes, which would be worse
                # than the file we started from.
                # ...but only when the hop is long enough to be worth it.
                # Retracting on EVERY travel took 12,580 retractions to 27,919,
                # which is its own defect: grinding, heat creep and time.
                if d > min_travel:
                    out.append(f"G1 E-{retract:.3f} F1800")
                    out.append(f"G1 X{entry[0]:.3f} Y{entry[1]:.3f} F{travel_f}")
                    out.append(f"G1 E{retract:.3f} F1800")
                    stats["retracts"] += 1
                else:
                    out.append(f"G1 X{entry[0]:.3f} Y{entry[1]:.3f} F{travel_f}")
                stats["travels"] += 1
            out.append(f"; FEATURE: {r.role}")
            out.append(f"; LINE_WIDTH: {r.width}")
            if r.feed:
                # WITHOUT THIS EVERY EXTRUSION INHERITS THE TRAVEL FEEDRATE.
                # Orca states the printing speed on bare "G1 F..." lines which
                # live between runs; dropping them left the whole disc set to
                # print at 150 mm/s.
                out.append(f"G1 F{r.feed:.0f}")
            _s, _e, body = r.emit(pos)
            out.extend(body)
            stats["runs"] += 1
            pos = _e
            prev_run = r
        below = material_of(runs)
    out.extend(footer)
    return "\n".join(out), stats


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print("usage: oneline-post <file.gcode>", file=sys.stderr)
        return 2
    path = argv[0]
    text = open(path, errors="ignore").read()
    new, st = process(text, e_per_mm=0.0685)
    open(path, "w").write(new)
    print(f"oneline-post: {st['layers']} layers, {st['runs']} runs, "
          f"{st['handoffs']} hand-offs, {st['travels']} travels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
