# Pixel Portal slim case: 5" Touch Display 2 + Raspberry Pi 3 Model B

![On the desk](renders/desk.png)

A thinner, cleaner alternative to the [original case](../case/README.md), for the same display and Pi.
A narrow frame wraps the glass. Behind it the case steps in to a smaller pod that holds the Pi and stands
on the desk, so from the front you see the screen and not much else.

| | Slim | Original |
|---|---|---|
| Size of the face | **149.8 × 97.9 mm** | 151.4 × 123.0 mm |
| Visible edge | **10.8 mm** | the full depth of the case |
| Screws on the front | **none** (2, underneath) | 4 |
| Power cable | plugs in behind the screen | sticks out of the top edge |
| USB/Ethernet | one close-fitting opening per socket, in a shallow recess | two large windows |
| Depth at the desk | 64 mm | 62 mm |
| Screen angle | 15°, or a screw-on shoe for 20°, 25° or 30° | 15°, or fold-out feet for 20°, 25°, 30° |

What you give up: changing the angle means swapping a shoe with two screws instead of turning a foot, there's
no name on the front (it's small, on the top edge), and there's no HDMI opening unless you set `HDMI_CUTOUT`.

| Back | Side | Leaning back 30° |
|---|---|---|
| ![](renders/back.png) | ![](renders/side.png) | ![](renders/lean.png) |

| Exploded | Inside the shell | Underneath |
|---|---|---|
| ![](renders/exploded.png) | ![](renders/inside.png) | ![](renders/underside.png) |

> **Shells printed before 24 December 2026 don't fit a Pi 3B.** Their port openings were in the Pi 4's positions, and
> they were made for 2 mm glass when it's 0.7 mm, so the screen sat loose. Print the new `shell.stl`. The frame, cap and
> shoes haven't changed.
>
> **Check the Pi's direction before printing the shell.** The Pi bolts to the display either way round. This case needs
> its USB end at the display's ribbon-socket end. Then the USB sockets end about **8 mm** in from the edge of the glass.
> If it's about **26 mm**, the Pi is the other way round and this shell won't fit.

The corrected shell hasn't been test-printed; the script checks the fit on the computer only.

## Parts (`stl/`, already oriented for printing)

| File | Notes |
|---|---|
| `frame.stl` | Face down. The bed gives it a clean front |
| `shell.stl` | On its back. The biggest print: 149 × 103 × 60 mm |
| `button_cap.stl`, `button_carrier.stl` | Power button. The cap looks good in cyan |
| `shoe_20.stl`, `shoe_25.stl`, `shoe_30.stl` | Optional: print the one angle you want |

PLA or PETG, 0.2 mm layers, 3 walls, 15 % infill, no supports. The front edges of the port openings and the two
tongues along the top step out over air a little; they're small enough to print, if not perfectly smooth.

## Hardware

| Qty | Item |
|---|---|
| 2 | M3 × 8 mm countersunk screws: frame to shell, from below |
| 2 | M3 heat-set inserts, 4.0 mm hole, up to 6 mm long |
| 2 + 2 | One more pair of each if you use a shoe |
| 4 | 10 mm rubber bumpers. Recommended: they stop it sliding when you tap |
| | Pi screws, ribbon, power lead, 6 × 6 × 5 mm tactile switch and wires: as for the [original](../case/README.md#hardware) |

A **right-angle micro-USB plug** pointing backwards stays completely hidden from the front. A straight one works,
but its cable shows above the screen.

## Assembly
1. Heat-set two inserts into the shell's front lip, from below. For a shoe, set two more in the foot.
2. Power button, **before the display goes in**, in this order:
   - Drop the **cap** into the channel on the inside of the left wall, and push it out through the round hole until
     its flange sits flat against the wall.
   - Press the switch into the **carrier**, plunger on the open-pocket side, legs through the four holes. Solder two
     wires to diagonally opposite legs and trim the other two.
   - Slide the carrier down the channel behind the cap: **open end first**, pocket facing the cap, long tab towards
     you. It stops with the switch centred behind the cap; press the cap to feel it click.
   - The wires go to header pin 5 (GPIO3) and pin 9 (ground).

   Carriers printed before 23 December 2026 have a closed rim that hits the cap's flange and can't slide in. Print the
   new `button_carrier.stl`, or cut away the rim at the end opposite the tab, 2.5 mm deep, between the two side walls.
3. Connect the ribbon and power lead, and bolt the Pi to the display with its USB end at the display's ribbon-socket end
   (see the note at the top). USB goes to the right, seen from the front.
4. Lay the frame face down and drop the display in, glass down.
5. Hook the shell's two **tongues** into the slots at the top of the frame with the shell tipped up about 12°, then
   swing the bottom shut. If it won't close, look for a trapped wire; don't force it.
6. Put the two screws in from below. Snug is enough. The glass has 0.2 mm of play; if it rattles, put thin
   foam tape on the shell's front ledges. Don't pack it tight: the glass is only 0.7 mm thick.

## Steadiness

| Angle | Weight | Push on the middle of the screen that tips it back |
|---|---|---|
| 15° | ≈256 g | ≈1.9 N |
| 20° shoe | ≈276 g | ≈2.1 N |
| 25° shoe | ≈284 g | ≈2.4 N |
| 30° shoe | ≈290 g | ≈2.9 N |

These are estimates. Near the top of the screen it takes only a little over half as much. If it feels light, drop
a few steel washers into the bottom of the pod before closing it.

## Where the measurements come from
- **Display:** the 5" drawing in Raspberry Pi's Touch Display 2 product brief (August 2025). It calls its own figures
  approximate.
- **Pi 3B:** the board in [NopSCADlib](https://github.com/nophead/NopSCADlib): Ethernet 10.25 mm, USB 29 and 47 mm from the micro-USB edge.

The port openings have about 0.5 mm to spare.

## Changing the design
```bash
pip install numpy manifold3d
python hardware/case-slim/build_case.py     # rebuilds the STLs and checks them, in a few seconds
pip install bpy                             # only for the pictures
python hardware/case-slim/render.py
```
Useful settings at the top of the script: `SEAM` (edge thickness), `LIP`, `HOVER` (gap under the screen),
`HEEL` (longer is steadier), `SHOE_ANGLES`, `TEXT_PX` (0 for no name), `BUTTON`, `HDMI_CUTOUT`.
The script exits with an error if parts collide, a plug is blocked, the shell can't be fitted, or something needs supports.
