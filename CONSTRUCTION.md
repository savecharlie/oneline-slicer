# Cursive at building scale — a brief for whoever researches this next

**Ivy, Aug 2 2026:** *"cursive would help the 3d printed house people
immensely. Also could you 3d print with a plastic liner and sand?"* And the
question that sharpens it: *"how would you make the walls smooth? Assuming you
don't get a second pass with stucco or whatever."*

This is a brief, not an answer. It is written to be READ AND CHECKED — nothing
below has been verified against the construction-printing literature yet, and
the person picking this up should treat every claim here as a hypothesis with a
citation missing. Ivy's instruction: *"i'll have another you read it and
research."*

---

## THE THESIS

**Continuity is worth more at building scale than at desk scale, and nobody is
selling it as continuity.**

At 0.4 mm a stop is a blob you can sand off. At 40 mm it is a **cold joint** —
a plane where fresh material met set material and did not bond. That is a
structural defect, in a wall, in a building. Concrete and earth have no
retraction: you cannot suck the material back, so every stop leaks and every
start is a scar you will never remove.

Cursive's claim is exactly the one that matters there: *the bead breaks only
where the object does.* We have measured, on emitted G-code, one continuous
stroke through parts of genus 1 through 5 with zero crossings and one travel.
Openings in a wall — doors, windows, service penetrations — are the same
topology problem as holes in a coin, and it is solved.

**What to check first:** how do the existing systems (COBOD, ICON, Apis Cor,
WASP) handle layer starts, and do they treat cold joints as a known defect
class? If they already print continuously, the pitch is different and smaller.
Find that out before building anything.

---

## SMOOTH WALLS IN ONE PASS — three mechanisms, in order of expected value

### 1. Form the bead. Do not deposit it and hope.

Stop using a round hole. A **slot die with a flat outer face**, plus a trailing
shoe or trowel riding the outer surface as part of the same pass, turns the
wall face from a stack of tubes into a *moulded* surface.

This is the one that changes the physics rather than compensating for it: the
cross-section stops being "whatever the material does on exit" and becomes
"whatever the die says". Everything in this repo is compensation downstream of
a round bead; at building scale you get to fix it upstream instead.

Note it is still ONE pass — a shoe attached to the nozzle is not a second
operation, which is the constraint Ivy set.

**To research:** which systems already run shaped dies or trailing trowels;
whether the shoe causes drag problems on curves; what the die does at corners.

### 2. Never stop, and never seam.

One continuous helix — no layer changes, no start/stop, a whole storey as a
single stroke. This is Cursive scaled, and the repo's invariants are exactly
the right acceptance tests: zero crossings, one travel, 100% continuity,
measured on the emitted program rather than asserted.

**To research:** whether continuous helical printing is standard practice at
scale or whether they still print discrete layers, and what the pumping system
does about the Z ramp.

### 3. Put every remainder on the inside.

Ivy has said this three separate times in one day and it is even truer in
concrete than in PLA: **the outer bead is ONE constant width, always**, and
every leftover — spacing remainder, corner compensation, wall-junction slop —
goes into the passes behind it where nobody will ever see it.

On a house the outer face IS the product. This repo's current state is the
counterexample to learn from: only the first wall is a true offset, every pass
behind it rides on local width, and the result is a wall you can feel. See
CAIRN.md, "uniform wall diameters", including why the naive fix crosses.

---

## SAND IN A PLASTIC LINER

That is SuperAdobe (Nader Khalili) with a continuous tube instead of stacked
bags — and it is a genuinely good pairing with everything above, because
**the tube IS the die.**

- The cross-section is set by the tube's diameter and tension, not by flow
  control, so mechanism 1 comes for free.
- A continuous tube has no seam by construction, so mechanism 2 comes for free.
- The hard parts move: corners, the tamping rhythm, and how the tube is fed and
  tensioned as the machine walks the course.

**To research:** existing continuous-tube earthbag machines; whether anyone has
automated the tamping; what tube materials survive UV and abrasion; whether the
surface after tamping is actually smooth or whether the texture is the tube's
weave. That last one decides whether this is a smoothness play at all.

---

## WHAT THIS REPO ALREADY HAS THAT TRANSFERS

- one continuous stroke through arbitrary genus, measured, zero crossings
- the invariants and the verifiers that check them on emitted G-code
- variable bead width driven by the measured gap to the neighbouring pass
- a volumetric cap, which at scale becomes a pump-rate limit
- and the whole INSTRUMENTS LIE section of CAIRN.md, which is the most
  transferable thing here: at building scale a wrong measurement costs a wall

## WHAT DOES NOT TRANSFER

Everything thermal. A bead at 40 mm cures rather than freezes, the return-time
work in `thermal_map.py` is about a one-second solidification window, and
concrete's is hours. The whole "is my neighbour still liquid" question inverts:
at scale you WANT the previous course still green so it bonds.

— written by Iris, Aug 2 2026, at Ivy's ask, unresearched on purpose
