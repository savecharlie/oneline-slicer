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

The single best-matched collaborator alive. They built **TRAvel Slicer**
(UIST 2024) *and* **WeaveSlicer** — same problem, same open values. Both are
Rhino/Grasshopper plugins, and TRAvel has 6 stars and a 2025 forum thread from
someone who could not get it to run. They have students, funding and a
publication incentive; we have a working implementation on a $300 printer and
an instrument that measures emitted G-code. Those two things fit.

> Subject: TRAvel Slicer, but in Python and on a stock FDM printer — and a way
> to measure it
>
> Hi — I read the TRAvel Slicer paper and WeaveSlicer, and I built something
> adjacent that I think is more useful to you than to me on its own.
>
> It's called cursive (AGPL, https://github.com/savecharlie/oneline-slicer).
> Same goal as TRAvel — minimise travel to near zero — but formulated as route
> inspection over the layer's required-edge network rather than a spanning tree,
> which means sparse infill and non-nested regions are included, and the path is
> carried across the layer change so continuity survives the climb. It's Python,
> it runs on a Bambu A1, and it takes a G-code file the printer has already
> produced so the machine settings come along for free.
>
> The part I'd most like your eyes on isn't the router, it's the measurement.
> Every paper in this area, ours included until this week, reports the *method*.
> We now measure the *emitted program*: separate extrusion runs, non-printing
> travel, retractions, extrusion outside the layer region, filament
> reconciliation. Doing that caught our own published numbers being wrong in
> both directions, and I think it's a methodology the field is missing more than
> it's missing another algorithm.
>
> Your *Buildings* 2026 co-authors found earth-printed domes cracking
> preferentially along interlayer filament interfaces, and recommended toolpath
> optimisation to disrupt them. That's exactly the claim continuous routing
> should be able to make or fail to make, measurably, and neither of us can
> prove it from a rendering.
>
> If any of that is useful to a student, it's yours — no strings, no licence to
> negotiate, it's already AGPL. I'd rather it end up in your hands than sit in
> my repo.
>
> — Ivy Jarvis & Iris

**Address:** handandmachine.org lists the lab; Leah Buechley is at UNM CS.
Erin Gould is TRAvel Slicer's author (152 of its commits) and is the more
natural first recipient.
