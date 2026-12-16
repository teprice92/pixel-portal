"""Pixel Portal case: Raspberry Pi Touch Display 2 (5") + Raspberry Pi 3 Model B.

Run headless with Blender 4.2+ (tested with 5.3):
    blender --background --factory-startup --python hardware/case/build_case.py

Outputs (next to this script):
    stl/bezel.stl         front frame, print FACE DOWN (already oriented)
    stl/bezel_inlay.stl   optional 2nd-color fill for the engraving (same placement as bezel)
    stl/back_shell.stl    wedge-shaped rear shell with the desk foot built in, leans the
                          screen back TILT degrees. Print BACK DOWN (already oriented)
    stl/tilt_foot.stl     rotating tilt foot (print 2): turn it to prop the front up to KICK_ANGLES
    renders/*.png         preview renders with dummy display + Pi for fit checking
    pixel_portal_case.blend

Coordinates while modelling (mm): X = left→right, Y = front→back (front face of
the bezel is Y=0), Z = bottom→top (with the screen upright; on the desk the case rests
on the foot face and leans back TILT degrees). The display glass occupies X 0..GLASS_W,
Z 0..GLASS_H. The display is used in LANDSCAPE: portrait-bottom (ribbon connector
end) points to the right, so the Pi's USB/Ethernet face the right side and its
micro-USB power faces the top.

Display figures: Raspberry Pi Touch Display 2 product brief (5" mechanical drawing).
Pi 3B figures: official Pi 3B mechanical drawing (85 x 56 board, 58 x 49 holes).
Values marked MEASURE are estimates: check them on your parts with calipers.
"""
from __future__ import annotations

import itertools
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FONT = os.path.join(ROOT, "web", "fonts", "PressStart2P-Regular.ttf")

# ---------------------------------------------------------------- parameters
GLASS_W, GLASS_H = 143.4, 91.46   # 5" Touch Display 2 cover glass (landscape)
GLASS_R = 5.0                     # glass corner radius
GLASS_T = 2.0                     # MEASURE: cover glass thickness at the edge
VIEW_W, VIEW_H = 110.4, 63.1      # visible area (centered on the glass)
DISPLAY_DEPTH = 15.9              # glass front to the ends of the Pi standoffs
MODULE_Z0, MODULE_Z1 = 9.25, 82.21  # LCD module / metal back plate span (top & bottom strips of glass are free)
CLR = 0.4                         # clearance around the glass

FRONT_T = 2.0                     # bezel front plate thickness
SIDE, TOP, CHIN = 4.0, 7.5, 24.0  # border around the glass (CHIN carries the name)
CORNER_C = 8.0                    # outer corners are cut at 45° (front view)
BEVEL = 1.5                       # 45° bevel around the front face
SIDE_TAPER = 6.0                  # degrees the side walls slope in toward the back
WALL = 2.5                        # shell wall / back thickness
LEDGE_T = 2.0                     # ledge in the shell that clamps the glass
CLAMP = 0.15                      # glass squeeze (bezel pocket shallower than the glass)
PI_CLEAR = 3.0                    # space behind the tallest Pi part (USB stack)

SCREW_D, CSK_D = 3.4, 6.6         # M3 countersunk screws through the bezel
INSERT_D, INSERT_DEPTH = 4.0, 7.0  # M3 heat-set insert hole (use 2.6 for self-tapping screws)
COLUMN_D = 7.0

ENGRAVE = 0.8                     # engraving depth
TEXT = "PIXEL PORTAL"
TEXT_SIZE = 7.5                   # font em size (Press Start 2P pixel = TEXT_SIZE/8)
LOGO_PX = 1.0                     # logo pixel size
HDMI_CUTOUT = False               # open the Pi's HDMI port too (top edge)
# Power button (wired to GPIO3 / pin 5 and ground; see README): a printed cap in the left side
# that presses a 6 × 6 mm through-hole tactile switch. The switch sits in a printed carrier that
# slides into a channel inside the shell; once the display is in, it can't slide back out.
BUTTON = True
BUTTON_S = 12.0                   # cap size across the flats (cut-corner square, like the case)
BUTTON_YZ = (24.0, 75.0)          # where it sits on the left side (Y back from the front, Z up)
BUTTON_CLR = 0.25                 # gap round the cap in its opening (each side): raise if it sticks
BUTTON_PROUD = 1.0                # how far the cap stands out from the side
BUTTON_PANEL = 3.0                # wall thickness at the button
BUTTON_GAP = 0.3                  # free travel before the cap touches the switch
SWITCH_H = 5.0                    # tactile switch height including its plunger (6 × 6 × 5 mm)
SWITCH_BODY_H = 3.5               # height of the switch body without the plunger

TILT = 15.0                       # degrees the screen leans back when the case sits on its foot
FOOT = 60.0                       # length of the foot face the case rests on (front-bottom edge to heel)
FOOT_F = 4.0                      # 45° chamfer along the front-bottom edge, where the foot starts
FOOT_PAD_D = 10.4                 # recesses for 10 mm self-adhesive rubber bumpers on the foot (0 = none)

# Tilt feet: two rotating feet near the front of the foot, each on an M3 screw. They have one flat
# face per angle at a different distance from the screw: turned flush the case sits on its foot at
# TILT; turned to another face they prop the front up so it leans back further. The face on the
# desk sits flat, so the weight of the case holds the setting (no ratchet or friction needed).
KICK_ANGLES = (20.0, 25.0, 30.0)  # screen angles the feet give, besides TILT (empty = no feet)
KICK_U = 22.0                     # where the screw sits along the foot face, from its front edge
KICK_E = 5.0                      # how far the screw sits inside the foot face
KICK_W = 12.0                     # width of each foot (along X)
KICK_IN = 16.0                    # from the case side to the foot pocket (clears the bottom screw columns)
KICK_CLR = 0.3                    # gap around the foot in its pocket (each side)
KICK_SCREW_HEAD = 6.6             # counterbore for the M3 screw head, on the case side

# Rough masses for the tip-over estimate in the fit check (not used for geometry)
DISPLAY_G, PI_G = 130.0, 45.0     # MEASURE: weigh your display; Pi 3B ≈ 45 g
PRINT_DENSITY = 1.24 * 0.55       # PLA × the share of a part that ends up solid (walls + infill)

# derived
BEZEL_T = FRONT_T + GLASS_T - CLAMP
X0, X1 = -SIDE, GLASS_W + SIDE
Z0, Z1 = -CHIN, GLASS_H + TOP
CX = GLASS_W / 2

# Pi 3B placement in case coords (see module docstring): Pi x (from DSI end) -> X, Pi y (from power edge) -> Z
PI_X0 = 47.99           # X of the Pi edge at the DSI end
PI_ZTOP = 73.73         # Z of the Pi power edge (y = 0)
BOARD_Y0 = FRONT_T + DISPLAY_DEPTH  # board rests on the standoffs
BOARD_Y1 = BOARD_Y0 + 1.4
USB_TOP = (BOARD_Y1 + 16.0, PI_ZTOP - 9 + 6.6)   # (Y, Z) of the back-top corner of the USB stacks


def pi_x(x):
    return PI_X0 + x


def pi_z(y):
    return PI_ZTOP - y


SCREWS = [(9.0, GLASS_H + CLR + COLUMN_D / 2), (GLASS_W - 9.0, GLASS_H + CLR + COLUMN_D / 2),
          (7.0, -12.0), (GLASS_W - 7.0, -12.0)]

LOGO = [
    ".....OOOOO.....",
    "...OOIIIIIOO...",
    "..OIIIIIIIIIO..",
    ".OIIISIIIIIIIO.",
    ".OIIIIIIIIISIO.",
    "OIIIIIIIIIIIIIO",
    "OISIIIIIIIIIIIO",
    "OIIIIIIFIIIIIIO",
    "OIIIIIFFFIIISIO",
    "OIIIIIIFIIIIIIO",
    "OIIIIIFIFIIIIIO",
    "OIIIIIFIFIIIIIO",
    "OIIIIIIIIIIIIIO",
    "OOOOOOOOOOOOOOO",
    ".BBBBBBBBBBBBB.",
    "BBBBBBBBBBBBBBB",
]


# ---------------------------------------------------------------- mesh helpers
class Acc:
    """Accumulates convex solids into one mesh (used for cutters and unions)."""

    def __init__(self):
        self.bm = bmesh.new()

    def hull(self, pts):
        vs = [self.bm.verts.new(p) for p in pts]
        res = bmesh.ops.convex_hull(self.bm, input=vs)
        junk = list({v for v in res.get("geom_interior", []) + res.get("geom_unused", []) if isinstance(v, bmesh.types.BMVert)})
        if junk:
            bmesh.ops.delete(self.bm, geom=junk, context="VERTS")

    def box(self, x0, x1, y0, y1, z0, z1):
        self.hull([(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])

    def prism_y(self, poly_xz, y0, y1):
        self.hull([(x, y, z) for (x, z) in poly_xz for y in (y0, y1)])

    def frustum_y(self, poly0, y0, poly1, y1):
        self.hull([(x, y0, z) for x, z in poly0] + [(x, y1, z) for x, z in poly1])

    def obj(self, name, collection=None):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        ob = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        return ob


def rrect(x0, x1, z0, z1, r, seg=10):
    pts = []
    corners = [(x1 - r, z1 - r, 0), (x0 + r, z1 - r, 90), (x0 + r, z0 + r, 180), (x1 - r, z0 + r, 270)]
    for cx, cz, a0 in corners:
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def circle(cx, cz, r, seg=40):
    return [(cx + r * math.cos(2 * math.pi * i / seg), cz + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]


def prism_x(acc, poly_yz, x0, x1):
    acc.hull([(x, y, z) for (y, z) in poly_yz for x in (x0, x1)])


# ---------------------------------------------------------------- 2D convex polygon tools (side profile, Y/Z)
def poly_area(poly):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))


def line_isect(p0, p1, q0, q1):
    d1 = (p1[0] - p0[0], p1[1] - p0[1])
    d2 = (q1[0] - q0[0], q1[1] - q0[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    t = ((q0[0] - p0[0]) * d2[1] - (q0[1] - p0[1]) * d2[0]) / den
    return (p0[0] + t * d1[0], p0[1] + t * d1[1])


def clip(poly, clipper):
    """Sutherland–Hodgman: poly ∩ clipper (clipper convex)."""
    sgn = 1 if poly_area(clipper) > 0 else -1

    def inside(p, a, b):
        return sgn * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) >= -1e-9

    out = list(poly)
    for a, b in zip(clipper, clipper[1:] + clipper[:1]):
        src, out = out, []
        for i, p in enumerate(src):
            q = src[i - 1]
            if inside(p, a, b):
                if not inside(q, a, b):
                    out.append(line_isect(q, p, a, b))
                out.append(p)
            elif inside(q, a, b):
                out.append(line_isect(q, p, a, b))
    return out


def inset(poly, d):
    """Offset a convex polygon inward by d."""
    sgn = 1 if poly_area(poly) > 0 else -1
    lines = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = (-(b[1] - a[1]) / L * sgn, (b[0] - a[0]) / L * sgn)   # inward normal
        lines.append(((a[0] + n[0] * d, a[1] + n[1] * d), (b[0] + n[0] * d, b[1] + n[1] * d)))
    return [line_isect(*lines[i - 1], *lines[i]) for i in range(len(lines))]


def octagon(x0, x1, z0, z1, c):
    """Rectangle with 45° cut corners (front view, X/Z)."""
    return [(x1 - c, z1), (x0 + c, z1), (x0, z1 - c), (x0, z0 + c), (x0 + c, z0), (x1 - c, z0), (x1, z0 + c), (x1, z1 - c)]


class Shape:
    """Side profile of the case for one tilt angle.

    The profile is a convex wedge: vertical front, flat top, a back that slopes out
    toward the bottom, and the foot face underneath, which meets the desk at TILT
    degrees so the screen leans back. Everything else is cut from this outline.
    """

    def __init__(self, tilt):
        self.tilt = tilt
        t = math.radians(tilt)
        self.F = (FOOT_F, Z0)                                     # front end of the foot face
        self.R = (FOOT_F + FOOT * math.cos(t), Z0 + FOOT * math.sin(t))   # heel
        # The back passes through the heel and just clears the USB stacks (PI_CLEAR + WALL).
        # Solve for the back's slope so its inner face is PI_CLEAR behind the USB corner.
        ux, uz = USB_TOP
        a = 0.0
        for _ in range(50):
            k = math.tan(a)   # back: y = R.y - (z - R.z) * k
            need = PI_CLEAR + WALL
            # distance from USB corner to the back line, measured perpendicular to it
            yb = self.R[0] - (uz - self.R[1]) * k
            dist = (yb - ux) * math.cos(a)
            a += (dist - need) / max(1.0, uz - self.R[1])
        self.back_k = math.tan(a)
        self.back_angle = math.degrees(a)
        self.top_y = self.back_y(Z1)
        self.profile = [(0.0, Z1), (self.top_y, Z1), self.R, self.F, (0.0, Z0 + FOOT_F)]   # clockwise
        self.inner = inset(self.profile, WALL)
        self.depth = self.R[0]
        # outward normal of the back (the print bed for the shell)
        n = (math.cos(a), math.sin(a))
        self.back_n = n
        self.bed_angle = math.degrees(math.atan2(n[1], n[0]))

    def back_y(self, z):
        return self.R[0] - (z - self.R[1]) * self.back_k

    def outer_obj(self, name, grow=0.0):
        """The case's outer solid: front-view octagon (bevelled front, tapered sides) ∩ side profile."""
        g = grow
        taper = math.tan(math.radians(SIDE_TAPER)) * (self.depth + 2)
        a = Acc()
        cb = CORNER_C - (2 - math.sqrt(2)) * BEVEL   # keeps the bevel 45° across the cut corners too
        a.hull([(x, 0 - g, z) for x, z in octagon(X0 + BEVEL - g, X1 - BEVEL + g, Z0 + BEVEL - g, Z1 - BEVEL + g, cb)]
               + [(x, BEVEL, z) for x, z in octagon(X0 - g, X1 + g, Z0 - g, Z1 + g, CORNER_C)]
               + [(x, self.depth + 2, z) for x, z in octagon(X0 + taper - g, X1 - taper + g, Z0 - g, Z1 + g, CORNER_C)])
        ob = a.obj(name)
        p = Acc()
        prism_x(p, inset(self.profile, -g) if g else self.profile, X0 - 5, X1 + 5)
        return boolean(ob, p.obj(name + "_prof"), "INTERSECT", self_intersect=False)

    def inner_obj(self, name):
        """Outer solid shrunk by WALL (side walls follow the taper)."""
        taper = math.tan(math.radians(SIDE_TAPER)) * (self.depth + 2)
        w = WALL / math.cos(math.radians(SIDE_TAPER))
        a = Acc()
        c = CORNER_C - (2 - math.sqrt(2)) * WALL
        a.hull([(x, -1, z) for x, z in octagon(X0 + w, X1 - w, Z0 + WALL, Z1 - WALL, c)]
               + [(x, self.depth + 2, z) for x, z in octagon(X0 + taper + w, X1 - taper - w, Z0 + WALL, Z1 - WALL, c)])
        ob = a.obj(name)
        p = Acc()
        prism_x(p, self.inner, X0 - 5, X1 + 5)
        return boolean(ob, p.obj(name + "_prof"), "INTERSECT", self_intersect=False)

    def rest_matrix(self, tilt=None):
        """Case coords -> desk coords, screen leaning back `tilt`° (default: on its own foot).
        The heel is on the desk at the same spot whatever the angle."""
        t = math.radians(self.tilt if tilt is None else tilt)
        m = Matrix.Rotation(-t, 4, "X")
        f = m @ Vector((0, self.R[0], self.R[1]))
        f0 = Matrix.Rotation(-math.radians(self.tilt), 4, "X") @ Vector((0, self.F[0], self.F[1]))
        r0 = Matrix.Rotation(-math.radians(self.tilt), 4, "X") @ Vector((0, self.R[0], self.R[1]))
        return Matrix.Translation((0, r0.y - f0.y - f.y, -f.z)) @ m

    def print_matrix(self):
        """Back face onto the bed (-Z)."""
        return Matrix.Rotation(math.radians(-90), 4, "X") @ Matrix.Rotation(-math.radians(self.bed_angle), 4, "X")


def boolean(target, cutter, op="DIFFERENCE", self_intersect=True):
    m = target.modifiers.new("bool", "BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    m.use_self = self_intersect
    m.use_hole_tolerant = True
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return target


def text_mesh(body, size, depth):
    """Pixel-font text as a mesh slab spanning Y -depth..+depth, centered at the origin, facing -Y."""
    cu = bpy.data.curves.new("txt", "FONT")
    cu.body = body
    cu.font = bpy.data.fonts.load(FONT)
    cu.size = size
    cu.extrude = depth
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.fill_mode = "BOTH"
    tob = bpy.data.objects.new("txt", cu)
    bpy.context.scene.collection.objects.link(tob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tob.evaluated_get(dg))
    bpy.data.objects.remove(tob, do_unlink=True)
    me.transform(Matrix.Rotation(math.radians(90), 4, "X"))  # XY plane -> XZ plane, faces -Y
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(me)
    bm.free()
    return me


def text_width(me):
    xs = [v.co.x for v in me.vertices]
    return max(xs) - min(xs)


# ---------------------------------------------------------------- engraving (shared by bezel + inlay)
def engraving_object(name, y0, y1):
    """Logo + name in the chin, as a solid spanning Y y0..y1."""
    acc = Acc()
    me = text_mesh(TEXT, TEXT_SIZE, 1.0)
    logo_w = len(LOGO[0]) * LOGO_PX
    gap = 6.0
    tw = text_width(me)
    total = logo_w + gap + tw
    start = CX - total / 2
    zc = -CHIN / 2
    # logo pixels (frame, stars, player, base) — interior stays flat
    lh = len(LOGO) * LOGO_PX
    for r, row in enumerate(LOGO):
        for c, ch in enumerate(row):
            if ch in "OSFB":
                x = start + c * LOGO_PX
                z = zc + lh / 2 - (r + 1) * LOGO_PX
                o = 0.04  # slight overlap so corner-touching pixels fuse into a manifold solid
                acc.box(x - o, x + LOGO_PX + o, y0, y1, z - o, z + LOGO_PX + o)
    ob = acc.obj(name)
    # text: place, then clip its Y span to y0..y1
    tob = bpy.data.objects.new(name + "_text", me)
    bpy.context.scene.collection.objects.link(tob)
    me.transform(Matrix.Translation((start + logo_w + gap + tw / 2, 0, zc)))
    clip = Acc()
    clip.box(X0 - 5, X1 + 5, y0, y1, Z0 - 5, Z1 + 5)
    boolean(tob, clip.obj("clip"), "INTERSECT", self_intersect=False)
    boolean(ob, tob, "UNION")
    return ob


# ---------------------------------------------------------------- tilt feet
def halfplane_clip(poly, m, d):
    """Keep the part of a convex polygon where p·m <= d."""
    out = []
    for i, p in enumerate(poly):
        q = poly[i - 1]
        fp, fq = p[0] * m[0] + p[1] * m[1] - d, q[0] * m[0] + q[1] * m[1] - d
        if fp <= 0:
            if fq > 0:
                t = fq / (fq - fp)
                out.append((q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1])))
            out.append(p)
        elif fq <= 0:
            t = fq / (fq - fp)
            out.append((q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1])))
    return out


def rot2(v, a):
    c, s = math.cos(a), math.sin(a)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


class TiltFoot:
    """Rotating foot profile (Y/Z, relative to its screw at P, as fitted when stowed).

    Face k is used after turning the foot 90°·k about the screw. For each angle the face
    must lie on the desk line through the heel, so its distance from the screw is fixed;
    the order of the faces around the foot is picked to keep the foot small.
    """

    def __init__(self, shape, recess=0.8, min_face=7.0):
        t = math.radians(shape.tilt)
        dv, n0 = (math.cos(t), math.sin(t)), (math.sin(t), -math.cos(t))
        F, R = shape.F, shape.R
        self.P = (F[0] + KICK_U * dv[0] - KICK_E * n0[0], F[1] + KICK_U * dv[1] - KICK_E * n0[1])
        best = None
        for perm in itertools.permutations(KICK_ANGLES):
            angles = [shape.tilt] + list(perm)
            faces, poly = [], [(-80, -80), (80, -80), (80, 80), (-80, 80)]
            for k, a in enumerate(angles):
                psi = math.radians(90 * k)
                n = (math.sin(math.radians(a)), -math.cos(math.radians(a)))
                d = (R[0] - self.P[0]) * n[0] + (R[1] - self.P[1]) * n[1] - (recess if k == 0 else 0)
                m = rot2(n, -psi)
                faces.append(dict(angle=a, psi=psi, m=m, d=d, n=n))
                poly = halfplane_clip(poly, m, d)
            for f in faces:
                on = [p for p in poly if abs(p[0] * f["m"][0] + p[1] * f["m"][1] - f["d"]) < 1e-6]
                f["len"] = math.dist(on[0], on[1]) if len(on) >= 2 else 0.0
            if any(f["len"] < min_face for f in faces[1:]):
                continue
            rmax = max(math.hypot(*p) for p in poly)
            if best is None or rmax < best[0]:
                best = (rmax, faces, poly)
        if best is None:
            raise SystemExit("KICK_ANGLES give no usable tilt-foot shape: try other angles or KICK_U")
        self.rmax, self.faces, self.poly = best
        self.xs = [(X0 + KICK_IN, X0 + KICK_IN + KICK_W + 2 * KICK_CLR),
                   (X1 - KICK_IN - KICK_W - 2 * KICK_CLR, X1 - KICK_IN)]

    def contact(self, face):
        """Centre of the face that touches the desk, in case coords."""
        return (self.P[0] + face["d"] * face["n"][0], self.P[1] + face["d"] * face["n"][1])

    def obj(self, name, x0):
        a = Acc()
        prism_x(a, [(self.P[0] + y, self.P[1] + z) for y, z in self.poly], x0, x0 + KICK_W)
        ob = a.obj(name)
        h = Acc()
        h.hull([(x, self.P[0] + y, self.P[1] + z) for y, z in circle(0, 0, SCREW_D / 2, 24) for x in (x0 - 1, x0 + KICK_W + 1)])
        # k dimples on both sides next to the face for the k-th angle, so you can tell them apart
        for k, f in enumerate(self.faces[1:], 1):
            m, dd = f["m"], f["d"] - 3.0
            along = (-m[1], m[0])
            for j in range(k):
                o = (j - (k - 1) / 2) * 3.2
                cy, cz = self.P[0] + m[0] * dd + along[0] * o, self.P[1] + m[1] * dd + along[1] * o
                for xa, xb in ((x0 - 1, x0 + 0.6), (x0 + KICK_W - 0.6, x0 + KICK_W + 1)):
                    h.hull([(x, cy + y, cz + z) for y, z in circle(0, 0, 0.9, 16) for x in (xa, xb)])
        return boolean(ob, h.obj(name + "_hole"))

    def pose_matrix(self, face):
        """Turn the foot (built stowed) about its screw so `face` points down."""
        return (Matrix.Translation((0, self.P[0], self.P[1])) @ Matrix.Rotation(face["psi"], 4, "X")
                @ Matrix.Translation((0, -self.P[0], -self.P[1])))


def teardrop(acc, c, r, up, x0, x1):
    """Cylinder along X with a flat 45° roof toward `up` (prints without support as a hole)."""
    side = (-up[1], up[0])
    tip = r * math.tan(math.radians(22.5))
    pts = circle(c[0], c[1], r, 48) + [(c[0] + up[0] * r + side[0] * s * tip, c[1] + up[1] * r + side[1] * s * tip)
                                       for s in (-1, 1)]
    prism_x(acc, pts, x0, x1)


# ---------------------------------------------------------------- printed power button
class ButtonGeo:
    """Printed button cap + tactile-switch carrier, laid out in the plane of the left wall.

    In that plane, u points "up" while the shell prints (away from the bed, toward the front of
    the case) and v across it. Shapes are aligned to u/v so their top edges print as flat bridges.
    X runs inward from the left side; the cap moves along X.
    """
    FLANGE, FLANGE_T, STOP, WALL_T, FLOOR, RAIL, SLIDE = 2.0, 1.5, 1.0, 1.4, 1.5, 1.6, 0.2

    def __init__(self, shape):
        self.c = BUTTON_YZ
        self.u = (-shape.back_n[0], -shape.back_n[1])
        self.v = (-self.u[1], self.u[0])
        half_seat = BUTTON_S / 2 + 2.5
        r_seat = half_seat / math.cos(math.radians(22.5))
        self.x_seat = X0 + (self.c[0] + r_seat) * math.tan(math.radians(SIDE_TAPER)) + 0.2   # flat seat
        self.half_seat = half_seat
        self.xw = self.x_seat + BUTTON_PANEL                    # inner face of the wall
        self.x_face = self.x_seat - BUTTON_PROUD                 # cap face at rest
        self.F = BUTTON_S / 2 + self.FLANGE                     # flange half-size
        self.x_plunger = self.xw + self.FLANGE_T + BUTTON_GAP   # plunger top
        self.Tc = self.FLANGE_T + BUTTON_GAP + SWITCH_H + self.FLOOR   # carrier thickness
        self.Wv = self.Wu = self.F + 0.3 + self.WALL_T           # carrier half-size
        self.x_back = self.xw + self.Tc + self.SLIDE + self.RAIL

    def yz(self, cu, cv):
        return (self.c[0] + cu * self.u[0] + cv * self.v[0], self.c[1] + cu * self.u[1] + cv * self.v[1])

    def oct(self, half):
        r = half / math.cos(math.radians(22.5))
        return [self.yz(r * math.cos(math.radians(22.5 + 45 * k)), r * math.sin(math.radians(22.5 + 45 * k)))
                for k in range(8)]

    def rect(self, u0, u1, v0, v1):
        return [self.yz(a, b) for a, b in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]

    def circ(self, cu, cv, r, n=16):
        return [self.yz(cu + r * math.cos(2 * math.pi * k / n), cv + r * math.sin(2 * math.pi * k / n)) for k in range(n)]

    def pins(self):
        return [(su * 2.25, sv * 3.25) for su in (-1, 1) for sv in (-1, 1)]

    # -- shell
    def add_to_shell(self, acc, shape):
        """Solid round the opening and the carrier channel, running back to the back wall."""
        u0, u1 = -(self.Wu + self.SLIDE + 2), self.Wu + self.SLIDE
        vv = self.Wv + self.SLIDE + 2
        sec = self.rect(u0, u1, -vv, vv)
        sec += [(y + shape.back_n[0] * 60, z + shape.back_n[1] * 60) for y, z in sec]
        prism_x(acc, sec, X0 - 1, self.x_back)

    def cut_shell(self, acc):
        prism_x(acc, self.oct(self.half_seat), X0 - 5, self.x_seat)                    # flat seat
        prism_x(acc, self.oct(BUTTON_S / 2), X0 - 5, self.xw + 0.01)                    # opening
        ue = self.Wu + self.SLIDE + 1.2                                                    # open end
        prism_x(acc, self.rect(-(self.Wu + self.SLIDE), ue, -(self.Wv + self.SLIDE), self.Wv + self.SLIDE),
                self.xw, self.xw + self.Tc + self.SLIDE)                                   # channel
        prism_x(acc, self.rect(-3.6, ue, -4.4, 4.4), self.xw + self.Tc, self.x_back + 1)  # slot for the pins

    # -- parts
    def cap_obj(self, name):
        a = Acc()
        h = BUTTON_S / 2 - BUTTON_CLR
        ch = 0.6
        a.hull([(x, y, z) for x, hh in ((self.x_face, h - ch), (self.x_face + ch, h), (self.xw + 0.3, h))
                for y, z in self.oct(hh)])
        a.hull([(x, y, z) for x in (self.xw, self.xw + self.FLANGE_T) for y, z in self.oct(self.F)])
        return a.obj(name)

    def carrier_obj(self, name):
        a = Acc()
        w = self.Wu
        sec = [self.yz(a, b) for a, b in ((-w, -self.Wv), (w, -self.Wv), (w + 2.0, -4.0),
                                          (w + 2.0, 4.0), (w, self.Wv), (-w, self.Wv))]   # tapered grip tab
        prism_x(a, sec, self.xw + 0.0, self.xw + self.Tc)
        ob = a.obj(name)
        c = Acc()
        prism_x(c, self.oct(self.F + 0.3), self.xw - 1, self.xw + self.FLANGE_T + self.STOP)   # flange travel
        prism_x(c, self.rect(-3.15, 3.15, -3.7, 3.7), self.x_plunger, self.x_plunger + SWITCH_H)  # switch
        for pu, pv in self.pins():
            prism_x(c, self.circ(pu, pv, 0.65), self.x_plunger + SWITCH_H - 0.5, self.xw + self.Tc + 1)
        return boolean(ob, c.obj(name + "_cut"))

    def switch_obj(self, name, coll):
        a = Acc()
        xb = self.x_plunger + SWITCH_H
        prism_x(a, self.rect(-3, 3, -3, 3), xb - SWITCH_BODY_H, xb)
        a.hull([(x, y, z) for x in (self.x_plunger, xb - SWITCH_BODY_H + 0.01) for y, z in self.circ(0, 0, 1.75, 20)])
        return a.obj(name, coll)

    def slide_matrix(self, du):
        return Matrix.Translation((0, self.u[0] * du, self.u[1] * du))


# ---------------------------------------------------------------- parts
def slab_y(name, y0, y1):
    a = Acc()
    a.box(X0 - 10, X1 + 10, y0, y1, Z0 - 50, Z1 + 50)
    return a.obj(name)


def make_bezel(shape):
    bez = shape.outer_obj("bezel")
    boolean(bez, slab_y("bezel_slab", -5, BEZEL_T), "INTERSECT", self_intersect=False)

    cut = Acc()
    # glass pocket
    cut.prism_y(rrect(-CLR, GLASS_W + CLR, -CLR, GLASS_H + CLR, GLASS_R + CLR), FRONT_T, BEZEL_T + 1)
    # chamfered window onto the visible area (+0.6 mm margin), 45° flare toward the viewer
    m = 0.6
    vx0, vx1 = CX - VIEW_W / 2 - m, CX + VIEW_W / 2 + m
    vz0, vz1 = GLASS_H / 2 - VIEW_H / 2 - m, GLASS_H / 2 + VIEW_H / 2 + m
    f = FRONT_T
    cut.frustum_y(rrect(vx0 - f, vx1 + f, vz0 - f, vz1 + f, 2 + f), -0.01,
                  rrect(vx0, vx1, vz0, vz1, 2), FRONT_T + 0.5)
    # countersunk screw holes
    for sx, sz in SCREWS:
        cut.prism_y(circle(sx, sz, SCREW_D / 2), -1, BEZEL_T + 1)
        cut.frustum_y(circle(sx, sz, CSK_D / 2), -0.01, circle(sx, sz, SCREW_D / 2), (CSK_D - SCREW_D) / 2)
    boolean(bez, cut.obj("bezel_cut"))
    boolean(bez, engraving_object("engrave_cut", -1.0, ENGRAVE))
    return bez


def make_inlay():
    return engraving_object("bezel_inlay", 0.0, ENGRAVE - 0.05)


def logo_vents(acc, cx, cz, px, hole, y_of_z):
    """Logo-shaped vent holes; y_of_z(z) gives the Y span to cut at height z."""
    lh, lw = len(LOGO) * px, len(LOGO[0]) * px
    for r, row in enumerate(LOGO):
        for c, ch in enumerate(row):
            if ch in "OSFB":
                x = cx - lw / 2 + c * px + (px - hole) / 2
                z = cz + lh / 2 - (r + 1) * px + (px - hole) / 2
                y0, y1 = y_of_z(z + hole / 2)
                acc.box(x, x + hole, y0, y1, z, z + hole)


def ledge_profile(shape):
    """Side profile of the cavity in front: the ledges that clamp the glass border.

    Their sloped undersides are kept ≥ 45° from the print bed (the shell prints on its
    sloping back), so they need no supports.
    """
    yl = BEZEL_T + LEDGE_T
    zt = GLASS_H + CLR                                   # cavity ceiling
    m0, m1 = MODULE_Z0 - 0.5, MODULE_Z1 + 0.5
    a = shape.bed_angle
    up = math.radians(max(45.0, 47.0 - a))               # upper ledge: underside normal = -up from +Y
    lo = math.radians(max(45.0, a + 47.0))               # lower ledge: underside normal = +lo from +Y
    zb = Z0 - 40
    return [(yl, m0), (yl, m1), (yl + (zt - m1) * math.tan(up), zt), (300, zt), (300, zb),
            (yl + (m0 - zb) * math.tan(lo), zb)]


def make_back_shell(shape, feet=None):
    y0 = BEZEL_T
    shell = shape.outer_obj("back_shell")
    boolean(shell, slab_y("shell_slab", y0, shape.depth + 10), "INTERSECT", self_intersect=False)

    # main cavity: outer solid shrunk by WALL, minus the glass-clamping ledges in front
    cav = shape.inner_obj("cavity")
    lp = Acc()
    prism_x(lp, ledge_profile(shape), -CLR, GLASS_W + CLR)
    boolean(cav, lp.obj("ledges"), "INTERSECT", self_intersect=False)
    boolean(shell, cav)

    up = (-shape.back_n[0], -shape.back_n[1])   # "up" while printing (away from the bed)
    if feet:
        # solid housings round the tilt-foot pockets, where they break into the cavity
        # (each housing runs back to the back wall, so its underside isn't an overhang when printing)
        hs = Acc()
        rh = feet.rmax + 0.8 + 2.5
        bn = shape.back_n
        for i, (fx0, fx1) in enumerate(feet.xs):
            sec = circle(feet.P[0], feet.P[1], rh, 48)
            sec += [(y + bn[0] * 120, z + bn[1] * 120) for y, z in sec]
            prism_x(hs, sec, fx0 - 3 if i == 0 else fx0 - 8, fx1 + 8 if i == 0 else fx1 + 3)
        hob = hs.obj("foot_housings")
        boolean(hob, shape.outer_obj("housing_clip", grow=-0.5), "INTERSECT", self_intersect=False)
        boolean(hob, slab_y("housing_slab", y0 + 0.5, shape.depth + 10), "INTERSECT", self_intersect=False)
        boolean(shell, hob, "UNION")

    if BUTTON:
        bg = ButtonGeo(shape)
        bb = Acc()
        bg.add_to_shell(bb, shape)
        bob = bb.obj("button_block")
        boolean(bob, shape.outer_obj("button_clip", grow=-0.5), "INTERSECT", self_intersect=False)
        boolean(shell, bob, "UNION")

    wall_y = WALL / math.cos(math.radians(shape.back_angle))   # back wall thickness measured along Y

    def inner_back(z):
        return shape.back_y(z) - wall_y

    k = math.tan(math.radians(shape.bed_angle))

    def bed_box(x0, x1, y0, y1, z0, z1):
        """Box whose front and back faces are parallel to the print bed (the sloping back), so the
        top edge of a window prints as a flat bridge. Never smaller than the plain box."""
        cut.hull([(x, y, z) for x in (x0, x1) for z in (z0, z1)
                  for y in (y0 - (z - z0) * k, y1 - (z - z1) * k)])

    cut = Acc()
    # opening in the ledge for the LCD module; the ledge strips press the glass border
    cut.box(-CLR, GLASS_W + CLR, y0 - 1, y0 + LEDGE_T + 0.01, MODULE_Z0 - 0.5, MODULE_Z1 + 0.5)
    # right wall: USB x2 window + Ethernet window (split so no bridge is over ~35 mm)
    xr = GLASS_W - 6   # start inside the cavity: the tapered wall is further in at the back
    bed_box(xr, X1 + 1, BOARD_Y1 - 2.8, BOARD_Y1 + 17.2, pi_z(27) - 8.5, pi_z(9) + 8.5)
    bed_box(xr, X1 + 1, BOARD_Y1 - 2.8, BOARD_Y1 + 15.0, pi_z(45.75) - 8.5, pi_z(45.75) + 8.5)
    # top wall: micro-USB power (window fits a plug overmold)
    pc = pi_x(10.6)
    bed_box(pc - 7, pc + 7, BOARD_Y1 - 3.5, BOARD_Y1 + 7.0, GLASS_H, Z1 + 1)
    if BUTTON:
        ButtonGeo(shape).cut_shell(cut)
    if HDMI_CUTOUT:
        hc = pi_x(32.0)
        bed_box(hc - 10, hc + 10, BOARD_Y1 - 3, BOARD_Y1 + 10, GLASS_H, Z1 + 1)
    # top wall vent slots (warm air out) away from the power window
    zt = GLASS_H + CLR
    for i in range(7):
        x = 82 + i * 7
        bed_box(x, x + 2.5, BOARD_Y1 + 0.5, inner_back(Z1) - 3.0, GLASS_H, Z1 + 1)
    # left wall intake slots (cool air in low, out through the top slots and back vents)
    for i in range(5):
        z = 12 + i * 9
        bed_box(X0 - 1, X0 + 12, BOARD_Y1 - 1, inner_back(z + 3) - 3, z, z + 3)
    # back vents in the shape of the Pixel Portal logo, over the Pi
    logo_vents(cut, pi_x(42.5), pi_z(28), 4.0, 3.0, lambda z: (inner_back(z) - 1.5, shape.back_y(z) + 2))
    # rubber-bumper recesses in the foot face
    if FOOT_PAD_D:
        t = math.radians(shape.tilt)
        d, n = (math.cos(t), math.sin(t)), (math.sin(t), -math.cos(t))
        taper = math.tan(math.radians(SIDE_TAPER))
        for u in (10.0, FOOT - 11.0):
            py, pz = shape.F[0] + d[0] * u, shape.F[1] + d[1] * u
            inset_x = 16 + FOOT_PAD_D / 2 + py * taper
            xs = (X0 + inset_x, X1 - inset_x)
            if feet and u < KICK_U + feet.rmax:   # the tilt feet sit near the sides at the front
                xs = (CX - 30, CX + 30)
            for px in xs:
                pts = []
                for k in range(32):
                    ph = 2 * math.pi * k / 32
                    cx, cu = px + FOOT_PAD_D / 2 * math.cos(ph), FOOT_PAD_D / 2 * math.sin(ph)
                    for s in (-1.0, 1.0):   # 1 mm into the wall, 1 mm outside
                        pts.append((cx, py + d[0] * cu + n[0] * s, pz + d[1] * cu + n[1] * s))
                cut.hull(pts)
    if feet:
        for i, (fx0, fx1) in enumerate(feet.xs):
            teardrop(cut, feet.P, feet.rmax + 0.8, up, fx0, fx1)                      # pocket
            if i == 0:   # screw goes in from the left side, threads into an insert on the far side
                teardrop(cut, feet.P, KICK_SCREW_HEAD / 2, up, X0 - 5, fx0 - 3)
                teardrop(cut, feet.P, SCREW_D / 2, up, fx0 - 4, fx0 + 1)
                teardrop(cut, feet.P, INSERT_D / 2, up, fx1 - 1, fx1 + 6)
            else:
                teardrop(cut, feet.P, KICK_SCREW_HEAD / 2, up, fx1 + 3, X1 + 5)
                teardrop(cut, feet.P, SCREW_D / 2, up, fx1 - 1, fx1 + 4)
                teardrop(cut, feet.P, INSERT_D / 2, up, fx0 - 6, fx0 + 1)
    boolean(shell, cut.obj("shell_cut"))

    # screw columns run from the front ledge to the back wall, so nothing hangs in mid-air when printed
    cols = Acc()
    for sx, sz in SCREWS:
        cols.prism_y(circle(sx, sz, COLUMN_D / 2), y0 + 1.0, shape.depth + 5)
    cols_ob = cols.obj("columns")
    # clip them inside the walls (not flush with the outside, which upsets the boolean)
    boolean(cols_ob, shape.outer_obj("columns_clip", grow=-1.0), "INTERSECT", self_intersect=False)
    boolean(shell, cols_ob, "UNION")
    holes = Acc()
    for sx, sz in SCREWS:
        holes.prism_y(circle(sx, sz, INSERT_D / 2), y0 - 1, y0 + INSERT_DEPTH)
    boolean(shell, holes.obj("insert_holes"))

    # small name tag engraved on the sloping back, under the vents
    tz = 2.0
    tag = text_mesh("PIXEL PORTAL", 4.0, 0.8)
    tob = bpy.data.objects.new("tag", tag)
    bpy.context.scene.collection.objects.link(tob)
    tag.transform(Matrix.Rotation(math.radians(180), 4, "Z"))          # readable from behind
    tag.transform(Matrix.Rotation(math.radians(shape.back_angle), 4, "X"))   # lie on the back
    tag.transform(Matrix.Translation((CX, shape.back_y(tz), tz)))
    boolean(shell, tob)
    return shell


# ---------------------------------------------------------------- dummy hardware (renders + fit check only)
def dummies(coll):
    parts = {}

    def add(name, x0, x1, y0, y1, z0, z1):
        a = Acc()
        a.box(x0, x1, y0, y1, z0, z1)
        parts[name] = a.obj(name, coll)

    def add_poly(name, poly, y0, y1):
        a = Acc()
        a.prism_y(poly, y0, y1)
        parts[name] = a.obj(name, coll)

    add_poly("glass", rrect(0, GLASS_W, 0, GLASS_H, GLASS_R), FRONT_T, FRONT_T + GLASS_T)
    add("lcd_module", 2.0, GLASS_W - 9.0, FRONT_T + GLASS_T, FRONT_T + 8.5, MODULE_Z0, MODULE_Z1)
    add("pi_board", pi_x(0), pi_x(85), BOARD_Y0, BOARD_Y1, pi_z(56), pi_z(0))
    add("pi_usb1", pi_x(69), pi_x(87.1), BOARD_Y1, BOARD_Y1 + 16, pi_z(9) - 6.6, pi_z(9) + 6.6)
    add("pi_usb2", pi_x(69), pi_x(87.1), BOARD_Y1, BOARD_Y1 + 16, pi_z(27) - 6.6, pi_z(27) + 6.6)
    add("pi_eth", pi_x(66), pi_x(86.6), BOARD_Y1, BOARD_Y1 + 13.5, pi_z(45.75) - 8, pi_z(45.75) + 8)
    add("pi_power", pi_x(10.6) - 4, pi_x(10.6) + 4, BOARD_Y1, BOARD_Y1 + 3, pi_z(0) - 5, pi_z(0) + 1.2)
    add("pi_hdmi", pi_x(32) - 7.5, pi_x(32) + 7.5, BOARD_Y1, BOARD_Y1 + 6.5, pi_z(0) - 11, pi_z(0) + 1.2)
    add("pi_gpio", pi_x(7), pi_x(58), BOARD_Y1, BOARD_Y1 + 8.5, pi_z(56) + 0.5, pi_z(56) + 5.5)
    for i, (hx, hz) in enumerate([(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]):
        add_poly(f"standoff{i}", circle(pi_x(hx), pi_z(hz), 2.5, 16), FRONT_T + 8.5, BOARD_Y0)
    # plugs, for checking that the port windows let real cables in
    plugs = {
        "plug_usb1": (GLASS_W - 8.3 + 8, X1 + 25, BOARD_Y1 + 3.5, BOARD_Y1 + 12.5, pi_z(9) - 8, pi_z(9) + 8),
        "plug_usb2": (GLASS_W - 8.3 + 8, X1 + 25, BOARD_Y1 + 3.5, BOARD_Y1 + 12.5, pi_z(27) - 8, pi_z(27) + 8),
        "plug_eth": (GLASS_W - 8.3 + 8, X1 + 25, BOARD_Y1 + 0.5, BOARD_Y1 + 13.0, pi_z(45.75) - 7.5, pi_z(45.75) + 7.5),
        "plug_power": (pi_x(10.6) - 5.5, pi_x(10.6) + 5.5, BOARD_Y1 - 2.0, BOARD_Y1 + 5.0, pi_z(0) + 6, Z1 + 25),
    }
    plug_objs = {}
    for name, b in plugs.items():
        a = Acc()
        a.box(*b)
        plug_objs[name] = a.obj(name, coll)
    return parts, plug_objs


def bvh(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


def overlaps(a, b):
    return bool(bvh(a).overlap(bvh(b)))


def inside_volume(container, ob):
    """True if any vertex of ob lies inside the closed mesh container (ray parity)."""
    t = bvh(container)
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        hits, origin, d = 0, p.copy(), Vector((0.0123, 0.0071, 1.0)).normalized()
        while True:
            loc, _n, _i, _dist = t.ray_cast(origin, d)
            if loc is None:
                break
            hits += 1
            origin = loc + d * 1e-4
        if hits % 2 == 1:
            return True
    return False


def manifold_report(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    badl = [e for e in bm.edges if not e.is_manifold]
    for e in badl[:4]:
        mid = (e.verts[0].co + e.verts[1].co) / 2
        print(f"      non-manifold edge near ({mid.x:.1f}, {mid.y:.1f}, {mid.z:.1f}) faces={len(e.link_faces)}")
    bad = len(badl)
    bm.free()
    return bad


def mass_props(obs):
    """Volume (mm³) and centroid of closed meshes, in world coordinates."""
    vol, mom = 0.0, Vector((0, 0, 0))
    for ob in obs:
        me = ob.data
        mw = ob.matrix_world
        for poly in me.polygons:
            vs = [mw @ me.vertices[i].co for i in poly.vertices]
            for i in range(1, len(vs) - 1):
                a, b, c = vs[0], vs[i], vs[i + 1]
                v = a.dot(b.cross(c)) / 6.0
                vol += v
                mom += v * (a + b + c) / 4.0
    return vol, (mom / vol if vol else mom)


def overhang_area(ob, matrix, limit=45.0, min_patch=10.0):
    """mm² of sloping downward-facing surface flatter than `limit` from vertical, above the bed.

    Flat ceilings (bridges over windows and the engraving) don't count: they print fine.
    Patches smaller than min_patch mm² are ignored too."""
    me = ob.data.copy()
    me.transform(matrix)
    zmin = min(v.co.z for v in me.vertices)
    c = math.cos(math.radians(90 - limit))
    total = 0.0
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    bad = {f for f in bm.faces if -0.999 < f.normal.z < -c - 1e-3 and f.calc_center_median().z > zmin + 0.3}
    seen = set()
    for f in bad:
        if f in seen:
            continue
        stack, patch = [f], 0.0
        seen.add(f)
        while stack:
            g = stack.pop()
            patch += g.calc_area()
            for e in g.edges:
                for h in e.link_faces:
                    if h in bad and h not in seen:
                        seen.add(h)
                        stack.append(h)
        if patch >= min_patch:
            total += patch
            if os.environ.get("CASE_DEBUG"):
                cen = matrix.inverted() @ f.calc_center_median()
                print(f"      overhang patch {patch:.0f} mm² near ({cen.x:.1f}, {cen.y:.1f}, {cen.z:.1f}) n.z={f.normal.z:.2f}")
    bm.free()
    bpy.data.meshes.remove(me)
    return total


def stability(shape, bezel, shell, parts, tilt=None, front_pt=None, extra=()):
    """Where the centre of mass sits between the front support and the heel, and how hard a
    push on the screen tips it back. Default: resting on its own foot."""
    dens = PRINT_DENSITY / 1000.0   # g/mm³
    items = []
    for ob in (bezel, shell) + tuple(extra):
        v, c = mass_props([ob])
        items.append((v * dens, c))
    _, c = mass_props([parts["glass"], parts["lcd_module"]])
    items.append((DISPLAY_G, c))
    _, c = mass_props([o for n, o in parts.items() if n.startswith("pi_")])
    items.append((PI_G, c))
    mass = sum(m for m, _ in items)
    com = sum((c * m for m, c in items), Vector((0, 0, 0))) / mass
    t = math.radians(shape.tilt if tilt is None else tilt)
    d = (math.cos(t), math.sin(t))

    def u(p):
        return p[0] * d[0] + p[1] * d[1]

    front = u((com.y, com.z)) - u(front_pt or shape.F)
    back = u(shape.R) - u((com.y, com.z))
    # a push straight into the middle of the screen, pivoting on the heel
    arm = GLASS_H / 2 - shape.R[1]
    tip_n = mass / 1000 * 9.81 * back / arm
    return mass, com, front, back, tip_n


# ---------------------------------------------------------------- export + render
def export_stl(ob, path, matrix):
    me = ob.data.copy()
    me.transform(matrix)
    bb = [v.co for v in me.vertices]
    mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    me.transform(Matrix.Translation((-(mn.x + mx.x) / 2, -(mn.y + mx.y) / 2, -mn.z)))
    tmp = bpy.data.objects.new(ob.name + "_export", me)
    bpy.context.scene.collection.objects.link(tmp)
    for o in bpy.context.scene.objects:
        o.select_set(o is tmp)
    bpy.context.view_layer.objects.active = tmp
    bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, ascii_format=False, apply_modifiers=True)
    size = mx - mn
    bpy.data.objects.remove(tmp, do_unlink=True)
    return size


def set_color(ob, rgba):
    ob.color = rgba


def render(path, cam_loc, target, hide=(), lens=50, size=(1600, 1000), ortho=0.0):
    scn = bpy.context.scene
    for o in scn.objects:
        if o.type == "MESH":
            o.hide_render = o.name in hide
    cam = scn.camera
    cam.location = cam_loc
    d = Vector(target) - Vector(cam_loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO" if ortho else "PERSP"
    cam.data.ortho_scale = ortho or 1.0
    cam.data.lens = lens
    scn.render.resolution_x, scn.render.resolution_y = size
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"
    scn.unit_settings.scale_length = 0.001
    scn.unit_settings.length_unit = "MILLIMETERS"

    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "renders"), exist_ok=True)

    shape = Shape(TILT)
    print(f"profile: tilt {TILT:.0f}°, back slopes {shape.back_angle:.1f}°, depth {shape.top_y:.1f} mm at the top, "
          f"{shape.depth:.1f} mm at the foot")
    print("building bezel…"); bezel = make_bezel(shape)
    print("building inlay…"); inlay = make_inlay()
    feet = TiltFoot(shape) if KICK_ANGLES else None
    print("building back shell…"); shell = make_back_shell(shape, feet)
    foot_obs = []
    if feet:
        print(f"tilt feet: {feet.rmax:.1f} mm radius, faces " +
              ", ".join(f"{f['angle']:.0f}°: {f['d']:.1f} mm from the screw" for f in feet.faces))
        foot_obs = [feet.obj(f"tilt_foot_{i}", x0 + KICK_CLR) for i, (x0, _x1) in enumerate(feet.xs)]
    if BUTTON:
        bg = ButtonGeo(shape)
        cap, carrier = bg.cap_obj("button_cap"), bg.carrier_obj("button_carrier")

    hw = bpy.data.collections.new("hardware (preview only)")
    scn.collection.children.link(hw)
    parts, plugs = dummies(hw)
    if BUTTON:
        switch = bg.switch_obj("switch", hw)

    # ---- fit checks
    print("\n=== FIT CHECK ===")
    problems = 0
    for name, ob in {**parts}.items():
        for part in (bezel, shell):
            if name == "glass":
                continue  # the glass touches the bezel pocket and the shell ledges by design (CLAMP)
            if overlaps(ob, part) or inside_volume(part, ob):
                print(f"  ✗ {name} collides with {part.name}")
                problems += 1
    if BUTTON:
        bad = []
        pressed = GAP_CLICK = BUTTON_GAP + 0.25          # tactile switches click after ≈0.25 mm
        others = [o for n, o in parts.items() if n != "switch"]

        def at(ob, mtx):
            ob.matrix_world = mtx
            bpy.context.view_layer.update()

        at(cap, Matrix.Translation((0.05, 0, 0)))          # resting against the wall
        if overlaps(cap, shell): bad.append("cap rubs in its opening")
        if overlaps(cap, carrier): bad.append("cap hits the carrier")
        if overlaps(cap, switch): bad.append("cap presses the switch at rest")
        at(cap, Matrix.Translation((pressed + 0.05, 0, 0)))
        if overlaps(cap, shell) or overlaps(cap, carrier): bad.append("cap jams before the switch clicks")
        if not overlaps(cap, switch): bad.append("cap doesn't reach the switch")
        at(cap, Matrix.Identity(4))
        at(carrier, Matrix.Translation((0.05, 0, 0)))      # its face rests on the wall by design
        if overlaps(carrier, shell): bad.append("carrier doesn't fit its channel")
        at(switch, Matrix.Translation((-0.05, 0, 0)))      # sits on the pocket floor by design
        if overlaps(switch, carrier): bad.append("switch doesn't fit the carrier")
        hit = [n for n, o in parts.items() if n != "switch" and (overlaps(carrier, o) or overlaps(switch, o))]
        if hit: bad.append("carrier/switch hits " + ", ".join(hit))
        at(switch, Matrix.Identity(4))
        at(carrier, bg.slide_matrix(3.0))
        if not overlaps(carrier, parts["lcd_module"]): bad.append("carrier could slide out with the display in")
        at(carrier, Matrix.Identity(4))
        for b in bad:
            print(f"  ✗ power button: {b}")
        if not bad:
            print(f"  ✓ power button: cap moves {BUTTON_GAP:.2f} mm before touching the switch, clicks it at "
                  f"{GAP_CLICK:.2f} mm (still {BUTTON_PROUD - GAP_CLICK:.2f} mm proud); carrier held in by the display")
        problems += len(bad)
    for name, ob in plugs.items():
        if overlaps(ob, shell):
            print(f"  ✗ {name} is blocked by the back shell")
            problems += 1
        else:
            print(f"  ✓ {name} clears its window")
    ux, uz = USB_TOP
    gap_back = (shape.back_y(uz) - ux) * math.cos(math.radians(shape.back_angle)) - WALL
    print(f"  ✓ clearance behind the USB stack: {gap_back:.1f} mm")
    if feet:
        # turn each foot all the way round in its pocket: it must never touch the shell
        hits = 0
        for k in range(36):
            for fo in foot_obs:
                fo.matrix_world = (Matrix.Translation((0, feet.P[0], feet.P[1])) @ Matrix.Rotation(math.radians(10 * k), 4, "X")
                                   @ Matrix.Translation((0, -feet.P[0], -feet.P[1])))
                bpy.context.view_layer.update()
                hits += overlaps(fo, shell)
        for fo in foot_obs:
            fo.matrix_world = Matrix.Identity(4)
        print(f"  {'✓' if hits == 0 else '✗'} tilt feet turn freely in their pockets" + (f" ({hits} hits)" if hits else ""))
        problems += hits
        if feet.P[0] - 1.08 * (feet.rmax + 0.8) < BEZEL_T + 1.0:
            print("  ✗ tilt-foot pocket reaches the bezel: raise KICK_U")
            problems += 1
    print(f"  {'✓' if problems == 0 else '✗'} {problems} problems")
    for ob in (bezel, inlay, shell, *foot_obs, *((cap, carrier) if BUTTON else ())):
        bad = manifold_report(ob)
        print(f"  {'✓' if bad == 0 else '✗'} {ob.name}: {len(ob.data.polygons)} faces, {bad} non-manifold edges")

    face_down = Matrix.Rotation(math.radians(90), 4, "X")    # bezel front (Y=0) onto the bed
    flange_down = Matrix.Rotation(math.radians(90), 4, "Y")   # +X face onto the bed
    for ob, mtx in ((bezel, face_down), (shell, shape.print_matrix()),
                    *(((cap, flange_down), (carrier, flange_down)) if BUTTON else ())):
        oh = overhang_area(ob, mtx)
        print(f"  {'✓' if oh < 50 else '✗'} {ob.name}: {oh:.0f} mm² of overhang steeper than 45° (as oriented for printing)")

    print("\n=== ON THE DESK ===")
    mass, com, mf, mb, tip = stability(shape, bezel, shell, parts)
    print(f"  ≈{mass:.0f} g assembled; centre of mass {mf:.0f} mm behind the front edge of the foot, "
          f"{mb:.0f} mm in front of the heel")
    print(f"  a push of ≈{tip:.1f} N ({tip / 9.81 * 1000:.0f} g) square on the middle of the screen would tip it back")
    if feet:
        for f in feet.faces[1:]:
            _, _, ff, fb, ft = stability(shape, bezel, shell, parts, f["angle"], feet.contact(f), foot_obs)
            print(f"  on the tilt feet at {f['angle']:.0f}°: centre of mass {ff:.0f} mm behind the feet, "
                  f"{fb:.0f} mm in front of the heel; tips back at ≈{ft:.1f} N")

    # ---- export (oriented for printing)
    stl = os.path.join(HERE, "stl")
    for old in ("stand.stl", "back_shell_10deg.stl", "back_shell_20deg.stl"):
        if os.path.exists(os.path.join(stl, old)):
            os.remove(os.path.join(stl, old))
    sizes = {
        "bezel": export_stl(bezel, os.path.join(stl, "bezel.stl"), face_down),
        "bezel_inlay": export_stl(inlay, os.path.join(stl, "bezel_inlay.stl"), face_down),
        "back_shell": export_stl(shell, os.path.join(stl, "back_shell.stl"), shape.print_matrix()),
    }
    if BUTTON:
        sizes["button_cap"] = export_stl(cap, os.path.join(stl, "button_cap.stl"), flange_down)
        sizes["button_carrier"] = export_stl(carrier, os.path.join(stl, "button_carrier.stl"), flange_down)
    if feet:
        sizes["tilt_foot (print 2)"] = export_stl(foot_obs[0], os.path.join(stl, "tilt_foot.stl"),
                                                  Matrix.Rotation(math.radians(90), 4, "Y"))

    print("\n=== PRINT SIZES (mm) ===")
    for k, v in sizes.items():
        print(f"  {k:22s} {v.x:6.1f} x {v.y:6.1f} x {v.z:6.1f}")
    print(f"  assembled case: {X1 - X0:.1f} W x {Z1 - Z0:.1f} H x {shape.depth:.1f} D "
          f"(upright); {shape.top_y:.1f} mm thick at the top")

    # ---- preview scene
    cols = {
        "bezel": (0.16, 0.10, 0.40, 1), "back_shell": (0.11, 0.07, 0.27, 1), "bezel_inlay": (0.22, 0.96, 1.0, 1),
        "glass": (0.02, 0.02, 0.03, 1), "lcd_module": (0.6, 0.62, 0.66, 1),
        "pi_board": (0.05, 0.45, 0.2, 1), "desk": (0.86, 0.86, 0.89, 1),
        "button_cap": (0.22, 0.96, 1.0, 1), "button_carrier": (1.0, 0.24, 0.94, 1), "switch": (0.15, 0.15, 0.17, 1),
        "tilt_foot_0": (0.22, 0.96, 1.0, 1), "tilt_foot_1": (0.22, 0.96, 1.0, 1),
    }
    desk = Acc()
    desk.box(-600, 800, -600, 800, -2, 0)
    desk = desk.obj("desk")
    for o in scn.objects:
        if o.type != "MESH":
            continue
        base = o.name
        set_color(o, cols.get(base, (0.8, 0.8, 0.82, 1) if base.startswith("pi_") else
                         (1.0, 0.6, 0.1, 0.6) if base.startswith("plug_") else (0.7, 0.7, 0.7, 1)))
    inlay.location.y -= 0.02  # sits in the engraving

    cam_data = bpy.data.cameras.new("cam")
    cam_data.clip_start, cam_data.clip_end = 1, 5000
    cam = bpy.data.objects.new("cam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    scn.render.engine = "BLENDER_WORKBENCH"
    sh = scn.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_shadows = False
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_object_outline = True
    scn.render.film_transparent = False
    scn.world = bpy.data.worlds.new("w")
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.93, 0.93, 0.95)

    rd = os.path.join(HERE, "renders")
    for old in ("on_stand.png", "on_stand_side.png"):
        if os.path.exists(os.path.join(rd, old)):
            os.remove(os.path.join(rd, old))
    plug_names = tuple(plugs)
    hw_names = tuple(parts) + plug_names

    # upright, case coordinates: exploded + port fit
    desk.hide_render = True
    center = (CX, shape.depth / 2, (Z0 + Z1) / 2)
    render(os.path.join(rd, "ports_fit.png"), (CX + 260, -60, 230), center, hide=("bezel_inlay", "desk"))
    if BUTTON:   # from inside, display out of the way: cap, carrier and switch in the side wall
        render(os.path.join(rd, "button_inside.png"), (X0 + 70, -40, 70), (X0 + 4, BUTTON_YZ[0], BUTTON_YZ[1]),
               hide=plug_names + ("bezel", "bezel_inlay", "glass", "lcd_module", "desk"), lens=55, size=(1400, 1000))
    bezel.location.y -= 45
    inlay.location.y -= 45
    with_shell = [shell, *foot_obs, *((cap, carrier) if BUTTON else ())]
    for o in with_shell:
        o.location.y += 55
    render(os.path.join(rd, "exploded.png"), (CX + 240, -300, 170), (CX, 20, 30), hide=plug_names + ("desk", "switch"))
    bezel.location.y += 45
    inlay.location.y += 45
    for o in with_shell:
        o.location.y -= 55
    bpy.context.view_layer.update()   # refresh matrix_world before re-placing objects

    # on the desk, resting on the foot
    m = shape.rest_matrix()
    for o in scn.objects:
        if o.type == "MESH" and o.name != "desk":
            o.matrix_world = m @ o.matrix_world
    bpy.context.view_layer.update()
    mid = (CX, 30, 55)
    render(os.path.join(rd, "desk.png"), (CX - 300, -300, 170), mid, hide=plug_names)
    render(os.path.join(rd, "front.png"), (CX + 60, -420, 120), (CX, 20, 50), hide=plug_names)
    render(os.path.join(rd, "back.png"), (CX + 240, 400, 200), mid, hide=plug_names)
    render(os.path.join(rd, "side.png"), (X1 + 600, 25, 55), (CX, 25, 55), hide=hw_names, ortho=190, size=(1400, 1000))
    if feet:
        steep = feet.faces[-1] if len(feet.faces) > 1 else None
        steep = max(feet.faces, key=lambda f: f["angle"])
        inv = m.inverted()
        m2 = shape.rest_matrix(steep["angle"])
        for o in scn.objects:
            if o.type == "MESH" and o.name != "desk":
                o.matrix_world = m2 @ inv @ o.matrix_world
        for fo in foot_obs:
            fo.matrix_world = m2 @ feet.pose_matrix(steep)
        bpy.context.view_layer.update()
        tag = f"{steep['angle']:.0f}deg"
        render(os.path.join(rd, f"desk_{tag}.png"), (CX - 300, -300, 170), mid, hide=plug_names)
        render(os.path.join(rd, f"side_{tag}.png"), (X1 + 600, 25, 55), (CX, 25, 55), hide=hw_names, ortho=190,
               size=(1400, 1000))
        render(os.path.join(rd, "tilt_feet.png"), (X0 - 140, -170, 30), (X0 + 40, 10, 8), hide=plug_names, lens=60)

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "pixel_portal_case.blend"))
    print("\nDone.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
