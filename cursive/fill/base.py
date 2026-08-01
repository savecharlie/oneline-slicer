"""Fill infrastructure.

Ported from OrcaSlicer, src/libslic3r/Fill/FillBase.{cpp,hpp} (AGPL-3.0; see
NOTICE).  Everything here is the part every infill pattern needs before it can
draw a single line: how far apart the lines go for a requested density, which
way they point on this layer, what region they are actually allowed to occupy,
and how a solid layer nudges its spacing so the last line lands on the wall
instead of a hair short of it.

Two deliberate omissions, and the reason, because they are 2,400 of the file's
2,784 lines:

  * `connect_infill` (~1,450 lines) walks the perimeter to splice infill line
    ends into longer extrusions.  That is Orca's answer to *our* question, and
    a strictly weaker one -- it can only join ends that already share a
    boundary, whereas our spanning-tree walk joins everything in the layer,
    infill and walls together.  Porting it would mean carrying a competitor to
    our own core.  What it has that we do not is *anchoring* (`infill_anchor`,
    `infill_anchor_max`: run a bounded distance along the wall so the infill is
    welded to it).  That is a real quality feature and it is noted in PORT.md
    as a later, separate job -- it is not this file's.
  * `connect_base_support` (~950 lines) is the same trick for support arches.
    Our supports are already one line per layer.

Units: millimetres throughout.  Orca works in scaled integers (coord_t, 1e-6 m)
and a couple of its epsilon tests only make sense in that world; where that is
true it is called out at the site.
"""
import math

import numpy as np

EPS = 1e-9


def bead_spacing(width, layer_height):
    """Centre-to-centre distance for beads of this width. NOT the width.

    `Flow::rounded_rectangle_extrusion_spacing`:

        spacing = width - height * (1 - pi/4)

    A bead is a rectangle with rounded sides, so neighbours interlock and sit
    CLOSER together than their nominal width. At 0.6 x 0.28 the spacing is
    0.540, not 0.600 -- tile at 0.600 and every pair of beads has a 0.06 mm
    gap between them, a tenth of a line width.

    We tiled at the width everywhere, and it did not show, because we were also
    over-extruding by 14% and the surplus filled the gaps. Fixing the flow on
    Aug 1 removed the surplus and the gaps appeared: Ivy, looking at a printed
    wall, "the outer wall and inner wall are higher than the space between".

    One bug was hiding another. Worth remembering that fixing something can be
    what REVEALS a defect rather than what causes it -- and that the honest
    reading of a regression is sometimes "this was always broken".
    """
    out = width - layer_height * (1.0 - 0.25 * np.pi)
    return out if out > 1e-6 else width


def adjust_solid_spacing(width, distance):
    """Grow the line spacing so a whole number of lines spans `width`.

    Faithful to `Fill::_adjust_solid_spacing`.  A solid layer that just uses the
    nominal spacing leaves a sliver at the far wall; widening the spacing by up
    to 20% so the count comes out whole is cheaper than a gap-fill pass.  Past
    20% it gives up and takes the 20%, leaving the sliver.

    Orca subtracts EPSILON from the width before the division to keep an exact
    multiple from rounding up to one interval too many.  In their scaled
    integers that epsilon is a hundred-thousandth of a millimetre; here it does
    the same job at float precision.
    """
    assert width >= 0.0
    assert distance > 0.0
    n = int((width - EPS) / distance)
    new = distance if n == 0 else (width - EPS) / n
    factor = new / distance
    if factor > 1.2:
        new = distance * 1.2
    return new


def layer_angle(idx, fixed=False):
    """The per-layer rotation of the fill direction: 0, 90, 0, 90 degrees.

    `Fill::_layer_angle`.  Alternating means consecutive sparse layers cross,
    which is what stops sparse infill from being a stack of parallel walls that
    can hinge.  Patterns that are already 3D between layers (gyroid, honeycomb,
    the TPMS family) override this to a constant -- their own geometry supplies
    the crossing.
    """
    return 0.0 if fixed else (math.pi / 2.0 if idx & 1 else 0.0)


def infill_direction(bbox, angle=0.0, layer_id=None, thickness_layers=1,
                     bridge_angle=None, fixed_angle=False, alternate=True,
                     angle_of=None):
    """(angle in radians, reference point) for this surface's fill.

    `Fill::_infill_direction`.  The reference point is the *object* bounding-box
    centre, not the surface's -- so the pattern is registered to the object and
    does not shift about from layer to layer as the cross-section changes shape.
    Getting that wrong makes infill that fails to land on the layer beneath it.

    A bridge overrides everything: its lines must run along the bridge, not at
    whatever angle the pattern wanted.

    The trailing +90 degrees is Orca's, and it is not cosmetic -- it is what
    makes a default `angle` of 45 degrees come out as the diagonal people
    expect on the plate.
    """
    lo, hi = np.asarray(bbox[:2], float), np.asarray(bbox[2:], float)
    shift = (lo + hi) / 2.0
    out = float(angle)
    if bridge_angle is not None and bridge_angle >= 0:
        out = float(bridge_angle)
    elif layer_id is not None and not fixed_angle and alternate:
        idx = layer_id // max(int(thickness_layers), 1)
        out += (angle_of or layer_angle)(idx)
    return out + math.pi / 2.0, shift


def extended_bounding_box(bbox):
    """Bounding box grown to cover the object at any rotation.

    `Fill::extended_object_bounding_box`.  It first merges the transposed
    corners -- squaring the box up -- and only then scales by sqrt(2) about the
    centre.  Both steps matter: the square makes the result rotation-invariant,
    the sqrt(2) covers the diagonal.  Patterns generate over this and then get
    clipped, so anything short of it shows up as a bald corner at 45 degrees.
    """
    minx, miny, maxx, maxy = map(float, bbox)
    lo = min(minx, miny)
    hi = max(maxx, maxy)
    ctr = (lo + hi) / 2.0
    half = (hi - lo) / 2.0 * math.sqrt(2.0)
    return (ctr - half, ctr - half, ctr + half, ctr + half)


def align_to_grid(value, spacing, base=0.0):
    """Round `value` DOWN onto a `spacing` lattice anchored at `base`.

    `align_to_grid` from Point.hpp.  Patterns align their bounding box to their
    own period before generating so the phase of the pattern is a function of
    absolute position -- which is what lets layer N's lines land on layer N-1's.
    """
    v = value - base
    return base + math.floor(v / spacing) * spacing


def fill_boundary(region, spacing, overlap=0.0):
    """The region infill may occupy: shrunk by half a line, plus overlap.

    `Fill::fill_surface` opens with
        offset_ex(surface, overlap - 0.5 * spacing)
    which is negative for any sane overlap, so it is a shrink.  The half-spacing
    is because a polyline is a *centreline*: without it every boundary line
    would be extruded half a width outside the surface.  `overlap` gives it back
    a controlled amount so infill fuses to the wall rather than merely touching.
    """
    d = float(overlap) - 0.5 * float(spacing)
    if abs(d) < 1e-12:
        return region
    out = region.buffer(d)
    return None if out.is_empty else out


def line_spacing(spacing, density, density_adjust=1.0, multiline=1):
    """Distance between adjacent fill lines for a requested density.

    Every pattern computes this the same way (`FillLine.cpp:22`,
    `FillGyroid.cpp:303`, and so on):

        distance = spacing / (density * pattern_adjust / multiline)

    `pattern_adjust` is per-pattern and is NOT a fudge -- it is the ratio
    between the line length that pattern lays down per unit area and what a
    plain rectilinear pattern would, so that the same requested density means
    the same mass whichever pattern you pick.  Gyroid's is 2.44.
    """
    d = max(float(density) * float(density_adjust) / max(int(multiline), 1), 1e-4)
    return float(spacing) / d


def rotate(points, angle, about=(0.0, 0.0)):
    """Rotate an Nx2 array of points by `angle` radians about `about`."""
    p = np.asarray(points, float)
    c, s = math.cos(angle), math.sin(angle)
    o = np.asarray(about, float)
    q = p - o
    return np.column_stack([q[:, 0] * c - q[:, 1] * s,
                            q[:, 0] * s + q[:, 1] * c]) + o


def rotate_region(region, angle, about=(0.0, 0.0)):
    """Shapely geometry rotated by `angle` radians about `about`."""
    from shapely import affinity
    return affinity.rotate(region, math.degrees(angle),
                           origin=tuple(float(v) for v in about))


class Fill:
    """Base for a fill pattern.

    Subclasses implement `_single(region, params)` in the pattern's own frame
    and get the rest for free.  The order of operations is Orca's and is the
    part that is easy to get subtly wrong:

        shrink to the boundary  ->  rotate the region INTO the pattern frame
        ->  generate  ->  rotate the lines BACK  ->  clip

    Generating in the pattern's frame rather than rotating the finished lines is
    what keeps the pattern registered to the object across layers.
    """

    #: ratio of this pattern's line length per unit area to rectilinear's
    density_adjust = 1.0

    #: Does this pattern consume `_infill_direction`?
    #:
    #: This is not a style choice, it is a split that runs through Orca's whole
    #: Fill directory and is invisible unless you go looking: some patterns take
    #: the `direction` pair `fill_surface` hands them, and some ignore it and
    #: read the raw `this->angle` member instead.
    #:
    #:    direction.first  ->  FillLine, FillHoneycomb
    #:    this->angle      ->  FillGyroid, FillCrossHatch, Fill3DHoneycomb,
    #:                         FillTpmsD/FK
    #:
    #: The ones that ignore it get NO per-layer 0/90 alternation and NOT the
    #: trailing +90 degrees, and the reason is structural: those patterns
    #: already vary with z and build geometry that runs BETWEEN layers.
    #: Rotating a gyroid 90 degrees every layer severs its vertical strands,
    #: which is the entire thing gyroid is for. Flat patterns have no such
    #: structure, so they need the alternation to get any cross-layer bonding
    #: at all.
    #:
    #: Ported wrong the first time -- gyroid was getting both, all through
    #: Phase 0 and Phase 1 -- and it took CrossHatch flipping direction on
    #: every layer in a render to show it.
    uses_infill_direction = True

    def __init__(self, spacing, layer_height=0.2, bbox=None):
        self.spacing = float(spacing)
        self.layer_height = float(layer_height)
        self.bbox = bbox

    def _single(self, region, params):
        raise NotImplementedError

    def fill(self, region, density=0.15, layer_id=0, z=0.0, angle=0.0,
             overlap=0.0, multiline=1, solid=False, bridge_angle=None,
             fixed_angle=False):
        bnd = fill_boundary(region, self.spacing, overlap)
        if bnd is None or bnd.is_empty:
            return []
        bbox = self.bbox or bnd.bounds
        if self.uses_infill_direction:
            a, shift = infill_direction(
                bbox, angle, layer_id, bridge_angle=bridge_angle,
                fixed_angle=fixed_angle, alternate=True,
                angle_of=(lambda i: layer_angle(i, fixed_angle)))
        else:
            # `this->angle` verbatim: no alternation, no +90 degrees. A bridge
            # still overrides, since a bridge must run along its span whatever
            # the pattern would rather do.
            lo, hi = np.asarray(bbox[:2], float), np.asarray(bbox[2:], float)
            shift = (lo + hi) / 2.0
            a = float(bridge_angle) if (bridge_angle is not None
                                        and bridge_angle >= 0) else float(angle)
        dist = line_spacing(self.spacing, density, self.density_adjust,
                            multiline)
        if solid and density > 0.9999:
            w = extended_bounding_box(bbox)
            dist = adjust_solid_spacing(w[2] - w[0], dist)
        params = dict(density=density, distance=dist, z=z, angle=a,
                      shift=shift, layer_id=layer_id, multiline=multiline,
                      solid=solid, spacing=self.spacing,
                      layer_height=self.layer_height)
        work = rotate_region(bnd, -a, shift) if abs(a) > 1e-9 else bnd
        lines = self._single(work, params)
        out = []
        for ln in lines:
            ln = np.asarray(ln, float)
            if len(ln) < 2:
                continue
            out.append(rotate(ln, a, shift) if abs(a) > 1e-9 else ln)
        return out
