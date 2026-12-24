#!/usr/bin/env bash
# Turn the picture: the app, the desktop and the boot animation together.
#
#   bash deploy/rotate.sh flip            # upside down? turn it by 180°
#   bash deploy/rotate.sh 0|90|180|270    # or set an exact rotation
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$APP_DIR/data/kiosk.env"
[[ $EUID -ne 0 || -n "${PIXELPORTAL_SPLASH_ROOT:-}" ]] || { echo "Run this as your normal user, without sudo (it asks when it needs to)."; exit 1; }

NOW=$(sed -n 's/^PIXELPORTAL_ROTATE=//p' "$ENV_FILE" 2>/dev/null | tail -1 || true)
case "$NOW" in 90|180|270) ;; *) NOW=0 ;; esac
case "${1:-}" in
  flip) NEW=$(( (NOW + 180) % 360 )) ;;
  0|90|180|270) NEW="$1" ;;
  *) echo "usage: bash deploy/rotate.sh flip|0|90|180|270   (now: $NOW)"; exit 1 ;;
esac

# the app: kiosk.sh applies this at login
mkdir -p "$APP_DIR/data"; touch "$ENV_FILE"
sed -i '/^PIXELPORTAL_ROTATE=/d' "$ENV_FILE"
[[ -z "$(tail -c1 "$ENV_FILE")" ]] || echo >> "$ENV_FILE"
echo "PIXELPORTAL_ROTATE=$NEW" >> "$ENV_FILE"

# the desktop: change its saved rotation now, if it has one (otherwise kiosk.sh saves it at the next start)
log() { echo "  desktop: $*"; }
source "$APP_DIR/deploy/rotation.sh"
KANSHI="${XDG_CONFIG_HOME:-$HOME/.config}/kanshi/config"
OUT=$(grep -oE 'DSI-[0-9A-Za-z-]+' "$KANSHI" 2>/dev/null | head -1 || true)
if [[ -n "$OUT" ]]; then
  WANT="$NEW"; [[ "$WANT" == 0 ]] && WANT=normal
  set +e; remember_rotation "$OUT" "$WANT"; set -e
fi

# the boot animation, if it's on
if [[ -d "${PIXELPORTAL_SPLASH_ROOT:-}/usr/share/plymouth/themes/pixelportal" ]]; then bash "$APP_DIR/deploy/splash.sh"; fi
echo "Rotation changed from $NOW to $NEW. Reboot to see it:  sudo reboot"
