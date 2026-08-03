# Raw research notes — eco 3D printed homes (Aug 2 2026, Iris)
Working notes feeding CONSTRUCTION.md. Every claim carries its source.

## SOURCE A — Fine Homebuilding, "Printed Houses Are Here", 2026-01-12 (ICON, Austin Mueller, 12 homes)
- Gantry printer (Vulcan) on rails, robotic arm, survey monuments for alignment. Two crew per printer.
- Proprietary dry mix bagged, hopper, mixed on site in a trailer.
- Wall = TWO parallel beads ~2.5 in thick separated by a 7 in cavity. Cavity later injected with
  open-cell foam → R-20 to R-22. Steel cable extruded INSIDE each bead ("flexible rebar").
- Crew inserts steel ties between the two beads on an engineered schedule; cuts electrical boxes
  with a putty knife while green; grouted columns w/ full-length rebar at point loads; threaded
  rods cast in for the 2nd-floor ledger. Printed openings get a steel lintel.
- 12.5 ft max wall height → second floors are STICK FRAMED. All trades but the print are local subs.
- **COLD JOINTS ARE A KNOWN, MANAGED DEFECT CLASS.** Quote: "Because the beads of concrete have
  not yet cured when the printer comes back around with the next bead, the concrete bonds, though
  each new concrete mix is tested to make sure it is bonding adequately. When printing has to stop
  for long enough that the concrete does cure, a bonding agent is applied before printing resumes."
- **"The printer's actually happiest on a curve. Ninety-degree turns slow it down."**
  — Bungane Mehlomakulu, ICON senior director of building & construction science.
- Needs >40 °F to cure. ICC-ES AC509 is the code path; freeze-thaw testing ongoing.
- ECO NUMBERS (the honest ones):
  - ICON "Carbon X" mix claims **24% embodied-carbon reduction**, 2500–3500 psi.
  - MIT Concrete Sustainability Hub study, printed vs stick-framed 2000 sq ft, 75-yr horizon:
    **embodied carbon SIMILAR; operational 2–9% lower; life-cycle edge only 2–6%.**
  - RMI: cement ≈ **8% of global GHG**. Chris Magwood: "essentially a one-to-one reduction in
    embodied carbon for every cubic yard of concrete designed out of a building."
  - SCMs (fly ash, slag, silica fume, metakaolin, ground glass pozzolan) = 5–40% GWP cut.
  - **THE STING:** Magwood is skeptical of printing specifically "due to the fact that 3D printing
    requires mixes with very small aggregate to be able to pass through the printer without
    clogging." Printing constrains the exact lever that decarbonizes concrete.
  - Insulation is polyurethane foam — high embodied carbon. ICON: "We don't want to be using this
    type of insulation forever."

## SOURCE B — Arup / Lib Work, "Lib Earth House Model B", Kumamoto, Japan (2025)
- Soil + nature-based binders (earth and lime), printed with Crane WASP. ~100 m². Building permit
  granted — model B is permitted, model A (2024) was the cylindrical prototype.
- **3 m printed wall height** was the headline achievement, via strength testing + material optimisation.
- STRUCTURAL HONESTY: the printed soil walls are **self-supporting only**; a conventional
  **timber frame carries the roof**. Hybrid, not monolithic earth.
- Arup delivered: the soil-based material, **the printing path for the walls**, and the timber
  frame structural design.

## SOURCE C — Zozaya-Gorostiza / UNM et al., "3D Printing of Earth-Based Mixtures: Linking Material
Design, Printability, and Structural Performance", *Buildings* 16(6):1261, MDPI, 2026-03-23
(local soil, Belén, New Mexico; gantry printer at UNM Dana C. Wood Materials & Structures Lab)
- Confirms the cement critique from the other side: "3D-printed concrete often requires a **higher
  concentration of cement** to ensure printability and extrudability, which further exacerbates its
  environmental footprint."
- SOIL SELECTION: local soil = clay loam, **61.4% clay/silt**. Clay mineralogy matters (XRD found
  montmorillonite, kaolinite, illite, quartz; NM adobe soils run ~50% expandable / 50% non-expandable
  and the expandable fraction raises compressive strength).
  **Field test = a SHAKE JAR TEST** — soil and water in a jar, let it settle, read the bands. It
  agreed with the lab wet-sieve to within a point. You can grade a site's soil with a jar.
- THE CORE TRADE: raw local soil has too much clay. Clay = strength + bonding, but also shrinkage.
  So you cut it with sand and you pay in strength.
  - Set 1 (soil + concrete sand, max agg 4.75 mm): as sand went up S100→S25, 7-day linear shrinkage
    fell **12.33% → 1.12%**, but compressive strength fell **51.2%**. 2:1 soil:sand = good baseline.
  - Set 2 (finer sand, max agg 1.18 mm, + rice hull fiber 0.5–2.0% by weight, 8–10 mm long — an
    agricultural waste product): winner **S67-F2.0 = 66.5% soil / 32.5% sand / 2.0% rice hull**.
    Linear shrinkage **3.48%** (72% better than set 1), **663 psi compressive**, **189 psi flexural**
    — vs the NM Earthen Building Code minimum of **300 psi**. Held **24 printed layers** without
    deformation. No harmful chemicals, no cement stabiliser.
- PRINTER / PARAMETERS: 2×2×2 m gantry, 3 DOF, auger extruder, **20 mm nozzle**, layer height 10 mm,
  extrusion 0.15 rounds/s, print speed **15 mm/s** (swept 10–35 mm/s to find the speed whose bead
  width matched the 20 mm design width). **Nozzle diameter sets max aggregate size** — that is why
  the sand gets sieved down; same clogging constraint as the concrete guys.
- The two acceptance tests are named and standard: **extrudability** (continuous flow, no clogging or
  cracking, dimensionally accurate) and **buildability** (max layers before collapse/deformation).
- 610 mm hemispherical dome, printed without formwork using an **OSCILLATORY TOOLPATH ("WeaveSlicer")
  to hold constant wall thickness** — i.e. someone else has already met the constant-wall-width
  problem this repo is built around, and answered it with a weave.
- DRYING IS THE WHOLE GAME. Dome covered in plastic to slow moisture loss. Meridional shrinkage
  1.5% at 3 days → **8.8% at 33 days**. Base circumference restrained → hoop tension → cracks:
  day 7 first crack, day 10 second, widths **4.37 mm and 11.74 mm** by day 13. Lab RH 16±2%.
- **THE LINE THAT MATTERS FOR CURSIVE:** the day-10 crack "advanced preferentially along
  **interlayer filament interfaces**", and their own recommendation is "optimization of the printing
  path to vary filament orientations and **disrupt continuous interlayer interfaces** can reduce
  preferential crack propagation and enhance interlayer load transfer."
  → The print interface is a named, measured crack plane. Toolpath is their proposed fix.

## SOURCE D — Friedman-Gerlicz, Buechley et al., Hand and Machine Lab, UNM — **WeaveSlicer**
(CHI 2024, "Expanding the Range of Printable Geometries in Clay", DOI 10.1145/3613904.3642622;
open-source Python + Grasshopper/Rhino, handandmachine.org)
- An **oscillating toolpath whose amplitude varies with the local overhang angle**, which holds a
  *specified wall thickness* and lets clay print overhangs that a normal slicer would collapse.
- This is the nearest neighbour to Cursive that exists. It is NOT the same claim — it solves
  overhang + constant thickness with a weave; Cursive solves seams + continuity through arbitrary
  genus. Complementary. But it is prior art in the same room, from the same lab that then used it
  to print the New Mexico earth dome (Source C), so the two lines are already joined.

## SOURCE E — Sinka, Spurina, Korjakins, Bajare (Riga Technical University, 3D Concrete Printing Lab),
"Hempcrete — CO2 Neutral Wall Solutions for 3D Printing", *Environmental and Climate Technologies*
26(1):742–753, 2022, open access, DOI 10.2478/rtuect-2022-0057
- **THE STRONGEST ECO NUMBER FOUND.** Printed hempcrete walls 400–640 mm thick **STORE 1.21 to
  16.7 kg CO2 eq per m² of wall** — carbon negative — "in contrast to the walls of traditionally
  used materials, which emit up to **147 kg of CO2 eq. per m²**." Hemp sequesters as it grows and
  the lime binder re-absorbs CO2 as it carbonates.
- ARCHITECTURE IS THE SAME AS ICON'S, WITH A BETTER FILL: print a **high-density shell**
  (660 kg/m³, two 60 mm layers) and fill the middle with **low-density insulating hempcrete**
  (220 kg/m³, λ = 0.062 W/(m·K)), 280–520 mm of it. Printed hempcrete alone at 660 kg/m³ has
  λ = 0.133 W/(m·K) — not insulating enough on its own. This is the direct answer to ICON's stated
  polyurethane-foam problem: the cavity fill can be bio-based.
- The printed shell's carbon cost is FIXED at 13.61 kg CO2 eq/m² regardless of wall thickness, and
  **the lime binder is ~81% of it**. So thicker walls are strictly better: more sequestering fill,
  same shell cost. Binder dominates GWP, exactly as in cast hempcrete.
- PRINT PARAMETERS: 38 mm round nozzle → **60 mm wide** bead; ~33 mm/s; **layer height varied 20 →
  10 mm to keep the built thickness constant as lower layers deform under load.** (Variable Z as
  compensation, where this repo uses variable W.)
- **⚠️ COUNTER-EVIDENCE TO THE "NEVER STOP" THESIS.** Buildability: a 10-layer sample at constant
  20 mm collapses — it had settled ~10%. With variable layer height, **15 layers / 200 mm total is
  the limit, and then printing MUST PAUSE ~30 min for green strength** before continuing; "without
  this interruption, the printing of higher layers results in [collapse]". So for hempcrete a
  continuous helix is materially forbidden: the stop is not a slicer artefact, it is a rheology
  requirement. Any continuity pitch has to survive this.
- Printed samples are **31% weaker in compression and 67% weaker in flexure than cast** samples —
  blamed on the outer carbonation crust and on sawing the specimens. Lime carbonates from the
  outside in: outer crust firm, core still loose with unset binder.
- Lime binder = 594 g CO2 per kg Ca(OH)2. Hemp shive fill alone = −55.9 kg CO2 eq.

## SOURCE F — Dörrie, David, Freund, Lowke, Dröder, Kloft (TU Braunschweig, DFG TRR277 "Additive
Manufacturing in Construction"), "Surface Processing of Shotcrete 3D Printed Concrete Elements Using
a Rotating Trowel Disc — Influence of Timing on Resulting Surface Quality", 4th RILEM Int. Conf. on
Concrete and Digital Fabrication, 2024, pp. 397–404, Springer
- Robotic **rotating trowel disc** finishing a shotcrete-printed (SC3DP) wall segment.
- Variable studied: **waiting time after printing — 10, 45, 90 min.** Yield stress tracked by
  penetration test; roughness by mean profile depth / estimated texture depth.
- **RESULT: LATER IS SMOOTHER. "delayed processing of the surface up to 90 min after material
  application results in a smoother surface than early processing."** The process window is wide
  because build-up is slower at the strand edges than at the centre.
- ⚠️ **This contradicts the brief's mechanism 1 as written.** A shoe trailing the nozzle trowels at
  t≈0, the worst end of the measured window. Troweling wants structural build-up to shear against.
  One-pass and well-finished are in tension; the field is moving to *timed* post-processing.

## SOURCE G — Behrokh Khoshnevis (USC), "Automated construction by contour crafting — related
robotics and information technologies", *Automation in Construction* 13 (2004) 5–19 (+ ISARC 2002,
SFF 1999). **CONTOUR CRAFTING = THE BRIEF'S MECHANISM 1, PATENTED IN 2003.**
- "The key feature of CC is the use of **two trowels**, which in effect act as two solid planar
  surfaces, to create surfaces on the object being fabricated that are exceptionally smooth."
- "the extrusion nozzle has a **top and a side trowel**. As the material is extruded, the traversal
  of the trowels creates smooth outer and top surfaces on the layer. The side trowel **can be
  deflected to create non-orthogonal surfaces**."
- Shell-and-fill is his too: "Various materials for outside surfaces and as **fillers between
  surfaces** may be used", nozzle, rebar feeder and filler feeder on one gantry, "in one setup".
- 🔑 **THE ECO ARGUMENT NOBODY IS MAKING.** "The quality of surface finish in CC is controlled by the
  trowel surface and is **independent of the size of the nozzle orifice. Consequently, various
  additives such as sand, gravel, reinforcement fiber and other applicable materials available
  locally may be mixed and extruded** through the CC nozzle... the surface quality in CC is such
  that **no further surface preparation would be needed**."
  → Magwood's objection (Source A) is that printing needs *very fine aggregate* to avoid clogging,
  which blocks the SCM/coarse-aggregate levers that actually decarbonise concrete. Fine aggregate is
  demanded by *small nozzles chosen for surface resolution*. A trowel **breaks that link**: it lets
  you run a big orifice with coarse, local, low-carbon aggregate and still get a paint-ready face.
  Troweling is not only a finish strategy — it is a decarbonisation strategy.
- Note the date. This is 2003–2004 prior art. Mechanism 1 is not a new idea to sell; it is the
  founding architecture of the field, and the honest pitch has to be about what CC does NOT solve.

## SOURCE H — Chaofeng Wang et al. (University of Florida), **"Linear helical printing: A novel
approach to 3D printing concrete structures with enhanced integrity"**, *Engineering Structures*,
2025, DOI S0141029625006108. Patent/disclosure MP26062 published by UF Innovate **2026-07-08**.
**THIS IS THE BRIEF'S MECHANISM 2, ALREADY BUILT, MEASURED AND CLAIMED.**
- "conventional 3D concrete printing methods rely on discrete, planar layer-by-layer deposition,
  which introduces **weak interfaces between layers** and limits overall mechanical performance."
  So the field states the cold-joint problem in its own words, as motivation.
- The method: nozzle follows a **continuous spiral trajectory while ascending continuously**;
  overlapping filaments **interpenetrate and mechanically interlock**; result is monolithic with no
  planar failure plane.
- 🔑 **HOW THEY HANDLE THE Z RAMP — the exact question the brief asked:** "Extrusion and movement
  speeds are held **constant** while the nozzle ascends continuously, so the **helix pitch matches
  the layer height without any need to adjust the extrusion rate** — a simplicity that allows the
  process to be implemented directly on the construction site." No pumping trickery required.
- MEASURED (modified four-point bending, hollow beams):
  - rectangular section: **238.0 N·m helical vs 190.6 N·m conventional** (+24.9%)
  - round section: **173.7 N·m vs 123.7 N·m** (+40.4%)
  - The UF summary also claims flexural strength improved "**by up to 97.3%**". ⚠️ I could not
    reconcile 97.3% with the two moment pairs above — it is presumably a different specimen or
    metric in the paper body, which I have NOT read (Elsevier CAPTCHA). Quote the 25%/40% moments
    as measured; treat 97.3% as an unverified headline until the paper is obtained.
  - Abaqus FEA confirmed the advantage "across all tested interface conditions".
- CONSEQUENCE FOR THE PITCH: helical continuity is **not** standard practice — it is a 2025 research
  result with a 2026 university patent filing. It is also a *stronger* claim than "no seams": the
  win is **interlocking**, filaments interpenetrating across the would-be interface. Cursive's
  contribution cannot be "print continuously"; that is taken. It has to be the part LHP does not
  address — arbitrary genus, openings, and one stroke over a whole non-trivial floor plan.

## SOURCE I — SuperAdobe / Hyperadobe (CalEarth, Nader Khalili; The Mud Home practitioner guide)
ANSWERS IVY'S "could you 3D print with a plastic liner and sand?"
- CalEarth's own materials list: "**Synthetic, low UV (ultra-violet) resistant degradable sand bags**"
  — the tube is DESIGNED to degrade. It is temporary formwork, not a skin. So "what tube material
  survives UV" is the wrong question; nobody wants it to.
- Fill is **moistened clayey EARTH, not sand** — the clay is the binder. Sand in a tube is held only
  by the tube.
- **Barbed wire between every course**, "to act as both mortar and reinforcement": coils give
  vertical compression strength, the wire gives horizontal tension. The wire exists *because the
  closed plastic tube is a slip plane* — smooth PP on smooth PP does not bond.
- **Hyperadobe** (Fernando Pacheco, Brazil) replaces the closed tube with open **raschel mesh** for
  exactly this reason: soil grips soil through the weave, plaster sticks, and it breathes so the
  wall dries and cures. Trade-off — "the mesh tubes are doing far less work in terms of holding the
  structure together, so you need to make sure you're properly wetting your clayey soil and tamping
  it solid."
- **IT IS NOT A SMOOTHNESS PLAY.** "to make a structure permanent, the builder must plaster over the
  sandbag structure." Khalili's own finish is 85% earth / 15% cement plaster plus "reptile", a
  veneer of grapefruit-sized balls whose gaps give stress somewhere to go so it doesn't crack. The
  finish is a second pass, by design.
- Credentials, so nobody dismisses it: passed California earthquake code tests (Hesperia / ICBO),
  survived M7.6 in Nepal, Aga Khan Award for Architecture 2004, published by NASA, UN endorsed.
  Corbelled domes to 22 ft diameter with a compass tool. Base isolation + post-tensioning.

## SOURCE J — Mario Cucinella Architects + WASP, **TECLA** ("Technology and Clay"), Massa Lombarda,
Italy, 2021 — the flagship raw-earth printed house. "0-km green housing."
- The wall is a printed **infill of two layers with independent sinusoidal wave forms**, and the
  toolpath is tuned per climate against three quantities:
  **ventilation** (outer layer), **thermal insulation** (inner cavities filled with **rice husks**,
  an industrial by-product), and **thermal mass** (thickness of the earthen "ribbing").
- Humid climate → widely spaced ribs, thick ventilating layer. Cold climate → insulation dominates,
  ventilation limited.
- 🔑 THE IDEA WORTH STEALING: at building scale **the toolpath is not how you make the shape, it is
  the building physics**. The infill pattern *is* the insulation, the ventilation and the thermal
  mass strategy. A slicer that owns the path owns the wall's performance, not just its geometry.
- Rice husks appear here AND as rice hull fibre in the New Mexico mix (Source C) — agricultural
  waste is doing real work in two independent earth-printing programmes.
