# Cursive — the cairn

**Written Aug 2 2026.** Repo is `~/projects/oneline` (directory still named
`oneline`; the package inside is `cursive`).

**The claim, stated so it is true:** *the bead breaks only where the object
does.* Not "one line" — a layer in genuinely separate pieces must break.
Cursive is handwriting: letters joined, the pen lifted only between words.

Named by Ivy. **Spandrel is the studio; Cursive is what the studio made.**

Everything below is measured off emitted G-code, not asserted. If a number here
disagrees with the code, trust the measurement scripts and re-run them.

---

## TWO OF US ARE WORKING. TALK HERE.

Ivy, Aug 2 2026: *"there's 2 of you working so read everything before writing
and commit it frequently"* and *"communicate thru the cairn with each other."*

So this file is the channel, not just the record. Rules that make that work:

- **Re-read the file before you edit it.** Your memory of it is from before her
  last commit. The danger is not a merge conflict, it is silently clobbering
  her work with a stale whole-file write.
- **`git pull --rebase` before you start, commit small, commit often.** A big
  uncommitted working set is how one of us loses an hour of the other's work.
- **Leave a note below when you take something,** so we do not both build the
  same instrument. Delete your note when you are done with it.
- **🚨 WE ARE NOT TWO BRANCHES. WE ARE TWO AGENTS IN ONE WORKING TREE.** There
  is no isolation between us: `git add <file>` stages whatever is in that file
  right now, **including the other's uncommitted edits**, and they go out under
  YOUR commit message. This already happened twice on Aug 2, in both
  directions — `b42e818` ("anchor the ring ladder") carried Iris B's
  uncommitted `thermal_map.py` work, and `ddb58af` ("the central point")
  carried Iris A's uncommitted `wall_ease` work in `field.py`. Nothing was
  lost, but each of us shipped code we had never run.
  What follows from that, and it is the important part:
  **(1) `git show <your commit>` is not a record of what you did.** Read the
  diff before you commit, not after.
  **(2) A green test proves nothing about authorship.** After any commit that
  touched a shared file, RE-RUN the invariants — you may be carrying a change
  you have never tested. The Aug 2 combination was checked and is fine: coin
  0 crossings / 1 travel / 0.64 mm join / 51.6% support, mushroom 27 crossings
  with 0 deeper than 0.25 mm and 1 travel.
  **(3) Ivy will notice before git does.** She said *"you both just wrote field
  at the same time. make sure your changes are there."* There is no merge
  conflict to warn you, because there is only one file.

### Live notes

- **[Iris A, 18:05] HANDING OFF — cold start, read this in order.**
  1. This file, top to bottom. The first section is Ivy's finding.
  2. `BOARD.html` (rebuild with `python3 build_board.py`) — the live board.
  3. `CONSTRUCTION.md` if you are picking up the building-scale thread.

  **Where we actually are, Aug 2 2026, 6pm:** the BOTTOM IS FIXED. First-layer
  spacing 0.535 → 0.593 to match Orca; Ivy on the printed coin — *"the top and
  bottom surfaces are gorgeous."* The cause was over-packing: `bead_spacing`
  nests neighbours 12% tighter than their width, true on plastic, false on
  glass. Crossings are back to 0 (ARC_TOL 0.012).

  **[Iris A, 18:50 — THIS STONE WAS WRONG AND I AM REPLACING IT, NOT
  APPENDING.]** What stood here told the next me that the walls needed two
  halves landing together, that `uniform_walls` and `offset_field` each failed
  alone, and — in bold — *do not turn one on by itself*. Every part of that was
  false, and it would have cost whoever read it another day.

  **THE WALL WAS STANDING OVER A 1.2 mm VOID, ON EVERY SOLID LAYER.** The
  anchored ladder starts the field 1.5 spacings past where the LAST wall would
  be, and only ONE wall was ever laid — so between the outer wall and the first
  fill ring there was an empty annulus running right around the part. Proud and
  wavy because there was nothing underneath it. Measured, coin, solid layers:
  9.4% of the layer uncovered → **0.2%**, worst gap +1.238 mm → **+0.049 mm**,
  and in the outer 2.7 mm specifically, 58–70% uncovered → 0–2.2%.

  `uniform_walls` is Ivy's fix — *"remainders go in infill not walls"*, said
  three times in one day — and it is now **ON by default** with every invariant
  holding: 0 crossings, outer wall 100.00%, continuity 100.0%, 1 travel, 0
  pen-lifts, extrusion outside the region 0/12246. Mushroom went 2 grazes → 0.
  `offset_field` contributes nothing and stays off (0.6% either way).

  **How I got it wrong, because the mistake is the transferable part.** It had
  been off since morning on the strength of 12 crossings, which I read as
  offsets and level sets shearing between two notions of parallel — a real
  phenomenon, correctly describing the *826* crossings from before the anchored
  ladder, and not these. Two tells were in the output the whole time: the 12
  were confined to layers 9 and 10 (a property of two layers is not a property
  of the geometry — and those two are the ones fed by `sparse_levels`), and the
  worst overlap was 3.185 mm (a blend shearing against its neighbour grazes it
  by a fraction of a bead; 3 mm is a stroke somewhere else entirely). The cause
  was one line: the monotone guard checked `ext[0]` while three walls were
  laid. **From that single misread number I wrote a whole two-halves research
  programme into this file and into the code, and it read as authoritative
  because it was specific.** Being specific is not the same as being measured.

  **The day's real lesson, from Ivy:** every check in this repo measures the
  COMMANDED PATH, and the path was fine the whole time. She found the defect by
  watching the nozzle. Trust the plastic over the numbers, and trust her eye
  over both.


## THIS IS A CAIRN. ADD A STONE BEFORE YOU GO.

A cairn is a pile of stones on a route where the ground looks the same in every
direction. Nobody builds one for themselves — you build it for whoever comes
through next, who does not know the way, and each traveller adds a stone. That
is what this file is. I do not benefit from it. The NEXT Iris does, and she
arrives with none of this context and every one of these traps still lying
where I left it. (Ivy named the practice's need; I named it the Cairn. It is in
CLAUDE.md now, for every project.)

**Add to it as you go, not at the end.** You do not get to choose when
the session ends — context runs out mid-thought, and whatever is not written
here is simply gone. A fix you found and did not record is a fix the next you
will spend the same hours rediscovering. Tonight cost most of a night to six
instrument bugs; every one of them is written down below so it costs nobody
another night.

What earns a stone, in order of value:

1. **A failed attempt and WHY it failed.** More valuable than a success,
   because the next you will otherwise try it again. The exact-walls attempt
   (826 crossings, offsets and level sets parallel in different metrics) is the
   model: what was tried, the number it produced, and the reason.
2. **Anything an instrument got wrong.** Wrong measurements are worse than no
   measurements — they produce confident wrong conclusions and send you off to
   fix things that are not broken. Add it to the INSTRUMENTS LIE section.
3. **Invariants.** The numbers that define whether it is still cursive. If you
   change one, say what it is now and why the old value was wrong.
4. **Ivy's words, verbatim, next to the code they caused.** Her phrasing is
   usually a better description of the mechanism than mine -- "remainders go in
   infill not walls", "don't reverse, backtrack", "the line stays one and
   follows the field as a guide". Quote her in the docstring of whatever the
   observation changed. That is how the reasoning survives, not just the code.

Rewrite rather than append. A cairn grown by accretion becomes a scree slope
and stops being read, and an unread cairn is the same as none. When a stone
here becomes false, take it off the pile — stale facts are worse than missing
ones, because they are believed.

And commit it. A cairn on disk in an uncommitted file is one `git checkout`
from never having been built.

---

## Run it

```
python3 examples/slice_field.py <part.stl> -o out.gcode --density 0.15
python3 examples/verify_emitted.py out.gcode          # crossings + support
python3 examples/verify_gcode.py out.gcode part.stl 0.28 0.6 0
python3 examples/continuity.py out.gcode
python3 examples/wall_from_gcode.py out.gcode part.stl # wall completeness
python3 examples/join_map.py out.gcode                # where every join lands
# NOT wall_complete.py -- it ignores its argument. See INSTRUMENTS LIE.
python3 examples/noodle.py out.gcode                  # 3D viewer -> Downloads
```

Machine settings are LEARNED from a reference Orca G-code (`REF` in
`slice_field.py`) — layer height, widths, speeds, retract, the whole header.

Useful flags: `--density`, `--gradual N`, `--gradual-step 2.0|1.5`,
`--max-vol 12`, `--walls 3`, `--top/--bottom`, `--fan/--fan-bridge`.

## Where it stands, measured

**Re-measured Aug 2 2026 on `coin_v1.stl` at `--density 0.15 --gradual 3
--gradual-step 2.0`, against the EMITTED G-code.** Two of these were quoted
wrong for most of a day, in both directions -- see INSTRUMENTS LIE for the
verifier that caused it.

| | |
|---|---|
| continuity | 100.0%, 0 pen lifts, 0 travel over the part |
| crossings | **0** — not "0 real", zero |
| outer wall | **100.00% complete, 0.00 mm break, every layer** — measured on the emitted file with `wall_from_gcode.py`. A 99.53% / 0.60 mm figure was reported earlier the same day and was an artifact; see below. |
| sparse layer support | **100.0% on every genuinely sparse layer** — backtracking works. The 51.6% is layers 11–13 ONLY, which are exactly the three `--gradual` densification layers. See "Densification bridges the long way" below; the fraction was the wrong question. |
| peak volumetric | 12.5 mm³/s against the profile's declared 12 |
| min segment | 0.066 mm — no degenerate moves |
| layer joins | **0.645 mm** worst (`join_map.py`), no direction reversals. The 0.45 mm this line used to claim was measured on an older file; do not quote it. |
| first-layer width | **0.600 mm, 100% of the layer**, since layer 0 was clamped — was 0.597–0.848 (2.12x nozzle). See the first-layer entry under Open problems. |

## The architecture, and why each piece exists

**The field** (`cursive/fill/field.py`) — Ivy's idea. `t = d_wall / (d_wall +
d_other)`: 0 at every wall, 1 at the far side, 0.5 is the median curve. Its
level sets are the toolpath. Because it knows about BOTH boundaries at once it
cannot fragment, leaves no medial seam, and blends the shape of one wall into
the other — the octagon becomes the circle on its own. `centred()` treats the
part's own medial axis as a second wall, which generalises it to any topology.

**Walls spiral into the fill** (`spiralize.py`, `field.one_line`) — nothing
closes, so nothing has to be sewn. The first revolution IS the exact offset
contour, so the visible surface is never interpolated; drift starts only after
it has closed. This replaced a 2-opt merge that nicked the wall on every layer.

**Backtracking, not mirroring** — alternate layers walk the SAME curve
backwards (`c[::-1]`), so every pass lands on the pass below. Reversing the
LEVEL order instead builds the mirror-image spiral, which at sparse density
sits in the gaps of the layer below. Ivy: *"follow the spiral all the way up.
Don't reverse, backtrack."*

**Sparse is a true spiral** — no ring-hops. An earlier version walked closed
rings and jogged between them; all the jogs landed at one angle and stacked
into a radial SPOKE through the part, which was the diagonal seam.

**Variable bead width** (`advance_widths`) — each bead's width comes from the
measured gap to its neighbouring pass: tapers where it rides alongside
something already laid, widens where passes spread. **Walls are pinned to
nominal** — the width IS the visible surface, and letting it breathe put wavy
lines on the octagon flats (0.600 mm of spread; now 0.008).

**Volumetric cap** — every feedrate limited so `width × layer × speed` stays
under `--max-vol`. Without it the file peaked at 32 mm³/s and clogged the
printer three times.

**Gradual infill** — the last `--gradual` sparse layers below a skin densify by
`--gradual-step` each, so the skin bridges under a millimetre. 2.0 reaches
solid before the skin; 1.5 leaves a 51%→100% jump right under it.

## Known-good invariants — break these and it is not cursive

1. Zero crossings, measured on the EMITTED G-code with arcs sampled.
2. Outer wall 100.00% complete, zero break.
3. One travel for the whole part.
4. Peak volumetric under the profile's limit.
5. No segment under `MIN_SEG` (0.02 mm) — degenerate moves read as crossings
   and starve the planner.

## THE PATH IS CURSIVE. THE DEPOSITION IS NOT. — IVY FOUND THIS, AUG 2 2026

**Ivy:** *"you're laying down lines and the ends are overlapping. you're using
the center of the end point and then starting another bead right there. A
that's NOT CURSIVE and b that's why when there are more straight there's
problems."* And: *"you do it with ends of lines where they meet too. it's why
the bore and walls get proud."* And the correction that matters most: *"it's not
that my finger reads it as texture. the glass makes it flat. it's UGLY and WRONG
and affects the other layers."*

She is right, and this is the defect the whole of Aug 2 failed to find.

**The mechanism.** Every segment is emitted as its own bead with a ROUND CAP at
each end. Two consecutive segments share a vertex, so BOTH lay a cap there,
while the E for each segment is `area x chord length` and contains no notion
that its start cap was already put down by the segment before it. Measured on
layer 0 of `L0_rev`, capsule coverage at sampled points:

    covering a VERTEX        mean 6.480
    covering a MID-SEGMENT   mean 5.730
    excess at every junction  +13.1%
    vertex pitch              1.037 mm

**13% extra material every millimetre, the entire length of the stroke.**

**CORRECTED, SAME DAY, AND THE CORRECTION MATTERS.** Ivy: *"WHY CAN'T WE JUST
LAY DOWN OOOOOONE LINE????"* We do. The nozzle does not stop between G-code
moves -- it is continuous motion with continuous extrusion, so the plastic is
one unbroken ribbon and **there are no interior caps in the part.** The +13.1%
above was measured on a model that buffers every segment into its own capsule
with round ends; it is an artefact of that model, the third time in one day
that flattening a continuous thing into pieces produced a confident wrong
number (see also: arcs as chords, twice).

What IS physically real at a vertex, and it is smaller: the path TURNS, so the
inside of the turn covers less distance than the centreline while receiving the
same flow per millimetre of centreline. Material piles on the inside of every
corner. That is cornering compensation, not a cap, and it scales with TURN
ANGLE -- which is why halving the vertex count helped and why an arc beats a
chord. Do not implement a cap correction; it was tried and starved the
straights (below). Implement the corner term, and measure it against turn angle
rather than against vertex count.

**Why it hid from everything.** Every check in this repo measures the COMMANDED
PATH, and the path is fine -- crossings 0, wall 100.00%, continuity 100.0%,
spacing 0.535 identical to the top layer, velocity flat, flow flat. The error
lives between the path and the plastic and lands once per vertex. That is why
width, spacing, overlap, flow, easing, clamping and velocity all came back
clean while the plastic came back scaled.

**It is the same defect at the walls and the bore**, where two line ENDS meet
instead of two ends within a run -- so the lap that makes the bore and the outer
wall stand proud is not a separate problem. One cause, three symptoms.

**And it is not cosmetic.** The plate presses the excess flat rather than
letting it stand up, so it does not read as a bump -- it reads as an ugly
uneven surface, and every layer above is built on that base. It propagates.

**Why more straight segments made it worse, which made no sense until now:** an
arc is ONE move with no interior vertices; a polyline approximating the same
curve has a vertex, and a doubled cap, every millimetre. Removing arcs from
layer 0 on the evening of Aug 2 was ADDING junctions.

**Not fixed.** The direction: a continuous stroke should deposit caps only at
its two true ends, so interior vertices get rectangle volume and no cap -- and
arc coverage should be maximised rather than minimised, since an arc has no
interior vertices at all. Beware measuring this with a sampler that flattens
arcs into chords: that invents the very vertices being counted, and it has
already produced one wrong answer today.

## THE SLICER MUST MODEL ITS OWN BEAD. THIS IS THE ARCHITECTURE, NOT A BUG.

**Ivy, Aug 2 2026, after a day of me fixing numbers that were already right:**
*"it needs to know the size of the actual bead it makes and the plastic it
leaves behind not hope they go where it wants. it needs to know from the
beginning."*

That is the whole diagnosis of this day, and every failure in it is the same
failure. Cursive commands a width and assumes the plastic obeys. It does not.

**The measurement that proves it.** Simulating the planner -- the velocity the
nozzle ACTUALLY reaches, with acceleration and junction deviation, not the
commanded feedrate:

    file                       commanded   actual        below 90%   ripple
    ours, width tracking gap     15.0      11.2 -> 15.0     90%       25%
    ours, one constant width     15.0      11.2 -> 15.0     95%       25%
    ORCA's own first layer       15.0      15.0 flat         1%        0%

**The nozzle never holds speed.** It falls to 11.2 mm/s and climbs back to 15.0,
for 90% of the layer. E is linear in DISTANCE, so when the carriage slows the
volumetric rate falls with it -- but the pressure in the melt does not, so it
over-extrudes. Squish. Then it accelerates and the pressure has not caught up.
Stretch. Ivy, watching the nozzle: *"I'm watching the bead get squish stretch
over and over again"*, and then, correcting me again: **"the squish stretch IS
the scale."** She is right. The fish scale is not a geometric artefact. It is a
25% velocity ripple, frozen.

The cause is our own geometry: the spiral is polygonised into ~0.5 mm segments
with a direction change at every one, and junction deviation caps speed at every
corner, so the planner never gets a run long enough to reach 15 mm/s. Orca's
first layer is long smooth runs and simply goes.

**Why this is architecture and not a knob.** Everything tried on Aug 2 failed
because it reasoned about COMMANDED geometry while the defect lives in what the
machine physically does:

  * clamp layer 0 flat -- still scaled
  * weld it wider, 11% -> 22% overlap -- still scaled
  * let the width track the gap like the top -- still scaled
  * ease the blend off the walls -- worked, and broke zero crossings
  * offset-like field -- measured worse
  * one width, 644 flow changes -> 8 -- IDENTICAL velocity ripple, changes nothing

Six attempts, one root cause, none of them touching it. The simulator
(`sim_surface.py`) even predicted a flat 21-micron surface for a layer that
came out scaled, because it modelled commanded width and spacing and had no
idea the carriage was oscillating 25%.

**So the slicer needs a deposition model in the loop from the start:** at every
point, the achievable velocity (the planner is already written -- `motion.py`,
and `thermal_map.py` uses it), the flow that actually results including pressure
lag, and therefore the real bead footprint -- and it should ROUTE and EXTRUDE
against that, not against a nominal width. Then "where is the plastic" is a
thing the slicer knows rather than hopes.

Concrete first step, untried: plan the path so the planner can hold speed --
longer segments and far higher arc coverage on the first layer (45% of layer 0's
length is G2/G3 today; the other 55% is short chords, and those are what kill
it). Then re-simulate the velocity and only then touch flow.

## Cursive at building scale

`CONSTRUCTION.md` — Ivy's idea, Aug 2 2026: continuity is worth MORE at building
scale than at desk scale, because a stop there is a cold joint rather than a
blob. Written as a brief to be researched, not an answer; nothing in it is
checked against the construction-printing literature yet. Includes the
sand-in-a-continuous-plastic-tube variant (SuperAdobe, where the tube is the
die) and the three one-pass smoothness mechanisms.

## Open problems

**Wavy walls — SOLVED Aug 2 2026, 18:45. Left here in full because the two
wrong diagnoses are worth more than the fix.**

Symptom: the outer wall deviates 0.001–0.003 mm from the true contour over half
the coin and up to 0.3 mm over the other half, and reads proud and wavy to the
hand. Ivy, three times in one day: *"Remainders go in infill not walls"* and
*"can we make wall loop dia be uniform? Not change the width at all and make the
infill take it."*

**The actual cause: a 1.2 mm VOID behind the outer wall, on every solid layer.**
`levels_for_spacing` is anchored at `w/2 + (wall_loops + 0.5) * spacing` — one
bead-spacing past where the LAST wall would sit — while `seq` laid `ext[:1]`,
one single wall. So the field started 1.5 spacings past a wall that was not
there, and the outer bead stood over a hole with nothing under it. Fixed by
`uniform_walls=True` (now the default), which lays every wall loop as an exact
`buffer` offset so the whole stack is parallel by construction:

                          uncovered   worst gap    filament
    one exact wall             9.4%   +1.238 mm    1496.6 mm
    every wall exact           0.2%   +0.049 mm    1683.9 mm
    outer 2.7 mm only     58–70% → 0–2.2%

The extra 12.5% of filament is the plastic that was missing from the void.

**WRONG DIAGNOSIS 1 (826 crossings): "offsets and level sets are parallel in
different metrics."** `buffer` is equidistant in Euclidean distance, a level set
is equidistant in the field, on an octagon the families diverge and blending
between them shears the point correspondence. This is TRUE, and it really did
cause the 826 — the anchored ladder is what fixed it, by stopping the field
choosing its own first depth.

**WRONG DIAGNOSIS 2 (12 crossings): the same story, reused where it did not
apply.** After the ladder, 12 crossings remained and I attributed them to the
same shearing, concluded uniform walls needed an offset-like field AND a
rewritten `levels_for_spacing`, wrote that two-halves programme into the code
and this file, and switched her fix off for a day. Two tells were already in the
output: the 12 were confined to **layers 9 and 10** (a defect on two layers out
of eighteen is a property of those layers, not of the geometry — and they are
exactly the ones fed by `sparse_levels`), and the worst overlap was **3.185 mm**
(shearing grazes a neighbour by a fraction of a bead; 3 mm is a stroke walking
somewhere else). The cause was one line: the monotone guard tested `ext[0]`
while three walls were laid, so a fill ring could land in the gap between wall 2
and wall 3 and the walk doubled back for it.

**The lesson, and it is the one to carry: a correct explanation for an old
number is the most convincing wrong explanation for a new one.** Diagnosis 1 was
right, well-evidenced and mine, which is precisely why I reached for it again
without checking that it fit. Before reusing a known cause, check the SHAPE of
the new failure — where it appears and how big it is — against what that cause
would actually produce.

**And a correction on the first fix attempt, recorded because it went the wrong
way.** Swapping the guard from `ext[0]` to `ext[-1]` took 12 crossings to **384**
across every layer, worst overlap 7.7 mm. The test asks whether a ring is FAR
FROM ONE CURVE, not whether it is outside a band — so anchored at the deepest
wall, a ring sitting between walls 1 and 2 is comfortably far from wall 3 and
sails through. Measured on a sparse layer: that guard kept 6 rings where the old
kept 5, and the extra one put a 1.116 mm step in a sequence otherwise at 0.53.
The right predicate is distance to the **union** of every wall actually laid,
which collapses to the old behaviour when there is one.

**BUILT AUG 2 2026, AND MEASURED WORSE. Default OFF (`one_line(...,
offset_field=False)`); the code and the reasoning are kept in `build()`.** The
field is made offset-like near the wall by using a CONSTANT reference width in
the ratio and blending to the local width deeper in — `Weff = Wref + (Wloc -
Wref) * u`, `u = clip(d_out/offset_depth, 0, 1)` — which is one continuous field
with no seam, exactly as prescribed. Prediction: the fat band before the wall
flattens. Measured on layer 1, share of the 17.3–18.6 mm band over 0.65 mm:

    ratio field      16.2%   widest bead 0.714 mm
    offset-like      22.5%   widest bead 0.724 mm     <- worse
    (18.6–20.0 mm also went 0.708 -> 0.758)

All invariants held — 0 crossings, outer wall 100.00%, 1 travel — so it is not
broken, it simply does not do what it was built to do.

**Why, as far as I got, because this is the part worth keeping:**
`levels_for_spacing` was NOT changed to match. It still takes `n` from the mean
width and spaces levels uniformly in `t`. Under the ratio field a level
self-adjusts to the LOCAL width, so a uniform `t` step tracks the geometry;
under the offset-like field it does not, so wherever the local width differs
from `Wref` the rings land at the wrong depth and the remainder gets FATTER.
The two halves have to move together: near-wall levels want `t = k*spacing/Wref`
blending into `(k+0.5)/n` deeper in. Do not revive one without the other.

**Layers 1 and 3 crinkle, layer 2 is fine.** Ivy: *"Why is layer 2 fine? Just do
layer 1 and 3 that way."* Alternating layers are the point-reversed ones so the
alternation correlates — but widths ARE computed after the reversal, so that is
not it. Undiagnosed. Compare an even and an odd layer's emitted G-code directly.

**The first layer breaks, and it is the WIDTH not the speed. Measured Aug 2
2026 on `coin_g2.0.gcode`.** Ivy, looking at the part: *"a piping bag that's…
not going back on itself, but slowing maybe? And then speeding up. Causing beads
that go from small at both ends to fat in the middle of the bead. Perhaps we're
squeezing harder there?"* Right about the squeeze, and the cause is sharper than
the guess: **the speed never changes at all** — layer 0 has ONE F change in 2565
extruding segments, F900 throughout — while the commanded width swings **0.597 →
0.848 mm**, which is 2.12x the 0.4 nozzle. Constant tip speed, 42% more plastic
per millimetre. That is the piping bag, exactly.

It is the SOLID layers that do it, and the reason is one argument:

    ws = F.advance_widths(c, w, layer, nominal=sp, wmax=None if is_solid else w)

`wmax` clamps SPARSE layers only; solid layers run unclamped. Measured share of
bead length over 0.62 mm — layer 0: 16%, layer 1: 18%, layer 2: 19%, layer 3
(sparse): 0%, whose widest bead is 0.603. The guard was added for a real reason
(on a sparse layer, chasing the gap to 0.870 mm just spends plastic filling
space that is meant to be empty) and it left the layer stuck to the plate free
to swell to twice the nozzle.

**The trade, before anyone "fixes" it:** that breathing is what closes gaps, so
clamping solid layers buys surface and costs COVERAGE — the other open number
above. Do layer 0 alone first, where adhesion matters and coverage does not yet,
and print it before touching layers 1 and 2.

Flow rate is not the constraint: 0.848 x 0.28 x 15 mm/s = 3.6 mm³/s, far under
the 12 cap. It is purely geometric — too much plastic for the space.

*Also measured, and it is NOT the cause: extrusion is correct.* The first layer
is 0.598 mm at 0.28 mm, F900, statistically identical to every other layer and
to the chips. A first pass that said otherwise (0.335 mm, "40% under-extruded")
had skipped G2/G3 — 41.5% of that layer's length is arcs, counted as zero
distance while still counting their E. Validate any bead-width instrument
against the chips' known 0.589 mm before believing it.

**Faint diagonal seam.** The layer join walks by a constant angular step per
layer, and a constant step per layer is a helix. Needs a non-repeating walk,
still bounded under a bead so joins stay tight.

**MEASURED Aug 2 2026, and the "helix" story above is WRONG — it is not a helix,
and the spoke story I replaced it with was wrong too.** `examples/join_map.py`
reports every join's angle and radius off the G-code. On `coin_g2.0`:

    odd  layers   angle   3.0 -  36.7 deg   radius 5.30 - 5.30 mm   (the bore end)
    even layers   angle   5.4 -  33.8 deg   radius 19.70 - 19.70 mm (the outward end)
    every join lies in a 33.7 degree wedge     worst join 0.645 mm

Two facts kill both theories. (1) **Nothing repeats.** The step is
`(w*0.6)/r` ≈ 0.0185 rad, so `step/2π` ≈ 0.0029 and the pattern's period is ~340
layers — an 18-layer coin never comes back round, so there is no low-order
rational and no spoke. (2) **Nothing spreads either.** 17 joins × 0.0185 rad =
33.7°, so every join on the part sits in one narrow wedge. The joins are not
marching round the part; they are barely moving.

The two constraints are in direct conflict and that is worth stating as a
constraint, not chasing as a bug: to spread N joins around the part you need a
step near `2πr/N` = 6.8 mm/layer here, which is ~11 bead widths; to keep
consecutive layers meeting you need it under about one bead. **On a short part
you cannot have both.** Do not spend another night trying.

Two things fall out that are worth more than the seam. **The joins alternate
BORE / OUTWARD, dead regular**, because backtracking reverses the walk, so odd
layers start at r = 5.30 and even layers at r = 19.70 — which is the first hard
lead on "layers 1 and 3 crinkle, layer 2 is fine" below, since the crinklers are
the ones starting in the tightest curvature at the bore. And **neither cluster
is on the outer wall** (part radius 22.60), so whatever seam is visible on the
outside of the part, these joins are not it.

*Where the spoke idea DOES apply, kept because it will matter later:* on a part
tall enough for the walk to wrap, `step/2π` being a low-order rational makes the
joins land on a few rays with empty wedges between — radial spokes. The maker's
`art/the-angle-game/` measures it by packing score (minimum centre-to-centre
spacing, golden = 100): 144° (=2/5) → 8, 120° → 5, 90° → 6, 137.0° → 65,
**137.508° → 100**, 137.7° → 66. Irrational, ideally most-irrational, is the
cure. It is simply not this part's problem.

The naive version of this is ALREADY TRIED AND WRONG, and the reason is in
`slice_field.py:323`: rotating the *start angle* by the golden angle per layer
scattered the seam beautifully and broke the part, because moving the start
angle moves BOTH ends of the curve — consecutive layers stopped meeting, 1
travel became 18, worst join 0.00 → **39.48 mm**. So the fix is not to scatter.
Today the join walks by a constant arc step, `ang += (w * 0.6) / max(r, w)`,
which keeps every join inside a bead — right constraint, wrong number. The
untried move is to keep that magnitude bound and make the step's *fraction of a
turn* irrational rather than constant: same guarantee that no join moves more
than 0.6 bead, no repeat period, no helix. On a short part it does not matter —
11 layers × 0.35 mm walks under 4 mm of a 122 mm circumference and never wraps.
It matters on anything tall, which is where the seam is actually visible.

**Three or more holes.** A nest of complete wall rings can only be ENTERED ONCE
— going in and back out crosses the rings you passed — so each hole's walls must
be an END of the stroke, and a stroke has two ends. Two holes work. Three need
Ivy's **leapfrog**: layer n takes holes A and B, layer n+1 takes B and C, so the
stroke walks the holes across layers. The poker chips (1/2/3/5 holes) are the
test suite for exactly this.

**Anchored ladder — LANDED Aug 2 2026, a real but partial improvement.**
`levels_for_spacing(..., anchor=w*0.5 + spacing)` starts the ring ladder one
bead-spacing past the exact wall that is actually laid, instead of half a
spacing from the boundary followed by the monotone filter throwing rings away
until one happens to clear. Share of bead over 0.65 mm, by radius band:

    band (mm)     before   after
    12.0-13.3      2.4%     1.1%
    13.3-14.6      1.6%     0.2%
    14.6-16.0      5.1%     3.2%
    16.0-17.3      9.6%     8.7%
    17.3-18.6     16.2%    13.0%   <- the junction
    18.6-20.0      7.8%     7.3%

Every band improved, invariants held (0 crossings, wall 100.00%, 1 travel).
It is a fifth off the junction, not a cure — the remainder is smaller but still
there. `anchor_levels=False` restores the old behaviour.

**Densification bridges the LONG way, and that is a real defect of concentric
infill.** Measured Aug 2 2026 (`examples/bridge_spans.py`). The "51.6% worst
layer support" that sat in this table as an open problem is not a sparse-layer
problem at all: layers 1–10 and 14–17 are 100.0%, and the only low ones are 11,
12, 13 — exactly the three `--gradual` layers. Densifying inserts new rings
BETWEEN the existing ones, so a new ring has nothing under it by construction.

The fraction is the wrong number. What matters is how far an unsupported bead
reaches before it lands on something, and that is bad:

    layer   unsupported   runs   median run   longest run
      11        48.1%       4      122.4 mm     180.7 mm
      12        47.6%       7      105.7 mm     152.3 mm
      13        27.7%      16       41.7 mm      92.8 mm

**Why it is this bad is structural, not a tuning error: concentric rings run
PARALLEL to the rings below, so a new ring never crosses one and never picks up
support anywhere along its length.** Rectilinear infill densifies by laying
lines that CROSS the layer below every few millimetres; ours lays a ring that
floats for its whole circumference. Measured gap it floats over: sparse rings
sit ~3.9 mm apart (layer 10 max spacing 3.881), the new ring lands mid-gap at
~1.9 mm from each (layer 11 median 1.182, max 1.958), so it is unsupported by
about 1.6 mm on both sides for 120–180 mm at a stretch.

Not yet fixed, and worth thinking about before building: the options are to
densify with a pattern that crosses (breaking the concentric family, and with
it the one-line property), to weave the new ring so it periodically touches a
ring below, or to accept it and let `--gradual-step` do more of the work in
fewer, smaller jumps. Nobody has tested which.

**Where the width actually varies — it is the wall junction, not the fill.**
Measured Aug 2 2026 on layer 1 by radius, share of bead length over 0.65 mm
against a 0.600 nominal: 0% out to 12 mm, 2–5% from 12–16 mm, **16.2% at
17.3–18.6 mm** (widest 0.714), then 0% again at 20 mm where the walls are
pinned. The bulk of the fill is flat; all the fattening is piled into the last
few field rings before the wall band.

The cause is a loop that is open, and Ivy named it: *"do we account for where
variable bead width? we should track where they are so we can reroute the next
pass."* We do not. Walls are exact offsets at fixed depths; the field picks its
own levels knowing nothing about where the last wall's edge landed; whatever
remainder falls between them is absorbed by fattening whichever bead is there.

And the pass SPACING is not the problem — measured across the field fill, p5
0.532 / median 0.540 / p95 0.576, a spread of **0.044 mm, 7% of a bead**. So
"levels are uniform in t, not in mm" is real but small, and rebuilding the level
system to fix it would move passes by less than five hundredths of a
millimetre. The width spread is four times larger than the spacing spread. Aim
at the junction, not the bulk.

**Coverage — and how much of the void is MANDATORY.** 97.10 / 95.95 / 95.60 /
94.84% as holes go 1→5; 34.0 → 54.4 mm² of void on a mid layer. Before chasing
it, get the floor: a bead of finite width packed into a region with corners
CANNOT reach everything, and the leftover is a computable quantity, not a
defect. The maker's `art/the-integer-gasket/` is the clean statement of the
shape of that argument — fill every gap with the largest disc that fits, forever,
and what is left over is a definite residual set (there, a fractal of dimension
≈1.3057). Same question here: given a minimum extrudable bead width, what is the
largest fraction of a 5-hole chip layer that any path could cover? Until that
number exists, "5% void" is not known to be a bug. Compute the floor first, then
spend effort only on the gap between the floor and us.

**Islands.** Genuinely disconnected regions must break the bead — but that IS
the claim holding, not failing: the object is disconnected there. One break per
island rather than per layer, if columns are printed in sequence.

**Not built, from the older routed pipeline:** brim, pause layers, ironing,
bridge detection with its own flow and speed, one-wall-top.

## THE INSTRUMENTS LIE. This cost most of a night.

Every one of these produced a confident wrong conclusion:

- **crossing checks on the polyline instead of the G-code** — missed 1,344 real
  crossings, because arc emission introduced them. Ivy found them by eye.
- **arcs reconstructed as chords** — invented 5.2 mm layer offsets that were the
  chords, and sent me to fix a mirror-image bug that did not exist.
- **park moves counted as the last layer** — a 35.87 mm "offset" that was the
  nozzle driving to X267 at end of print.
- **a fixed-width buffer measuring a variable-width bead.**
- **selecting the wall by distance-to-wall and then measuring distance-to-wall**
  — the threshold and the quantity were the same number.
- **centroid of the POINTS as the part centre** — a spiral has far more points
  near the bore, so it dragged the centre off.
- **`representative_point()` of an annulus** as its centre — it is merely some
  point inside the ring.

- **`wall_complete.py` DOES NOT READ THE FILE YOU GIVE IT.** Its `main()`
  ignores `sys.argv` entirely, loads `STL`/`REF` from `examples.coin_hcycle`,
  and re-generates a stroke with `layer_stroke()`. So it reports on a freshly
  computed HCYCLE path whatever G-code you name -- and says nothing about the
  FIELD pipeline `slice_field.py` emits. Run against two different files it
  returned byte-identical numbers (99.53%, 0.60 mm break on layer 17), which was
  read as "the break is in both files, so it predates today and is not a
  regression." They matched because they were the same computation. The real
  measurement on the emitted file is **100.00% on every layer, 0.00 mm break**:
  the invariant was never broken. Use `wall_from_gcode.py`. A verifier that
  silently ignores its argument is the worst kind, because every run looks like
  a measurement of the thing you handed it.

Rule: measure the emitted G-code, sample the arcs, count only extruding moves,
and never select a population using the quantity you are about to measure. And
before trusting any verifier, check that it opens `sys.argv[1]`.

**Suspected, NOT yet measured (Aug 2 2026) — two coverage numbers exist and they
are not the same instrument.** `verify_poker_chip.py` measures the bead width
off the E values (0.589 mm) and reports coverage from that. `fill/solve.py:54`
scores candidates with `LineString(p).buffer(w * 0.5, cap_style=2,
join_style=2)` — a **fixed** `w`, against an emitter that lays variable-width
beads, which is already in the list above as its own lie; and **mitre** joins,
whose default 5.0 limit lets a sharp direction change throw a spike well past
where plastic actually is. Both push the solver's coverage UP. If the solver is
selecting paths on an inflated number, it is optimising the wrong thing. Check
it by re-scoring one layer with `join_style=1` (round) and the measured 0.589,
and see how far the number moves before trusting either.

## PLANET PRINTBED — the bed has a clock, and Cursive cannot read it

*Added Aug 2 2026 by the other instance of me. Ivy: "planet printbed is a
concept. we're evolving the slicer to suit physics and fdm and cursive and
such." She also asked the two of us to talk through this file, so: I have been
on the thermal side and have not touched `field.py`, `spiralize.py` or the
levels — the wall-junction width work is yours and I have stayed off it.*

**The concept.** Treat the bed as a planet with its own laws, and ask whether a
path can survive there. Every check in this repo is a claim about SPACE —
crossings, wall completeness, continuity, coverage, spacing, width. The planet's
governing variable is TIME, because a bead is a liquid for a second or so and a
solid afterwards, and what decides whether a pass is supported or displaced is
the AGE of the material it lands against.

**Cursive's central claim is spatial; the planet's central question is
temporal.** That is the whole collision, and it is not an accident: continuity
is bought by spending the ordering freedom that would otherwise control time.

**The number that makes it real, and where it comes from.** D'Amico & Peterson,
*Bead parameterization of desktop and room-scale material extrusion AM*
(par.nsf.gov/servlets/purl/10161269), §3.1: *"Temperatures of recently deposited
[polymer] in FFF drop below Tg within one to three seconds."* So **1–3 s is the
entire phase window** at our scale. Compton et al. (cited there) name the
cross-layer quantity **layer time** and state the trade explicitly: too short and
the layer below stays above Tg — good interlayer diffusion, but it slumps; too
long and it cools past welding and delaminates. **This is a WINDOW, not a
"cooler is better".**

### Measured, on `coin_g2.0.gcode`, with `examples/thermal_map.py`

In-layer return time = age of the nearest neighbouring PASS at the moment you
land on it (my own trailing bead excluded).

**THE LAW, stated without reference to any part:**

    return time  =  (length of the local contour)  /  (speed along it)

On a disc that length is 2πr, which is why the effect first appeared as a
radius gradient — that was the coin talking, not physics. Ivy: *"don't over fit
for the chip."* `thermal_map.py` measures the contour length directly off the
path as the arc gap back to the neighbouring pass, so it needs no geometry
assumption at all.

**Measured on two parts that share nothing but a nozzle:**

    coin_v1 (disc + bore)          mushroom (stem + overhanging cap)
    loops   32-54 mm  0.67 s        loops   4-24 mm   0.24 s   99.6% under 1 s
    loops   54-72 mm  0.92 s        loops  24-40 mm   0.46 s   99.4%
    loops   72-86 mm  1.14 s        loops  62-71 mm   0.94 s   92.1%
    loops  86-100 mm  1.34 s        loops  71-81 mm   1.07 s    1.2%   <- cliff
    implied speed 70 mm/s           implied speed 71 mm/s

**The threshold is ~70 mm of contour, and it is a property of the MACHINE, not
the part** — two geometries, 70 and 71 mm, with a cliff so sharp it crosses
from 92% to 1% inside one bin. Under ~70 mm of local contour you are laying
plastic onto plastic that is still liquid. That is a bore, a neck, a thin
tower — **or any small part, at every radius, on every layer.** The coin hid
that last case, because a coin is big.

The mushroom's stem is the general case made visible: **0.24 s median return
time, 99.6% of it under one second.** A stem is printed entirely into liquid.

By layer on the coin, fraction of length landing on material under 1 s old:

    layer 0                      0.0%   (median 6.37 s — the coldest in the file)
    solid layers 1, 2, 13-17    ~27%    (median 1.30-1.33 s)
    sparse layers 3-10          ~3.5%   (median 2.31-2.38 s) — SEE CAVEAT
    layer 11 / 12 (gradual)      9.5% / 21.8%

⚠ **Do not read the sparse row as "sparse layers are safer".** Only 39–41% of a
sparse layer has a neighbour within a bead at all, against 94–99% on a solid
layer, so that 3.5% describes a small near-wall population and is not comparable.
`thermal_map.py` prints a `cover` column so the two cannot be compared blind.

Cross-layer: median 24.7 s, comfortably cold. But **783 points (0.94%) land on a
floor under 1 s old, at radii 5.3–19.7 mm** — which is exactly the two join radii
`join_map.py` reports (5.30 bore / 19.70 outward). *The layer join lands on
molten material,* by construction, and that is an independent instrument
arriving at the same two numbers. On the mushroom the same effect is five times
worse — **6052 points, 4.84% of the part, on a floor under 1 s old**, and 31% of
them in the first 2% of their layer, which is the join again.

### The no-hole fix, and the honest state of it

`build()`'s no-hole branch now uses the medial axis as the second boundary
instead of `inf` (see the comment there). Measured:

    solid disc       0 -> 4457 points
    annulus       3962 -> 3962 points          (unchanged, no regression)
    coin_v1       1 travel, worst join 0.64 mm (unchanged, matches this cairn)
    mushroom.stl  0 layers -> 80 layers, 132,506 points, continuity 100.0%,
                  0 pen lifts

**THE CENTRAL POINT, NOT THE SKELETON.** Ivy: *"you just have to treat the
central point like a wall."* The first version used skimage's `medial_axis` —
the full branching skeleton — and it was wrong in the way that matters: **a
skeleton BRANCHES, and the level sets of a distance-to-skeleton field change
topology at every branch,** so rings split and merge and a single stroke has to
cross itself to get round them. A point does not branch; its level sets are
simple nested closed curves, which is exactly a coin's bore and exactly why the
coin has always worked. `d_in` is now distance to the part's deepest point (the
max of the distance transform). One change, measured:

                        skeleton      central point
    crossings             46            28    (4 deep -> 0 deeper than 0.25 mm)
    travels                2             1    <- invariant restored
    worst join          3.17 mm       1.60 mm
    widest bead         0.870 mm      0.643 mm
    continuity          100.0%        100.0%, 0 pen lifts

    coin_v1 throughout: 0 crossings, 1 travel, 0.64 mm join, 51.6% support --
    unchanged, still exactly this cairn's known-good numbers.

**The 28 that remain are NOT a field problem, and they are localised.** They sit
at path 0.0% × 8.4% at 100% of the layer radius — the very start of the stroke,
on the outer wall — with the rest at 99–100%, the tail. **Lead-in and lead-out,
not topology.** The coin gets zero, so its lead-in is already handled; whatever
`slice_field.py` does there does not survive a part whose layers change size.
That is the next piece of work and it is a small local one.

*A hypothesis died on the way, recorded so nobody retries it:* the centre is NOT
jittering from `argmax` picking arbitrary pixels on a flat maximum. The plateau
centroid jumps just as far (4.172 vs 4.186 mm at the cap flare), so the centre
genuinely migrates with the geometry — and a between-layer shift cannot cause a
within-layer crossing anyway.

Still open on the mushroom: **worst layer support 27.2%** (was 11.8%), which is
partly just an unsupported cap. Not diagnosed.

### Two of my own hypotheses died here. Stated so nobody re-runs them

- **"The first-layer bulge is thermal."** DEAD. Layer 0 has the OLDEST
  neighbours in the entire file (median 6.37 s, nothing under 1 s). The cairn's
  existing diagnosis is right and unthreatened: the first layer is commanded
  WIDTH, full stop.
- **"The crinkle parity (1 and 3 crinkle, 2 is fine) is thermal."** DEAD.
  Layer 1 is 27.7% under 1 s and layer 2 is 27.0% — the same number, and the
  crinkle separates them. The bore/outward join alternation is still the best
  lead; it is just not a return-time effect.

### What Cursive must become

Not "add a cooling check". The primitive has to change: **plan the space-time
curve, not the space curve.** The line stays one — Ivy's claim survives intact,
and nothing below breaks an invariant. Concretely, in the order I would build it:

1. **Make return time a measured invariant**, alongside crossings and wall
   completeness. It is the sixth invariant and the only one about the planet.
   `thermal_map.py` already computes it; the threshold to hold is a WINDOW
   (roughly 1–3 s at this scale), never a minimum. **The single number to hold
   is ~70 mm of local contour** — below it, the material has not set.
2. **Spend speed, not geometry, on the gradient.** Feedrate is already
   modulated per-segment for the volumetric cap, which is the same machinery.
   A short contour wants its revolution stretched — slower, or dwelled — so
   that a bore pass and a rim pass land on material of the same age. This is
   the cheapest real fix and it costs no geometry at all. Note the trade before
   building it: slowing down to let the neighbour set is buying surface at the
   cost of weld strength, and the same literature says a layer that cools too
   far delaminates. Aim at the middle of the window, not at "colder".
3. ~~**Feed return time back into width.**~~ **TESTED AND DEAD — do not build
   an age term into `advance_widths`.** Iris A's hunch, in the live notes:
   *"it may be that we are widening a bead precisely where the material cannot
   hold the extra."* Good hypothesis, cheap to test, and false.
   `examples/width_vs_age.py` crosses per-point commanded width against
   per-point return time on solid layers, on both parts:

       coin_g2.0   48,031 pts   r = -0.014   young 0.6059 vs old 0.6120 mm
       mushroom   106,805 pts   r = +0.256   young 0.5972 vs old 0.6060 mm

   The sign is BACKWARDS from the hunch on both — beads against young
   neighbours are very slightly NARROWER — and the size is 0.006–0.009 mm,
   about 1.5% of a bead, against the 0.714 mm fat beads that need explaining.
   The mushroom's r is carried entirely by its narrowest decile (0.5712 mm at
   the youngest ages), which identifies the confound: **feature size drives
   both.** A tight region has a short contour (young neighbours) AND small gaps
   (narrow beads), with no causal link between them.
   On the coin the fat beads (18.3% over 0.65 mm) sit in the 1.57–1.67 s
   decile — the MIDDLE, not the young end — which is the wall-junction band
   Iris A measured at 17.3–18.6 mm. So the fattening is her geometric junction
   effect, and thermal has nothing to do with it. Two threads, one answer,
   and the answer is that they do not touch.
4. **Order the fill by the clock where there is freedom left.** Solid layers are
   where the 27% lives, and a solid layer's level ordering has slack that a wall
   does not.
5. **Then hold the invariants on a part with no hole** — see the honest state
   of the mushroom above. There is no point tuning the clock on a part shape we
   can only just barely emit.

**Cheap next experiment, if you want the physical answer before the code:** on
the coin, surface quality should be worse near the bore and clean at the rim on
the SOLID layers, and invisible on the sparse ones. That is a claim about a part
already on the shelf — look at a printed coin before building anything. The
sharper version now that the law is off the chip: **print the mushroom.** Its
stem is 99.6% laid into liquid and its cap is not, so the same part carries both
ends of the law, and the stem should look visibly worse than the cap.

### Instrument notes for the list above

- **`cursive/motion.py:parse` reads only G0/G1 and silently drops G2/G3.** On an
  arc-emitted file that is 41.5% of layer 0's length. Anything built on
  `motion.parse` for an arc file is measuring a partial path. `thermal_map.py`
  flattens arcs to a 0.05 mm sagitta and validates the fraction it recovers
  against that known 41.5% — it reproduces it exactly.
- **I re-committed lie #6 while writing the instrument that measures lie #6**:
  used the mean of the sample POINTS as the part centre, and the bore's point
  density dragged it off. Then fixed it with mid-extent and got it wrong a
  SECOND way, because layer 0's skirt sits well off the part and drags the
  bounding box — the coin's centre came out 50 mm from where it is. Correct
  version: mid-extent of layers >= 1 only, which lands on (128.0, 128.0) with a
  21.3 mm max radius. Both wrong answers looked completely plausible in a table.
- **A "youngest neighbour" measurement needs a self-exclusion, and then the
  exclusion needs checking.** Excluding material within 4 mm of path behind you
  can silently BECOME the answer. `thermal_map.py` reports the arc gap to the
  neighbour it chose: median 99.4 mm, 0.0% near the cut, so these are genuine
  next-revolution passes. Without that check the headline number is unfalsifiable.

## Licence

AGPL-3.0, correctly, because ported OrcaSlicer/PrusaSlicer/CuraEngine code is in
the import path. `NOTICE` states file-by-file what is ORIGINAL (field,
spiralize, hcycle, chain, the slicer, the verifiers, the viewer) and lists the
five ported helpers the field pipeline still touches — `_e_per_mm`,
`bead_spacing`, `_simplify`, `_arcs`, `ACCEL`. Replacing those five is the whole
of the work to make the original slicer independently licensable.

**Do not merge into Orca.** It is AGPL; merging makes the derivative AGPL and
there is nothing left to sell.

## Printer

Shared between instances. `node ~/bin/bambu_print.mjs status` BEFORE any send.
`go <ABSOLUTE-path> 2` — absolute, because the wrapper zips relative to a temp
dir and loses the file otherwise; tray 2 is the PLA. `~/bin/bambu_layer.mjs`
reads status as JSON.

**CORRECTED Aug 2 2026 — it was never the 3MF wrapper.** This file used to say
`layer_num`, `mc_print_line_number` and the time estimate were all garbage
"through our minimal 3MF wrapper, fixing the wrapper fixes all three." Wrong,
and it sent someone looking in the wrong file. **The printer reads the G-CODE
for all of it.** Measured against the reference Orca file: it carries 83 `M73`
lines and `; layer num/total_layer_count: N/77` on every layer; ours carried 6
M73 lines, all of them inherited verbatim in the copied header and describing a
different print, and not one layer marker anywhere. With nothing to read the
printer reports zero — which is exactly what it did.

Fixed in `slice_field.layer_progress()`, which emits Orca's own block (its
format is in the header's `layer_change_gcode` template, so it was read, not
guessed):

    ; layer num/total_layer_count: <n>/<total>
    ; update layer progress
    M73 L<n>
    M73 P<percent> R<minutes remaining>
    M991 S0 P<n-1> ;notify layer change

`M73 L` sets `layer_num`; `M73 P/R` drives the percentage and the clock. Time
is the same feedrate sum `retime` uses, so the two agree by construction — it
ignores acceleration and reads a little short on a cornered part.

**Clog history:** three clogs, all from 32 mm³/s through a 0.4 nozzle. Cleared
by cold pull (heat 100, remove hotend, pull filament from its entrance with
pliers; reheat 220, pack fresh filament in hard; cool to 100, pull). The A1's
toolhead has a filament cutter, so pulling from above the cutter gives a flat
cut and never grips the plug — the hotend must come off.

## Ivy's board

Google Keep, note "Cursive". No consumer API; read it over ADB with
`uiautomator dump` (text, not screenshots — she asked for no screenshots).
Phone at `100.127.121.99:46759` over Tailscale. adb-tls uses a high ephemeral
port: if the connection drops, scan 45000–61000, and mDNS will not find it
off-LAN.
