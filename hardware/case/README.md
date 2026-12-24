# Pixel Portal case — 5" Touch Display 2 + Raspberry Pi 3 Model B

> **Known problems, not fixed here yet:** the USB/Ethernet windows are in the Pi 4's positions rather than the Pi 3B's, the
> glass is taken as 2 mm thick when it's 0.7 mm, and the switch carrier can't slide in past the button cap. See the
> [slim case](../case-slim/README.md) for corrected figures.

![On the desk](renders/desk.png)

A 3D-printable enclosure in landscape orientation. The back shell is a **wedge with the desk foot built in**,
so the case stands on its own with the screen leaning back 15°. You don't print a separate stand.
Two small **tilt feet** fold out of the foot to lean it back further: 20°, 25° or 30°.
The outline is angular: 45° cut corners, a bevelled front edge and side walls that taper toward the back.
**PIXEL PORTAL** and the pixel portal logo are engraved in the chin, and the back vents are cut in the shape of the logo.

| | |
|---|---|
| Assembled size | 151.4 W × 123.0 H mm; 34 mm deep at the top, 62 mm at the foot |
| Screen angle | 15° on the built-in foot; 20°, 25° or 30° with the tilt feet turned out |
| Fits | Raspberry Pi Touch Display 2 **5-inch** + Raspberry Pi **3 Model B** (also 3B+; the port layout is the same) |
| Ports reachable | micro-USB power (top), 2 × USB stacks + Ethernet (right side) |
| Power button | Printed button cap high on the left side, pressing a 6 × 6 mm tactile switch held in a slide-in carrier |

| 15° (feet tucked in) | 30° (feet out) | Tilt feet |
|---|---|---|
| ![](renders/side.png) | ![](renders/side_30deg.png) | ![](renders/tilt_feet.png) |

| Back (logo vents) | Exploded | Power button, from inside |
|---|---|---|
| ![](renders/back.png) | ![](renders/exploded.png) | ![](renders/button_inside.png) |

## Parts (`stl/`, already oriented for printing)

| File | Print | Notes |
|---|---|---|
| `bezel.stl` | **face down**, no supports | Engraving and countersinks face the bed for a clean front |
| `bezel_inlay.stl` | optional | Same position as the engraving. For multi-color printers load it *as a part* of the bezel and give it a second filament (cyan looks great on purple). Single-color: skip it, or paint the engraving |
| `back_shell.stl` | **on its sloping back** (as exported), no supports | Every downward-facing surface is ≥ 45° or a flat bridge. Longest bridge ≈ 34 mm (top of the USB window) |
| `tilt_foot.stl` | **print 2**, flat side down | 100 % infill or 5+ walls: they carry the case |
| `button_cap.stl` | flange down (as exported), no supports | The cap that sticks out of the left side. Print it in an accent color |
| `button_carrier.stl` | pockets up (as exported), no supports | Holds the tactile switch behind the cap |

Suggested settings: PLA or PETG, 0.2 mm layers, 3 walls, 15–20 % infill, 0.4 mm nozzle.
For the bezel, a 0.12–0.16 mm first-layer height and "ironing" on top layers are optional extras.

### Changing the angle
Each tilt foot turns on an M3 screw and has four flat sides at different distances from the screw.
Lift the front of the case a little and turn both feet the same way until the side with the dots
you want points down:

| Side down | Screen angle |
|---|---|
| tucked in (flush with the foot) | 15° |
| 1 dot | 20° |
| 2 dots | 25° |
| 3 dots | 30° |

The side that's down sits flat on the desk, so the weight of the case keeps the setting. Nothing has to
click into place. If the feet swing about while you carry the case, tighten their screws a little for some friction.

### How steady is it?
The build script estimates the weight and centre of mass (≈340 g with the display and Pi). It then works out
how hard you'd have to push square on the middle of the screen to tip the case back onto its heel.
A normal tap is well under these figures. Steeper angles are less steady, because the weight moves back toward the heel. Stick 10 mm rubber bumpers into the
four recesses on the foot so it doesn't slide. For extra weight, drop a few steel washers into the hollow foot
before you close the case.

| Angle | Centre of mass: distance behind the front support / in front of the heel | Push to tip back |
|---|---|---|
| 15° (built-in foot) | 28 / 32 mm | ≈2.0 N |
| 20° (tilt feet) | 10 / 28 mm | ≈1.7 N |
| 25° (tilt feet) | 14 / 23 mm | ≈1.4 N |
| 30° (tilt feet) | 18 / 17 mm | ≈1.1 N |

If it does get pushed over the front support, it just drops back onto the built-in foot.

## Hardware

| Qty | Item |
|---|---|
| 4 | M3 × 10 mm countersunk (flat-head) screws — bezel to back shell |
| 6 | M3 heat-set inserts, 4.0 mm hole × up to 7 mm long (or use self-tapping screws: set `INSERT_D = 2.6`) |
| 2 | M3 × 20 mm socket- or pan-head screws — tilt-foot axles |
| 4 | M2.5 screws for the Pi — included with the Touch Display 2 |
| 1 | 15-pin to 15-pin display ribbon (the "standard" cable in the display box; the Pi 3B uses this one) |
| 1 | Display power lead (in the box) — goes to the Pi's GPIO 5 V and GND pins |
| 1 | 5 V 2.5 A micro-USB power supply. A **right-angle** micro-USB plug looks tidiest coming out of the top |
| 1 | (optional) 6 × 6 × 5 mm through-hole tactile switch (the common 4-leg kind, 5 mm tall including the plunger), and 2 jumper wires with a female end |
| 4 | (optional) 10 mm self-adhesive rubber bumpers for the foot |

## Assembly
1. Heat-set four inserts into the screw columns of the back shell (soldering iron ~220 °C, press straight in).
   Heat-set the other two into the far side of the tilt-foot pockets: reach in through the pocket opening.
   Hold each tilt foot in its pocket, flat side out, and screw it in from the side of the case.
   Don't tighten fully: the foot must still turn.
2. Connect the 15-pin ribbon to the display, then bolt the Pi to the four posts on the back of the display
   (components facing away from the display) with the M2.5 screws, and plug the ribbon into the Pi's
   **DISPLAY** connector. Connect the power lead to the display and to the Pi GPIO 5 V/GND pins.
3. Lay the bezel face down, drop the display in (glass down). The Pi's USB/Ethernet end goes to the
   **right** when you look at the front, so it lines up with the side windows.
4. Power button (optional). Do this before the display goes in:
   - From inside the back shell, push the **button cap** out through the eight-sided hole in the left side. Its
     flange stops it falling out.
   - Push the tactile switch into the **carrier's** pocket, plunger first, with its four legs through the
     holes in the floor. Solder (or crimp) the two wires to **diagonally opposite** legs: that pair always
     switches, whichever way round the switch went in. Trim the other two legs short.
   - Slide the carrier into the channel behind the cap, from the open (display) side, pocket facing the cap,
     until it stops. Once the display is in, the display blocks the carrier from sliding back out.
   - Plug one wire onto header **pin 5 (GPIO3)** and the other onto **pin 9 (ground)**.
   What it does is in the main README's [Power button](../../README.md#power-button) section.
   The cap moves 0.3 mm before it touches the switch and clicks it at about 0.55 mm. If the cap sticks,
   raise `BUTTON_CLR`. If it rattles or doesn't click, change `BUTTON_GAP`.
5. Put the back shell on and screw it to the bezel from the front with the four M3 screws. The shell's
   ledges press the glass border into the bezel (0.15 mm squeeze). Don't overtighten.
6. Stand it on its foot. Set the screen rotation so the picture is upright:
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
unsupported overhangs in the print orientation, that the tilt feet turn freely, that the power button
cap moves freely and clicks the switch, that its carrier clears the display and Pi (and can't slide out once
the display is in), and the tip-over estimate for each angle.

Handy knobs at the top of the script:
- **Shape:** `TILT` (screen angle on the built-in foot), `FOOT` (foot length: longer is steadier),
  `SIDE_TAPER`, `CORNER_C`, `BEVEL`
- **Tilt feet:** `KICK_ANGLES` (up to three angles; the feet are reshaped to suit), `KICK_U`, `KICK_W`
- **Front:** `TEXT`, `TEXT_SIZE`, `ENGRAVE`, `CHIN`
- **Fit and hardware:** `HDMI_CUTOUT`, `INSERT_D`, `PI_CLEAR`, `FOOT_PAD_D`
- **Power button:** `BUTTON` (False for no button), `BUTTON_YZ` (where it sits), `BUTTON_S` (cap size),
  `BUTTON_CLR` (gap round the cap), `BUTTON_PROUD`, `BUTTON_GAP` (free travel), `SWITCH_H` (5 for a 6 × 6 × 5 mm switch)

The back's slope isn't a knob: the script works it out so the back clears the USB stacks by `PI_CLEAR`.
