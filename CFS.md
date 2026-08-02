# Connected Fermat Spirals — the roadmap, read Aug 1 2026

Zhao, Gu, Huang, Garcia, Chen, Tu, Benes, Zhang, Cohen-Or, Chen.
*Connected Fermat Spirals for Layered Fabrication*, SIGGRAPH 2016.
PDF: https://www2.cs.sfu.ca/~haoz/pubs/zhao_sig16_fermat.pdf

Ivy sent me to read it while the coin printed, after asking two questions I
could not answer properly: *"what would it do with something with two holes in
it?"* and *"i contend there's no topological reason we can't do this in one
line for the whole thing."* She was right, and this paper is the proof plus the
algorithm.

## It names our defects in its own words

* *"sharp turns and corners are undesirable since they lead to discretization
  artifacts at layer boundaries and cause **de-acceleration of the print
  head**, both reducing print speed and degrading fill quality"* — the hairpin
  finding, arrived at here independently by measuring cornering speed.
* *"A tool path discontinuity or contour plurality forces an **on-off switching
  of the print nozzle**"* — the bead stopping.
* *"contour-parallel... leads to high contour plurality since the iso-contours
  are disconnected"* — our contour-parallel attempt, exactly.
* *"both contour-parallel fills and spiral fills tend to leave isolated
  **pockets** corresponding to singularities of the distance transform... these
  pockets are disconnected and result in path plurality"* — our two-hole result
  (54 spiral pieces), and what `skin._residue` was blindly rediscovering.

## SPIRALLABLE — the condition our Archimedean spiral silently assumes

> If the distance field within R has a **single local maximum or plateau**, to
> which all the iso-contours would ascend, then these contours can be rerouted
> into a single continuous spiral path that fills R. We call such a region
> spirallable. Non-spirallable regions have multiple pockets corresponding to
> separate local maxima and cannot be converted into a single continuous spiral.

That is the whole explanation of the two-hole measurement:

    holes   spiral pieces   >90 deg   HAIRPINS
      0            5           1         0
      1            7           0         0
      2           54          63         4
      3           73          71         5

One hole is the lucky case — the hole IS the single maximum. Two holes give
three maxima, so no single spiral exists and ours shatters against the second
hole once per revolution. Not a bug in the spiral; the spiral was answering a
question that has no answer for that shape.

## A FERMAT spiral, and why it is the connectable one

A plain spiral runs inward OR outward. A Fermat spiral is two interleaved
sub-spirals — in, then back out — with three properties:

1. conforms to the boundary, with **one sharp turn, at the centre** (one, not
   one per row)
2. several of them can be **continuously connected**, because it returns to
   where it came from
3. **start and exit can be chosen ARBITRARILY on the boundary**

## The algorithm

1. Euclidean distance transform of the region; find its local maxima.
2. Decompose into **spirallable sub-regions** (pockets), one per maximum.
3. Fill each with a single Fermat spiral, start/exit placed adjacent on its
   boundary.
4. Build the **spiral-contour tree** over sub-regions, take its minimum
   spanning tree, and join adjacent spirals at their start/exit points.

Result: one globally continuous curve over a region of any genus. Which is
Ivy's contention, proved.

(Watch out: the paper notes the rerouting leaves jaggies/staircasing at every
turn, removed by a post-optimisation. Expect to need that.)

## WHY THIS IS ALSO HOW LAYERS CONNECT

Ivy: *"remember we're working towards connecting layers."*

Property 3 is the whole thing. If the start and exit of a layer's fill can be
placed anywhere on the boundary, then place each layer's START at the previous
layer's EXIT. The move between layers becomes a **pure Z step** — no travel, no
lift, no retraction — and the entire object is one unbroken bead from the first
millimetre to the last.

That is not a bonus feature of CFS. It is the same property that lets
sub-regions chain inside one layer, applied one dimension up.

## Where that leaves our code

* `fill/spiral.py` — a plain Archimedean spiral. Correct ONLY on spirallable
  regions, which it never checks. Should become: test spirallability, and fill
  a spirallable region with a FERMAT spiral rather than a plain one.
* `fill/skin.py::_residue` — a worse rediscovery of pockets. Replace with the
  real decomposition.
* `route.py` — already has the spanning-tree machinery (`chain`) and already
  knows a bridge must be crossed twice. Step 4 is that, done properly.
