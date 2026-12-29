# 🕹️ Pixel Portal — *Choose your world.*

A touch-screen hub for a retro console stand. Tap a console on the Raspberry Pi Touch
Display 2 and Pixel Portal:

- switches the **TESmart HSW801-E23** 8-port HDMI switch to that console (over Ethernet),
- lights that console's cube with **Govee** Wi-Fi lights (one strip per cube *or* one segmented RGBIC strip for the whole stand),
- plays a themed sound and animation,
- and answers **Alexa** ("Alexa, turn on N64") without any Amazon skill or cloud account.

Everything runs on your local network. If the internet goes down, the touch screen,
switching and lights keep working; only Alexa voice and the Update button need internet.

Features: custom port names, console badges for 19 systems (Atari 2600 → Xbox 360 / Wii) in modern
(card / glass / minimal) or pixel-art styles that match each theme, or your own uploaded logos, light modes (Spotlight / Solo / Match / Off), idle rainbow "attract mode",
screensaver, swappable themes (see [docs/THEMES.md](docs/THEMES.md)), on-screen keyboard, phone
access from any browser on your Wi-Fi, one-tap self-update from GitHub, restart/reboot/reset.

---

## What you need
| Item | Notes |
|---|---|
| Raspberry Pi 4 or 5 (2 GB+) | Raspberry Pi OS **with desktop** (Bookworm or newer) |
| Raspberry Pi Touch Display 2 | Runs in landscape (1280×720) |
| TESmart HSW801-E23 | LAN port connected to your network or straight to the Pi |
| Govee lights (optional) | Must support **LAN Control** (check in the Govee Home app before buying). For one strip around the whole stand, get an **RGBIC** strip (per-segment colors) |
| Amazon Echo (optional) | Same network as the Pi |
| Push button (optional) | A 6 × 6 × 5 mm tactile switch for the case's printed button, or any momentary button: screen off/on, shut down, and turn the Pi back on. See [Power button](#power-button) |

## 1. Put the project on GitHub (once, from your PC)
```bash
git remote add origin https://github.com/<your-user>/pixel-portal.git
```
```bash
git push -u origin main
```
A **public** repo is simplest: the Pi can pull updates with no password. If you make it
private, add a read-only [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)
on the Pi and clone with the `git@github.com:` address instead.

## 2. Install on the Pi (runs on every boot)
On the Pi, open a terminal:
```bash
git clone https://github.com/<your-user>/pixel-portal.git ~/pixel-portal
```
```bash
cd ~/pixel-portal && bash deploy/install.sh --rotate 90
```
```bash
sudo reboot
```
After the reboot the Pi logs in by itself and opens Pixel Portal full-screen.

What `install.sh` sets up:
- **`pixelportal.service`** (systemd): starts the server at boot and restarts it if it crashes or after an update.
- **Kiosk browser**: Chromium full-screen on the touch display at login (`deploy/kiosk.sh`, restarts if closed).
- Desktop auto-login, screen blanking off.
- Permission for the app's **Reboot** and **Shut down** buttons (`/etc/sudoers.d/pixelportal`, only those two commands).
- The Pixel Portal wallpaper, for the moment the desktop shows before the app opens. A picture you chose yourself is kept.
  On its own: `bash deploy/wallpaper.sh` (or `bash deploy/wallpaper.sh off`).
- The [power button](#power-button) on GPIO3, and permission for the app to switch the screen's backlight off.

`--rotate` sets screen rotation (0/90/180/270). If the picture is upside down, run
`bash deploy/rotate.sh flip` and reboot: it turns the app, the desktop and the boot animation by 180° together. To set an
exact rotation instead, use `bash deploy/rotate.sh 270` (or 0, 90, 180).
It's also saved in the desktop's own settings (`~/.config/kanshi/config`) the first time Pixel Portal starts, so from
the next boot the desktop comes up the right way round. It's applied for the first two minutes after login, in case the desktop turns the screen back. If the screen still
starts the wrong way round, check `cat data/kiosk.env` and `grep -i rotat ~/.cache/pixelportal/kiosk.log`.
If touches land in the wrong place after rotating, set the same rotation in *Preferences → Screen
Configuration* (Raspberry Pi OS keeps touch aligned with the screen).

### Boot animation (optional)
Shows a swirling pixel portal instead of the Raspberry Pi boot screens. Set the rotation first, then:
```bash
bash deploy/splash.sh
```
`deploy/rotate.sh` updates it when you change the rotation; `bash deploy/splash.sh off` puts everything back. The screen is still black for
a moment at power-on, and the desktop can show briefly before Pixel Portal opens.

Handy commands:
```bash
journalctl -u pixelportal -f
```
```bash
sudo systemctl restart pixelportal
```
```bash
bash deploy/uninstall.sh
```

## 3. Network
**Wi-Fi:** *Settings → Wi-Fi* on the Pi's own screen lists the networks nearby; tap one and type its password. If it doesn't
work, the Pi goes back to the network it was on. Phones can't change it. If it says it isn't allowed to, run
`deploy/install.sh` again. Work or school networks that ask for a user name aren't supported.

### Reaching the HDMI switch
The TESmart ships as **192.168.1.10**, TCP port **5000**. Pick one:

- **A. Switch on your home network.** If your router uses 192.168.1.x, plug the switch into it and you're done.
  If not, change the switch's IP with TESmart's LAN tool and enter the new IP in *Settings → Switch*.
- **B. Private cable (closed network).** Plug the switch's LAN port straight into the Pi's Ethernet port and
  keep the Pi on Wi-Fi for lights/Alexa/updates. Connect the Pi to Wi-Fi (above), then run `bash deploy/switch-lan.sh`.
  It sends only the switch's traffic over the cable, checks that the switch answers, and stays set after a reboot. It works
  even if your Wi-Fi is also 192.168.1.x. `bash deploy/switch-lan.sh off` undoes it.

**Not using all 8 inputs?** Turn the others off in *Settings → Switch → Inputs in use*. They leave the main screen and Alexa,
and keep their settings for when you turn them back on. The switch's own buttons and remote can still pick them.

Then *Settings → Switch → Test*. If it fails, the message says what's wrong. If it stopped answering
(for example after the Pi lost power), press *Reset* below it; if that doesn't help, it asks you to turn the switch off for
10 seconds and shows when it's connected again.

To double-check how your unit numbers inputs:
```bash
.venv/bin/python tools/tesmart_probe.py 192.168.1.10 --cycle
```

## 4. Lights (Govee)
1. In the Govee Home app: each light → ⚙ → turn on **LAN Control**. Keep the lights on the same Wi-Fi as the Pi.
2. Pixel Portal: *Settings → Lights → 🔍 Find lights*. The light controls show up on the main screen once one is found.
3. Choose your setup:
   - **One strip per cube:** tap ✎ on each console tile and tick its strip. Use 💡 Blink to see which is which.
   - **One RGBIC strip around the whole stand (cheaper):** in *Settings → Lights*, set **Segments** on that strip
     to the number of segments the Govee app shows for it (often 10–15 per strip; longer strips have more). Then tap ✎ on each console
     and tap the segments that wrap that cube. Each tap blinks that segment so you can find it.
     You can mix both setups.
4. Pick a mode on the bottom bar: **Spotlight** (selected cube bright, others dim), **Solo**, **Match**, **Off**.

> Segment control uses Govee's undocumented local "ptReal" command, which works on many RGBIC strips but
> not every model. Tap a segment in the editor: if only that segment blinks, your strip supports it.
> If not, use one strip per cube.

## 5. TV (LG webOS)
Pick a console and Pixel Portal turns the TV on if it's off, then changes it to the right input. It works over your home
network, with no internet and no LG account.
1. Turn the TV on. In its settings, switch on **Turn on via Wi-Fi** (called **Mobile TV On** on some models; where it is depends on the model).
2. Pixel Portal: *Settings → TV → Find TVs → Connect*, then choose **Yes** (or **Accept**) on the TV with its remote.
3. Choose the TV input the HDMI switch is plugged into, then press **Test**.

It reacts to consoles picked in the app, on a phone or with Alexa. Buttons on the switch itself, and inputs the switch changes on
its own, don't touch the TV, so it never turns on by surprise. If the TV turns off fine but won't turn on: check step 1, try the TV's
**Quick Start+** setting the other way, or connect the TV by network cable. If the TV gets a new address, connect it again (or
reserve its address in your router).

**A picture mode for each console:** tap ✎ on a console and choose its **TV picture**, such as Game or Cinema, or set the
picture on the TV and press **Use the one on now**. A TV connected before this existed has to allow it once: the button is in the
same place. LG has no official way to do this, so some models may refuse; leave those on **No change**.

## 6. Upscaler (Morph 4K or RetroTINK 4K)
Optional. Pixel Portal can load a picture preset when you pick a console, and act as the upscaler's remote.
Choose yours in **Settings → Upscaler**. A **Picture** button then appears at the bottom of the main screen: it
opens the remote, and the upscaler's own menu shows on the TV.

- **Morph 4K**: put it on the same Wi-Fi as the Pi. Enter the user name and password of its web page, then press
  **Test**. The password is stored in `data/config.json` on the Pi.
- **RetroTINK 4K (Pro/CE)**: connect its USB-C port to the Pi, then press **Find**. That port also powers the
  RetroTINK, and the Pi can't supply enough, so use a cable or powered hub that brings in the RetroTINK's own power.
  Firmware 1.75 or newer is best: older versions work but never answer, so problems can't be reported.
  If it says it isn't allowed to use the USB port, run `deploy/install.sh` again and reboot.

Then tap ✎ on each console and choose its preset (Morph) or profile button 1–12 (RetroTINK). Make the presets on the
upscaler first; Pixel Portal only loads them.

**A console with its own cable to the upscaler** (a Genesis on component, say): set **Plugged into** to **Upscaler**.
Its tile then leaves the HDMI switch alone. Save its preset on the upscaler with that input selected, so loading it
also changes the input. There are 8 tiles in all, shared between both kinds.

## 7. Alexa
*Settings → Alexa* must be on. Say **"Alexa, discover devices."** Each console appears as a smart plug
named after its tile, plus **Game Lights**, **Attract Mode**, **Surprise Me** and **Pixel Portal** (off = done playing). Then:
"Alexa, turn on GameCube" · "Alexa, turn off game lights" · "Alexa, turn on attract mode".
Renamed a console? Discover again. Tip: Alexa Routines give you custom phrases ("Alexa, it's Mario time" → turn on N64).

## 8. Updating, restarting, resetting
*Settings → System*:
- **Check for updates / Update now** pulls the newest version from GitHub, installs it and restarts (about a minute).
- **Restart app**, **Reload screen**, **Reboot Pi**, **Shut down**.
- **Factory reset** puts names, badges, light assignments and preferences back to defaults.

Your settings live in `data/config.json` (not in git), so updates never overwrite them.

### Backup
Open Pixel Portal on your phone or computer, then *Settings → System → Backup*: **Save backup** downloads one file with
your names, casings, logos, lights and preferences; **Restore backup** puts it back, also on a new SD card. The TV pairing
and the upscaler's password aren't in the file: on a new card, connect the TV again and retype the password.

## Games button
Opens [Pour Decisions](https://github.com/teprice92/pour-decisions) on a phone, on the games of the console that's on; on the Pi's own screen it shows a QR code,
because the lists are kept on the phone. Change or remove the address under *Settings → Display → Games app*.

## Surprise me
**🎰** hops from console to console, slower and slower, and switches to the one it lands on; the lights follow along.
It never picks the console that's already on, or inputs you've turned off. Tap a tile to choose for yourself instead.
"Alexa, turn on Surprise Me" works too (discover devices again once).

## Done playing
**🌙 Done** turns off the TV, the lights and the Pi's screen in one go. Picking a console turns them all back on. The
consoles stay on: turn those off yourself. An LG TV that's showing something else, like Netflix, is left on.
"Alexa, turn off Pixel Portal" does the same (discover devices again once). Choose what it turns off under
*Settings → System*, where the power button's short press can be set to do it too.

## Night mode
*Settings → Display → Night mode*: on a schedule (say 10 PM to 7 AM) or right now. It dims the Pi's screen and the
lights, and turns off the menu sounds and the HDMI switch's beep.

## Notes for each console
Hold a console's tile to keep notes on it: how to pair a controller, the buttons that open a mod's menu, and so on.
**Add note** has ready-made ones to start from (`consoles/tips.json`). Combos differ between mods, so try each one once
and change the note if yours is different. A tile with notes shows 📝.

## Volume
*Settings → System → Pi volume* sets the Pi's own output volume and mute (whatever the TV or speaker
hears). It works with PipeWire (Raspberry Pi OS Bookworm desktop) or plain ALSA.
*Settings → Display → Sound effects volume* is only Pixel Portal's own beeps.

## Power button
A momentary push button between **GPIO3 (header pin 5)** and **ground (pin 9)**, with no resistor needed:

| Press | Does |
|---|---|
| Short press | Screen off / on (the backlight goes off; Pixel Portal, Alexa and the lights keep running). Can be Done playing instead |
| Hold 3 s | Shuts down cleanly. The screen shows a countdown: let go to cancel |
| Press while it's shut down | Turns the Pi back on (Pi 3 and 4; on a Pi 5 use its own power button) |

Tapping the dark screen, or choosing a console by Alexa, also turns the screen back on.
Change what each press does, or the hold time, in *Settings → System → Power button*. Restart is an option too.

`install.sh` adds `dtoverlay=gpio-key,gpio=3,active_low=1,gpio_pull=up,keycode=148` to `config.txt`, so
reboot once after installing. The button can't share GPIO3 with I2C (`dtparam=i2c_arm=on`). The case
has a printed button on the left side that presses a 6 × 6 mm tactile switch inside: see [hardware/case/README.md](hardware/case/README.md).
"Shut down" doesn't cut the power: unplug it if you're putting the hub away.

The button can't put the Pi in a boot loop, even with a bad wire (GPIO3 low also *wakes* the Pi):
hold-to-shut-down is ignored for 90 s after boot, ignored while the button reads as pressed from the
moment Pixel Portal starts (until it's released), and the button is switched off if it keeps
triggering on its own. *Settings → System → Power button* says when it's being ignored and why.
Nothing needs to be connected: with no button, the pin just reads "not pressed".

## Getting to the desktop
On the Pi's own screen: **Settings → System → Exit to desktop**. Double-tap the **Pixel Portal** icon to come back
(it's in the Raspberry Pi menu too), or restart the Pi.

## If the picture flickers
On an LG TV, turn off **QMS** (Quick Media Switching) for the HDMI input the switch is plugged into. That stopped the
flicker on every console going through the TESmart switch, while the same consoles were fine straight into the TV.

## If the switch changes inputs by itself
- **Auto detect** jumps to a console when it's turned on, and away from one that's turned off. Turn it on or off under
  *Settings → Switch*, or with **M** on the switch's remote.
- **Scan** keeps cycling through the consoles that are on (green status light). Press **Scan** on the switch to stop it.
- **Close** turns the HDMI output off and on. Press it again if there's no picture at all.

TESmart has no network command for Scan and Close, so Pixel Portal can't change them or show whether they're on.

## If something feels slow
*Settings → System → Check health* shows the power supply, temperature, processor, memory, SD card, Wi-Fi strength, HDMI
switch, Alexa, TV and clock, and says what to do about anything that isn't right.

## If it keeps crashing or restarting
See what happened on the Pi:
```bash
journalctl -u pixelportal -b --no-pager | tail -60    # the app (a Python traceback shows the cause)
vcgencmd get_throttled                                # anything but 0x0 = power problem
```
- **The app** restarts itself if it stops (every 5 s). After 3 failed starts in a row it starts in
  **safe mode**: no power button and no Alexa, so the screen and the switch keep working. The screen
  says so. It goes back to normal by itself once a start succeeds. Stopping, restarting or rebooting normally doesn't count as a failed start. Force it with `PIXELPORTAL_SAFE=1`.
- **The screen keeps reloading** while the app log looks fine: that's the kiosk browser, not the app.
  Its log is `~/.cache/pixelportal/kiosk.log`. Only one kiosk runs even if the desktop starts it twice,
  and if Chromium keeps closing it's retried more slowly and then without GPU acceleration.
  To always run without the GPU, add `PIXELPORTAL_KIOSK_GPU=0` to `data/kiosk.env`.
- **Slow or laggy taps:** *Settings → Display → Effects*. **Auto** (the default) uses **Lite** on a
  Raspberry Pi: no blur, moving backgrounds or particles, which is what a Pi 3 can't keep up with.
  Still slow? `vcgencmd get_throttled` should print `throttled=0x0`; anything else means the Pi has slowed itself down
  because of a weak power supply or heat. `grep GPU ~/.cache/pixelportal/kiosk.log` shows if it had to give up on
  graphics acceleration.
- **On a big HDMI monitor** a Pi 3 has 2-4x more pixels to draw than on the Touch Display 2.
  Add `PIXELPORTAL_RESOLUTION=1280x720` to `data/kiosk.env` (the UI's design size) and reboot.
- **Button icons** (🌈 🎨 ⚙ ...) come from small fonts bundled with the app (`web/fonts/PPIcons-*`),
  so they show even though Raspberry Pi OS has no emoji font. Added a new symbol to the UI? Run
  `python tools/make_icon_fonts.py`.
- **Alexa says "waiting for the network"** right after boot: it starts by itself once Wi-Fi is up,
  and restarts if the Pi's address changes.
- **A broken `data/config.json`** is moved aside to `config.broken.json` and defaults are used.
- **The HDMI switch or lights being off or unreachable** never stops the app: the switch shows as
  disconnected and is retried every few seconds, and light commands are simply dropped.
- **The whole Pi rebooting** (rather than the app) is usually power: `get_throttled` not `0x0` means
  the supply sags. The Touch Display 2 is powered from the Pi, so use the 5 V 2.5 A+ supply and a short, thick cable.
- To rule the power button out completely, comment out the `dtoverlay=gpio-key,...` line in
  `/boot/firmware/config.txt` and reboot.

## Use it from your phone
*Settings → System → Open from your phone* shows the hub's full address and a QR code: scan it with
your phone's camera (same Wi-Fi). `http://<hostname>.local:8080` usually works too. Uploading custom console logos is easiest from a phone or PC.

### Android app
On an Android phone, open Pixel Portal in the browser and tap **📲 Get the app**, or tap
*Settings → System → 📲 Install on a phone* on the Pi and scan the code. It downloads from the Pi, not the Play Store, so Android asks once to allow
installs from your browser, and may offer to scan the app first.

The app opens full screen and finds the Pi on your home Wi-Fi by itself, also when the Pi's address changes. It works without
internet. Updating the Pi updates what the app shows; when the app itself has a new version, *Settings → System* offers it.
Source and build steps: [android/](android/README.md).

### iPhone and iPad
Tap **📲 Get the app** in Safari for the steps (Share → Add to Home Screen). The icon remembers the address you added it
from: use the `.local` one if it opens on your phone, or reserve the Pi's address in your router.

## Themes
11 built-in themes: six pixel-art era themes (Pixel Portal, 8-Bit Classic, 16-Bit Blast, Polygon Era, Neon Arcade,
Y2K Chrome) and HD themes with painted backgrounds (Codec Ops, Ringworld, Colony Noir, High Roller, Crimson Moon).
Add your own by dropping a folder into `themes/`:
see [docs/THEMES.md](docs/THEMES.md), or ask Claude Code to "add a theme" (it has a skill for it).

## 3D-printed case
A printable case for the 5" Touch Display 2 + Raspberry Pi 3B, with **PIXEL PORTAL** engraved on the
front, a wedge-shaped back with the desk foot built in, fold-out tilt feet (15°–30°) and a printed
power button: see [hardware/case/README.md](hardware/case/README.md).

There's also a slimmer version with a narrow frame, no case screws (it snaps together) and the power cable hidden behind the
screen: see [hardware/case-slim/README.md](hardware/case-slim/README.md).

## Development (Windows/macOS/Linux)
```bash
python -m venv .venv
```
```bash
.venv/Scripts/python -m pip install -r requirements-dev.txt
```
```bash
.venv/Scripts/python -m pytest -q
```
Run with fake hardware (fake switch + fake 24-segment light strip), then open http://localhost:8080:
```bash
PIXELPORTAL_MOCK=1 PYTHONPATH=server PIXELPORTAL_DATA=data/dev .venv/Scripts/python -m pixelportal
```
Project notes for Claude Code are in [CLAUDE.md](CLAUDE.md).

## Credits
LG TV pairing details follow [aiowebostv](https://github.com/home-assistant-libs/aiowebostv) (Apache-2.0).
Fonts: SIL Open Font License (see `web/fonts/OFL-NOTICE.txt`). Drawn console badges are original art;
the console photos are by Evan Amos (public domain, two CC BY-SA 3.0: see `consoles/badges/photo/CREDITS.md`);
console names are trademarks of their owners and are used only to label your own hardware.
