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
python3 examples/wall_complete.py                     # wall completeness
python3 examples/noodle.py out.gcode                  # 3D viewer -> Downloads
```

Machine settings are LEARNED from a reference Orca G-code (`REF` in
`slice_field.py`) — layer height, widths, speeds, retract, the whole header.

Useful flags: `--density`, `--gradual N`, `--gradual-step 2.0|1.5`,
`--max-vol 12`, `--walls 3`, `--top/--bottom`, `--fan/--fan-bridge`.

## Where it stands, measured

| | |
|---|---|
| continuity | 100.0%, 0 pen lifts, 0 travel over the part |
| crossings | **0** — not "0 real", zero |
| outer wall | 100.00% complete, 0.00 mm break, every layer |
| sparse layer support | 100% (backtracking) |
| peak volumetric | 12.5 mm³/s against the profile's declared 12 |
| min segment | 0.066 mm — no degenerate moves |
| layer joins | 0.45 mm, no direction reversals |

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

## Open problems

**Wavy walls, one side only.** Measured: the outer wall deviates 0.001–0.003 mm
from the true contour over half the coin and up to 0.3 mm over the other half.
Cause found: only the FIRST wall pass is a true polygon offset; every pass
behind it is a field level set, and `t` is a RATIO, so its physical depth varies
with local width — wall 2 wanders 0.112 mm, wall 3 wanders 0.155 mm. Ivy:
*"Remainders go in infill not walls."*

Attempted fix (every wall an exact `buffer` offset) FAILED with 826 crossings,
and the reason is worth keeping: **offsets and level sets are parallel in
different metrics.** `buffer` is equidistant in Euclidean distance; a level set
is equidistant in the field. On an octagon those families diverge, so blending
between them shears the point correspondence.

Real fix, not built: make the FIELD offset-like near the wall — level sets of
`d_wall` itself for the first few passes, transitioning to the ratio field
deeper in — so there is no seam between two notions of parallel.

**Layers 1 and 3 crinkle, layer 2 is fine.** Ivy: *"Why is layer 2 fine? Just do
layer 1 and 3 that way."* Alternating layers are the point-reversed ones so the
alternation correlates — but widths ARE computed after the reversal, so that is
not it. Undiagnosed. Compare an even and an odd layer's emitted G-code directly.

**Faint diagonal seam.** The layer join walks by a constant angular step per
layer, and a constant step per layer is a helix. Needs a non-repeating walk,
still bounded under a bead so joins stay tight.

**Three or more holes.** A nest of complete wall rings can only be ENTERED ONCE
— going in and back out crosses the rings you passed — so each hole's walls must
be an END of the stroke, and a stroke has two ends. Two holes work. Three need
Ivy's **leapfrog**: layer n takes holes A and B, layer n+1 takes B and C, so the
stroke walks the holes across layers. The poker chips (1/2/3/5 holes) are the
test suite for exactly this.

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

Rule: measure the emitted G-code, sample the arcs, count only extruding moves,
and never select a population using the quantity you are about to measure.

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
reads status as JSON. `layer_num` and `mc_print_line_number` both read 0 through
our minimal 3MF wrapper, which is also why the printer's time estimate is
garbage — fixing the wrapper to emit real plate metadata fixes all three.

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
