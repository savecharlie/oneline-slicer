"""Adaptive cubic infill.

Ported from OrcaSlicer, src/libslic3r/Fill/FillAdaptive.{cpp,hpp} (AGPL-3.0; see
NOTICE).  Their own header credits the idea to @mboerwinkle's work for Cura
(CuraEngine issues/381, PR 401), and notes two ways their version differs: it
subdivides only cubes that actually contain a triangle, and its line extraction
is linear rather than quadratic.

The idea: instead of one uniform lattice through the whole part, build an octree
over the mesh and subdivide a cube only where there is *surface* inside it.  Deep
subdivision near the shell, none in the middle.  So the material goes where the
model is, the shell is supported everywhere it needs to be, and the hollow
interior is not paid for.  This is what Ivy's own profile slices with.

Two pieces of it are worth understanding before reading the code, because both
look arbitrary and neither is:

**The octree stands on a corner.**  `octree_rot = (5pi/4, 215.264 deg, pi/6)`.
The middle angle is the giveaway -- 215.264 = 180 + 35.264, and 35.264 degrees
is `atan(1/sqrt(2))`, the angle that tips a cube onto a vertex.  Standing on a
corner means a horizontal slice through the lattice cuts every cube the same
way, at the same three directions 120 degrees apart, at every height.  That is
where `sqrt(3)`, `sqrt(2)` and `sqrt(6)` all come from below: they are the
body diagonal, the face diagonal, and the corner-to-edge distance of a cube
seen from its vertex.

**One line per cube per direction, and adjacent cubes' lines are merged.**  The
traversal order of the eight children is chosen per direction so that a line
crossing many cubes is visited in strictly monotonic order -- which is what lets
Orca extend a line in O(1) instead of stitching fragments afterwards.  The three
orders are not interchangeable and must agree with the three angles.

Not ported yet: `connect_lines_using_hooks`, which anchors short infill lines to
long ones with little hooks so they are not left floating.  Our spanning-tree
walk connects everything in the layer anyway, so this is not needed for path
continuity -- but it IS structural anchoring, and it is the same debt as the
`infill_anchor` machinery skipped in `base.py`.  Both are logged in PORT.md as
one job.
"""
import math

import numpy as np

from .base import Fill

#: Rotation that stands the octree on a corner: (X, Y, Z) applied Z*Y*X.
#: 215.264 deg = 180 + atan(1/sqrt(2)) in degrees -- the cube-on-vertex angle.
OCTREE_ROT = (5.0 * math.pi / 4.0, math.radians(215.264), math.pi / 6.0)

#: The three in-plane line directions, 120 degrees apart. Must agree with
#: TRAVERSAL_ORDER below.
DIRECTION_ANGLES = (0.0, 2.0 * math.pi / 3.0, -2.0 * math.pi / 3.0)

#: Ordering of the eight children, as unit direction vectors from the centre.
CHILD_CENTERS = np.array([
    [-1, -1, -1], [1, -1, -1], [-1, 1, -1], [1, 1, -1],
    [-1, -1, 1], [1, -1, 1], [-1, 1, 1], [1, 1, 1],
], float)

#: Per-direction traversal order, so a line crossing cubes is met monotonically.
TRAVERSAL_ORDER = (
    (2, 3, 0, 1, 6, 7, 4, 5),
    (4, 0, 6, 2, 5, 1, 7, 3),
    (1, 5, 0, 4, 3, 7, 2, 6),
)

EPS = 1e-9
UNUSED = float("inf")


def _rot(axis, angle):
    c, s = math.cos(angle), math.sin(angle)
    if axis == 0:
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)
    if axis == 1:
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


def transform_to_world():
    """`transform_to_world` -- octree space to print space."""
    return _rot(2, OCTREE_ROT[2]) @ _rot(1, OCTREE_ROT[1]) @ _rot(0, OCTREE_ROT[0])


def transform_to_octree():
    """`transform_to_octree` -- print space to octree space."""
    return (_rot(0, -OCTREE_ROT[0]) @ _rot(1, -OCTREE_ROT[1])
            @ _rot(2, -OCTREE_ROT[2]))


def cube_properties(max_edge, line_spacing):
    """`make_cubes_properties`: edge lengths doubling up from 2x the spacing.

    The four derived lengths are the cube's geometry as seen standing on a
    vertex: body diagonal (height), face diagonal, and the two distances that
    place the cut line within the cube.
    """
    max_edge += EPS
    out = []
    edge = line_spacing * 2.0
    while True:
        out.append(dict(edge=edge, height=edge * math.sqrt(3.0),
                        diagonal=edge * math.sqrt(2.0),
                        line_z=edge / math.sqrt(3.0),
                        line_xy=edge / math.sqrt(6.0)))
        if edge > max_edge:
            break
        edge *= 2.0
    if len(out) == 1:
        # Orca's fix: with a single level build_octree inserts nothing and the
        # fill comes out disconnected from the walls at low densities.
        e = out[-1]["edge"] * 2.0
        out.append(dict(edge=e, height=e * math.sqrt(3.0),
                        diagonal=e * math.sqrt(2.0),
                        line_z=e / math.sqrt(3.0),
                        line_xy=e / math.sqrt(6.0)))
    return out


def line_spacing_for(density, extrusion_width, multiline=1):
    """`adaptive_fill_line_spacing`'s `to_line_spacing`.

    `width / (density * 1/3)` -- the third is because a cubic lattice standing
    on its corner puts three line directions through every height, so each
    direction only has to carry a third of the requested density.
    """
    d = max(float(density), 1e-4)
    return extrusion_width / (d * 0.3333333333) * max(int(multiline), 1)


def tri_aabb_hit(verts, center, half):
    """Triangle/AABB overlap, vectorised over triangles.  Separating-axis test.

    `verts` is (N,3,3).  Returns a boolean (N,).  This is the standard
    Akenine-Moller 13-axis SAT that Orca uses (they took theirs from MathGeoLib,
    itself following Ericson's Real-Time Collision Detection pp.169-172).

    It matters that this is exact rather than a bounding-box approximation: a
    long thin triangle lying diagonally across a cube has a bounding box that
    overlaps many cubes it never touches, and over-subdividing there is exactly
    the waste adaptive infill exists to avoid.
    """
    v = verts - center                      # (N,3,3)
    h = np.asarray(half, float)

    # 1) the three box face normals
    ok = np.all((v.min(axis=1) <= h) & (v.max(axis=1) >= -h), axis=1)
    if not ok.any():
        return ok

    e = np.stack([v[:, 1] - v[:, 0], v[:, 2] - v[:, 1], v[:, 0] - v[:, 2]], 1)

    # 2) the triangle's own plane
    n = np.cross(e[:, 0], e[:, 1])
    r = np.abs(n) @ h
    ok &= np.abs(np.einsum("ij,ij->i", n, v[:, 0])) <= r

    # 3) the nine edge x axis cross products, in closed form
    for j in range(3):
        f = e[:, j]
        for k in range(3):
            a, b = (k + 1) % 3, (k + 2) % 3
            # axis = unit_k x f  ->  components (-f[b], f[a]) on axes (a, b)
            p = -f[:, b] * v[:, :, a].T + f[:, a] * v[:, :, b].T   # (3,N)
            rr = np.abs(f[:, b]) * h[a] + np.abs(f[:, a]) * h[b]
            ok &= ~((p.min(axis=0) > rr) | (p.max(axis=0) < -rr))
    return ok


class Cube:
    __slots__ = ("center", "children")

    def __init__(self, center):
        self.center = center
        self.children = [None] * 8


class Octree:
    """`Octree` -- subdivided only where a triangle lives."""

    def __init__(self, center, props):
        self.root = Cube(np.asarray(center, float))
        self.props = props
        self.origin = np.zeros(3)

    @property
    def depth(self):
        return len(self.props) - 1

    def insert(self, verts, cube, bbox_min, bbox_max, depth):
        """`Octree::insert_triangle`, batched over the triangles in the parent.

        Orca expands each child's box by an epsilon and says why: "We will
        rather densify the octree a bit more than necessary instead of missing
        a triangle."  A missed triangle is an unsupported shell; a spurious
        cube is a little wasted plastic.
        """
        depth -= 1
        edge = self.props[depth]["edge"]
        for i in range(8):
            d = CHILD_CENTERS[i]
            lo = np.where(d < 0, bbox_min, cube.center - EPS)
            hi = np.where(d < 0, cube.center + EPS, bbox_max)
            c = (lo + hi) * 0.5
            half = (hi - lo) * 0.5
            hit = tri_aabb_hit(verts, c, half)
            if not hit.any():
                continue
            if cube.children[i] is None:
                cube.children[i] = Cube(cube.center + d * (edge / 2.0))
            if depth > 0:
                self.insert(verts[hit], cube.children[i], lo, hi, depth)


def build_octree(mesh, line_spacing):
    """`build_octree`.  `mesh` is a trimesh in PRINT coordinates."""
    to_oct = transform_to_octree()
    verts = np.asarray(mesh.vertices, float) @ to_oct.T
    tris = verts[np.asarray(mesh.faces)]                 # (N,3,3)

    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
    center = (lo + hi) * 0.5
    props = cube_properties(float((hi - lo).max()), line_spacing)
    oct_ = Octree(center, props)

    if len(props) > 1:
        half = 0.5 * props[-1]["edge"]
        d = np.array([half, half, half])
        oct_.insert(tris, oct_.root, center - d, center + d, oct_.depth)
        # to world, so the per-layer extraction needs no rotation at all
        R = transform_to_world()
        _transform_centers(oct_.root, R)
        oct_.origin = R @ oct_.origin
    return oct_


def _transform_centers(cube, R):
    cube.center = R @ cube.center
    for c in cube.children:
        if c is not None:
            _transform_centers(c, R)


class _Context:
    """`FillContext` -- one line direction's traversal state for one layer."""

    def __init__(self, oct_, z, idx):
        self.props = oct_.props
        self.z = z
        self.order = TRAVERSAL_ORDER[idx]
        a = DIRECTION_ANGLES[idx]
        self.cos_a, self.sin_a = math.cos(a), math.sin(a)
        # one slot per octree "wall"; a line crossing cubes accumulates here
        self.temp = [None] * ((1 << len(oct_.props)) - 1)
        self.out = []

    def rotate(self, x, y):
        return (self.cos_a * x - self.sin_a * y,
                self.sin_a * x + self.cos_a * y)


def _lines_recursive(ctx, cube, address, depth):
    """`generate_infill_lines_recursive`.

    A cube standing on its corner is cut by a horizontal plane in a hexagon;
    the single line drawn here is the wall that splits the cube in two, and its
    length shrinks to nothing as the plane approaches the cube's extremes --
    which is the `(zdist - |z_diff|) / zdist` factor.
    """
    p = ctx.props[depth]
    z_diff = ctx.z - cube.center[2]
    z_abs = abs(z_diff)

    if z_abs > p["height"] / 2.0:
        return

    if z_abs < p["line_z"]:
        zd = p["line_z"]
        fx = 0.5 * p["diagonal"] * (zd - z_abs) / zd
        fy = p["line_xy"] - (zd + z_diff) / math.sqrt(2.0)
        ax, ay = ctx.rotate(fx, fy)
        bx, by = ctx.rotate(-fx, fy)
        ox, oy = cube.center[0], cube.center[1]
        a = (ax + ox, ay + oy)
        b = (bx + ox, by + oy)

        last = ctx.temp[address]
        if last is None:
            ctx.temp[address] = [a, b]
        else:
            # same wall, adjacent cube: extend if the ends meet, else flush
            if max(abs(a[0] - last[1][0]), abs(a[1] - last[1][1])) > 1e-3:
                ctx.out.append(last)
                ctx.temp[address] = [a, b]
            else:
                last[1] = b

    address = address * 2 + 1
    depth -= 1
    for i, child_idx in enumerate(ctx.order):
        child = cube.children[child_idx]
        if child is not None:
            _lines_recursive(ctx, child, address, depth)
        if i == 3:
            address += 1


class FillAdaptive(Fill):
    """Adaptive cubic.  Needs an octree, which is per-object, not per-layer."""

    #: reads `this->angle`; its direction comes from the lattice, not the layer
    uses_infill_direction = False

    def __init__(self, spacing, layer_height=0.2, bbox=None, octree=None):
        super().__init__(spacing, layer_height, bbox)
        self.octree = octree

    @classmethod
    def for_mesh(cls, mesh, spacing, density, layer_height=0.2, multiline=1):
        """Build the octree once for the whole object, then fill any layer."""
        ls = line_spacing_for(density, spacing, multiline)
        f = cls(spacing, layer_height, octree=build_octree(mesh, ls))
        f._line_spacing = ls
        return f

    def _single(self, region, params):
        from shapely.geometry import LineString

        if self.octree is None:
            raise ValueError("FillAdaptive needs an octree; use for_mesh()")

        segs = []
        for idx in range(3):
            ctx = _Context(self.octree, params["z"], idx)
            _lines_recursive(ctx, self.octree.root, 0, self.octree.depth)
            segs.extend(ctx.out)
            segs.extend(t for t in ctx.temp if t is not None)

        minlength = 0.8 * self.spacing
        out = []
        for a, b in segs:
            if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9:
                continue
            clipped = LineString([a, b]).intersection(region)
            if clipped.is_empty:
                continue
            parts = ([clipped] if clipped.geom_type == "LineString"
                     else list(getattr(clipped, "geoms", [])))
            for q in parts:
                if q.geom_type != "LineString" or q.length < minlength:
                    continue
                c = np.asarray(q.coords, float)
                # a clipped straight line only needs its endpoints
                out.append(c[[0, -1]] if len(c) > 2 else c)
        return out
