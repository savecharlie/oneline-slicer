"""Two dials. The part supplies the rest.

Ivy: *"cursive slicer should just have a couple sliders. Strength. Quality.
Etc and the program does the rest."* And before that: *"you upload the stl and
cursive just prints it right. no fiddling with settings. it knows what to do
from the part."*

The distinction the whole design rests on, and it must not be blurred:

    the PART says what it needs      a top surface here, a 0.545 mm ribbon
                                     there, a bridge over that, this wall is
                                     1.31 mm thick so it takes three beads
    the DIAL says what you value     only where physics genuinely forks and
                                     both answers are defensible

Where there is no fork there is no dial. That is not minimalism for its own
sake -- a knob over a question that has a correct answer is a way of blaming
the user for our not having worked it out. The forbidden list at the bottom of
this file is the load-bearing half of the design, and it should get longer over
time, never shorter: every time we learn what the part already implies, a
setting dies.

Time is not a dial. It is what the other two spend, and it is reported, never
requested -- asking for all three is asking for a triangle to have four corners.

    >>> Dials(strength=0.8, quality=0.3).emit_kwargs()
    {'wall_loops': 4, 'density': 0.34, 'top_shell': 4, ...}
"""
from dataclasses import dataclass


def _lerp(a, b, t):
    return a + (b - a) * max(0.0, min(1.0, t))


def _step(a, b, t):
    """Integer dial: round, but never below `a` or above `b`."""
    return int(round(_lerp(a, b, t)))


@dataclass
class Dials:
    """What you value, 0 to 1. Not what the printer should do.

    strength -- how hard the part will be asked to work. Spends plastic and
                time on structure: more loops around the outside, denser
                lattice inside, more courses of solid over and under.
    quality  -- how much the faces matter. Spends time, not plastic: thinner
                layers, slower on the surfaces you can see, another top course
                so the skin lies on something flat, ironing at the very top.
    """

    strength: float = 0.5
    quality: float = 0.5

    # -- what STRENGTH buys -------------------------------------------------
    # Walls first, infill second: a wall carries load along its whole length
    # and a lattice only where it happens to be, so per gram of plastic the
    # loops win. This is also why the range starts at 2 and not 1 -- a single
    # wall is a dimension, not a structure.
    def wall_loops(self):
        return _step(2, 5, self.strength)

    def density(self):
        return round(_lerp(0.10, 0.40, self.strength), 3)

    def bottom_shell(self):
        return _step(2, 5, self.strength)

    # -- what QUALITY buys --------------------------------------------------
    # The top shell answers to BOTH: strength wants courses of solid, quality
    # wants the skin to lie on something already flat. Take the larger ask.
    def top_shell(self):
        return max(_step(3, 6, self.quality), _step(2, 5, self.strength))

    def layer(self, machine_layer):
        """Layer height, as a fraction of what the machine's profile uses.

        Anchored to the machine rather than to an absolute: a 0.4 nozzle and a
        0.6 nozzle do not agree about what "fine" is, and the profile already
        knows which one is fitted.
        """
        return round(machine_layer * _lerp(1.0, 0.45, self.quality), 3)

    def iron(self):
        # ironing costs a whole extra pass over the top face for a very small
        # gain, so it only earns its time in the last quarter of the dial
        return self.quality >= 0.75

    def surface_speed_scale(self):
        """Multiplier on the speeds of features you can SEE."""
        return round(_lerp(1.0, 0.55, self.quality), 3)

    # -----------------------------------------------------------------------
    def emit_kwargs(self):
        """Goes straight into `emit_route.emit(**kwargs)`. Wired and tested."""
        return dict(
            wall_loops=self.wall_loops(),
            density=self.density(),
            top_shell=self.top_shell(),
            bottom_shell=self.bottom_shell(),
            iron=self.iron(),
        )

    def pending(self, machine=None):
        """Derived, correct, and NOT YET CONSUMED by `emit()`.

        Kept separate on purpose. `emit()` reads layer height straight off the
        machine profile and has no per-feature speed scale, so returning these
        alongside the live ones would be a dial that looks connected and moves
        nothing -- which is worse than an absent dial, because it silently
        makes the quality slider a lie for two of the four things it claims.
        """
        ml = 0.28
        if machine is not None:
            ml = machine.s.get("layer_height", ml) or ml
        return dict(layer=self.layer(ml),
                    surface_speed_scale=self.surface_speed_scale())


#: Named positions, so nobody has to guess what 0.7 means.
DRAFT = Dials(strength=0.2, quality=0.1)
NORMAL = Dials(strength=0.5, quality=0.5)
STRONG = Dials(strength=1.0, quality=0.35)
FINE = Dials(strength=0.4, quality=1.0)


# ---------------------------------------------------------------------------
# THE FORBIDDEN LIST
#
# None of these may become a dial, because each has a right answer that the
# part, the machine or the physics already gives. Exposing one would be asking
# the user to guess something we know.
#
#   one wall on top          a top surface IS the condition (emit_route.
#                            _one_wall_top). Orca ships it as a checkbox, off
#                            by default; here it is not a question.
#   bead width on a ribbon   `beading.BeadingStrategy` answers 0.545 for a
#                            0.545 gap. There is nothing to prefer.
#   sweep or ring a region   the shape decides: the morphological opening by
#                            one spacing is exactly the part a sweep can reach
#                            (fill.skin.fill).
#   line spacing             w - h(1 - pi/4). Geometry of a squashed bead.
#                            Getting it wrong leaves a 0.06 mm trench.
#   flow per mm              h(w - h(1 - pi/4)) / filament area. Physics.
#                            We used w*h for a day and over-extruded 14%.
#   trail or circuit         the graph decides. Two odd nodes is a trail;
#                            forcing a circuit is what made the skin stop.
#   fan on a bridge          full. A bridge droops because it stays molten.
#   widths, speeds, temps    read off a file the machine actually printed
#                            (machine.learn). Never typed in.
#   dimensional offsets      measured off Ivy's calipers (compensate.py).
#   adaptive layer height    non-negotiable, always on.
#
# When a new behaviour wants a knob, that is the signal it is not finished.
# Go and find what in the part already implies the answer.
# ---------------------------------------------------------------------------
