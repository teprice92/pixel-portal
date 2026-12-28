"""Pixel Portal SLIM case: Raspberry Pi Touch Display 2 (5") + Raspberry Pi 3 Model B.

    pip install numpy manifold3d
    python hardware/case-slim/build_case.py            # STLs + fit check (a few seconds)

Writes stl/*.stl, already oriented for printing, and exits non-zero if a check fails.
render.py (needs `pip install bpy`) makes the pictures from assembled().

Coordinates (mm), as in ../case: X left→right, Y front→back (front of the frame is Y=0),
Z bottom→top along the screen. The glass is X 0..GLASS_W, Z 0..GLASS_H. The Pi's
USB/Ethernet end points right, its micro-USB edge points up.

Shape: a thin FRAME wraps the glass; the SHELL plugs into it from behind (two tongues at the
top, two bumps that click into the frame at the bottom; no screws) and narrows at once into a smaller POD that holds the
Pi and stands on the desk. Everything prints without supports.
"""
from __future__ import annotations

import heapq
import math
import os
import struct
import sys

import numpy as np
from manifold3d import CrossSection, Manifold

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- hardware
# Display: "5″ display" drawing in Raspberry Pi's Touch Display 2 product brief (August 2025).
# Pi 3B: NopSCADlib's RPI3 (github.com/nophead/NopSCADlib, vitamins/pcbs.scad). A Pi 4 has its sockets
# in different places: USB at 9 and 27, Ethernet at 45.75. Don't mix them up.
GLASS_W, GLASS_H, GLASS_R = 143.4, 91.46, 5.0
GLASS_T = 0.7                     # cover glass ("lens") thickness
VIEW_W, VIEW_H = 110.4, 63.1
DISPLAY_DEPTH = 15.9              # glass front to the ends of the Pi standoffs
STANDOFF = 8.5                    # standoffs, measured from the metal back
MODULE_Z0, MODULE_Z1 = 9.25, 82.21  # metal back plate; the glass is free above and below it
MODULE_X0, MODULE_X1 = 12.8, 137.54  # the same, left to right (with the 2 mm tab at the right)
# The Pi's SD-card end sits at the display's ribbon-socket end (left, seen from the front), because that's where the
# Pi's own display socket is. Its USB sockets then end 25.9 mm in from the edge of the glass.
PI_X0, PI_ZTOP = 30.41, 73.73
STANDOFFS = [(x, z) for x in (33.91, 91.91) for z in (21.23, 70.23)]
ETH_AT, USB_AT = 10.25, (29.0, 47.0)  # Pi 3B: socket centres from the micro-USB edge

# ---------------------------------------------------------------- shape
CLR = 0.4                         # clearance round the glass
FRONT_T = 1.6                     # frame front plate
LIP = 2.2                         # how far the frame laps over the glass
SKIRT = 2.8                       # frame side wall
SEAM = 10.8                       # depth of the frame = visible edge thickness
CHAMFER = 1.2                     # front edge
FIT = 0.2                         # shell plug to frame
GLASS_GAP = 0.2                   # play behind the glass: it's thin, so the case must not squeeze it
WALL = 2.4
POD_IN = 8.6                      # how far the pod sits in from the frame at the sides
POD_R = 4.0                       # pod edge radius (runs into a 45° chamfer at the bed)
TILT = 15.0                       # screen angle standing on the pod
HOVER = 7.0                       # gap from desk to the lowest edge of the frame
TOE = 13.0                        # Y of the pod's front, below the frame
HEEL = 66.0                       # Y of the heel (outside)
PI_CLEAR = 2.0                    # space behind the USB stacks
SHOE_ANGLES = (20, 25, 30)        # optional press-on shoes for a steeper lean
SHOE_EXTRA = {20: 4.0, 25: 9.0, 30: 15.0}  # how far each shoe reaches out behind the heel
SHOE_MIN = 3.0
PAD_D = 10.4                      # recesses for 10 mm rubber bumpers

# Two solid bumps on the shell's lower edge click into pockets in the frame. The frame's bottom bar is what bends, over
# its whole length, so nothing thin has to flex. Taller = holds tighter
SNAP_X = (GLASS_W / 2 - 25.0, GLASS_W / 2 + 25.0)
SNAP_W, SNAP_H = 14.0, 0.8
SNAP_PAD = 0.2                    # frame to glass line at the bumps: raised, so the shell can't lift off its bumps
SNAP_PULL = 0.15                  # how far the pockets pull the shell in
RIB_H, RIB_Y = 4.0, 3.0           # rib under the frame's bottom bar: without it the bar bows and the bumps let go
PEG_D, PEG_HOLE, PEG_L = 4.8, 5.2, 6.0   # press-on shoes: pegs with three crush ribs
PEG_RIB = 0.08                    # how far the ribs bite into the hole, per side
TONGUE_X = (28.0, GLASS_W - 28.0)
TONGUE_W, TONGUE_H = 18.0, 1.1
HDMI_CUTOUT = False

TEXT_PX = 0.6                     # wordmark on the top edge (0 = none)
LOGO_PX, LOGO_HOLE = 4.0, 3.0     # logo vents in the back

BUTTON = True
BTN_D, BTN_CLR, BTN_PROUD, BTN_GAP = 11.0, 0.25, 1.0, 0.3
BTN_YZ = (32.0, 48.0)
SWITCH_H, SWITCH_BODY_H = 5.0, 3.5

DISPLAY_G, PI_G = 130.0, 45.0     # for the tip-over estimate only
PRINT_DENSITY = 1.24e-3 * 0.55

# ---------------------------------------------------------------- derived
CX = GLASS_W / 2
B = CLR + SKIRT
X0, X1, Z0, Z1 = -B, GLASS_W + B, -B, GLASS_H + B
OUT_R = GLASS_R + B
GLASS_BACK = FRONT_T + GLASS_T
BOARD_Y0 = FRONT_T + DISPLAY_DEPTH
MODULE_BACK = BOARD_Y0 - STANDOFF  # face of the metal back
BOARD_Y1 = BOARD_Y0 + 1.4
PORT_IN = PI_X0 + 87.1 + 0.5      # inner face of the port wall, just past the USB sockets
PORT_WALL = 1.2
PODX0, PODX1 = X0 + POD_IN, PORT_IN + 2 * PORT_WALL   # the pod ends right at the sockets...
WIDEX1 = X1 - POD_IN              # ...and a 45° cheek carries the shell out to the frame's edge there
PCX = (PODX0 + PODX1) / 2


def pi_x(x): return PI_X0 + x
def pi_z(y): return PI_ZTOP - y


PORTS = {"eth": (pi_z(ETH_AT), 8.0, 13.5), "usb1": (pi_z(USB_AT[0]), 6.6, 16.0), "usb2": (pi_z(USB_AT[1]), 6.6, 16.0)}  # Z centre, half height, depth
# plug slots through the cheek: bottom, top, depth at the bottom (they slope with the print bed). Fins stay between them
SLOTS = [(pi_z(ETH_AT) - 7.6, pi_z(ETH_AT) + 7.6, BOARD_Y1 + 1.6)] + [(pi_z(a) - 7.9, pi_z(a) + 7.9, BOARD_Y1 + .1) for a in USB_AT]
PORT_Z0, PORT_Z1 = (min(c - h for c, h, _ in PORTS.values()), max(c + h for c, h, _ in PORTS.values()))


LOGO = """.....OOOOO.....
...OO.....OO...
..O.........O..
.O...S.......O.
.O.........S.O.
O.............O
O.S...........O
O......F......O
O.....FFF...S.O
O......F......O
O.....F.F.....O
O.....F.F.....O
O.............O
OOOOOOOOOOOOOOO
.BBBBBBBBBBBBB.
BBBBBBBBBBBBBBB""".splitlines()

GLYPHS = {
    "P": "11110 10001 10001 11110 10000 10000 10000", "I": "111 010 010 010 010 010 111",
    "X": "10001 10001 01010 00100 01010 10001 10001", "E": "11111 10000 10000 11110 10000 10000 11111",
    "L": "10000 10000 10000 10000 10000 10000 11111", "O": "01110 10001 10001 10001 10001 10001 01110",
    "R": "11110 10001 10001 11110 10100 10010 10001", "T": "11111 00100 00100 00100 00100 00100 00100",
    "A": "01110 10001 10001 11111 10001 10001 10001", " ": "00 00 00 00 00 00 00"}


# ---------------------------------------------------------------- solids
def hull(pts): return Manifold.hull_points(np.asarray(pts, dtype=np.float64))
def union(ms): return sum(ms, Manifold())


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def rrect(x0, x1, z0, z1, r, n=16):
    return [(cx + r * math.cos(math.radians(a0 + 90 * i / n)), cz + r * math.sin(math.radians(a0 + 90 * i / n)))
            for cx, cz, a0 in ((x1 - r, z1 - r, 0), (x0 + r, z1 - r, 90), (x0 + r, z0 + r, 180), (x1 - r, z0 + r, 270))
            for i in range(n + 1)]


def at_y(poly, y): return [(x, y, z) for x, z in poly]
def prism_y(poly, y0, y1): return hull(at_y(poly, y0) + at_y(poly, y1))
def prism_z(poly, z0, z1): return hull([(x, y, z) for x, y in poly for z in (z0, z1)])
def prism_x(poly, x0, x1): return hull([(x, y, z) for y, z in poly for x in (x0, x1)])


def rod(p, q, r0, r1=None, n=48):
    """Cylinder / cone from p to q."""
    p, q = np.array(p, float), np.array(q, float)
    d = (q - p) / np.linalg.norm(q - p)
    a = np.cross(d, (1, 0, 0) if abs(d[0]) < .9 else (0, 1, 0)); a /= np.linalg.norm(a)
    b = np.cross(d, a)
    r1 = r0 if r1 is None else r1
    return hull([c + r * (math.cos(t) * a + math.sin(t) * b) for c, r in ((p, r0), (q, r1))
                 for t in np.linspace(0, 2 * math.pi, n, endpoint=False)])


# ---------------------------------------------------------------- side profile (Y, Z)
T = math.radians(TILT)
DESK_D, DESK_N = np.array((math.cos(T), math.sin(T))), np.array((math.sin(T), -math.cos(T)))   # along / into the desk
DESK_C = np.dot((SEAM, Z0), DESK_N) + HOVER                      # desk line: p·DESK_N = DESK_C


def desk_z(y): return (y * DESK_N[0] - DESK_C) / -DESK_N[1]


def _solve_back():
    """Back line through the heel, clearing a socket of USB height anywhere up to PORT_Z1."""
    hy, hz = HEEL, desk_z(HEEL)
    uy, uz = BOARD_Y1 + 16.0, 71.33
    lo, hi = 0.0, math.radians(40)
    for _ in range(60):
        a = (lo + hi) / 2
        gap = (hy - uy) * math.cos(a) + (hz - uz) * math.sin(a)
        lo, hi = (a, hi) if gap > PI_CLEAR + WALL else (lo, a)
    return a


BACK_A = _solve_back()
BACK_N = np.array((math.cos(BACK_A), math.sin(BACK_A)))          # outward normal of the back = down when printing
BACK_C = float(np.dot((HEEL, desk_z(HEEL)), BACK_N))
UP = -BACK_N
TOP_A = BACK_A + math.radians(45.5)                              # steepest top facet that prints without support
TOP_N = np.array((math.cos(TOP_A), math.sin(TOP_A)))
TOP_C = float(np.dot((SEAM, Z1), TOP_N))


def back_y(z): return (BACK_C - z * BACK_N[1]) / BACK_N[0]


def _area(p): return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def isect(l0, l1):
    return np.linalg.solve(np.array((l0[0], l1[0])), np.array((l0[1], l1[1])))


def pod(inset, r, x1=None):
    """Pod grown inward by `inset`: rounded edges, 45° chamfers where it meets the print bed."""
    x1 = PODX1 if x1 is None else x1
    e, s2 = inset + r, inset + r * math.sqrt(2)
    lines = [(TOP_N, TOP_C - e), (BACK_N, BACK_C - s2), (DESK_N, DESK_C - e), (np.array((-1.0, 0)), -(TOE + inset) - r)]
    top, back, desk, toe = lines
    front = (np.array((-1.0, 0)), -(SEAM + 1.0))
    # above the frame's lower edge the pod starts inside the flare; below it, at the toe
    upper = [isect(front, top), isect(top, back), isect(back, desk), isect(desk, toe), isect(toe, (np.array((0, 1.0)), 6.0))]
    ball = Manifold.sphere(r, 32)
    out = []
    for y, z in upper:
        for x in (PODX0 + e, x1 - e):
            tip = Manifold.hull_points(np.array([(x + dx, y + BACK_N[0] * r * math.sqrt(2) + 0 * dx, z + BACK_N[1] * r * math.sqrt(2))
                                                for dx in (-.01, .01)] + [(x, y, z), (x, y + .01, z), (x, y, z + .01)]))
            out.append(Manifold.batch_hull([ball.translate((x, y, z)), tip]))
    body = Manifold.batch_hull(out)
    # the hull spans from the toe to the frame; keep only what is behind the toe below the flare
    return body - box(X0 - 9, X1 + 9, -50, TOE + inset, -90, Z0 + 1)


def flare(inset=0.0):
    """From the frame's outline at the seam, 45° inwards to the pod."""
    d = POD_IN
    k = inset * math.sqrt(2)
    run = d * 1.1                                                        # a touch steeper than 45°: prints clean
    top_in = run / math.tan(TOP_A)
    r = OUT_R - inset
    a = rrect(X0 + inset, X1 - inset, Z0 + inset, Z1 - inset, r)
    y0 = SEAM - (k - inset if inset else 0)
    b = rrect(X0 + inset + d, X1 - inset - d, Z0 + inset + d, Z1 - inset - top_in, 0.6)
    return hull(at_y(a, y0) + at_y(b, y0 + run))


def body(inset, r, inset_flare=None):
    """Pod + flare, with the 45° cheek on the port side."""
    i = inset * 1.5                                                      # the slanted wall, measured along Y
    y1 = SEAM + (X1 - PODX1) * 1.1 - i
    x = PODX1 - inset
    keep = prism_z([(X0 - 20, -60), (X1 + 60, -60), (X1 + 60, y1 - (X1 + 60 - x) * 1.1),
                    (x - 9, y1 + 9.9), (X0 - 20, y1 + 9.9)], -120, 160)      # runs on into the pod's rounded edge: no ledge
    wide = (flare(inset if inset_flare is None else inset_flare) + pod(inset, r, WIDEX1)) ^ keep
    return wide + pod(inset, r)


def shear_box(x0, x1, y0, y1, z0, z1, both=False):
    """Box whose front face (a ceiling while printing) is parallel to the bed, so it bridges."""
    k = math.tan(BACK_A)
    return hull([(x, y, z) for x in (x0, x1) for z in (z0, z1)
                 for y in (y0 - (z - z0) * k, y1 + ((z1 - z) * k if both else 0))])


# ---------------------------------------------------------------- parts
def snap(x):
    """A bump on the shell's lower edge. Gentle ramp in, steeper one out."""
    top, w, h = -(CLR - FIT), SNAP_W / 2, SNAP_H
    prof = [(4.6, 0), (6.4, h), (7.2, h), (7.2 + h, 0)]
    return hull([(x + k * (w - t), y, top - t) for k in (-1, 1) for y, t in prof]
                + [(x + k * w, y, top + .5) for k in (-1, 1) for y, t in (prof[0], prof[3])])


def make_frame():
    c = CHAMFER
    body = hull(at_y(rrect(X0 + c, X1 - c, Z0 + c, Z1 - c, OUT_R - c), 0) + at_y(rrect(X0, X1, Z0, Z1, OUT_R), c)
                + at_y(rrect(X0, X1, Z0, Z1, OUT_R), SEAM))
    body -= prism_y(rrect(-CLR, GLASS_W + CLR, -CLR, GLASS_H + CLR, GLASS_R + CLR), FRONT_T, SEAM + 1)
    f = FRONT_T - 0.4                                                    # 45° flare, 0.4 mm land at the glass
    body -= hull(at_y(rrect(LIP - f, GLASS_W - LIP + f, LIP - f, GLASS_H - LIP + f, 3.0 + f), -.001)
                 + at_y(rrect(LIP, GLASS_W - LIP, LIP, GLASS_H - LIP, 3.0), f))
    body -= prism_y(rrect(LIP, GLASS_W - LIP, LIP, GLASS_H - LIP, 3.0), f - .01, FRONT_T + 1)
    # stiffening rib under the bottom bar, behind the front edge; ends run out at 45°
    body += hull([(x, y, z) for k, z in ((0, Z0 + .5), (0, Z0), (RIB_H, Z0 - RIB_H)) for x in (OUT_R + k, GLASS_W - OUT_R - k)
                  for y in (RIB_Y + k * 1.1, SEAM - .2 * k / RIB_H)])
    top = -(CLR - FIT)
    for x in SNAP_X:
        w = SNAP_W / 2 + .4
        body += prism_x([(2.7, Z0 + 1), (2.7, -CLR), (3.0, -SNAP_PAD), (SEAM - .6, -SNAP_PAD), (SEAM, -SNAP_PAD - .6), (SEAM, Z0 + 1)], x - w - 3, x + w + 3)
        y = 7.2 + SNAP_H - SNAP_PULL                                     # this corner rests on the bump's 45° back
        body -= prism_x([(4.0, 0), (6.0, top - SNAP_H - .2), (y - .4, top - SNAP_H - .2), (y, -SNAP_PAD), (y, 0)], x - w, x + w)
    # fingertip notch behind the rib: pull down here to open the case
    body -= box(CX - 9, CX + 9, SEAM - 2.2, SEAM + 1, Z0 - 1.2, Z0 + .8)
    for x in TONGUE_X:                                                   # slots for the shell's tongues
        w = TONGUE_W / 2 + 0.4
        body -= box(x - w, x + w, 5.5, 8.6, GLASS_H, GLASS_H + CLR + TONGUE_H + 0.3)
    if TEXT_PX:
        body -= wordmark(TEXT_PX, 0.5)
    return body


def wordmark(px, depth):
    """PIXEL PORTAL on the top edge, reads from the front."""
    cells, col = [], 0
    for ch in "PIXEL PORTAL":
        rows = GLYPHS[ch].split()
        cells += [(col + c, r) for r, row in enumerate(rows) for c, v in enumerate(row) if v == "1"]
        col += len(rows[0]) + 1
    x0, y0 = CX - (col - 1) * px / 2, (SEAM + CHAMFER + 7 * px) / 2
    o = 0.02
    return union([box(x0 + c * px - o, x0 + (c + 1) * px + o, y0 - (r + 1) * px - o, y0 - r * px + o, Z1 - depth, Z1 + 1)
                  for c, r in cells])


class Button:
    """Printed cap + slide-in carrier for a 6 × 6 × 5 mm tactile switch, in the pod's left wall.
    u = up while printing (towards the screen), v across it; the cap moves along X."""
    FL, FT, W, FLOOR, RAIL, S = 2.0, 1.5, 1.4, 1.5, 1.6, 0.2
    PIN, SOLDER = 1.0, 1.8       # radius of the holes for the switch's legs, and of their wide end

    def __init__(self):
        self.c = np.array(BTN_YZ)
        self.u, self.v = UP, np.array((-UP[1], UP[0]))
        self.xw = PODX0 + 2.8
        self.R = BTN_D / 2 + self.FL
        self.xp = self.xw + self.FT + BTN_GAP                            # plunger top
        self.t = self.FT + BTN_GAP + SWITCH_H + self.FLOOR
        self.h = self.R + 0.3 + self.W
        self.xb = self.xw + self.t + self.S + self.RAIL
        # the grip tab reaches to 0.8 mm behind the display, which then keeps the carrier in
        self.tab = (self.c[0] - (MODULE_BACK + 0.8) - 4 * abs(self.v[0])) / abs(self.u[0])

    def yz(self, a, b): return tuple(self.c + a * self.u + b * self.v)
    def rect(self, u0, u1, v0, v1): return [self.yz(a, b) for a, b in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
    def disc(self, r, a=0, b=0, n=64):
        return [self.yz(a + r * math.cos(t), b + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, n, endpoint=False)]

    def add(self): return prism_x(self.rect(-60, self.h + self.S, -(self.h + self.S + 2), self.h + self.S + 2), PODX0 + 1, self.xb)

    def cut(self):
        s, h = self.S, self.h
        return union([prism_x(self.disc(BTN_D / 2) + [self.yz(BTN_D / 2, k * BTN_D * .207) for k in (-1, 1)],   # flat top: prints clean
                              PODX0 - 5, self.xw + .01),
                      prism_x(self.rect(-(h + s), 60, -(h + s), h + s), self.xw, self.xw + self.t + s)
                      ^ box(-99, 99, MODULE_BACK, 99, -99, 99),
                      prism_x(self.rect(-3.6, 60, -4.4, 4.4), self.xw + self.t, self.xb + 1)])

    def cap(self):
        r, c = BTN_D / 2 - BTN_CLR, 0.8
        xf = PODX0 - BTN_PROUD
        a = hull([(xf, *p) for p in self.disc(r - c)] + [(x, *p) for x in (xf + c, self.xw + .3) for p in self.disc(r)])
        return a + prism_x(self.disc(self.R), self.xw, self.xw + self.FT)

    def carrier(self):
        h, w, back, c = self.h, self.h - .15, self.xw + self.t - .1, 1.0  # 0.35 mm a side in the channel, 0.3 front to back
        a = hull([(x, *p) for x in (self.xw, back) for p in self.rect(-h + c, h, -w, w)]
                 + [(x, *p) for x in (self.xw + c, back - c) for p in self.rect(-h, h, -w + c, w - c)])   # tapered nose
        a += prism_x(self.rect(0, self.tab, -4, 4), self.xw, back)
        a -= prism_x(self.disc(self.R + .3), self.xw - 1, self.xw + self.FT + 1.0)
        a -= prism_x(self.rect(-h - 1, 0, -self.R - .3, self.R + .3), self.xw - 1, self.xw + self.FT + 1.0)   # open nose: slides past the cap's flange
        a -= prism_x(self.rect(-3.15, 3.15, -3.7, 3.7), self.xp, self.xp + SWITCH_H)
        for a0 in (-2.25, 2.25):
            for b0 in (-3.25, 3.25):
                a -= prism_x(self.disc(self.PIN, a0, b0, 24), self.xp + SWITCH_H - .5, self.xw + self.t + 1)
                a -= hull([(x, *p) for x, r in ((back - .9, self.PIN), (back + .1, self.PIN + (self.SOLDER - self.PIN) / .9))
                           for p in self.disc(r, a0, b0, 24)])          # flared at the back: room for the iron and the solder
        return a

    def switch(self):
        xb = self.xp + SWITCH_H
        return prism_x(self.rect(-3, 3, -3, 3), xb - SWITCH_BODY_H, xb) + prism_x(self.disc(1.75), self.xp, xb - 1)




def foot_pt(y, off=0.0):
    """Point on the foot face at depth y, moved `off` out of the case."""
    p = np.array((y, desk_z(y))) + DESK_N * off
    return p


SHOE_PEGS = [(PCX - 38, 38.0), (PCX + 38, 38.0)]   # either side of the logo vents


def foot_span():
    """Y of the first and last point of the flat foot face."""
    e, s2 = POD_R, POD_R * math.sqrt(2)
    toe = isect((DESK_N, DESK_C - e), (np.array((-1.0, 0)), -TOE - e)) + DESK_N * e
    heel = isect((DESK_N, DESK_C - e), (BACK_N, BACK_C - s2)) + DESK_N * e
    return toe, heel


def pads(front_y, back_y_, normal, z_of, xs):
    out = []
    for y in (front_y, back_y_):
        p = np.array((y, z_of(y)))
        for x in xs:
            out.append(rod((x, *(p - normal * 1.0)), (x, *(p + normal * 1.0)), PAD_D / 2))
    return union(out)


def make_shell(btn, snaps=True):
    outer = body(0, POD_R) - box(X0 - 9, X1 + 9, -9, SEAM, Z0 - 9, Z1 + 9)
    # plug that enters the frame and sits just behind the free strips of glass above and below the LCD
    f = CLR - FIT
    y_glass = GLASS_BACK + GLASS_GAP
    plug = prism_y(rrect(-f, GLASS_W + f, -f, GLASS_H + f, GLASS_R + f), y_glass, SEAM + 1)

    # cavity: display-sized mouth, then hollow. Its two front ledges slope so they need no support
    m0, m1 = MODULE_Z0 - .5, MODULE_Z1 + 2.0                              # extra at the top: room to tip the shell in
    up, lo = math.radians(46), BACK_A + math.radians(46)
    far = 90.0
    led = [(y_glass - 1, m0), (y_glass - 1, m1), (y_glass + 5.5, m1), (y_glass + 5.5 + 40 * math.tan(up), m1 + 40), (far, m1 + 40),
           (far, -60), (y_glass + 4 + (m0 + 60) * math.tan(lo), -60), (y_glass + 4, m0)]
    mask = Manifold.extrude(CrossSection([led if _area(led) > 0 else led[::-1]]), 200).transform(   # (Y,Z) polygon extruded along X
        np.array([[0, 0, 1, X0 - 20], [1, 0, 0, 0], [0, 1, 0, 0]], float))
    mouth = box(-f, GLASS_W + f, y_glass - 1, SEAM + .5, 1.5, GLASS_H - 1.0)
    inner = body(WALL, POD_R - WALL, WALL + .4) + mouth
    # room for the USB/Ethernet sockets right up to the thin port wall
    inner += box(pi_x(66), PORT_IN, BOARD_Y0 - 1.0, BOARD_Y1 + 17.0, PORT_Z0 - 1.4, PORT_Z1 + 1.4) ^ outer
    # shadow line at the seam: hides small mismatches and gives room to swing the shell in
    outer -= box(X0 - 9, X1 + 9, SEAM - 1, SEAM + .4, Z0 - 9, Z1 + 9) - prism_y(
        rrect(X0 + .5, X1 - .5, Z0 + .5, Z1 - .5, OUT_R - .5), SEAM - 2, SEAM + 1)
    # stays solid between the display and the plug slots; thinner where the display's mounting brackets stick out
    inner -= box(PORT_IN, X1, MODULE_BACK + 3.6, 60, PORT_Z0 - 5, PORT_Z1 + 3)
    inner -= box(PORT_IN, X1, MODULE_BACK + .8, 60, 26.5, 65)
    solid = outer + plug
    shell = solid - (inner ^ mask)

    add, cut = [], []
    pc = pi_x(10.6)
    # power: a pocket behind the screen, so the plug and cable stay out of sight
    add.append(shear_box(pc - 9.3, pc + 9.3, 13.9, far, 75.6, 100))
    cut.append(shear_box(pc - 7.5, pc + 7.5, 16.9, far, 77.2, 92.3))
    cut.append(shear_box(pc - 6.5, pc + 6.5, 16.2, 26.0, 74, 78))
    if HDMI_CUTOUT:
        cut.append(shear_box(pi_x(32) - 10, pi_x(32) + 10, BOARD_Y1 - 1, BOARD_Y1 + 10, 76, 110))
    if btn:
        add.append(btn.add())
        cut.append(btn.cut())
    for x, y in SHOE_PEGS:                                               # holes for the optional shoes' pegs
        p, q = foot_pt(y, 1), foot_pt(y, -PEG_L - 3)
        r = rod((x, *p), (x, *q), 4.4)
        add.append(Manifold.batch_hull([r, r.translate((0, *(BACK_N * 60)))]))
        cut.append(rod((x, *p), (x, *foot_pt(y, -PEG_L - .6)), PEG_HOLE / 2))
    if add:
        shell += (union(add) ^ body(.6, POD_R - .6)) - box(X0 - 9, X1 + 9, -9, SEAM, Z0 - 9, Z1 + 9)
    # ports: a slot through the cheek per socket, open to the side and the back, then a close-fitting opening
    # (the thin web's front edges print as line ends stepping out 0.5 mm a layer, so they stay square)
    for z0, z1, y0 in SLOTS:
        cut.append(shear_box(PORT_IN + PORT_WALL, X1 + 5, y0, BOARD_Y1 + 17.4, z0, z1))
        cut.append(shear_box(PODX1, X1 + 5, y0, 70, z0, z1))
    for c, h, d in PORTS.values():
        cut.append(box(PORT_IN - 1.5, PODX1 + .01, BOARD_Y1 - .5, BOARD_Y1 + d + .6, c - h - .6, c + h + .6))
    # warm air out: slots in the top facet, hidden behind the screen
    for i in range(9):
        x = 58 + i * 6
        cut.append(shear_box(x, x + 2.6, 27.5, 34, 74, 110) ^ (pod(-1, POD_R + 1) - pod(WALL + 1, 1)))
    # cool air in: ducts through the toe, in the shadow under the screen
    duct = [tuple(foot_pt(y, -o)) for y, o in ((TOE - 3, 4.0), (42, 4.0), (42, 7.6), (TOE - 3, 7.6))]   # parallel to the foot
    for i in range(9):
        x = PCX + (i - 4) * 6.0
        cut.append(prism_x(duct, x - 1.5, x + 1.5))
    # logo vents
    lw, lh = len(LOGO[0]) * LOGO_PX, len(LOGO) * LOGO_PX
    lc = 41.0
    for r, row in enumerate(LOGO):
        for c, ch in enumerate(row):
            if ch != ".":
                x = PCX + lw / 2 - (c + 1) * LOGO_PX + (LOGO_PX - LOGO_HOLE) / 2     # reads from behind
                z = lc + lh / 2 - (r + 1) * LOGO_PX
                cut.append(box(x, x + LOGO_HOLE, back_y(z) - 5.0, back_y(z) + 3, z, z + LOGO_HOLE))
    toe, heel = foot_span()
    cut.append(pads(toe[0] + PAD_D / 2 + 1, heel[0] - PAD_D / 2 - 1, DESK_N, desk_z, (PODX0 + 14, PODX1 - 14)))
    shell -= union(cut)
    if snaps:
        shell += union([snap(x) for x in SNAP_X])
    # tongues, chamfered so the shell can be tipped in top edge first
    for x in TONGUE_X:
        w, z = TONGUE_W / 2, GLASS_H + f
        shell += hull([(x + sx * (w - .6 * k), y, zz) for sx in (-1, 1)
                       for k, y, zz in ((0, 5.9, z - 1), (0, 8.2, z - 1), (0, 5.9, z), (0, 8.2, z),
                                        (1, 6.5, z + TONGUE_H), (1, 7.6, z + TONGUE_H))])
    return shell


def make_shoe(angle):
    """Wedge that presses onto the underside of the pod and leans it back to `angle`. Longer at the back for grip."""
    toe, heel = foot_span()
    extra = SHOE_EXTRA[angle]
    d = math.radians(angle)
    sd, sn = np.array((math.cos(d), math.sin(d))), np.array((math.sin(d), -math.cos(d)))
    c = float(np.dot(heel, sn)) + SHOE_MIN                              # shoe's own desk line
    r = 1.2
    top_f, top_b = toe + DESK_D * -1.0, heel + DESK_D * 2.0
    back = heel + sd * (extra + 2) 
    pts = [top_f + DESK_N * r, top_b + DESK_N * r]
    bot = lambda p: p + sn * (c - r - float(np.dot(p, sn)))
    pts += [bot(top_f + DESK_D * 1.5), bot(back)]
    ball = Manifold.sphere(r, 24)
    e = r + 3.0
    cyl = [ball.translate((x, *p)) for p in pts for x in (PODX0 + e, PODX1 - e)]
    shoe = Manifold.batch_hull(cyl)
    shoe -= prism_x([toe - DESK_D * 30, heel + DESK_D * 60, heel + DESK_D * 60 - DESK_N * 30, toe - DESK_D * 30 - DESK_N * 30],
                    X0 - 9, X1 + 9)
    for x, y in SHOE_PEGS:
        q, t, e = foot_pt(y, 1.5), foot_pt(y, -PEG_L + .8), foot_pt(y, -PEG_L)
        shoe += rod((x, *q), (x, *t), PEG_D / 2) + rod((x, *t), (x, *e), PEG_D / 2, PEG_D / 2 - .8)
        for k in range(3):
            a = math.radians(90 + 120 * k)
            rr = PEG_HOLE / 2 + PEG_RIB - .5
            dx, dd = rr * math.cos(a), DESK_D * rr * math.sin(a)
            shoe += rod((x + dx, *(q + dd)), (x + dx, *(t + dd)), .5, n=16) + rod((x + dx, *(t + dd)), (x + dx * .7, *(e + dd * .7)), .5, .2, n=16)
    zf = lambda y: (y * sn[0] - c) / -sn[1]
    fy, by = bot(top_f)[0] + PAD_D / 2 + 3, bot(back)[0] - PAD_D / 2 - .5
    shoe -= pads(fy, by, sn, zf, (PODX0 + 14, PODX1 - 14))
    front, rear = bot(top_f + DESK_D * 1.5) + sn * r, bot(back) + sn * r
    return shoe, sn, c, front, rear


# ---------------------------------------------------------------- dummy hardware
def dummies():
    y1, m = BOARD_Y1, MODULE_BACK
    (ez, eh, ed), (az, ah, ad), (bz, bh, bd) = PORTS["eth"], PORTS["usb1"], PORTS["usb2"]
    d = {
        "glass": prism_y(rrect(0, GLASS_W, 0, GLASS_H, GLASS_R), FRONT_T, GLASS_BACK),
        "lcd_module": box(MODULE_X0, MODULE_X1, GLASS_BACK, m, MODULE_Z0, MODULE_Z1)
        # the four mounting brackets on the metal back, 3 mm high
        + union([box(x - a, x + a, m - .1, m + 3, z - c, z + c)
                 for x, a, c in ((19.85, 5, 9), (123.55, 9, 5)) for z in (20.23, 71.23)]),
        "pi_board": box(pi_x(0), pi_x(85), BOARD_Y0, y1, pi_z(56), pi_z(0)),
        "pi_usb1": box(pi_x(69), pi_x(87.1), y1, y1 + ad, az - ah, az + ah),
        "pi_usb2": box(pi_x(69), pi_x(87.1), y1, y1 + bd, bz - bh, bz + bh),
        "pi_eth": box(pi_x(66), pi_x(87.1), y1, y1 + ed, ez - eh, ez + eh),
        "pi_power": box(pi_x(10.6) - 4, pi_x(10.6) + 4, y1, y1 + 3, pi_z(0) - 5, pi_z(0) + 1.2),
        "pi_hdmi": box(pi_x(32) - 7.5, pi_x(32) + 7.5, y1, y1 + 6.5, pi_z(0) - 11, pi_z(0) + 1.2),
        # header with jumper housings plugged on (14 mm) and room for the wires to bend
        "pi_gpio": box(pi_x(7), pi_x(58), y1, y1 + 24, pi_z(56) + .5, pi_z(56) + 5.5),
        "pi_sd": box(pi_x(-2.5), pi_x(12), BOARD_Y0 - 1.5, BOARD_Y0, pi_z(34), pi_z(22)),
    }
    for i, (hx, hz) in enumerate(((3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5))):
        d[f"standoff{i}"] = rod((pi_x(hx), m, pi_z(hz)), (pi_x(hx), BOARD_Y0, pi_z(hz)), 2.5)
    face = PORT_IN + PORT_WALL + .05                                     # where a plug's moulding stops
    pc = pi_x(10.6)
    y = BOARD_Y1 + 1.5
    plugs = {
        "plug_usb_a": box(face, X1 + 25, y1 + .5, y1 + 8.5, az - 7.5, az + 7.5),
        "plug_usb_b": box(face, X1 + 25, y1 + 8.6, y1 + 16.6, bz - 7.5, bz + 7.5),
        "plug_eth": box(pi_x(86.6), X1 + 25, y1 + 2, y1 + 13, ez - 7, ez + 7),
        "plug_power": box(pc - 5.5, pc + 5.5, y - 3.5, y + 3.5, 76, 102),
        "plug_power_right_angle": box(pc - 5.5, pc + 5.5, y - 3.5, y + 3.5, 76, 87) + box(pc - 5.5, pc + 5.5, y, 60, 79.5, 87),
    }
    return d, plugs


# ---------------------------------------------------------------- checks + export
def rot_x(a, pivot=(0.0, 0.0), shift=(0.0, 0.0)):
    """3×4 matrix: turn by a (radians) about X at (y, z) = pivot, then shift."""
    c, s = math.cos(a), math.sin(a)
    m = np.array(((c, -s), (s, c)))
    t = np.array(pivot) - m @ np.array(pivot) + np.array(shift)
    return np.array([[1, 0, 0, 0], [0, c, -s, t[0]], [0, s, c, t[1]]], float)


FACE_DOWN = rot_x(math.pi / 2)
BACK_DOWN = rot_x(-math.pi / 2 - BACK_A)
X_DOWN = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0]], float)     # +X face onto the bed


def tris(m):
    g = m.to_mesh()
    return np.asarray(g.vert_properties)[:, :3][np.asarray(g.tri_verts)].astype(float)


def overhang(m, limit=45.0):
    """mm² of downward surface flatter than `limit`, off the bed. Flat ceilings (bridges) don't count."""
    t = tris(m)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    a = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(2 * a, 1e-12)
    zc = t[:, :, 2].mean(1)
    bad = (nz < -math.sin(math.radians(limit)) - .02) & (nz > -.999) & (zc > t[:, :, 2].min() + .7) & (a > .02)
    return a[bad].sum(), t[bad], a[bad]   # edges rounded by up to 1.5 mm on the bed are ignored too


def bridge(m):
    """Span of the widest flat ceiling (short side of each connected patch)."""
    t = np.round(tris(m), 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ok = (n[:, 2] < -.999 * np.linalg.norm(n, axis=1)) & (t[:, :, 2].mean(1) > t[:, :, 2].min() + .3)
    patches = []
    for tri in t[ok]:
        keys = {tuple(v) for v in tri}
        joined = [q for q in patches if q & keys]
        patches = [q for q in patches if not q & keys] + [keys.union(*joined)]
    return max((min(np.ptp(np.array(list(q)), axis=0)[:2]) for q in patches), default=0)


def write_stl(m, name, matrix):
    m = m.transform(matrix)
    b = m.bounding_box()
    m = m.translate((-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2]))
    t = tris(m).astype("<f4")
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, t
    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    with open(os.path.join(HERE, "stl", name + ".stl"), "wb") as fh:
        fh.write(b"\0" * 80 + struct.pack("<I", len(t)) + rec.tobytes())
    return (b[3] - b[0], b[4] - b[1], b[5] - b[2])


def bar_stiffness(frame, e=2000.0, n=145):
    """N per mm, per bump, to bend the frame's bottom bar away (both bumps at once): with corners that turn freely, and rigid
    ones. The truth is in between. Beam model, PETG."""
    xs = np.linspace(0, GLASS_W, n)
    h, k = xs[1], np.zeros((2 * n, 2 * n))
    for i in range(n - 1):
        x = min(max((xs[i] + xs[i + 1]) / 2, OUT_R), GLASS_W - OUT_R)
        a = sz = szz = 0.0
        cut = (frame ^ box(x - 1, x + 1, -1, 20, Z0 - 9, 8)).transform(np.array([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, -x]], float))
        for p in cut.slice(0).to_polygons():
            p = np.array(p); q = np.roll(p, -1, 0); c = p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]
            a += c.sum() / 2; sz += ((p[:, 1] + q[:, 1]) * c).sum() / 6
            szz += ((p[:, 1] ** 2 + p[:, 1] * q[:, 1] + q[:, 1] ** 2) * c).sum() / 12
        k[2 * i:2 * i + 4, 2 * i:2 * i + 4] += e * (szz - sz ** 2 / a) / h ** 3 * np.array(
            [[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h], [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]])
    at = [2 * int(round(x / h)) for x in SNAP_X]
    out = []
    for held in ((0, 2 * n - 2), (0, 1, 2 * n - 2, 2 * n - 1)):
        free = [d for d in range(2 * n) if d not in held]
        f, u = np.zeros(2 * n), np.zeros(2 * n)
        f[at] = 1
        u[free] = np.linalg.solve(k[np.ix_(free, free)], f[free])
        out.append(1 / u[at[0]])
    return out


def centroid(m):
    t = tris(m)
    v = np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    return (v[:, None] * t.sum(1) / 4).sum(0) / v.sum()


def assembled():
    btn = Button() if BUTTON else None
    parts = {"frame": make_frame(), "shell": make_shell(btn)}
    if btn:
        parts["button_cap"], parts["button_carrier"] = btn.cap(), btn.carrier()
    shoes = {a: make_shoe(a) for a in SHOE_ANGLES}
    hw, plugs = dummies()
    if btn:
        hw["switch"] = btn.switch()
    return parts, shoes, hw, plugs, btn


def main():
    parts, shoes, hw, plugs, btn = assembled()
    frame, shell = parts["frame"], parts["shell"]
    fails = []

    def check(ok, good, bad=None):
        print(f"  {'✓' if ok else '✗'} {good if ok else (bad or good)}")
        if not ok:
            fails.append(bad or good)

    def hit(a, b): return (a ^ b).volume()

    print(f"back slopes {math.degrees(BACK_A):.1f}°")
    print("=== FIT ===")
    everything = {**parts, **{f"shoe_{a}": s[0] for a, s in shoes.items()}}
    for n, m in everything.items():
        pieces = [p for p in m.decompose() if p.volume() > .01]
        check(len(pieces) == 1, f"{n}: one closed solid", f"{n}: {len(pieces)} separate pieces")
    pull = union([box(x - 9, x + 9, 7, SEAM, -1.2, 0) for x in SNAP_X])      # the pockets press on the bumps on purpose
    check(hit(frame - pull, shell) < .01 and hit(frame, shell) < 1.5, f"frame and shell only touch at the bumps ({hit(frame, shell):.2f} mm³ of pull)",
          f"frame/shell overlap {hit(frame - pull, shell):.2f} mm³, bumps {hit(frame, shell):.2f} mm³")
    for n, m in hw.items():
        for pn, p in parts.items():
            if n == "glass" and pn == "shell":
                continue                                                 # checked below
            v = hit(m, p.translate((.05, 0, 0)) if pn in ("button_cap", "button_carrier") and n == "switch" else p)
            if n == "switch" and pn == "button_carrier":
                v = hit(m.translate((-.05, 0, 0)), p)
            if v > .01:
                check(False, "", f"{n} hits {pn}: {v:.2f} mm³")
    check(hit(hw["glass"], shell) < .01, "shell doesn't squeeze the glass")
    check(hit(hw["glass"].translate((0, GLASS_GAP + .1, 0)), shell) > 1, f"glass is held front and back, with {GLASS_GAP} mm of play")
    for n, x, z in [(f"hole {i}", x, z) for i, (x, z) in enumerate(STANDOFFS)]:
        near = min(math.hypot(pi_x(a) - x, pi_z(b) - z) for a in (3.5, 61.5) for b in (3.5, 52.5))
        check(near < .05, f"Pi {n} is on its standoff", f"Pi {n} is {near:.2f} mm off its standoff")
    for n, m in plugs.items():
        v = hit(m, shell) + hit(m, frame)
        check(v < .01, f"{n} fits", f"{n} blocked: {v:.1f} mm³")
    check(plugs["plug_power_right_angle"].bounding_box()[5] < Z1, "right-angle power plug stays below the top of the screen")

    # take the closed shell off: search for any path (swing, slide out, slide down) that never touches
    flex = union([box(x - 12, x + 12, 2, SEAM + 1, -CLR, 0) for x in SNAP_X])   # the raised pads give way with the bar
    inner = (frame - flex) + hw["lcd_module"] + union([m for n, m in hw.items() if n.startswith(("pi_", "stand"))])
    bare = make_shell(btn, snaps=False)                                  # the bumps are meant to touch: checked on their own below
    heap, seen, ok, widest = [(0, 0, 0, 0)], {(0, 0, 0)}, False, 0
    while heap and len(seen) < 6000 and not ok:
        _, ang, y, z = heapq.heappop(heap)                               # steps of 1°, 0.2 mm, 0.2 mm
        ok, widest = y >= 60, max(widest, ang)                           # 12 mm clear of the frame at the top
        for q in ((ang + 1, y, z), (ang - 1, y, z), (ang, y + 1, z), (ang, y - 1, z), (ang, y, z + 1), (ang, y, z - 1),
                  (ang, y + 1, z + 1), (ang + 1, y, z + 1), (ang + 1, y + 1, z)):
            if q in seen or not (0 <= q[0] <= 25 and -3 <= q[1] and -4 <= q[2] <= 25):
                continue
            seen.add(q)
            if hit(inner, bare.transform(rot_x(math.radians(q[0]), (SEAM, Z1 - 1), (q[1] * .2, -q[2] * .2)))) < .15:
                heapq.heappush(heap, (-3 * q[1] - 2 * q[2] - min(q[0], 12), *q))
    check(ok, f"shell tips in past the Pi, tongues first (swings {widest}° at most)", "no way to tip the shell in")
    check(hit(frame, shell.translate((0, 1.0, 0))) > 1, "tongues hold the top of the shell")
    grip = SNAP_H + CLR - FIT - SNAP_PAD
    check(all(hit(snap(x).translate((0, .5, 0)), frame) > 1 for x in SNAP_X), f"bumps catch by {grip:.2f} mm")
    stiff = bar_stiffness(frame)
    check(grip * stiff[0] * 2 > 5, f"bottom bar takes {grip * stiff[0]:.0f} to {grip * stiff[1]:.0f} N per bump to let go",
          f"bottom bar bends too easily: {grip * stiff[0]:.1f} N per bump lets go")
    wall = (frame ^ box(SNAP_X[0] - .5, SNAP_X[0] + .5, 6, 7.5, Z0 - 1, -CLR)).volume() / 1.5
    check(wall > 1.6, f"frame is still {wall:.1f} mm thick behind the bumps")
    for a, (sh, *_) in shoes.items():
        v = hit(sh, shell)
        check(.2 < v < 8, f"{a}° shoe presses on: ribs bite {v:.1f} mm³", f"{a}° shoe overlaps the shell by {v:.1f} mm³")
    neck = min((shell ^ box(70, 71, y, y + .2, 80, Z1 + 1)).volume() / .2 for y in np.arange(4, SEAM + 6, .4))
    check(neck > WALL, f"top bar is at least {neck:.1f} mm thick where it joins the shell", f"top bar's neck is only {neck:.1f} mm thick, less than the shell's walls")
    # the ribbon goes from the display's socket round the Pi's SD-card end to the Pi's display socket
    ribbon = box(pi_x(-8), pi_x(-3), MODULE_BACK + .5, BOARD_Y1 + 8, pi_z(37), pi_z(19))
    check(hit(ribbon, shell + (parts["button_carrier"] if btn else Manifold())) < .01, "room for the ribbon to bend round the Pi")
    if btn:
        cap, car, sw = parts["button_cap"], parts["button_carrier"], hw["switch"]
        p = BTN_GAP + .25
        at = lambda m, x: m.translate((x, 0, 0))
        check(hit(at(cap, .05), shell) < .01 and hit(at(cap, p + .05), shell + car) < .01, "button cap slides freely")
        check(hit(at(cap, .05), sw) < .01 and hit(at(cap, p + .05), sw) > .1, "cap clicks the switch, and rests clear of it")
        check(hit(at(car, .05), shell) < .01, "switch carrier fits its channel")
        seat = hit(at(sw, .1), car) / .1                                 # what the switch pushes on when the button is pressed
        check(seat > 20, f"carrier backs the switch with {seat:.0f} of its 36 mm²")
        check(hit(car.translate((0, *(UP * 1.5))), hw["lcd_module"]) > .1, "display keeps the carrier in")
        way = [(3.9, d) for d in range(40, -1, -1)] + [(x, 0) for x in np.arange(3.8, 0, -.2)]   # down the channel, then out
        out = max(hit(cap.translate((x, *(UP * d))), shell) for x, d in way)
        check(out < .01, "cap goes in through the carrier's channel", f"cap can't be put in: {out:.1f} mm³")
        seated = shell + at(cap, .05)                                    # the cap is already in when the carrier follows
        out = max(hit((car + at(sw, -.02)).translate((.05, *(UP * d))), seated) for d in np.arange(0, 40, .5))
        check(out < .01, "carrier and switch slide in past the cap", f"carrier can't be slid in: {out:.1f} mm³")

    print("=== PRINT ===")
    beds = {"frame": FACE_DOWN, "shell": BACK_DOWN, "button_cap": X_DOWN, "button_carrier": X_DOWN}
    beds |= {f"shoe_{a}": rot_x(math.radians(-a)) for a in shoes}
    for n, m in everything.items():
        o, bt, ba = overhang(m.transform(beds[n]))
        if n == "shell":                                                 # small on purpose: 1.2 mm tongues, edges of the thin port web
            inv = np.linalg.inv(np.vstack((beds[n], (0, 0, 0, 1))))
            c = bt.mean(1) @ inv[:3, :3].T + inv[:3, 3]
            small = (c[:, 2] > GLASS_H + .1) & (c[:, 1] < SEAM) | (c[:, 0] > PORT_IN - 2) & (abs(c[:, 1] - BOARD_Y1) < 2.5) & (c[:, 2] > 15)
            for x, y in SHOE_PEGS:                                       # and the roofs of the peg holes
                small |= np.hypot(c[:, 0] - x, (c[:, 1:] - foot_pt(y)) @ DESK_D) < PEG_HOLE / 2 + .2
            print(f"    (shell: {ba[small].sum():.0f} mm² of tiny ledges not counted: tongues, port edges, insert holes)")
            o, bt, ba = ba[~small].sum(), bt[~small], ba[~small]
        size = write_stl(m, n, beds[n])
        w = bridge(m.transform(beds[n]))
        check(o < 60, f"{n}: {size[0]:.0f} × {size[1]:.0f} × {size[2]:.0f} mm, {m.volume() / 1000:.0f} cm³, "
                      f"{o:.0f} mm² steep overhang, widest flat ceiling {w:.0f} mm", f"{n}: {o:.0f} mm² of overhang")
        if o >= 60 or os.environ.get("CASE_DEBUG"):
            inv = np.linalg.inv(np.vstack((beds[n], (0, 0, 0, 1))))
            for i in np.argsort(-ba)[:8]:
                c = inv @ np.append(bt[i].mean(0), 1)
                nn = np.cross(bt[i][1] - bt[i][0], bt[i][2] - bt[i][0]); nn /= np.linalg.norm(nn)
                nn = inv[:3, :3] @ nn
                print(f"      {ba[i]:.1f} mm² near ({c[0]:.0f}, {c[1]:.0f}, {c[2]:.0f}) facing ({nn[0]:.2f}, {nn[1]:.2f}, {nn[2]:.2f})")

    print("=== ON THE DESK ===")
    items = [(DISPLAY_G, centroid(hw["glass"] + hw["lcd_module"])), (PI_G, centroid(hw["pi_board"] + hw["pi_usb1"] + hw["pi_usb2"] + hw["pi_eth"]))]
    items += [(m.volume() * PRINT_DENSITY, centroid(m)) for m in parts.values()]
    toe, heel = foot_span()
    under = shell ^ prism_x([tuple(toe + DESK_D * 1), tuple(heel - DESK_D * 1), tuple(heel - DESK_D * 1 - DESK_N * 1.0),
                             tuple(toe + DESK_D * 1 - DESK_N * 1.0)], PODX0 + 25, PODX1 - 25)
    print(f"  foot face {under.volume() / ((heel - toe) @ DESK_D - 2) / (PODX1 - PODX0 - 50) * 100:.0f}% solid between the pads")
    for ang in (TILT, *shoes):
        it, f, h = list(items), toe, heel
        if ang in shoes:
            s = shoes[ang]
            it.append((s[0].volume() * PRINT_DENSITY, centroid(s[0]))); f, h = s[3], s[4]
        mass = sum(i[0] for i in it)
        com = sum(i[0] * i[1] for i in it)[1:] / mass
        t = math.radians(ang)
        d, scr = np.array((math.cos(t), math.sin(t))), np.array((0, GLASS_H / 2))
        fr, bk = np.dot(com - f, d), np.dot(h - com, d)
        push = mass / 1000 * 9.81 * bk / (scr[1] - h[1])
        check(fr > 8 and push > 1.5, f"{ang:.0f}°: {mass:.0f} g, balance point {fr:.0f} mm behind the front / {bk:.0f} mm ahead of the heel, "
                                     f"tips back at ≈{push:.1f} N")
    b = (frame + shell).bounding_box()
    print(f"  size {b[3] - b[0]:.1f} W × {Z1 - Z0:.1f} screen height, edge {SEAM:.1f}, {b[4]:.1f} deep at the heel")
    print(f"\n{len(fails)} problems")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
