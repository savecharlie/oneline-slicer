"""How many beads, how wide, and where across the wall.

Ported from OrcaSlicer, src/libslic3r/Arachne/BeadingStrategy/
{BeadingStrategy,DistributedBeadingStrategy}.cpp, with the two threshold
formulas from WallToolPaths.cpp (AGPL-3.0; the Arachne files carry Ultimaker's
own AGPL notice -- see NOTICE).

**This file was claimed as done in Phase 0 and was never actually committed.**
PORT.md and NOTICE both asserted it existed and that it had been "verified:
zero void at every thickness tested". Neither was true -- no commit in the
repository ever added it. Written for real on Jul 31 when `arachne/skeleton.py`
went to import it and found nothing. The lesson is the one this project keeps
re-learning: a claim in a document is not a deliverable, and the only thing
that makes it one is a test that runs.

The problem it solves: a wall of arbitrary thickness has to be covered by a
whole number of beads. Two beads of 0.45 cover 0.9 exactly; a 1.1 mm wall
covers with two beads of 0.55, or three of 0.367, and the choice matters --
pick wrong and you leave a void down the centreline or you over-extrude.

Three decisions, each with its own formula:

* **how many beads** (`optimal_bead_count`). Fit as many optimal-width lines as
  go in, then add one more if the remainder is at least a threshold. The
  threshold DIFFERS for odd and even counts, and that asymmetry is the point:
  going from an even count to odd means *splitting a middle wall in two*, while
  even means *adding a new middle between the innermost pair*. Those are not
  equally cheap, so they get different thresholds.
* **how wide each bead** (`compute`). Not equal widths. The slack is
  distributed with a quadratic weight peaking at the middle bead, so the
  outermost walls stay closest to the optimal width -- they are the ones you
  see and the ones that determine dimensional accuracy. The innermost absorb
  the error.
* **where each bead goes** (`toolpath_locations`), accumulated from the outside
  in, each at half its own width past the previous bead's edge.
"""
import numpy as np


class Beading:
    """One wall's answer: widths, centre positions, and any leftover."""

    __slots__ = ("total_thickness", "bead_widths", "toolpath_locations",
                 "left_over")

    def __init__(self, thickness):
        self.total_thickness = float(thickness)
        self.bead_widths = []
        self.toolpath_locations = []
        self.left_over = 0.0

    def covered(self):
        return float(sum(self.bead_widths))

    def void(self):
        """Thickness not covered by any bead. Should be zero for count >= 1."""
        return self.total_thickness - self.covered()

    def __repr__(self):
        w = ", ".join(f"{x:.3f}" for x in self.bead_widths)
        return (f"<Beading t={self.total_thickness:.3f} "
                f"widths=[{w}] left_over={self.left_over:.3f}>")


class BeadingStrategy:
    """`DistributedBeadingStrategy`."""

    def __init__(self, optimal_width=0.45, min_bead_width=None,
                 outer_width=None, distribution_radius=2,
                 transitioning_angle=np.radians(50.0),
                 default_transition_length=0.4):
        self.optimal_width = float(optimal_width)
        outer = float(outer_width or optimal_width)
        mbw = float(min_bead_width if min_bead_width is not None
                    else 0.85 * optimal_width)
        # WallToolPaths.cpp:521-522, verbatim including the clamps
        self.split_threshold = min(max(2.0 * mbw / outer - 1.0, 0.01), 0.99)
        self.add_threshold = min(max(mbw / optimal_width, 0.01), 0.99)
        self.transitioning_angle = float(transitioning_angle)
        self.default_transition_length = float(default_transition_length)
        r = max(int(distribution_radius), 1)
        self.inv_radius_sq = 1.0 / ((r - 1) ** 2) if r >= 2 else 1.0

    # -- thickness <-> bead count -----------------------------------------

    def optimal_thickness(self, bead_count):
        return self.optimal_width * bead_count

    def transition_thickness(self, lower_bead_count):
        """Thickness at which `lower_bead_count` becomes `+1`."""
        lo = self.optimal_thickness(lower_bead_count)
        hi = self.optimal_thickness(lower_bead_count + 1)
        thr = (self.split_threshold if lower_bead_count % 2 == 1
               else self.add_threshold)
        return lo + thr * (hi - lo)

    def transitioning_length(self, lower_bead_count):
        """How far a bead-count change is spread along the wall.

        `BeadingStrategy::getTransitioningLength`. Zero beads is special-cased
        to a hair (0.01 mm) -- there is nothing to grow out of, so the change
        is effectively instant.
        """
        if lower_bead_count == 0:
            return 0.01
        return self.default_transition_length

    def transition_anchor_pos(self, lower_bead_count):
        """Where in the transition the midpoint sits, as a fraction.

        `BeadingStrategy::getTransitionAnchorPos`. NOT 0.5. The transition
        thickness does not sit halfway between the two optimal thicknesses --
        it sits at the odd/even threshold -- so the anchor is offset to match,
        and the two halves of a transition have different lengths.
        """
        lo = self.optimal_thickness(lower_bead_count)
        tp = self.transition_thickness(lower_bead_count)
        hi = self.optimal_thickness(lower_bead_count + 1)
        return 1.0 - (tp - lo) / (hi - lo)

    def optimal_bead_count(self, thickness):
        """`DistributedBeadingStrategy::getOptimalBeadCount`."""
        if thickness <= 0:
            return 0
        naive = int(thickness / self.optimal_width)
        remainder = thickness - naive * self.optimal_width
        min_line = self.optimal_width * (self.split_threshold if naive % 2 == 1
                                         else self.add_threshold)
        return naive + (1 if remainder >= min_line else 0)

    # -- the distribution --------------------------------------------------

    def compute(self, thickness, bead_count=None):
        """`DistributedBeadingStrategy::compute`."""
        thickness = float(thickness)
        if bead_count is None:
            bead_count = self.optimal_bead_count(thickness)
        out = Beading(thickness)

        if bead_count > 2:
            to_divide = thickness - bead_count * self.optimal_width
            middle = (bead_count - 1) / 2.0
            w = np.array([max(0.0, 1.0 - self.inv_radius_sq * (i - middle) ** 2)
                          for i in range(bead_count)])
            total = w.sum()
            acc = 0.0
            for i in range(bead_count):
                # the LAST bead takes whatever is left, which is what makes the
                # total exactly the thickness rather than nearly it
                if i == bead_count - 1:
                    width = thickness - acc
                else:
                    width = self.optimal_width + to_divide * (w[i] / total)
                if i == 0:
                    out.toolpath_locations.append(width / 2.0)
                else:
                    out.toolpath_locations.append(
                        out.toolpath_locations[-1]
                        + (out.bead_widths[-1] + width) / 2.0)
                out.bead_widths.append(width)
                acc += width
            out.left_over = 0.0
        elif bead_count == 2:
            outer = thickness / 2.0
            out.bead_widths = [outer, outer]
            out.toolpath_locations = [outer / 2.0, thickness - outer / 2.0]
            out.left_over = 0.0
        elif bead_count == 1:
            out.bead_widths = [thickness]
            out.toolpath_locations = [thickness / 2.0]
            out.left_over = 0.0
        else:
            out.left_over = thickness
        return out


class LimitedBeadingStrategy:
    """Cap the wall count, and mark where the walled area ends.

    `LimitedBeadingStrategy`. A meta-strategy wrapping another one: however
    many beads would fit across the thickness, never emit more than
    `max_bead_count`.

    Without it the answer is arithmetically right and practically absurd.
    Running the bare strategy over a real maze-disc layer returned bead counts
    of 93 to 128 -- because the medial axis of a layer runs through its open
    INTERIOR too, and 58 mm of interior really would take 128 beads to cross.
    That region is not wall; it is what infill is for. Orca caps the count and
    hands the remainder to the fill.

    The zero-width bead is the interesting part and not a quirk. When the count
    is capped, an extra bead of width 0 is inserted at the inner edge to record
    where the walled area stops -- so infill and skin have an exact boundary to
    align to rather than guessing an offset. It is a marker, not a toolpath.
    """

    def __init__(self, parent, max_bead_count=None, wall_loops=None):
        """`max_bead_count` is TWICE the wall loop count, not the loop count.

        `WallToolPaths.cpp:525`: `max_bead_count = 2 * inset_count`. A wall
        loop appears on BOTH faces of a section, so three loops means six beads
        across it. Pass `wall_loops=` and this does the doubling; pass
        `max_bead_count=` only if you already have the doubled figure. Getting
        it wrong halves the walls on every thick section and looks entirely
        plausible while doing it.
        """
        self.parent = parent
        if max_bead_count is None:
            if wall_loops is None:
                raise ValueError("give wall_loops= or max_bead_count=")
            max_bead_count = 2 * int(wall_loops)
        self.max_bead_count = int(max_bead_count)

    # pass-throughs, so this is usable anywhere the parent is
    def __getattr__(self, name):
        return getattr(self.parent, name)

    def optimal_bead_count(self, thickness):
        n = self.parent.optimal_bead_count(thickness)
        return min(n, self.max_bead_count + 1)

    def wall_beads(self, thickness):
        """Only the beads that are actually WALL: real width, cap respected.

        Use this rather than `compute` until the note below is resolved.
        Returns [(centre_offset, width), ...] from the outside in.
        """
        r = self.compute(thickness)
        out = []
        for loc, wid in zip(r.toolpath_locations, r.bead_widths):
            if wid <= 1e-9:                 # the boundary marker, not a path
                continue
            if wid > self.parent.optimal_width * 2.5:
                continue                    # the leftover interior; see note
            out.append((loc, wid))
        return out[:self.max_bead_count]

    def compute(self, thickness, bead_count=None):
        """NOTE, unresolved: for thicknesses far above the cap this reproduces
        Orca's arithmetic literally and the result contains a bead whose width
        is the whole un-walled interior -- 56.25 mm on a 57.6 mm section --
        while `left_over` reports the same 56.25 mm, so the region appears
        twice. That is what their code computes; what their CALLER does with it
        I have not yet traced (`WallToolPaths` presumably takes only the first
        `max_bead_count` toolpaths). Until that is checked, use `wall_beads`,
        which returns only beads of plausible width. Flagged rather than
        quietly "fixed", because a transcription I do not understand is exactly
        the kind of thing that looks right and is not.
        """
        if bead_count is None:
            bead_count = self.optimal_bead_count(thickness)
        mx = self.max_bead_count

        if bead_count <= mx:
            ret = self.parent.compute(thickness, bead_count)
            n = len(ret.toolpath_locations)
            if n % 2 == 0 and n == mx:
                loc = ret.toolpath_locations[mx // 2 - 1]
                wid = ret.bead_widths[mx // 2 - 1]
                ret.toolpath_locations.insert(mx // 2, loc + wid / 2.0)
                ret.bead_widths.insert(mx // 2, 0.0)
            return ret

        # over the cap: lay out the maximum at its OPTIMAL thickness, then
        # leave the rest over for infill rather than stretching the walls
        optimal = self.parent.optimal_thickness(mx)
        ret = self.parent.compute(optimal, mx)
        n = len(ret.toolpath_locations)
        ret.left_over += thickness - ret.total_thickness
        ret.total_thickness = thickness

        if n % 2 == 1:
            ret.toolpath_locations[n // 2] = thickness / 2.0
            ret.bead_widths[n // 2] = thickness - optimal
        for i in range((n + 1) // 2):
            ret.toolpath_locations[n - 1 - i] = (thickness
                                                 - ret.toolpath_locations[i])
        if mx // 2 >= 1:
            loc = ret.toolpath_locations[mx // 2 - 1]
            wid = ret.bead_widths[mx // 2 - 1]
            ret.toolpath_locations.insert(mx // 2, loc + wid / 2.0)
            ret.bead_widths.insert(mx // 2, 0.0)
        return ret
