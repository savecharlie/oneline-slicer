"""Which fill goes on which surface.

Ported from OrcaSlicer, src/libslic3r/Fill/Fill.cpp -- `group_fills` and
`SurfaceFillParams` (AGPL-3.0; see NOTICE).

Orca arrives here with its surfaces already classified: every island on a layer
is already tagged top / bottom / internal-solid / internal / bridge by the
slicing stage, and `group_fills` only has to decide what to *do* with each tag.
We do not have that -- our layers are bare polygons -- so this module is two
things stacked:

  `classify()`   the geometry Orca does elsewhere, deriving the tags from the
                 layer stack itself.
  `plan()`       Orca's decision table, transcribed.

Not ported, deliberately: the infill-rotation *template metalanguage*
(`calculate_infill_rotation_angle`, ~330 lines of regex DSL that lets a profile
write things like "45,-45,90/2" to drive the angle per layer). The default path
through it is one line -- `deg2rad(fixed_infill_angle)` -- and that is what is
here. Also skipped: multi-extruder assignment, lattice/locked-zag skin params.

THE SUBTLETY WORTH THE WHOLE FILE, because it bites exactly our setup:

    sparse infill spacing is computed at the object's NOMINAL layer height,
    never at the current layer's height.

Orca's own comment: "so that internal infill will be aligned over all layers of
the current region." With adaptive layer height on -- which is non-negotiable
here -- consecutive layers have different heights, so a spacing derived from the
current height would drift, and sparse infill would stop landing on the layer
below it. Solid and bridge infill do the opposite and use the real layer height,
because they must match the actual bead being laid down. Getting this backwards
produces infill that looks fine in preview and delaminates on the plate.
"""
from enum import Enum

TOP = "top"
BOTTOM = "bottom"
SOLID = "internal_solid"
SPARSE = "internal"
BRIDGE = "bridge"


class Role(str, Enum):
    """Extrusion roles, matching the `; FEATURE:` names a gcode viewer expects."""
    TOP = "Top surface"
    BOTTOM = "Bottom surface"
    SOLID = "Internal solid infill"
    SPARSE = "Sparse infill"
    BRIDGE = "Bridge infill"
    INTERNAL_BRIDGE = "Internal bridge infill"


def printable(geom, spacing):
    """Drop the pieces of `geom` too narrow to be a surface at all.

    Ported from OrcaSlicer, src/libslic3r/Fill/Fill.cpp (`split_surface_fill`,
    the "merge very small areas" loop): shrink by half a line spacing, and if
    the piece vanishes it is not filled as its own surface. Orca's own comment
    on why these appear at all could be about this file --

        "we need to detect any narrow surfaces that might collapse ... such
         narrow surfaces are often generated ... as a result of the
         subtraction of the combinable area from the layer infill area, which
         leaves small areas near the perimeters"

    -- and `classify` is nothing BUT subtraction of neighbouring layers, so it
    manufactures them by the layer. A ring 0.09 mm across is not a top
    surface; you cannot lay a 0.42 mm bead in it. Left in, the skin router
    spent 5,263 mm of extruded path walking around a 16 mm^2 hairline that
    needed 45. Measured on the coupon, both numbers.

    A piece that survives the shrink is returned WHOLE, not shrunk -- a real
    surface with a hairline fused to its edge keeps the hairline, which is
    right: it gets filled as part of the surface next to it.
    """
    if geom is None or geom.is_empty or spacing is None or spacing <= 0:
        return geom
    parts = [geom] if geom.geom_type == "Polygon" else [
        g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"]
    keep = [p for p in parts if not p.buffer(-spacing * 0.5).is_empty]
    if not keep:
        return None
    if len(keep) == len(parts):
        return geom
    from shapely.geometry import MultiPolygon
    return keep[0] if len(keep) == 1 else MultiPolygon(keep)


def classify(regions, i, top_shell=4, bottom_shell=3, eps=1e-6, spacing=None):
    """Split layer `i`'s infill region into Orca's four surface kinds.

    `regions` is the list of per-layer infill regions (walls already removed);
    entries may be None for empty layers.

    The geometry is the standard one, and it is all difference-of-neighbours:

      * a piece of this layer with nothing above it is a TOP surface,
      * with nothing below it, a BOTTOM surface,
      * a piece with air within `top_shell` layers above (or `bottom_shell`
        below) is INTERNAL SOLID -- the shell that makes a top look solid
        rather than a lid over a hole,
      * whatever is left is SPARSE.

    The shells are unions over each individual offset rather than a single
    lookahead, because a hole that opens at layer i+3 must thicken layer i even
    if layer i+1 was momentarily full.
    """
    reg = regions[i] if i < len(regions) else None
    if reg is None or reg.is_empty:
        return {}

    def at(j):
        return regions[j] if 0 <= j < len(regions) else None

    def missing(j):
        """Part of this layer not covered by layer j (j absent -> all of it)."""
        o = at(j)
        if o is None or o.is_empty:
            return reg
        d = reg.difference(o)
        return None if d.is_empty else d

    top = printable(missing(i + 1), spacing)
    bottom = printable(missing(i - 1), spacing)

    shell = None
    for k in range(1, max(int(top_shell), 0) + 1):
        m = missing(i + k)
        shell = m if shell is None else (shell.union(m) if m is not None else shell)
    for k in range(1, max(int(bottom_shell), 0) + 1):
        m = missing(i - k)
        shell = m if shell is None else (shell.union(m) if m is not None else shell)

    out = {}
    external = None
    for name, geom in ((TOP, top), (BOTTOM, bottom)):
        if geom is not None and geom.area > eps:
            out[name] = geom
            external = geom if external is None else external.union(geom)

    covered = external
    if shell is not None and not shell.is_empty:
        s = shell if external is None else shell.difference(external)
        s = printable(s, spacing)
        if s is not None and not s.is_empty and s.area > eps:
            out[SOLID] = s
            # only what we actually kept counts as covered -- a piece dropped
            # for being too narrow falls through to SPARSE rather than leaving
            # a void, which is Orca's disposal for it too ("merge very small
            # areas ... to the normal infill")
            covered = s if covered is None else covered.union(s)

    rest = reg if covered is None else reg.difference(covered)
    if rest is not None and not rest.is_empty and rest.area > eps:
        out[SPARSE] = rest
    return out


def plan(kind, cfg, layer_id=0, bridge_angle=None):
    """Orca's `group_fills` decision, for one surface kind.

    Returns a dict the pattern classes take directly. `cfg` is a plain dict of
    the handful of profile keys that actually reach this decision.
    """
    c = dict(
        sparse_pattern="gyroid", sparse_density=0.15,
        top_pattern="monotonic", top_density=1.0,
        bottom_pattern="monotonic", bottom_density=1.0,
        internal_solid_pattern="rectilinear",
        infill_direction=45.0, solid_infill_direction=45.0,
        infill_anchor=4.0, infill_anchor_max=20.0,
        multiline=1, gyroid_optimized=True,
    )
    c.update(cfg or {})

    is_bridge = kind == BRIDGE
    if is_bridge:
        pattern, density, role = "rectilinear", 1.0, Role.BRIDGE
    elif kind == TOP:
        pattern, density, role = c["top_pattern"], c["top_density"], Role.TOP
        if density <= 0:
            return None                      # top_surface_density 0 = skip it
    elif kind == BOTTOM:
        pattern, density, role = (c["bottom_pattern"], c["bottom_density"],
                                  Role.BOTTOM)
    elif kind == SOLID:
        pattern, density, role = c["internal_solid_pattern"], 1.0, Role.SOLID
    else:
        pattern, density, role = (c["sparse_pattern"], c["sparse_density"],
                                  Role.SPARSE)
        if density <= 0:
            return None

    sparse = role is Role.SPARSE
    angle = c["infill_direction"] if sparse else c["solid_infill_direction"]

    # Anchoring: how far a sparse infill line may run along the inner wall so
    # it is welded to it. Percentages are of the line spacing. Solid and bridge
    # are unlimited -- there is nothing to anchor to that is not already solid.
    if sparse:
        anchor = min(c["infill_anchor"], c["infill_anchor_max"])
    else:
        anchor = float("inf")

    return dict(
        kind=kind, pattern=pattern, density=float(density), role=role,
        angle=float(angle), bridge_angle=bridge_angle,
        # see the module docstring: sparse spacing rides the NOMINAL height
        spacing_at_nominal_height=sparse,
        anchor=anchor,
        multiline=int(c["multiline"]) if sparse else 1,
        solid=density > 0.9999,
        alternate=sparse,
        gyroid_optimized=bool(c["gyroid_optimized"]),
    )


def surfaces(regions, i, cfg=None, **kw):
    """classify() + plan(), the pair, for layer `i`.

    Yields (region, plan) in the order Orca emits them: solid before sparse, so
    that a layer's structural work is laid before its filler.
    """
    cls = classify(regions, i, **{k: v for k, v in kw.items()
                                  if k in ("top_shell", "bottom_shell")})
    for kind in (BOTTOM, TOP, SOLID, SPARSE):
        geom = cls.get(kind)
        if geom is None or geom.is_empty:
            continue
        p = plan(kind, cfg, layer_id=i)
        if p is not None:
            yield geom, p
