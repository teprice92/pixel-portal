# Pixel Portal slim case: 5" Touch Display 2 + Raspberry Pi 3 Model B

![On the desk](renders/desk.png)

A thinner, cleaner alternative to the [original case](../case/README.md), for the same display and Pi.
A narrow frame wraps the glass. Behind it the case steps in to a smaller pod that holds the Pi and stands
on the desk, so from the front you see the screen and not much else.

| | Slim | Original |
|---|---|---|
| Size of the face | **149.8 × 97.9 mm** | 151.4 × 123.0 mm |
| Visible edge | **10.8 mm** | the full depth of the case |
| Case screws | **none**, it hooks and snaps together | 4 on the front |
| Power cable | plugs in behind the screen | sticks out of the top edge |
| USB/Ethernet | one slot per socket, open to the side and back | two large windows |
| Depth at the desk | 64 mm | 62 mm |
| Screen angle | 15°, or a press-on shoe for 20°, 25° or 30° | 15°, or fold-out feet for 20°, 25°, 30° |

What you give up: changing the angle means swapping a shoe instead of turning a foot, there's
no name on the front (it's small, on the top edge), and there's no HDMI opening unless you set `HDMI_CUTOUT`.

| Back | Side | Leaning back 30° |
|---|---|---|
| ![](renders/back.png) | ![](renders/side.png) | ![](renders/lean.png) |

| Exploded | Inside the shell | Underneath |
|---|---|---|
| ![](renders/exploded.png) | ![](renders/inside.png) | ![](renders/underside.png) |

> **Shells from the earlier versions don't fit.** They were made for the Pi mounted the other way round, so the
> top opening lands on the HDMI socket and the side openings sit about 18 mm away from the USB sockets. The bar along
> the top was also only 0.6 mm thick where it joins, and snapped off. It's meant to stay on. Print the new
> `frame.stl` **and** `shell.stl` (they now snap together, so old and new don't mix), and a new shoe if you use one. The
> button cap hasn't changed. The carrier (28 December 2026) only has wider holes for soldering; one you've already printed still fits.
>
> **If the bottom pops open, reprint only `frame.stl`.** The first snap-together frame (24 December 2026) had no rib under
> its bottom bar, so the bar bowed and the bumps let go. The new one has the rib and fits the same shell.
>
> **Measure before printing the shell.** Seen from the front, with the Pi's USB sockets pointing right and its micro-USB
> socket at the top, these are the distances from the edges of the glass:
>
> | | Should be about |
> |---|---|
> | End of the USB sockets to the **right** edge | **26 mm** |
> | Middle of the micro-USB power socket to the **left** edge | **41 mm** |
> | Middle of the HDMI socket to the **left** edge | **62 mm** |
>
> If the USB sockets end about 8 mm from the edge, the Pi is the other way round and this shell won't fit.

The shell has been printed and fits a Pi 3B. The frame with the rib has only been checked on the computer.

## Parts (`stl/`, already oriented for printing)

| File | Notes |
|---|---|
| `frame.stl` | Face down. The bed gives it a clean front |
| `shell.stl` | On its back. The biggest print: 149 × 104 × 61 mm |
| `button_cap.stl`, `button_carrier.stl` | Power button. The cap looks good in cyan |
| `shoe_20.stl`, `shoe_25.stl`, `shoe_30.stl` | Optional: print the one angle you want |

PETG is best for the frame, because it bends a little at each snap; PLA works too. Use 0.2 mm layers, 3 walls, 15 % infill, no supports. The front edges of the port openings and the two
tongues along the top step out over air a little; they're small enough to print, if not perfectly smooth.

## Hardware

| Qty | Item |
|---|---|
| 4 | 10 mm rubber bumpers. Recommended: they stop it sliding when you tap |
| | Pi screws, ribbon, power lead, 6 × 6 × 5 mm tactile switch and wires: as for the [original](../case/README.md#hardware) |

A **right-angle micro-USB plug** pointing backwards stays completely hidden from the front. A straight one works,
but its cable shows above the screen.

## Assembly
1. Check the two bumps on the shell's lower edge and trim off any stringing.
2. Power button, **before the display goes in**, in this order:
   - Drop the **cap** into the channel on the inside of the left wall, and push it out through the round hole until
     its flange sits flat against the wall.
   - Press the switch into the **carrier**, plunger on the open-pocket side, legs through the four holes. On the
     back, solder two wires to diagonally opposite legs, in the wide ends of the holes, and trim the other two. Be
     quick with the iron, because the plastic softens.
   - Slide the carrier down the channel behind the cap: **open end first**, pocket facing the cap, long tab towards
     you. It stops with the switch centred behind the cap; press the cap to feel it click.
   - The wires go to header pin 5 (GPIO3) and pin 9 (ground).

   Carriers printed before 23 December 2026 have a closed rim that hits the cap's flange and can't slide in. Print the
   new `button_carrier.stl`, or cut away the rim at the end opposite the tab, 2.5 mm deep, between the two side walls.
3. Connect the ribbon and power lead, and bolt the Pi to the display with its SD-card end at the display's ribbon-socket end
   (see the note at the top). USB goes to the right, seen from the front.
4. Lay the frame face down and drop the display in, glass down.
5. Leave the frame face down. Hook the shell's two **tongues** into the slots at the top of the frame with the shell tipped up about 12°, then
   swing the bottom down until it nearly closes. If it stops early, look for a trapped wire; don't force it.
6. Squeeze the bottom edge of the frame and the shell together until **both bumps click**. The glass has 0.2 mm of play; if it rattles, put thin
   foam tape on the shell's front ledges. Don't pack it tight: the glass is only 0.7 mm thick.

**To open it:** lay it face down on something soft. Put a fingertip in the notch behind the rib, in the middle of the
frame's bottom edge, pull the rib down, and swing the bottom of the shell out. Then unhook the top.

**Shoes** press on: line up the two pegs with the holes in the foot and push. Pull straight off to swap.

**Too tight or too loose?** File the bumps down a little if it's too tight. If it opens too easily, raise `RIB_H` or `SNAP_PULL` and
print the frame again. For the shoes, change `PEG_RIB`.

The case itself needs no tools, but bolting the Pi to the display still takes a small screwdriver, and the optional
power button needs soldering.

## Steadiness

| Angle | Weight | Push on the middle of the screen that tips it back |
|---|---|---|
| 15° | ≈266 g | ≈2.0 N |
| 20° shoe | ≈284 g | ≈2.2 N |
| 25° shoe | ≈290 g | ≈2.5 N |
| 30° shoe | ≈296 g | ≈2.9 N |

These are estimates. Near the top of the screen it takes only a little over half as much. If it feels light, drop
a few steel washers into the bottom of the pod before closing it.

## Where the measurements come from
- **Display:** the 5" drawing in Raspberry Pi's Touch Display 2 product brief (August 2025). It calls its own figures
  approximate.
- **Pi 3B:** the board in [NopSCADlib](https://github.com/nophead/NopSCADlib): Ethernet 10.25 mm, USB 29 and 47 mm from the micro-USB edge.

The port openings have about 0.6 mm to spare. The slots leading to the USB sockets are 15.8 mm wide, so very chunky
USB sticks need a short extension lead.

## Changing the design
```bash
pip install numpy manifold3d
python hardware/case-slim/build_case.py     # rebuilds the STLs and checks them, in a few seconds
pip install bpy                             # only for the pictures
python hardware/case-slim/render.py
```
Useful settings at the top of the script: `SEAM` (edge thickness), `LIP`, `HOVER` (gap under the screen),
`HEEL` (longer is steadier), `RIB_H` (how firmly it snaps), `SHOE_ANGLES`, `TEXT_PX` (0 for no name), `BUTTON`, `HDMI_CUTOUT`.
The script exits with an error if parts collide, a plug is blocked, the shell can't be fitted, or something needs supports.
