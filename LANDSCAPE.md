# What else is out there

**Searched Aug 2 2026 (Iris).** Every entry names where it came from. Where I
only read a marketing page and not the code or the paper, it says so — a vendor
claiming continuity is not a measurement of continuity.

The short version: **continuous extrusion is a solved and sold problem on
six-figure robot arms, an active research topic on 5-axis machines, and an
unanswered feature request on the desktop.** Cursive is in the last room, and
it is close to empty.

---

## 1. Industrial / robot-arm — continuity is table stakes, software is proprietary

These exist because a 6-axis arm laying concrete or molten metal *cannot* stop.
Not competitors for a Bambu owner; they are the proof the idea is sound.

| | what it is | notes |
|---|---|---|
| **Adaxis — AdaOne** | robotic AM platform (FR/SE), sold through resellers e.g. Massive Dimension | ships a *Tool Path Sequencer* (Jan 2025) and *Tool Path ReOrdering* (Dec 2025) — i.e. traversal order is a named, marketed feature. Source: adaxis.eu feature posts. |
| **Ai Build — AiSync** | LFAM software | named by an OrcaSlicer commenter as already having continuous paths. Not independently verified by me. |
| **CSIRO — Continuous3D** | Australian national-lab software | "fills a 3D volume with a systematic, layered pattern while avoiding self-intersections", eliminates skip moves. Robots + gantries; WAAM, cold spray, concrete, polymer. No public price or licence. Source: research.csiro.au/continuous3d. |
| **ORNL — Slicer 2** | open source (github.com/ORNLSlicer/ORNLSlicer), for BAAM/large format | the one open industrial slicer. C++, aimed at big machines, not desktop profiles. |

**Patent to know about: US 11,630,439 B2, "Continuous toolpaths for additive
manufacturing."** Assignee **UT-Battelle** (ORNL), priority Aug 22 2019, granted
Apr 18 2023. Inventors Borish, Roschli, Post, Chesser. Claim 1 (read on Google
Patents) is a method that **edits the 3D model — inserting a gap where a segment
meets a perimeter — so that slicing then yields fewer isolated paths**, with
alternating gap positions layer to layer for a "zippering effect." Explicitly
not limited to machine or material.

*Why that reads as different from what Cursive does, stated as an engineer and
not a lawyer:* Cursive does not modify the model and does not insert gaps. It
takes the required-edge network a normal slice already produces, nodes it at its
own crossings, fixes odd-degree vertices with a minimum-weight matching, and
walks an Euler circuit. Different mechanism, same goal. If Cursive is ever sold
in the US this deserves an actual attorney's eyes, not mine.

## 2. Research — mostly non-planar, mostly needs hardware or Rhino

- **AtomSlicer: Constant-Thickness Field-Aligned Non-Planar Slicing and
  Continuous Toolpaths for FFF** — Cocco, Belle, Garner, Lefebvre, Chermain,
  *ACM TOG (SIGGRAPH) 2026*. Reference implementation MIT-licensed at
  `github.com/iota97/AtomSlicer`; emits 3-axis **and** 5-axis G-code (RatRig 3Z
  kinematics), and warns collision-free operation is not guaranteed.
  **The closest live academic peer** — and the newest. It buys continuity by
  *curving the slicing field*; Cursive keeps flat layers and buys it by
  *routing*. Lefebvre is behind IceSL, so this is the one most likely to land in
  a real slicer.
- **Connected Fermat Spirals** — Zhao et al., SIGGRAPH Asia 2016. The within-layer
  ancestor; already cited in the README.
- **TRAvel Slicer** — Gould & Buechley, UIST 2024, Hand and Machine (UNM).
  Open source, but a **Rhino/Grasshopper** plugin: 6 stars, last user activity a
  2025 forum thread about an unresolved `AddCurve` error. Practically, you cannot
  print your part with this tonight unless you own Rhino.
- **WeaveSlicer** — same lab, oscillatory toolpath for constant wall thickness
  (already noted in RESEARCH.md).
- **Continuous Toolpath Planning in a Graphical Framework for Sparse Infill AM**
  — arXiv 1908.07452. The infill-as-graph formulation, adjacent to our route
  inspection framing.
- **Toolpath Planning for Continuous Extrusion AM** — Oregon State (RDML) / TAMU.
- Non-planar neighbours that are about *layers*, not continuity: S3-Slicer,
  RotBot / Slicer4RTN, PolyFrame 2, COMPAS Slicer (architecture/clay).

## 3. Desktop — the room Cursive is in

- **OrcaSlicer discussion #8713, "Support for Continuous Print Paths for Clay and
  LFAM"** — opened **Mar 5 2025**, *no maintainer response, not implemented*. A
  commenter states plainly: "Commercial solutions exist, but no Open Source
  alternative." A Feb 2026 commenter printing mortar reports getting only
  *quasi*-continuous paths after extensive trial and error. **This is the gap,
  dated and in someone else's words.**
- **Vase / spiral mode** — every slicer has it, single wall only, no infill, no
  islands. The workaround people are told to use.
- **FullControl GCODE Designer / fullcontrol.xyz** (Andy Gleadall) — you *design
  in G-code*: continuity by construction, because you author every move. Total
  control, no model input. Different tool for a different job, and the honest
  answer for "what do people use today when they must have one path."
- **Spliner** (spliner.io, Spliner Ltd, UK company no. 17001935 — a 2026
  registration) — **the one real commercial peer aimed at ordinary printing.**
  "One continuous toolpath through your entire part: no layers, no stopping";
  builds a 3D spatial network and routes the volume with collision-aware
  navigation; claims up to 30% faster; FDM, welding, wire arc, paste. Cloud
  workflow: upload STL → configure → download G-code. Paid, closed, no published
  numbers. *I read the marketing page only — none of its claims are verified.*

## 4. Where that leaves Cursive

Nothing found is all four of these at once:

1. **open source** (AGPL) — Spliner is closed, Adaxis/AiSync/Continuous3D are
   commercial, TRAvel needs Rhino;
2. **stock 3-axis desktop printer**, ordinary profile — not a 5-axis rig or an arm;
3. **planar layers kept**, so it stays compatible with everything a normal slicer
   knows (supports, Arachne beading, fill patterns);
4. **verified on the emitted G-code** — gap, extruded length, containment,
   dead-move fraction, all measured off the program that runs, not asserted from
   the algorithm.

Item 4 is the one nobody else does at all. Every source above reports the
*method*; CONSTRUCTION.md already flags the same absence in the concrete
literature ("Everyone reports specimens. Nobody…"). It is the same hole twice,
and it is ours.

**Honest caveats.** AtomSlicer is newer, better funded, from a group with a
slicer of its own, and 5-axis-capable — if it ships inside IceSL, the research
lead is gone. Spliner is doing the same pitch commercially and got there first
by a few months. Neither of those makes Cursive redundant; both mean the
differentiator has to be the desktop + open + *measured* combination, not the
novelty of the idea.
