"""Pixel Portal case: Raspberry Pi Touch Display 2 (5") + Raspberry Pi 3 Model B.

Run headless with Blender 4.2+ (tested with 5.3):
    blender --background --factory-startup --python hardware/case/build_case.py

Outputs (next to this script):
    stl/bezel.stl         front frame, print FACE DOWN (already oriented)
    stl/bezel_inlay.stl   optional 2nd-color fill for the engraving (same placement as bezel)
    stl/back_shell.stl    rear shell, print BACK DOWN (already oriented)
    stl/stand.stl         desk stand, tilts the case back STAND_TILT degrees
    renders/*.png         preview renders with dummy display + Pi for fit checking
    pixel_portal_case.blend

Coordinates while modelling (mm): X = left→right, Y = front→back (front face of
the bezel is Y=0), Z = bottom→top. The display glass occupies X 0..GLASS_W,
Z 0..GLASS_H. The display is used in LANDSCAPE: portrait-bottom (ribbon connector
end) points to the right, so the Pi's USB/Ethernet face the right side and its
micro-USB power faces the top.

Display figures: Raspberry Pi Touch Display 2 product brief (5" mechanical drawing).
Pi 3B figures: official Pi 3B mechanical drawing (85 x 56 board, 58 x 49 holes).
Values marked MEASURE are estimates: check them on your parts with calipers.
"""
from __future__ import annotations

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
CORNER_R = 6.0                    # outer corner radius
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

STAND_TILT = 12.0                 # degrees the case leans back on the stand
STAND_W = 100.0

# derived
BEZEL_T = FRONT_T + GLASS_T - CLAMP
DEPTH = FRONT_T + DISPLAY_DEPTH + 1.4 + 16.0 + PI_CLEAR + WALL   # glass..standoffs..board..USB..air..wall
X0, X1 = -SIDE, GLASS_W + SIDE
Z0, Z1 = -CHIN, GLASS_H + TOP
CX = GLASS_W / 2

# Pi 3B placement in case coords (see module docstring): Pi x (from DSI end) -> X, Pi y (from power edge) -> Z
PI_X0 = 47.99           # X of the Pi edge at the DSI end
PI_ZTOP = 73.73         # Z of the Pi power edge (y = 0)
BOARD_Y0 = FRONT_T + DISPLAY_DEPTH  # board rests on the standoffs
BOARD_Y1 = BOARD_Y0 + 1.4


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
        junk = [v for v in res.get("geom_interior", []) + res.get("geom_unused", []) if isinstance(v, bmesh.types.BMVert)]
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


# ---------------------------------------------------------------- parts
def make_bezel():
    acc = Acc()
    acc.prism_y(rrect(X0, X1, Z0, Z1, CORNER_R), 0, BEZEL_T)
    bez = acc.obj("bezel")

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


def logo_vents(acc, cx, cz, px, hole, y0, y1):
    lh, lw = len(LOGO) * px, len(LOGO[0]) * px
    for r, row in enumerate(LOGO):
        for c, ch in enumerate(row):
            if ch in "OSFB":
                x = cx - lw / 2 + c * px + (px - hole) / 2
                z = cz + lh / 2 - (r + 1) * px + (px - hole) / 2
                acc.box(x, x + hole, y0, y1, z, z + hole)


def make_back_shell():
    y0, y1 = BEZEL_T, DEPTH
    acc = Acc()
    acc.prism_y(rrect(X0, X1, Z0, Z1, CORNER_R), y0, y1)
    shell = acc.obj("back_shell")

    cut = Acc()
    inner_back = y1 - WALL
    # main cavity. Its front edges slope at 45° so the glass-clamping ledges print
    # without supports (the shell prints back-down, so they'd otherwise be overhangs).
    yl = y0 + LEDGE_T
    zb = Z0 + WALL            # cavity floor in the chin
    zt = GLASS_H + CLR        # cavity ceiling
    m0, m1 = MODULE_Z0 - 0.5, MODULE_Z1 + 0.5
    prof = [(yl, m0), (yl, m1), (yl + (zt - m1), zt), (inner_back, zt), (inner_back, zb), (yl + (m0 - zb), zb)]
    cut.hull([(x, y, z) for (y, z) in prof for x in (-CLR, GLASS_W + CLR)])
    # opening in the ledge for the LCD module; the ledge strips press the glass border
    cut.box(-CLR, GLASS_W + CLR, y0 - 1, y0 + LEDGE_T + 0.01, MODULE_Z0 - 0.5, MODULE_Z1 + 0.5)
    # right wall: USB x2 window + Ethernet window (split so no bridge is over ~35 mm)
    cut.box(GLASS_W, X1 + 1, BOARD_Y1 - 2.8, BOARD_Y1 + 17.2, pi_z(27) - 8.5, pi_z(9) + 8.5)
    cut.box(GLASS_W, X1 + 1, BOARD_Y1 - 2.8, BOARD_Y1 + 15.0, pi_z(45.75) - 8.5, pi_z(45.75) + 8.5)
    # top wall: micro-USB power (window fits a plug overmold)
    pc = pi_x(10.6)
    cut.box(pc - 7, pc + 7, BOARD_Y1 - 3.5, BOARD_Y1 + 7.0, GLASS_H, Z1 + 1)
    if HDMI_CUTOUT:
        hc = pi_x(32.0)
        cut.box(hc - 10, hc + 10, BOARD_Y1 - 3, BOARD_Y1 + 10, GLASS_H, Z1 + 1)
    # top wall vent slots (warm air out) away from the power window
    for i in range(7):
        x = 82 + i * 7
        cut.box(x, x + 2.5, BOARD_Y1 + 0.5, inner_back - 3, GLASS_H, Z1 + 1)
    # left wall intake slots (cool air in low, out through the top slots and back vents)
    for i in range(5):
        z = 12 + i * 9
        cut.box(X0 - 1, 0, BOARD_Y1 - 1, inner_back - 3, z, z + 3)
    # back vents in the shape of the Pixel Portal logo, over the Pi
    logo_vents(cut, pi_x(42.5), pi_z(28), 4.0, 3.0, inner_back - 1, y1 + 1)
    shell_cut = cut.obj("shell_cut")

    # screw columns (union), then their insert holes
    cols = Acc()
    for sx, sz in SCREWS:
        cols.prism_y(circle(sx, sz, COLUMN_D / 2), y0 + 1.0, inner_back + 0.5)  # starts inside the solid ledge/border
    boolean(shell, shell_cut)
    boolean(shell, cols.obj("columns"), "UNION")
    holes = Acc()
    for sx, sz in SCREWS:
        holes.prism_y(circle(sx, sz, INSERT_D / 2), y0 - 1, y0 + INSERT_DEPTH)
    # small name tag on the back
    boolean(shell, holes.obj("insert_holes"))
    tag = text_mesh("PIXEL PORTAL", 4.0, 1.0)
    tob = bpy.data.objects.new("tag", tag)
    bpy.context.scene.collection.objects.link(tob)
    tag.transform(Matrix.Rotation(math.radians(180), 4, "Z"))   # readable from behind
    tag.transform(Matrix.Translation((CX, y1, -12)))
    boolean(shell, tob)
    return shell


def case_on_stand_matrix():
    """Case placement on the stand: front-bottom edge at stand (Y=0, Z=pz), leaning back."""
    t = math.radians(STAND_TILT)
    pz = 3.0 + DEPTH * math.sin(t) + 0.5   # keeps the back-bottom corner above the stand floor
    return (Matrix.Translation((0, 0, pz))
            @ Matrix.Rotation(-t, 4, "X")
            @ Matrix.Translation((0, 0, CHIN)))


def make_stand():
    t = math.radians(STAND_TILT)
    m = case_on_stand_matrix()
    # profile in YZ, extruded along X
    back_y = 68
    prof = [(-4, 0), (back_y, 0), (back_y, 52), (back_y - 16, 52), (-4, 14.5)]
    acc = Acc()
    x0, x1 = CX - STAND_W / 2, CX + STAND_W / 2
    acc.hull([(x, y, z) for (y, z) in prof for x in (x0, x1)])
    stand = acc.obj("stand")
    # pocket: the case's outer box (+0.3 mm), placed as it sits on the stand
    pocket = Acc()
    pocket.box(X0 - 20, X1 + 20, -0.3, DEPTH + 0.3, Z0 - 0.3, Z1 + 40)
    pob = pocket.obj("pocket")
    pob.data.transform(m)
    boolean(stand, pob)
    # rubber-foot recesses (10 mm bumpers, 1 mm deep)
    feet = Acc()
    for fx in (x0 + 10, x1 - 10):
        for fy in (6, back_y - 8):
            pts = [(fx + 5.2 * math.cos(a), fy + 5.2 * math.sin(a)) for a in [2 * math.pi * i / 32 for i in range(32)]]
            feet.hull([(x, y, z) for (x, y) in pts for z in (-1, 1.0)])
    boolean(stand, feet.obj("feet"))
    return stand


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


def render(path, cam_loc, target, hide=(), lens=50, size=(1600, 1000)):
    scn = bpy.context.scene
    for o in scn.objects:
        if o.type == "MESH":
            o.hide_render = o.name in hide
    cam = scn.camera
    cam.location = cam_loc
    d = Vector(target) - Vector(cam_loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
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

    print("building bezel…"); bezel = make_bezel()
    print("building inlay…"); inlay = make_inlay()
    print("building back shell…"); shell = make_back_shell()
    print("building stand…"); stand = make_stand()

    hw = bpy.data.collections.new("hardware (preview only)")
    scn.collection.children.link(hw)
    parts, plugs = dummies(hw)

    # ---- fit checks
    print("\n=== FIT CHECK ===")
    problems = 0
    for name, ob in {**parts}.items():
        for part in (bezel, shell):
            if name == "glass" and part is bezel:
                continue  # glass touches the bezel pocket by design
            if name == "glass" and part is shell:
                continue  # the ledge clamps the glass by design (CLAMP)
            if overlaps(ob, part) or inside_volume(part, ob):
                print(f"  ✗ {name} collides with {part.name}")
                problems += 1
    for name, ob in plugs.items():
        if overlaps(ob, shell):
            print(f"  ✗ {name} is blocked by the back shell")
            problems += 1
        else:
            print(f"  ✓ {name} clears its window")
    gap_back = (DEPTH - WALL) - (BOARD_Y1 + 16)
    print(f"  ✓ clearance behind the USB stack: {gap_back:.1f} mm")
    print(f"  {'✓' if problems == 0 else '✗'} {problems} problems")
    for ob in (bezel, inlay, shell, stand):
        bad = manifold_report(ob)
        print(f"  {'✓' if bad == 0 else '✗'} {ob.name}: {len(ob.data.polygons)} faces, {bad} non-manifold edges")

    # ---- export (oriented for printing)
    stl = os.path.join(HERE, "stl")
    face_down = Matrix.Rotation(math.radians(90), 4, "X")    # bezel front (Y=0) onto the bed
    back_down = Matrix.Rotation(math.radians(-90), 4, "X")   # shell back onto the bed
    sizes = {
        "bezel": export_stl(bezel, os.path.join(stl, "bezel.stl"), face_down),
        "bezel_inlay": export_stl(inlay, os.path.join(stl, "bezel_inlay.stl"), face_down),
        "back_shell": export_stl(shell, os.path.join(stl, "back_shell.stl"), back_down),
        "stand": export_stl(stand, os.path.join(stl, "stand.stl"), Matrix.Identity(4)),
    }
    print("\n=== PRINT SIZES (mm) ===")
    for k, v in sizes.items():
        print(f"  {k:12s} {v.x:6.1f} x {v.y:6.1f} x {v.z:6.1f}")
    print(f"  assembled case: {X1 - X0:.1f} W x {Z1 - Z0:.1f} H x {DEPTH:.1f} D")

    # ---- preview scene
    cols = {
        "bezel": (0.16, 0.10, 0.40, 1), "back_shell": (0.11, 0.07, 0.27, 1), "bezel_inlay": (0.22, 0.96, 1.0, 1),
        "stand": (1.0, 0.24, 0.94, 1), "glass": (0.02, 0.02, 0.03, 1), "lcd_module": (0.6, 0.62, 0.66, 1),
        "pi_board": (0.05, 0.45, 0.2, 1),
    }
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
    sh.show_shadows = True
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_object_outline = True
    scn.render.film_transparent = False
    scn.world = bpy.data.worlds.new("w")
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.93, 0.93, 0.95)

    rd = os.path.join(HERE, "renders")
    plug_names = tuple(plugs)
    center = (CX, DEPTH / 2, (Z0 + Z1) / 2)
    render(os.path.join(rd, "front.png"), (CX - 140, -330, 110), (CX, 10, 35), hide=plug_names + ("stand",))
    render(os.path.join(rd, "back.png"), (CX + 190, 380, 150), center, hide=plug_names + ("stand",))
    render(os.path.join(rd, "ports_fit.png"), (CX + 260, -60, 230), center, hide=("bezel_inlay", "stand"))

    # exploded view
    bezel.location.y -= 45
    inlay.location.y -= 45
    shell.location.y += 55
    stand.hide_render = True
    render(os.path.join(rd, "exploded.png"), (CX + 230, -300, 160), (CX, 15, 30), hide=plug_names + ("stand",))
    bezel.location.y += 45
    inlay.location.y += 45
    shell.location.y -= 55
    bpy.context.view_layer.update()   # refresh matrix_world before re-placing objects

    # on the stand
    m = case_on_stand_matrix()
    for o in scn.objects:
        if o.type == "MESH" and o.name != "stand":
            o.matrix_world = m @ o.matrix_world
    stand.hide_render = False
    bpy.context.view_layer.update()
    render(os.path.join(rd, "on_stand.png"), (CX - 190, -290, 190), (CX, 25, 60), hide=plug_names)
    render(os.path.join(rd, "on_stand_side.png"), (CX + 330, 20, 70), (CX, 25, 50), hide=plug_names)

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "pixel_portal_case.blend"))
    print("\nDone.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
