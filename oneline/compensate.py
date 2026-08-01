"""Push the compliant layers out, because they are going to pull themselves in.

An FDM part comes out with an hourglass: correct at top and bottom, narrow
through the middle. Ivy measured it on four coupons in a row and it survived
every other fix, including the 14% over-extrusion correction, so it is not flow.

**Source.** Each layer contracts as it cools and pulls inward. Whether it
actually moves depends on what is holding it. A layer bonded to solid material
cannot; a layer over sparse infill has almost nothing bracing it. Printers
forums describe exactly this and describe the tell that proves it: the walls
bow inward and then *snap back to true at the bridge layer* -- the first solid
course -- and stay true above it. Not bed lifting, which would straighten
progressively; a stiffness effect, which corrects the instant stiffness
arrives.

So a part with a solid bottom shell, a sparse middle and a solid top shell has
an hourglass built into it. Ours is 3 solid / 11 sparse / 4 solid.

**Prior art, and its limit.** The standard fix is an XY scaling factor applied
to the model before slicing. The SFF 2023 work on shrinkage compensation for
FDM (Paderborn) says plainly why that is not enough: deviation grows with
nominal dimension and varies locally, so one constant factor over-compensates
somewhere and under-compensates elsewhere. Their contribution is adaptive
scaling factors in x-y.

**What we can do instead.** We generate the toolpath layer by layer and we
already classify every layer into solid and sparse. So the compensation does
not have to be a constant, or even a function of dimension -- it can be a
function of the thing that actually causes it: **how much of THIS layer is
braced.** Solid layers get nothing. Fully sparse layers get the full offset.

    offset(layer) = amount * (1 - solid_fraction(layer))

`amount` is a real measured distance and is NOT guessed here. It defaults to
zero -- compensation off -- until someone puts calipers across a printed part
and measures the difference between its waist and its ends. Half that
difference is the offset. Shipping a plausible-looking number here would be
inventing a physical constant, which is exactly the sort of thing that looks
right and is not.
"""


def solid_fraction(cls, kinds_solid, kind_sparse):
    """How much of a classified layer is braced by solid material."""
    solid = 0.0
    sparse = 0.0
    for k, g in cls.items():
        if g is None or g.is_empty:
            continue
        if k in kinds_solid:
            solid += g.area
        elif k == kind_sparse:
            sparse += g.area
    total = solid + sparse
    return 1.0 if total <= 0 else solid / total


def offset_for(cls, amount, kinds_solid, kind_sparse):
    """Outward offset for this layer, in mm.

    Zero where the layer is fully solid, `amount` where it is fully sparse,
    linear between. The linearity is an assumption and is flagged as one: the
    true relation between bracing and contraction is not linear, but nobody has
    measured it for this printer and a straight line is the honest first guess
    once the endpoints are known.
    """
    if not amount:
        return 0.0
    return amount * (1.0 - solid_fraction(cls, kinds_solid, kind_sparse))
