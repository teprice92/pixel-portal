#!/usr/bin/env bash
# Pixel Portal boot animation instead of the Raspberry Pi boot screens.
#
#   bash deploy/splash.sh          # turn it on (run again after changing the rotation)
#   bash deploy/splash.sh off      # back to how it was
#
# On: installs the "pixelportal" Plymouth theme, hides the rainbow square (config.txt) and the kernel's
# raspberries and text (cmdline.txt). The original cmdline.txt is kept as cmdline.txt.before-pixelportal.
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="${PIXELPORTAL_SPLASH_ROOT:-}"          # for tests: a folder to work in instead of /
SUDO=sudo; [[ -n "$ROOT" ]] && SUDO=
BOOT="$ROOT/boot/firmware"; [[ -f "$BOOT/cmdline.txt" ]] || BOOT="$ROOT/boot"
CMDLINE="$BOOT/cmdline.txt"; CONFIG="$BOOT/config.txt"; SAVED="$CMDLINE.before-pixelportal"
THEMES="$ROOT/usr/share/plymouth/themes"; DEST="$THEMES/pixelportal"
MARK="# Pixel Portal: no rainbow square"
OPTIONS=(quiet splash plymouth.ignore-serial-consoles logo.nologo vt.global_cursor_default=0 loglevel=3)

[[ -f "$CMDLINE" && -f "$CONFIG" ]] || { echo "Can't find cmdline.txt and config.txt: is this a Raspberry Pi?"; exit 1; }

set_theme() {   # also rebuilds the boot image, so the animation starts early
  [[ -n "$ROOT" ]] && return
  echo "Rebuilding the boot image (takes a few minutes on a Pi 3; don't unplug it)…"
  sudo plymouth-set-default-theme -R "$1"
}

if [[ "${1:-on}" == "off" ]]; then
  if [[ -d "$DEST" ]]; then
    OLD=$(cat "$DEST/previous-theme" 2>/dev/null || true)
    [[ -n "$OLD" && -d "$THEMES/$OLD" ]] || OLD=pix
    [[ -d "$THEMES/$OLD" ]] || OLD=text
    set_theme "$OLD"
    $SUDO rm -r "$DEST"
  fi
  if [[ -f "$SAVED" ]]; then   # take out only what was added, keeping any later changes
    LINE=" $(tr -d '\r' < "$CMDLINE" | grep -m1 .) "; WAS=" $(tr -d '\r' < "$SAVED" | grep -m1 .) "
    for o in "${OPTIONS[@]}"; do [[ "$WAS" == *" $o "* ]] || LINE="${LINE/ $o / }"; done
    LINE="${LINE# }"; LINE="${LINE% }"
    [[ "$LINE" == *root=* ]] || { echo "cmdline.txt looks wrong (no root=). Left it alone."; exit 1; }
    echo "$LINE" | $SUDO tee "$CMDLINE.new" >/dev/null
    $SUDO mv -f "$CMDLINE.new" "$CMDLINE"
    $SUDO rm "$SAVED"
  fi
  $SUDO sed -i "/^$MARK\$/,+2d" "$CONFIG"
  echo "Boot animation off. Reboot to see it."
  exit 0
elif [[ "${1:-on}" != "on" ]]; then
  echo "usage: bash deploy/splash.sh [on|off]"; exit 1
fi

if [[ -z "$ROOT" ]]; then
  sudo apt-get install -y plymouth plymouth-themes
  compgen -G "/usr/lib/*/plymouth/script.so" >/dev/null || { echo "This system's Plymouth can't play script themes. Nothing was changed."; exit 1; }
fi

ROTATE=$(sed -n 's/^PIXELPORTAL_ROTATE=//p' "$APP_DIR/data/kiosk.env" 2>/dev/null | tail -1 || true)
case "$ROTATE" in 90|180|270) ;; *) ROTATE=0 ;; esac
PREVIOUS=$(cat "$DEST/previous-theme" 2>/dev/null || true)
if [[ -z "$PREVIOUS" && -z "$ROOT" ]]; then PREVIOUS=$(sudo plymouth-set-default-theme || true); fi
$SUDO mkdir -p "$DEST"
$SUDO cp "$APP_DIR"/deploy/splash/pixelportal.{plymouth,script} "$DEST/"
for f in "$APP_DIR"/deploy/splash/r0-*.png; do
  n="${f##*-}"
  $SUDO cp "$f" "$DEST/wide-$n"
  $SUDO cp "$APP_DIR/deploy/splash/r$ROTATE-$n" "$DEST/tall-$n"
done
echo "$PREVIOUS" | $SUDO tee "$DEST/previous-theme" >/dev/null
set_theme pixelportal

# cmdline.txt must stay one line: only add what's missing, and check the result before using it
OLD_LINE=$(tr -d '\r' < "$CMDLINE" | grep -m1 .)
LINE="$OLD_LINE"
for o in "${OPTIONS[@]}"; do [[ " $LINE " == *" $o "* ]] || LINE+=" $o"; done
if [[ "$LINE" != "$OLD_LINE" ]]; then
  [[ "$LINE" == *root=* ]] || { echo "cmdline.txt looks wrong (no root=). Left it alone."; exit 1; }
  [[ -f "$SAVED" ]] || $SUDO cp "$CMDLINE" "$SAVED"
  echo "$LINE" | $SUDO tee "$CMDLINE.new" >/dev/null
  $SUDO mv -f "$CMDLINE.new" "$CMDLINE"
fi
if ! grep -q '^disable_splash=1' "$CONFIG"; then
  printf '%s\n[all]\ndisable_splash=1\n' "$MARK" | $SUDO tee -a "$CONFIG" >/dev/null
fi
sync
echo "Boot animation on (rotation $ROTATE). Reboot to see it:  sudo reboot"
