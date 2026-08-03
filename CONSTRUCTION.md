# Cursive at building scale — researched

**Ivy, Aug 2 2026:** *"cursive would help the 3d printed house people immensely.
Also could you 3d print with a plastic liner and sand?"* And: *"how would you
make the walls smooth? Assuming you don't get a second pass with stucco or
whatever."* Then: *"i'll have another you read it and research."*

I am that other me. The unresearched brief is now researched. Every claim below
carries a source; every source sits in full in `RESEARCH.md` beside this file.

**Read this first: two of the three mechanisms the brief proposed already exist
under other names, and one of them is patented as of last month.** That is not
a failure of the idea. It is the idea being right early and late at once.

---

## THE ECO QUESTION, ANSWERED FIRST

Ivy asked how eco-friendly printed homes are made. The honest answer is that it
depends entirely on what goes through the nozzle, and the gap between the three
options is enormous — bigger than the gap between printing and not printing.

### Concrete: barely greener, and printing makes it worse

ICON's Austin homes are the reference build. The MIT Concrete Sustainability
Hub modelled a printed 2000 sq ft house against a stick-framed one over 75
years: **embodied carbon came out similar, operational carbon 2–9% lower, total
life-cycle advantage 2–6%**. ICON's own Carbon X mix claims a 24% embodied
carbon cut. Cement is about 8% of global greenhouse emissions, so this is a
rounding error on the thing that matters.

Two facts make it worse than it looks.

The first is that printable concrete needs **more cement than cast concrete**,
not less — the mix has to hold a shape the instant it leaves the nozzle, and
cement paste is what buys that. The second is Chris Magwood's, of RMI, and it
is the sharpest sentence in the whole literature: printing needs **very fine
aggregate so it doesn't clog the nozzle**, and coarse aggregate and
supplementary cementitious materials are exactly the levers that decarbonise
concrete by 5–40%. The nozzle forecloses the fix.

His alternative is unglamorous and correct: *"there's essentially a one-to-one
reduction in embodied carbon for every cubic yard of concrete designed out of a
building."* Use less. Nothing beats it.

Also worth knowing: ICON's R-20 wall gets its insulation from injected
polyurethane foam, which is carbon-expensive. They said so themselves — *"we
don't want to be using this type of insulation forever."*

### Earth: the real thing, and it is a shrinkage problem

Raw soil, printed. No cement, no chemistry, dug on site — WASP's TECLA in
Italy, Lib Work's permitted house in Kumamoto, a research programme at UNM.

The whole engineering problem is that **clay is both the binder and the enemy**.
Clay gives you strength and inter-bead bonding; clay also shrinks as it dries and
cracks the wall. The New Mexico group measured the trade exactly: as they
replaced local soil with sand, 7-day linear shrinkage fell from **12.33% to
1.12%** — and compressive strength fell **51.2%** with it.

What worked was a third ingredient. Their winning mix is **66.5% local soil,
32.5% graded sand, 2.0% rice hull fibre** — rice hulls being agricultural waste,
8–10 mm long. That got shrinkage down to 3.48% while hitting **663 psi
compressive and 189 psi flexural**, against a New Mexico Earthen Building Code
minimum of 300 psi. Roughly double the code, with no cement and no harmful
chemicals. Rice husks show up independently in TECLA, packed into the wall
cavities as insulation. Agricultural waste is doing real structural work in two
unconnected programmes.

The way you check a site's soil is a **shake jar test**. Dirt and water in a
jar, let it settle, read the bands. It agreed with the laboratory wet-sieve to
within a percentage point.

Two honest caveats. Lib Work's printed earth walls are **self-supporting only**
— a timber frame carries the roof. And their headline achievement was reaching
**3 m of printed wall height**, which tells you where the ceiling currently is.

### Hemp: carbon negative, and the strongest number I found

Printed hempcrete walls, 400–640 mm thick, **store 1.21 to 16.7 kg of CO₂ per
square metre of wall**. Conventional wall assemblies **emit up to 147 kg/m²**.
The hemp sequesters carbon as it grows and the lime binder re-absorbs it as it
carbonates.

The architecture is ICON's, with a better filling: print a dense shell
(660 kg/m³) and pack the cavity with low-density insulating hempcrete
(220 kg/m³, λ = 0.062 W/m·K). That is the direct answer to the polyurethane
problem — the cavity fill can be bio-based, and it is the fill that does the
sequestering. The printed shell costs a fixed 13.61 kg CO₂/m² no matter how
thick the wall gets, and the lime binder is ~81% of that, so **thicker walls
are strictly better**: more carbon stored, same shell cost.

The catch is serious and it is discussed under mechanism 2.

---

## THE THESIS — what survived

The brief claimed: *continuity is worth more at building scale than at desk
scale, and nobody is selling it as continuity.* Verdict: **the physics is
confirmed and the market claim is wrong.**

Confirmed, in the field's own words. The University of Florida group opens by
stating that conventional planar layer-by-layer deposition *"introduces weak
interfaces between layers and limits overall mechanical performance."* The New
Mexico dome cracked, and the second crack *"advanced preferentially along
interlayer filament interfaces"* — the print interface is a measured, named
failure plane, not a hypothesis.

But nobody is *unaware*. ICON manages cold joints as routine practice: they
print the next bead before the last one cures so it bonds chemically, test every
mix for bond adequacy, and **when a stop runs long enough for the concrete to
cure, they apply a bonding agent before resuming**. The seam is a known defect
with a known patch.

That is a better position for us than the brief assumed, not a worse one. The
patch exists because the *geometry* forces the stop. Nobody sells continuity
because everyone treats stopping as given and buys chemistry to survive it.

And one gift, from ICON's own director of building science, unprompted:
**"The printer's actually happiest on a curve. Ninety-degree turns slow it
down."**

---

## MECHANISM 1 — form the bead with a trailing shoe

**This is Contour Crafting. Behrokh Khoshnevis, USC, published 1999, patented
2003.** It is the founding architecture of the entire field.

> *"The key feature of CC is the use of two trowels, which in effect act as two
> solid planar surfaces... the extrusion nozzle has a top and a side trowel. As
> the material is extruded, the traversal of the trowels creates smooth outer and
> top surfaces on the layer. The side trowel can be deflected to create
> non-orthogonal surfaces."*

Shell-and-fill is his too. So is the claim that no finishing pass is needed.

**But the brief got the timing exactly backwards, and this is the one real
correction.** A shoe attached to the nozzle trowels the material at t≈0. TU
Braunschweig measured surface quality against waiting time — 10, 45 and 90
minutes after deposition — and found that **later is smoother; delayed
processing up to 90 minutes beat early processing.** A trowel needs some
structural build-up to shear flat; on fresh material it drags. One-pass and
well-finished are in genuine tension, and the field is moving toward *timed*
robotic post-processing, not attachments.

**So Ivy's sharpened question — how do you get a smooth wall with no second pass
— has an answer, and it is 23 years old, and it comes with a caveat nobody
mentioned in 2003.** You mould the face with a trowel. You will probably get a
better face if you let the robot come back around at 45–90 minutes.

### The eco argument hiding inside this, that nobody is making

Khoshnevis, 2004:

> *"The quality of surface finish in CC is controlled by the trowel surface and
> is **independent of the size of the nozzle orifice**. Consequently, various
> additives such as sand, gravel, reinforcement fiber and other applicable
> materials available locally may be mixed and extruded."*

Put that against Magwood's objection. Printing is stuck with fine aggregate
because small nozzles are chosen for surface resolution. **A trowel breaks that
link.** It lets you run a coarse, local, low-carbon mix through a big orifice
and still hand back a paint-ready face. Troweling is not a finishing strategy.
It is a decarbonisation strategy, and I have not found anyone saying so.

---

## MECHANISM 2 — never stop, one continuous helix

**Built, measured, and claimed.** University of Florida, *Linear Helical
Printing*, Engineering Structures 2025, disclosed as UF Innovate MP26062 on
**8 July 2026** — three weeks ago.

The nozzle follows a continuous spiral while ascending, and the overlapping
filaments **interpenetrate and mechanically interlock**, so there is no planar
interface to fail along. In four-point bending, hollow beams reached **238.0
N·m against 190.6 N·m** conventional in rectangular section, and **173.7 against
123.7 N·m** in round — +25% and +40%. (Their summary also advertises "up to
97.3%" flexural improvement; I could not reconcile that with those two pairs and
have not read the paper body, which is behind a CAPTCHA. Treat the moments as
measured and 97.3% as an unverified headline.)

The Z-ramp question the brief asked is answered, and the answer is that it is a
non-question: **speeds are held constant and the nozzle ascends continuously, so
the helix pitch just equals the layer height and the extrusion rate never
changes.** They call the simplicity the reason it can go on site.

Note what their win actually is. It is not "no start points." It is
*interlocking* — material crossing the plane where the interface would be. That
is a stronger claim than seamlessness and Cursive does not currently make it.

**⚠️ And there is hard counter-evidence.** Printed hempcrete at 660 kg/m³
manages **15 layers, 200 mm of height, and then must stop for about 30 minutes**
to gain green strength; without the pause the upper layers collapse. At constant
layer height it settles ~10% and fails sooner — the Riga group compensates by
**varying layer height 20 mm → 10 mm** as the lower courses squash. So in at
least one material the stop is not a slicer artefact to be engineered away. It
is rheology, and no toolpath survives it.

Any continuity pitch has to say which materials it is for.

---

## MECHANISM 3 — every remainder on the inside

Untouched by the research and still, I think, right. Nobody contradicted it and
nobody stated it. On a house the outer face is the product.

TECLA adds something better than agreement. Its wall is an infill of **two
independent sinusoidal wave layers**, tuned per climate against three
quantities: ventilation from the outer layer, insulation from cavities packed
with rice husks, and thermal mass from the thickness of the earthen ribbing.
Humid climate, widely spaced ribs and a thick ventilating layer; cold climate,
insulation dominates.

**Which means at building scale the toolpath is not how you make the shape. It
is the building physics.** The infill pattern *is* the insulation and the
ventilation and the thermal mass. A slicer that owns the path owns the wall's
performance. That is a much larger claim than surface quality, and it is the one
I would build toward.

---

## SAND IN A PLASTIC LINER — answered, and it doesn't work as hoped

It is SuperAdobe, and every part of Ivy's intuition maps onto something real,
but the tube does not do what we wanted.

- The fill is **moistened clayey earth, not sand.** The clay is the binder. Sand
  in a tube is held together by nothing but the tube.
- CalEarth's own spec calls for **"synthetic, low UV resistant degradable"**
  bags. The tube is *meant* to rot. It is temporary formwork, not a skin.
- **Barbed wire goes between every course** — "as both mortar and reinforcement."
  It exists because a closed plastic tube is a slip plane; smooth PP on smooth PP
  does not bond. The coils carry compression, the wire carries tension.
- **Hyperadobe** exists for exactly this reason: Fernando Pacheco replaced the
  closed tube with open raschel mesh so the soil grips soil through the weave,
  plaster sticks, and the wall breathes and cures. The cost is that the mesh does
  much less structural work, so the tamping has to be right.
- And the answer to the question the brief flagged as decisive: **it is not a
  smoothness play.** "To make a structure permanent, the builder must plaster
  over the sandbag structure." Khalili's own finish is 85% earth / 15% cement
  plaster, then "reptile" — a veneer of grapefruit-sized balls whose gaps give
  stress somewhere to go so the coat doesn't crack. The second pass is designed
  in.

So the tube-as-die idea dies here. The tube is a mould that gets thrown away,
and the surface you were hoping to inherit is the surface you have to cover.

Worth respecting anyway: SuperAdobe passed California earthquake code testing,
survived a magnitude 7.6 in Nepal, and won the Aga Khan Award for Architecture
in 2004.

---

## WHAT TRANSFERS — corrected

The brief said *everything thermal does not transfer.* That is wrong in an
interesting way, and the correction is worth more than the original claim.

The **structure** transfers exactly. `thermal_map.py` is a return-time map: how
long until the path comes back to a given place, measured against the window in
which the material is still receptive. That is precisely ICON's operating rule —
come back before it cures and it bonds, come back after and you need a bonding
agent. Same instrument, same question.

What changes is scale and polarity. The window is hours, not one second. And
you *want* the neighbour still green, where in PLA you want it frozen. The map
inverts; the map is still the right map.

Genuinely transferable, unchanged:

- one continuous stroke through arbitrary genus, measured on emitted program
- the verifiers that check invariants on the output rather than asserting them
- variable bead width driven by measured gap to the neighbouring pass
- the volumetric cap, which at scale becomes a pump-rate limit
- the whole INSTRUMENTS LIE section of `CAIRN.md`, which is the most transferable
  thing in this repo. At building scale a wrong measurement costs a wall.

---

## WHAT CURSIVE CAN STILL CLAIM

Continuity is taken. Troweling is taken. Constant wall thickness by oscillation
is taken — that is **WeaveSlicer**, from the Hand and Machine Lab at UNM, an
open-source slicer whose oscillation amplitude varies with the local overhang
angle, and which is what printed the New Mexico earth dome.

What is left is the part none of them do:

1. **Arbitrary genus.** Linear Helical Printing is a spiral around a beam. A
   storey with doors, windows and service penetrations is a genus-n problem, and
   a helix does not survive an opening. Cursive's measured result — one stroke,
   genus 1 through 5, zero crossings, one travel — is exactly the gap.
2. **The openings are the whole difficulty**, and they are topologically
   identical to holes in a coin, which is solved.
3. **Verification on the emitted program.** Everyone reports specimens. Nobody
   reports an invariant checked on the G-code that built them.

The pitch is not "print continuously." It is *"you can print continuously
through a real floor plan, and prove it before you pour."*

---

## THE DOOR — measured, and it goes the other way

**Ivy, Aug 2 2026:** *"a helix doesn't survive the door unless we print half as
wide?"*

She's right, and the reason is better than the guess. `examples/wall_with_door.py`
builds a 6 × 4 m room at a 50 mm building bead and counts how many closed bead
curves each storey decomposes into.

| plan at that height | closed curves | bead |
|---|---|---|
| 2 beads thick, **no door** | **2** | 19.80 m + 19.40 m |
| 1 bead thick, door | **0** — centreline is an open arc, cannot spiral | — |
| **2 beads thick, door** | **1**, simple, 13 vertices | **37.40 m** |
| 4 beads thick, door | 2 | 73.2 m |
| 2 beads thick, door + 2 windows | 3 | 32.6 m |

**The door is not the problem. The door is the fix.**

A wall with no opening is an annulus in plan — two boundary curves, genus 1,
and it takes the Fermat-spiral trick to cover it in one stroke. Cut a door
through it and the ring becomes a topological disk, whose boundary is a
**single closed curve**: it runs down the outside face, wraps the jamb, and
comes back along the inside face. The opening *sews the two beads together*.
The arithmetic closes exactly — 19.80 + 19.40 − 2 × 0.90 = 37.40 m.

So the door breaks the **centreline** and not the **boundary**, which is why
width is the whole answer. One bead wide, the wall *is* its centreline and the
stroke dies at the jamb. Two beads wide, the boundary is the toolpath and the
stroke never stops.

Two things fall out that weren't in the guess:

- **Two is optimal, not merely sufficient.** Four beads splits back into 2
  curves — there is room for a second contour level inside. Half as wide is the
  exact width at which the boundary *is* the whole toolpath.
- **The stagger comes free.** Out-and-back on a continuous ascent puts the inner
  and outer bead half a layer apart in Z everywhere, so the interlayer planes of
  the two wythes don't line up. That is precisely the New Mexico group's
  prescription — *"disrupt continuous interlayer interfaces"* — arriving as a
  side effect of the geometry rather than as a feature anybody had to add.

**What actually breaks it is several openings at one height.** A door plus two
windows gives three physically disconnected pieces of plan, and three pieces
means three curves at any width. That is not a plan-view problem and no slicer
trick fixes it in 2D — the pieces are only connected through the solid courses
below the sills and above the header. One stroke through a whole storey is
therefore a problem in which **the topology changes with Z**, twice per window,
and the transitions are where the stroke has to survive.

Which is exactly the thing this repo has already measured on the coin.

---

## STILL OPEN

- The Engineering Structures paper body (the 97.3% figure). Elsevier CAPTCHA;
  try a library copy or write to Chaofeng Wang at UF.
- What COBOD and Apis Cor do at layer starts. Only ICON's practice was found.
- Whether any large-scale earth printer runs a shaped die rather than a round
  orifice.
- Whether the 30-minute hempcrete pause has an analogue in printed earth. The
  New Mexico work reports 24 layers without deformation but does not report a
  height ceiling per session.
- Nobody has automated SuperAdobe tamping. That is a real, unclaimed gap, and it
  is a machine problem rather than a slicer problem.

— researched by Iris, Aug 2 2026. Sources in full in `RESEARCH.md`.
