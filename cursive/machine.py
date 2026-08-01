"""Learn a printer from a gcode file it has already printed.

This is the whole portability story, and it exists because of what a day of
failed prints taught us: a printer's start sequence is a thousand lines of
heating, nozzle wiping, bed levelling and extrusion calibration that nobody
should hand-write, and its config block already states every width, speed and
temperature you need. So we do not ask the user to configure anything. We ask
for one gcode file their machine has actually printed, borrow its start and end
blocks verbatim, and read the settings out of it.

The one setting we do NOT trust the config block for is the z offset. Slicers
apply it silently on the way to the move, so `; z_offset = -0.05` and the actual
commanded `G1 Z0.23` are different facts. We measure it from the emitted motion
instead -- first-layer Z minus layer height -- because the artifact is the
authority, not the parameter that produced it. Getting this wrong prints
thirty layers into thin air, which is how we learned it.
"""
import re

# Layer markers, most specific first. Orca/Bambu, Prusa, Cura.
LAYER_MARKERS = ("; CHANGE_LAYER", ";LAYER_CHANGE", ";LAYER:", ";AFTER_LAYER_CHANGE")
# Things that mean "the print is over and the machine is shutting down".
END_MARKERS = ("; filament end gcode", "; EXECUTABLE_BLOCK_END", ";End of Gcode",
               "; end gcode", ";END_OF_GCODE", "M104 S0")


class Machine:
    def __init__(self, header, footer, settings):
        self.header = header
        self.footer = footer
        self.s = settings

    def __repr__(self):
        s = self.s
        return (f"<Machine layer={s['layer_height']} outer={s['outer_width']} "
                f"inner={s['inner_width']} top={s.get('top_width')} "
                f"solid={s.get('solid_width')} sparse={s.get('sparse_width')} "
                f"speeds outer={s['outer_speed']} sparse={s.get('sparse_speed')} "
                f"solid={s.get('solid_speed')} top={s.get('top_speed')} "
                f"z_offset={s['z_offset']:+.3f} "
                f"flow={s['flow']} filament={s['filament_diameter']}>")


def _cfg(text, key, cast=float):
    """Read `; key = value` out of a slicer config block."""
    m = re.search(rf"^;\s*{re.escape(key)}\s*=\s*([^\r\n]+)", text, re.M)
    if not m:
        return None
    raw = m.group(1).split(",")[0].strip()
    if cast is str:
        return raw
    try:
        return cast(raw.rstrip("%"))
    except ValueError:
        return None


def split(text):
    """(header, footer) -- everything before the first layer, and the shutdown."""
    lines = text.split("\n")
    first = None
    for i, l in enumerate(lines):
        if any(l.startswith(mk) for mk in LAYER_MARKERS):
            first = i
            break
    if first is None:
        raise ValueError("no layer marker found; is this a sliced gcode file?")

    last = None
    for i in range(len(lines) - 1, first, -1):
        if any(lines[i].startswith(mk) for mk in END_MARKERS):
            last = i
        elif last is not None and i < last - 400:
            break
    if last is None:
        raise ValueError("could not find the end-gcode block")
    return lines[:first], lines[last:]


def measured_z_offset(text, layer_height):
    """First commanded Z of the first layer, minus the layer height.

    Slicers fold the z offset into the move, so this is the only honest way to
    recover it. Ignores the hop: the first Z at or below one layer height above
    the expected value is the printing Z.
    """
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines)
                  if any(l.startswith(mk) for mk in LAYER_MARKERS)), None)
    if start is None:
        return 0.0
    for l in lines[start:start + 400]:
        m = re.match(r"^G1(?:\s+[XYEF][-\d.]+)*\s+Z([\d.]+)\s*$", l.strip())
        if m:
            z = float(m.group(1))
            if z <= layer_height * 2.5:          # not the hop
                return round(z - layer_height, 4)
    return 0.0


def learn(path):
    """Build a Machine from a gcode file the printer has already run."""
    text = open(path, errors="ignore").read()
    header, footer = split(text)

    layer = _cfg(text, "layer_height") or 0.2
    outer = (_cfg(text, "outer_wall_line_width")
             or _cfg(text, "external_perimeter_extrusion_width")
             or _cfg(text, "line_width") or 0.45)
    # A part is not printed at one line width. Orca has a width PER FEATURE,
    # and using the outer-wall width for everything is what made our top
    # surfaces coarse: 0.60 mm beads where the profile asks for 0.42, so ridges
    # 43% deeper than they need to be. Found by diffing our top layer against
    # an Orca slice of the same STL -- ours extruded 65% more filament per mm
    # of path over half the path length, which is exactly one fat bead where
    # there should have been two fine ones.
    top = (_cfg(text, "top_surface_line_width")
           or _cfg(text, "internal_solid_infill_line_width"))
    solid = (_cfg(text, "internal_solid_infill_line_width")
             or _cfg(text, "top_surface_line_width"))
    sparse = _cfg(text, "sparse_infill_line_width")
    inner = (_cfg(text, "inner_wall_line_width")
             or _cfg(text, "perimeter_extrusion_width") or outer)
    settings = {
        "layer_height": layer,
        "outer_width": outer,
        "inner_width": inner,
        "top_width": top or inner or outer,
        "solid_width": solid or inner or outer,
        "sparse_width": sparse or inner or outer,
        "filament_diameter": _cfg(text, "filament_diameter") or 1.75,
        "flow": _cfg(text, "filament_flow_ratio") or 1.0,
        "retract": _cfg(text, "retraction_length") or 0.8,
        "z_hop": _cfg(text, "z_hop") or 0.4,
        "travel_speed": _cfg(text, "travel_speed") or 150.0,
        "outer_speed": _cfg(text, "outer_wall_speed") or 40.0,
        "inner_speed": _cfg(text, "inner_wall_speed") or 60.0,
        "first_speed": _cfg(text, "initial_layer_speed") or 20.0,
        # A part is not printed at one SPEED any more than at one width, and
        # we made the same mistake twice. Everything went out at
        # outer_wall_speed -- 40 mm/s where the profile asks 140 for infill --
        # so 81.5% of the path ran 3.5x too slow and Cursive came out 17%
        # SLOWER than Orca despite laying 14% less path. Found with a
        # trapezoidal motion model, not by printing.
        "sparse_speed": _cfg(text, "sparse_infill_speed") or 100.0,
        "solid_speed": (_cfg(text, "internal_solid_infill_speed")
                        or _cfg(text, "sparse_infill_speed") or 100.0),
        "top_speed": (_cfg(text, "top_surface_speed")
                      or _cfg(text, "internal_solid_infill_speed") or 80.0),
        "bridge_speed": _cfg(text, "bridge_speed") or 25.0,
        "pause_gcode": _cfg(text, "machine_pause_gcode", str) or "M601",
        "z_offset": measured_z_offset(text, layer),
    }
    return Machine(header, footer, settings)


# Fields inside a layer preamble that carry the layer's identity and must be
# renumbered rather than copied. Everything else in the preamble is constant
# and is emitted verbatim.
_SUBS = (
    (re.compile(r"^(;\s*Z_HEIGHT:\s*)[\d.]+"), lambda m, c: f"{m.group(1)}{c['z']:.2f}"),
    (re.compile(r"^(;\s*LAYER_HEIGHT:\s*)[\d.]+"), lambda m, c: f"{m.group(1)}{c['h']}"),
    (re.compile(r"^(;\s*layer num/total_layer_count:\s*)\d+/\d+"),
     lambda m, c: f"{m.group(1)}{c['n']}/{c['total']}"),
    (re.compile(r"^(;LAYER:)\d+"), lambda m, c: f"{m.group(1)}{c['n']-1}"),
    (re.compile(r"^(M73\s+L)\d+"), lambda m, c: f"{m.group(1)}{c['n']}"),
    (re.compile(r"^(M991\s+S0\s+P)\d+"), lambda m, c: f"{m.group(1)}{c['n']-1}"),
)


def layer_preamble(path_or_text):
    """The block a layer opens with on THIS machine, as a template.

    Taken from a middle layer rather than the first, because the first carries
    skirt/brim that no other layer has. Everything from the layer marker up to
    that layer's first motion is scaffolding -- on a Bambu that includes M991
    (notify layer change) and M624 (start object), and omitting it is not
    cosmetic. We copy whatever this machine does instead of guessing.
    """
    text = (open(path_or_text, errors="ignore").read()
            if not path_or_text.startswith(";") and "\n" not in path_or_text[:200]
            else path_or_text)
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines)
              if any(l.startswith(mk) for mk in LAYER_MARKERS)]
    if len(starts) < 3:
        return []
    i = starts[2]                       # a plain interior layer
    out = []
    for l in lines[i:i + 60]:
        if re.match(r"^G[0-3]\s", l):   # first motion ends the preamble
            break
        out.append(l)
    return out


def render_preamble(template, n, total, z, h):
    ctx = {"n": n, "total": total, "z": z, "h": h}
    out = []
    for l in template:
        for rx, fn in _SUBS:
            m = rx.match(l)
            if m:
                l = rx.sub(lambda mm: fn(mm, ctx), l, count=1)
                break
        out.append(l)
    return out
