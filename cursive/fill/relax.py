"""Make the curve curve, keep it parallel to itself, and close the gaps.

Ivy, two messages apart:

    *"i just feel like if they had to curve they'd leave less gaps..."*
    *"they should try to be parallel to themselves too"*

Those are one knob, and she got to it from the picture before I got to it from
the paper. A square sub-cell grid laid against a round wall cannot reach into
the margin -- measured on a real layer of the coin, 91.87% coverage, 98.6 mm^2
missing, with one connected gap of 31.6 mm^2. That is not a sliver, it is a
hole, and it is STC's one genuine weakness (the survey: "however, it leaves the
partially occupied cells uncovered"). A curve that followed the wall would not
leave it. And two neighbouring passes held exactly one bead apart -- parallel
to themselves -- is the definition of no gaps, since a bead is exactly one
spacing wide.

This is the second half of the architecture in Bedel et al., *Closed
space-filling curves with controlled orientation for 3D printing* (EG 2022):

    a combinatorial optimizer ... exploring Hamiltonian cycles ... Once the
    global connectivity is determined, our second geometric optimizer further
    refines [it] for even coverage, smoothness, orientation.

The split is what makes it safe. The combinatorial step already fixed the
TOPOLOGY -- one closed loop, every cell once, no crossings -- and this step
only moves points. It never reorders them, never adds or removes one. So the
Hamiltonian property and the no-crossing guarantee cannot be spent here; the
worst a bad relaxation can do is look wrong, and that is checked by measuring
crossings afterwards rather than trusting the argument.

Three forces, one per thing that is wrong:

    coverage    every uncovered patch pulls the nearest point of the curve
                toward it. This is Bedel's ECVT, the term that "encourages T
                to be as close as possible to every point of P".
    spacing     non-adjacent passes push apart when closer than one bead and
                pull together when further. This is "parallel to themselves":
                the equilibrium is exactly one spacing, which is exactly full
                coverage with no double-extrusion.
    smoothing   a Laplacian on the vertices. This is "if they had to curve" --
                it rounds the 90-degree sub-cell staircase into arcs, which
                also raises the cornering speed limit.

Held inside the region by projection at every step, so nothing wanders off the
part while chasing a gap.
"""
import numpy as np
from scipy.spatial import cKDTree


def resample(curve, step, closed=True):
    """Even arc-length sampling. The forces assume equal masses."""
    p = np.asarray(curve, float)
    if closed and not np.allclose(p[0], p[-1]):
        p = np.vstack([p, p[:1]])
    d = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(d)])
    total = s[-1]
    if total <= 0:
        return p[:1]
    n = max(8, int(round(total / step)))
    t = np.linspace(0.0, total, n + 1)[:-1] if closed else np.linspace(0, total, n + 1)
    x = np.interp(t, s, p[:, 0])
    y = np.interp(t, s, p[:, 1])
    return np.column_stack([x, y])


def _uncovered_points(pts, target, w, grid):
    """Sample the target region and return the samples no bead reaches."""
    minx, miny, maxx, maxy = target.bounds
    gx = np.arange(minx, maxx + grid, grid)
    gy = np.arange(miny, maxy + grid, grid)
    X, Y = np.meshgrid(gx, gy)
    S = np.column_stack([X.ravel(), Y.ravel()])

    from shapely.geometry import Point
    from shapely.prepared import prep
    pr = prep(target)
    keep = np.array([pr.contains(Point(*q)) for q in S])
    S = S[keep]
    if not len(S):
        return S, np.zeros(0, int)
    tree = cKDTree(pts)
    d, idx = tree.query(S)
    miss = d > w * 0.5
    return S[miss], idx[miss]


def relax(curve, target, limit, spacing, w, iters=60,
          k_cov=0.55, k_sp=0.35, k_lap=0.25, skip=6, verbose=False):
    """Move the points. Never reorder them.

    `target` is what must end up under a bead; `limit` is where a bead centre
    is allowed to sit. They differ by about half a bead, which is what keeps
    the fill from climbing over the innermost wall.
    """
    from shapely.geometry import Point
    from shapely.prepared import prep

    p = resample(curve, spacing * 0.75, closed=True)
    n = len(p)
    if n < 8:
        return np.asarray(curve, float), {}
    lim = prep(limit)
    bnd = limit.boundary
    hist = []

    for it in range(iters):
        f = np.zeros_like(p)

        # --- coverage: uncovered patches pull the nearest point toward them
        S, idx = _uncovered_points(p, target, w, spacing * 0.8)
        if len(S):
            np.add.at(f, idx, (S - p[idx]) * k_cov)

        # --- spacing: hold neighbouring PASSES exactly one bead apart. Points
        # near each other along the curve are excluded -- they are supposed to
        # be close; it is the other lane we care about.
        tree = cKDTree(p)
        pairs = tree.query_pairs(spacing * 1.8, output_type="ndarray")
        if len(pairs):
            a, b = pairs[:, 0], pairs[:, 1]
            along = np.minimum(np.abs(a - b), n - np.abs(a - b))
            keep = along > skip
            a, b = a[keep], b[keep]
            if len(a):
                d = p[a] - p[b]
                r = np.linalg.norm(d, axis=1)
                r = np.where(r < 1e-9, 1e-9, r)
                u = d / r[:, None]
                # equilibrium at one spacing: push in, pull out
                push = (spacing - r)[:, None] * u * k_sp
                np.add.at(f, a, push)
                np.add.at(f, b, -push)

        # --- smoothing: the Laplacian that turns the staircase into a curve
        lap = 0.5 * (np.roll(p, 1, axis=0) + np.roll(p, -1, axis=0)) - p
        f += lap * k_lap

        step = np.clip(f, -spacing * 0.5, spacing * 0.5)
        q = p + step

        # --- stay on the part
        out = np.array([not lim.contains(Point(*v)) for v in q])
        if out.any():
            for i in np.nonzero(out)[0]:
                q[i] = np.array(bnd.interpolate(bnd.project(Point(*q[i]))).coords[0])
        p = q
        if verbose and (it % 10 == 0 or it == iters - 1):
            hist.append((it, len(S)))
            print(f"    iter {it:3d}  uncovered samples {len(S)}")

    return p, dict(points=len(p), history=hist)
