# What else Cursive could do

Written Aug 1 2026, from twelve thoughts on one question: **what does the
deposition ORDER control, that every other slicer throws away?**

Every slicer treats a layer as a *set* of things to print and optimises the
tour for length. Cursive treats it as a *sequence* — and an Euler circuit has
enormous freedom in that sequence. We already spent some of it on overlap (the
swerve at lattice junctions). The question is what else is buying.

The generative test for everything below: **is it only possible because the
bead is continuous, or is it just a nice feature?** Only the first kind is
worth our time — the second is available to anyone.

---

## 1. Conductive filament, and computed resistance

**A continuous bead is a continuous conductor with no joints.**

Every other slicer breaks the trace at every seam, so a printed heater or
strain gauge has hundreds of junctions of random contact resistance and cannot
be calibrated. Ours has none, because it cannot have any.

The part that makes it a product rather than a curiosity: **we can compute the
resistance before printing.** R = ρL/A. We know L to the micron because we
generated the path. We know A because the flow model is now correct
(`h·(w − h(1−π/4))`, fixed Aug 1 after being 14% wrong). So

> *"print me a 47 Ω heater in this shape"*

becomes solvable — tune width, or passes, to hit a target value. Printed
heating elements, strain gauges, antennas, capacitive surfaces, all integral to
the object.

Nobody else can offer this, because their L is unknown and their joints are
random. **This is the strongest idea here and the only one that is a product
rather than a refinement.**

Objections worth keeping: conductive PLA is kΩ/cm, so it is a resistor and not
a wire — which is exactly right for heaters and sensors, and wrong for power.
And a joint is not an open circuit, just a bad contact; the point is that bad
contacts are *unpredictable*, and unpredictable is what kills calibration.

---

## 2. "Age at contact" — the general theory

How long ago we printed a spot is a variable we control and no other slicer
even represents. Thermal warping is one instance of it, not the whole idea.

Different features want **opposite** values of the same variable:

| feature | wants the material below to be | why |
|---|---|---|
| a weld (Z-strength) | **young** | a bead only fuses if the layer below is still above Tg |
| a bridge anchor | **old** | land a bridge on a soft pad and the end sinks in |
| a support interface | **old** | cold support = weak bond = clean peel |
| a wall over sparse infill | **young** | less time to contract before the next layer braces it |

Same lever, different signs, per feature. That is an objective function over
the Euler freedom, and it is a *new kind* of objective — every slicer's
ordering objective is distance.

**Honest limit.** On a small coupon a layer takes ~15 s and a 0.28 mm bead is
cold long before we return, so within-layer ordering is probably weak. The
lever is real at the **layer scale**, and on **large parts** where a lap takes
minutes. Which is exactly why the maze disc warps and the coupon barely does —
and gives a clean prediction to test.

We already get one instance for free: the layer hand-off lands the new layer
where the last one finished, median gap 0.000 mm, so the hand-off weld is the
youngest possible. That was an accident. It could be deliberate and global.

---

## 3. Bedslinger-aware routing

The A1 throws the **bed** in Y. The part itself gets accelerated, not just the
toolhead — so Y moves shake the thing being built, and X moves do not.

So: prefer long runs in X, keep Y gentle, and choose Euler pairings that
smooth the curvature sequence. We already spend pairing freedom on overlap;
spending some on jerk is the same machinery, different score.

Ringing reduction from ordering alone, on close to the most popular printer in
the world. Machine-specific in a way that suits a slicer which already
characterises the machine by reading its own output.

---

## 4. Witnesses on every part

Ivy's skirt trick, generalised: **attaching something costs us nothing**,
because we are continuous and it needs no travel. It detaches because it
touches at one point.

So print the calibration targets *onto the part*. The three dimensional
witnesses she measured by hand tonight — bottom, middle, top — could be small
bosses of known nominal size on every print. Then every part recalibrates the
compensation, and the manual loop we ran twice tonight closes itself.

Others in the same family: a thin-wall flow witness whose measured thickness
IS the flow error; a temperature witness up the side of a real part.

This matches what Cursive already is — `machine.learn` characterises the
printer by reading a gcode it already ran. The machine is known through its own
artefacts.

---

## 5. Steady pressure makes variable width executable

Our flow does not stop, so melt pressure sits at equilibrium instead of
perpetually recovering from a start/stop transient.

Arachne computes variable-width walls that normal printers execute *badly*,
because every width change is a flow transient stacked on top of start/stop
noise. On a steady bead it should actually land.

**So Arachne may work better in Cursive than in Orca — not because our port is
better, but because the execution regime is cleaner.** Testable: print the same
variable-width wall both ways and measure the widths.

---

## Ranked

1. **Conductive / computed resistance** — the only one that is a new product
2. **Age at contact** — the only new *kind* of ordering objective
3. **Bedslinger routing** — concrete, testable, A1-specific
4. **Witnesses** — closes a loop we are already running by hand
5. **Steady pressure / Arachne** — a consequence to verify, not a feature to build

And the counterweight, which outranks all of them: **supports**. Cursive cannot
currently print anything with an overhang. That is a bigger hole than any
feature above is a win.
