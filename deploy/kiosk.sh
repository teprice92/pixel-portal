#!/usr/bin/env bash
# Starts the full-screen Pixel Portal UI on the Pi's touch screen.
# Launched at login by deploy/install.sh; restarts the browser if it ever closes.
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
URL="http://localhost:8080/"
[[ -f "$APP_DIR/data/kiosk.env" ]] && source "$APP_DIR/data/kiosk.env"

# Touch Display 2 is portrait-native; Pixel Portal is designed for landscape.
# Set PIXELPORTAL_ROTATE (0/90/180/270) with: bash deploy/install.sh --rotate 90
if [[ -n "${PIXELPORTAL_ROTATE:-}" && "${PIXELPORTAL_ROTATE}" != "0" ]] && command -v wlr-randr >/dev/null; then
  OUT=$(wlr-randr | awk '/^DSI/ {print $1; exit}')
  [[ -n "$OUT" ]] && wlr-randr --output "$OUT" --transform "$PIXELPORTAL_ROTATE"
fi

# wait (up to 90 s) for the server
for _ in $(seq 1 90); do
  curl -fs "${URL}api/state" >/dev/null 2>&1 && break
  sleep 1
done

BROWSER=$(command -v chromium || command -v chromium-browser)
PROFILE="$HOME/.config/pixelportal-kiosk"
while true; do
  # clear "restore pages?" prompts after a power cut
  sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' \
    "$PROFILE/Default/Preferences" 2>/dev/null || true
  "$BROWSER" --kiosk "$URL" \
    --user-data-dir="$PROFILE" \
    --noerrdialogs --disable-infobars --disable-session-crashed-bubble \
    --disable-translate --no-first-run --password-store=basic \
    --autoplay-policy=no-user-gesture-required \
    --overscroll-history-navigation=0 --disable-pinch \
    --check-for-update-interval=31536000 \
    --ozone-platform-hint=auto >/dev/null 2>&1
  sleep 2
done
