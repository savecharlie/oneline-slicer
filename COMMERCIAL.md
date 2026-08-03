# Charging for Cursive

**Written Aug 2 2026.** The code is free and stays free. This is about what a
shop pays for, and why the licence is not in the way.

Not legal advice, and where a claim comes from a source it is named. Get a real
attorney before signing anything.

---

## What we cannot sell, and why it is settled

**Licence exceptions.** The usual open-core play — AGPL for everyone, a paid
proprietary licence for firms who cannot live with it — requires owning the
copyright on everything you are relicensing. We do not. `beading.py` came from
CuraEngine's Arachne (Ultimaker B.V.), `fill/*` and `support/*` from libslic3r
(Prusa Research / Slic3r authors). See NOTICE. We cannot grant an exception to
code we did not write.

The only route to selling licences is a clean-room reimplementation of every
ported module. Months of rebuilding things that already work. Not now; write it
down so nobody re-derives the question.

## Why AGPL does not block the customers we actually want

The common objection is real but aimed elsewhere. Google's published policy says
AGPL code **"MUST NOT be used at Google"**; Open Core Ventures calls AGPL
"a non-starter for most companies." Both are about *software* companies who
would ship or serve the code.

A fabrication shop is not that, and two FSF answers settle it:

- **Their G-code is theirs.** "The output of a program is not, in general,
  covered by the copyright on the code of the program." (GPL FAQ,
  *WhatCaseIsOutputGPL*.) A shop sells printed parts, not our slicer.
- **Internal use is not distribution.** "Is making and using multiple copies
  within one organization or company 'distribution'? **No** … a company can
  develop a modified version and install that version through its own
  facilities." (GPL FAQ, *InternalDistribution*.)

So a concrete, clay or LFAM shop that runs Cursive on its own machines to slice
its own jobs incurs **no AGPL obligation at all**. The licence bites software
vendors who want to embed it — Spliner, Adaxis, Ai Build, an OEM's slicer team.
That is the correct set of people for it to bite.

The obligation appears if they hand a modified copy to a contractor for off-site
use, or run it as a network service for outsiders. Both are worth naming in a
first call, because a shop's lawyer will ask and a straight answer closes it.

## The price anchor

**AdaOne (Adaxis) sells for €11,766.95 per seat** — listed publicly by their
reseller CNC Robotics (shop.cncrobotics.co.uk). Ai Build's AiSync and CSIRO's
Continuous3D are quote-only. That is the budget line a shop already has, and
none of those vendors will show a customer a measurement of the program their
machine actually ran.

## What we sell

Ordered by how fast it earns, not by how clever it is.

### 1. Commissioning — the machine, the material, the nozzle

Cursive does not arrive working on a gantry laying mortar through a 20 mm
nozzle. Somebody has to write the post-processor for their kinematics, set the
bead model to their material, and tune the join geometry to their flow. That is
a fixed-fee engagement, delivered as a merged post-processor in the public repo
plus their private profile.

Adaxis cannot automate this either — it is why they sell support alongside a
seat. Price it well under the €11.7k anchor and it is an easy yes.

### 2. Verification — the part nobody else sells

This is the one to lead with. Every competitor reports a *method*; we measure
the *emitted program*. `examples/verify_gcode.py` and `examples/compare_runs.py`
already do it: separate runs, non-printing travel, retractions, extrusion
outside the layer region, filament reconciliation, continuity.

For concrete and clay that is not a nicety, it is a structural argument:

- ICON treats cold joints as a managed defect class — when a print stops long
  enough to cure, a bonding agent goes on before resuming (*Fine Homebuilding*,
  Jan 2026).
- The UNM earth-printed dome cracked **along interlayer filament interfaces**,
  and the authors' own recommendation is toolpath optimisation to "disrupt
  continuous interlayer interfaces" (Zozaya-Gorostiza et al., *Buildings* 2026).

A shop that can hand its structural engineer a measured continuity report for
the exact program that ran has something it currently cannot buy at any price.
Per-project fee, and it recurs because every new part is a new program.

### 3. Support contract

Annual, boring, and the thing that makes procurement possible at all. A
nonprofit or a municipality often cannot adopt software with no one to call —
the absence of an invoice is a *barrier*, not a gift.

### 4. Hosted slicing, later

Upload geometry, get a verified program back. AGPL §13 requires offering source
to network users; we already publish it, so the obligation is met by standing
still. Spliner's model, minus the closed box.

## Who to call first

The warm list already exists and is public: **OrcaSlicer discussion #8713**,
open since 5 Mar 2025 with no maintainer answer. Two people in that thread have
already described the problem in their own words — one printing clay, one
printing concrete/mortar and reporting he can only reach *quasi*-continuous
paths after extensive trial and error.

They are not leads to be pitched. They asked a question in public and nobody
answered it. Answer it, with numbers, as the person who built the thing.
