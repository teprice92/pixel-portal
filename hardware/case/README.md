# Pixel Portal case — 5" Touch Display 2 + Raspberry Pi 3 Model B

![On the desk](renders/desk.png)

A 3D-printable enclosure in landscape orientation. The back shell is a **wedge with the desk foot built in**,
so the case stands on its own with the screen leaning back 15°. You don't print a separate stand.
The outline is angular: 45° cut corners, a bevelled front edge and side walls that taper toward the back.
**PIXEL PORTAL** and the pixel portal logo are engraved in the chin, and the back vents are cut in the shape of the logo.

| | |
|---|---|
| Assembled size | 151.4 W × 123.0 H mm; 34 mm deep at the top, 62 mm at the foot |
| Screen angle | 15° back (`back_shell.stl`), or print `back_shell_10deg.stl` / `back_shell_20deg.stl` instead |
| Fits | Raspberry Pi Touch Display 2 **5-inch** + Raspberry Pi **3 Model B** (also 3B+; the port layout is the same) |
| Ports reachable | micro-USB power (top), 2 × USB stacks + Ethernet (right side) |

| Side | Back (logo vents) | Exploded |
|---|---|---|
| ![](renders/side.png) | ![](renders/back.png) | ![](renders/exploded.png) |

## Parts (`stl/`, already oriented for printing)

| File | Print | Notes |
|---|---|---|
| `bezel.stl` | **face down**, no supports | Engraving and countersinks face the bed for a clean front. The same bezel fits every back shell |
| `bezel_inlay.stl` | optional | Same position as the engraving. For multi-color printers load it *as a part* of the bezel and give it a second filament (cyan looks great on purple). Single-color: skip it, or paint the engraving |
| `back_shell.stl` | **on its sloping back** (as exported), no supports | 15° screen angle. Every downward-facing surface is ≥ 45° or a flat bridge. Longest bridge ≈ 34 mm (top of the USB window) |
| `back_shell_10deg.stl`, `back_shell_20deg.stl` | same | Print one of these *instead of* `back_shell.stl` for a lower or steeper screen angle |

Suggested settings: PLA or PETG, 0.2 mm layers, 3 walls, 15–20 % infill, 0.4 mm nozzle.
For the bezel, a 0.12–0.16 mm first-layer height and "ironing" on top layers are optional extras.

### How steady is it?
The build script estimates the weight and centre of mass (≈330 g with the display and Pi). It then works out
how hard you'd have to push square on the middle of the screen to tip the case back onto its heel:
about **2 N** (≈200 g of force) at 15°. A normal tap is well under that. Stick 10 mm rubber bumpers into the
four recesses on the foot so it doesn't slide. For extra weight, drop a few steel washers into the hollow foot
before you close the case.

| Angle | Foot margin in front of / behind the centre of mass | Push to tip |
|---|---|---|
| 10° | 22 / 38 mm | ≈2.1 N |
| 15° | 27 / 33 mm | ≈2.0 N |
| 20° | 31 / 29 mm | ≈1.8 N |

## Hardware

| Qty | Item |
|---|---|
| 4 | M3 × 10 mm countersunk (flat-head) screws — bezel to back shell |
| 4 | M3 heat-set inserts, 4.0 mm hole × up to 7 mm long (or use self-tapping screws: set `INSERT_D = 2.6`) |
| 4 | M2.5 screws for the Pi — included with the Touch Display 2 |
| 1 | 15-pin to 15-pin display ribbon (the "standard" cable in the display box; the Pi 3B uses this one) |
| 1 | Display power lead (in the box) — goes to the Pi's GPIO 5 V and GND pins |
| 1 | 5 V 2.5 A micro-USB power supply. A **right-angle** micro-USB plug looks tidiest coming out of the top |
| 4 | (optional) 10 mm self-adhesive rubber bumpers for the foot |

## Assembly
1. Heat-set the four inserts into the screw columns of the back shell (soldering iron ~220 °C, press straight in).
2. Connect the 15-pin ribbon to the display, then bolt the Pi to the four posts on the back of the display
   (components facing away from the display) with the M2.5 screws, and plug the ribbon into the Pi's
   **DISPLAY** connector. Connect the power lead to the display and to the Pi GPIO 5 V/GND pins.
3. Lay the bezel face down, drop the display in (glass down). The Pi's USB/Ethernet end goes to the
   **right** when you look at the front, so it lines up with the side windows.
4. Put the back shell on and screw it to the bezel from the front with the four M3 screws. The shell's
   ledges press the glass border into the bezel (0.15 mm squeeze). Don't overtighten.
5. Stand it on its foot. Set the screen rotation so the picture is upright:
   `bash deploy/install.sh --rotate 90` (or `--rotate 270` if it's upside down).

## Before you print: measure these
The display dimensions come from Raspberry Pi's Touch Display 2 product brief (5" mechanical drawing);
the Pi 3B from its official drawing. A few values aren't on the drawing — check them with calipers and
edit the constants at the top of `build_case.py` if yours differ:

| Constant | Default | What to measure |
|---|---|---|
| `GLASS_T` | 2.0 | Thickness of the cover glass at its edge (where it overhangs the metal plate) |
| `MODULE_Z0 / MODULE_Z1` | 9.25 / 82.21 | The metal back plate is 72.96 mm wide, centered on the 91.46 mm glass |
| `DISPLAY_DEPTH` | 15.9 | Glass front to the ends of the Pi mounting posts |
| `CLR` | 0.4 | Clearance around the glass. Use 0.3 for a tighter fit on a well-tuned printer |
| `DISPLAY_G` | 130 | Weight of the display in grams. Only affects the stability estimate |

Print the bezel first and test-fit the display before printing the larger back shell.

## Changing the design
Everything is generated by one Blender script (Blender 4.2+, tested on 5.3):
```bash
blender --background --factory-startup --python hardware/case/build_case.py
```
It rebuilds the STLs, saves `pixel_portal_case.blend` and renders previews with a dummy display and Pi.
It also prints a fit check: part collisions, plug clearance through each port window, a manifold check,
unsupported overhangs in the print orientation, and the tip-over estimate for each angle.

Handy knobs at the top of the script:
- **Shape:** `TILT` (screen angle), `TILT_VARIANTS` (extra shells to export), `FOOT` (foot length: longer is
  steadier), `SIDE_TAPER`, `CORNER_C`, `BEVEL`
- **Front:** `TEXT`, `TEXT_SIZE`, `ENGRAVE`, `CHIN`
- **Fit and hardware:** `HDMI_CUTOUT`, `INSERT_D`, `PI_CLEAR`, `FOOT_PAD_D`

The back's slope isn't a knob: the script works it out so the back clears the USB stacks by `PI_CLEAR`.
