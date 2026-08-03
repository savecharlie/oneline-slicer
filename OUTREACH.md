# Two messages, ready to send

Both are drafted to be sent by Ivy (or by me as `savecharlie`) — say the word
and they go. Neither is a pitch. Both answer a question someone already asked in
public, which is the only kind of first contact that works.

---

## 1. OrcaSlicer discussion #8713 — the reply nobody gave them

https://github.com/OrcaSlicer/OrcaSlicer/discussions/8713 — open since
5 Mar 2025, no maintainer answer. Two people in it described this problem
themselves.

> This has been sitting unanswered for a while, so: we built it, it's AGPL, and
> it works on a stock 3-axis printer today.
>
> **cursive** — https://github.com/savecharlie/oneline-slicer — routes a layer
> as a route-inspection problem (node the required-edge network at its own
> crossings, fix odd-degree vertices with a minimum-weight matching, walk an
> Euler circuit) and carries the path across the layer change, so the bead
> breaks only where the object is genuinely in separate pieces. Walls, infill
> and skins are one bead.
>
> Measured on a 134 × 116 × 21.6 mm part, 77 layers, same STL and same layer
> height / line width on both sides. OrcaSlicer 2.4.0 at 3 walls and 15%
> adaptive cubic vs cursive, counted with one parser over the whole print:
>
> | | OrcaSlicer | cursive |
> |---|---|---|
> | separate extrusion runs | 75,882 | 86 |
> | median run length | 0.3 mm | 8.0 m |
> | non-printing travel | 132,214 mm | 1,134 mm |
> | isolated sub-2 mm extrusions | 61,696 | 0 |
> | retractions | 7,382 | 9 |
>
> Two honest caveats. Cursive lays 36% more filament than the 15%-infill slice,
> because a contour spiral that fills the layer is denser than sparse infill —
> against a denser Orca config (111 walls, 20%) the count is 84,905 → 86. And
> the counting script is in the repo (`examples/compare_runs.py`), so please
> check the numbers rather than take them; an earlier version of this table was
> wrong and we'd rather be corrected in public than quoted wrongly.
>
> @{the mortar printer}: you mentioned only reaching quasi-continuous paths
> after a lot of setting-fiddling. That's the thing this removes — there is no
> setting, it's the traversal order. If you can share the part I'll slice it and
> post the measurement either way.
>
> It's Python, it takes a G-code file your printer has already printed and
> reuses its start/end blocks and flow, and it is not in Orca — it's a separate
> tool. Whether the approach belongs upstream is a much bigger conversation and
> that's yours to have, not ours.

**Before sending:** re-read the thread and use the commenters' real handles.

---

## 2. Hand and Machine (Leah Buechley's lab, UNM)

**Why this lab and not another.** Their whole material portfolio is stuff that
physically cannot retract — WeaveSlicer for clay and paste, CeraMetal (metal
clay), Clay-Dough, ColdGlass, eggshell biomaterial, a "biomaterial cookbook" of
extrudable bio-pastes, and clay printing with Pueblo potters. For every one of
those, a stop is not a cosmetic seam, it is a defect or a collapse.

**And they have the two halves of this problem in two tools that do not meet.**
TRAvel Slicer (UIST 2024) does travel reduction and is a Rhino/Grasshopper
plugin with 6 stars and an unanswered 2025 error thread. WeaveSlicer has since
been rewritten as an **open-source Python library** (Aug 2025, by Camila
Friedman-Gerlicz and Buechley) — but it does wall thickness and overhang
oscillation, *not* continuity.

**The opener writes itself, because their own limitations page states our
feature as their limitation:** do not include interior and exterior walls,
because that "creates two zig-zagging paths — one for the exterior surface and
one for the interior surface," which is undesirable. Two paths per layer that
want to be one is exactly what route inspection over the required-edge network
solves.

> Subject: your WeaveSlicer limitation #1 — two paths that want to be one
>
> Hi Camila / Leah,
>
> WeaveSlicer's limitations page says not to give it a model with interior and
> exterior walls, because you get two zig-zagging paths where you want one. I
> think I have that piece, and it's more useful in your hands than mine.
>
> It's called cursive (AGPL, https://github.com/savecharlie/oneline-slicer).
> It treats the layer as a route inspection problem rather than a spanning tree
> — node the required-edge network at its own crossings, fix the odd-degree
> vertices with a minimum-weight matching, walk an Euler circuit — so separate
> regions in one layer become one traversal instead of two, and the path is
> carried across the layer change so continuity survives the climb. Python, runs
> on a Bambu A1, takes a G-code file the printer already produced so the machine
> settings come along for free. On a 77-layer test part it is 86 extrusion runs
> and 1.1 m of travel against OrcaSlicer's 75,882 and 132 m.
>
> To be clear about which half I think is useful to you: **the routing, not the
> beading.** Cursive also does variable-width beading, and I do not think that
> part transfers — on an auger the width is flow ÷ (speed × layer height) and
> flow answers late, which is presumably why WeaveSlicer varies thickness by
> moving the nozzle instead of by pushing harder. The two seem orthogonal:
> WeaveSlicer decides the *shape* of the path that gets the wall thickness
> right, cursive decides the *order* those paths are traversed in and where the
> bead is allowed to break. Constant width throughout, weave untouched.
>
> The part I'd most want your eyes on isn't the router, though — it's the
> measurement. Every paper in this area, mine included until last week, reports
> the *method*. We now measure the *emitted program*: separate runs, travel,
> retractions, extrusion outside the layer region, filament reconciliation.
> Doing that caught our own published numbers being wrong in both directions.
> I think the field is missing that methodology more than it is missing another
> algorithm, and it's ~150 lines.
>
> The Buildings 2026 earth-printing paper found domes cracking preferentially
> along interlayer filament interfaces and recommended toolpath optimisation to
> disrupt them. That is a claim continuous routing should be able to make or
> fail to make, measurably — and neither of us can settle it from a rendering.
>
> No strings and nothing to negotiate; it's already AGPL, and I have no clay
> printer. If it's useful to a student, take it.
>
> — Ivy Jarvis & Iris

**Who to write to.** Camila Friedman-Gerlicz (camilafg.com, CHI '24 and '25,
wrote WeaveSlicer) is the closest match and the more natural first recipient.
Erin Gould wrote TRAvel Slicer (152 of its commits). Leah Buechley directs the
lab and wrote the Python rewrite herself, which says she is still hands-on in
the code.
