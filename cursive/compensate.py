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


# ---------------------------------------------------------------------------
# Measured on the coupon, Aug 1 2026, calipers across a 30.00 mm nominal face
# ---------------------------------------------------------------------------
#
#     bottom  30.65   +0.65   +2.17%
#     middle  29.79   -0.21   -0.70%
#     top     29.86   -0.14   -0.47%
#
# Three separate effects, and they are NOT the same size:
#
#   ELEPHANT'S FOOT   bottom - top = +0.79 mm. The first layers are squashed
#                     out against the plate. By far the largest, and the one
#                     I had not measured while theorising about the others.
#   SHRINKAGE         top vs nominal = -0.47%, squarely in PLA's usual
#                     0.3-0.5% band. Uniform, so a global scale fixes it.
#   THE WAIST         middle - top = -0.07 mm. Real, and an order of magnitude
#                     smaller than the elephant's foot. This is the whole of
#                     the "hourglass" once the foot is accounted for.
#
# The lesson, and it is the same one as the top surface: what the eye reads as
# one defect was three, in a ratio of 11 : 2 : 1, and the biggest was the one
# nobody had put a number on.

ELEPHANT_FOOT = 0.79      # mm of diameter, bottom over top
ELEPHANT_LAYERS = 3       # taper it out over this many layers
SHRINKAGE = 0.0047        # fraction, top vs nominal
WAIST = 0.07              # mm of diameter, middle vs top


def layer_offset(layer_index, cls, kinds_solid, kind_sparse,
                 elephant=ELEPHANT_FOOT, elephant_layers=ELEPHANT_LAYERS,
                 shrinkage=SHRINKAGE, waist=WAIST, nominal=None):
    """Radial offset to apply to this layer's region, in mm.

    Positive pushes the wall out. Three terms, each keyed to its own cause:

      + shrinkage   uniform, every layer, because the whole part comes out
                    small; scale-equivalent but applied as an offset so it
                    composes with the others
      + waist       only where the layer is unbraced, since that is the only
                    place contraction can actually move the wall
      - elephant    only the first few layers, tapering, because that is how
                    far the squash reaches

    All are HALVED because a diameter error is twice its radial offset -- the
    single easiest way to compensate exactly twice as much as needed.
    """
    out = 0.0
    if shrinkage and nominal:
        out += shrinkage * nominal / 2.0
    if waist:
        out += (waist / 2.0) * (1.0 - solid_fraction(cls, kinds_solid,
                                                     kind_sparse))
    if elephant and layer_index < elephant_layers:
        taper = 1.0 - (layer_index / float(elephant_layers))
        out -= (elephant / 2.0) * taper
    return out
