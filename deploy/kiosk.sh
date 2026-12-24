#!/usr/bin/env bash
# Starts the full-screen Pixel Portal UI on the Pi's touch screen.
# Launched at login by deploy/install.sh; restarts the browser if it ever closes.
#
# Safety:
#  * Only one copy runs. The desktop may start this from more than one autostart place; a second
#    copy would launch Chromium again, which hands the URL to the running browser and exits,
#    over and over: the page would reload every few seconds.
#  * If Chromium keeps dying straight after starting, it's restarted more slowly and, after a few
#    tries, without GPU acceleration (the usual cause on a Pi 3).
#  * Everything is logged to ~/.cache/pixelportal/kiosk.log.
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
URL="http://localhost:8080/"
[[ -f "$APP_DIR/data/kiosk.env" ]] && source "$APP_DIR/data/kiosk.env"

LOG_DIR="$HOME/.cache/pixelportal"
LOG="$LOG_DIR/kiosk.log"
mkdir -p "$LOG_DIR"
# keep the log small
[[ -f "$LOG" && $(stat -c %s "$LOG" 2>/dev/null || echo 0) -gt 1000000 ]] && mv -f "$LOG" "$LOG.old"
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

# ---- one copy only
LOCK="${XDG_RUNTIME_DIR:-/tmp}/pixelportal-kiosk.lock"
exec 9>"$LOCK"
if command -v flock >/dev/null && ! flock -n 9; then
  log "kiosk.sh already running (pid $$ exiting)"
  exit 0
fi
log "kiosk.sh started (pid $$)"

# Touch Display 2 is portrait-native; Pixel Portal is designed for landscape.
# Set PIXELPORTAL_ROTATE (0/90/180/270) with: bash deploy/install.sh --rotate 90
# The desktop's own screen manager (kanshi) starts at the same moment and can put the screen back to its
# saved rotation, or the screen may not be ready yet. So keep checking for the first two minutes.
rotation_now() {  # prints "<output> <transform>" for the first DSI screen
  wlr-randr 2>>"$LOG" | awk '/^[^ ]/ {out = ($1 ~ /^DSI/) ? $1 : ""} out && /^ *Transform:/ {print out, $2; exit}'
}
# Save the rotation in the desktop's own settings (kanshi, what Screen Configuration writes), so that from the
# next start the desktop comes up the right way round instead of being turned once it's already showing.
remember_rotation() {  # <output> <transform>
  local out="$1" want="$2" f="${XDG_CONFIG_HOME:-$HOME/.config}/kanshi/config" new
  mkdir -p "$(dirname "$f")"; [[ -f "$f" ]] || : > "$f"
  new=$(awk -v out="$out" -v want="$want" '
    function turn(line) {
      if (line ~ /transform +[^ }]+/) sub(/transform +[^ }]+/, "transform " want, line)
      else if (line ~ /}[ \t]*$/ && line ~ /output.*{/) sub(/}[ \t]*$/, "transform " want " }", line)
      else sub(/[ \t]*$/, " transform " want, line)
      return line
    }
    block { if ($1 == "transform") next; if ($1 == "}") block = 0; print; next }
    $1 == "output" && ($2 == out || $2 == "\"" out "\"") {
      found = 1
      if ($0 ~ /{[ \t]*$/) { print; print "\t\ttransform " want; block = 1; next }
      print turn($0); next
    }
    { print }
    END { exit found ? 0 : 3 }' "$f")
  if (( $? == 3 )); then   # this screen has no saved settings yet: add them, naming the other screens in use too
    new+=$'\n'"profile {"$'\n'
    local o
    for o in $(wlr-randr 2>/dev/null | awk '/^[^ ]/ {o = $1} /^ *Enabled: yes/ {print o}'); do
      if [[ "$o" == "$out" ]]; then new+=$'\t'"output $o enable transform $want"$'\n'; else new+=$'\t'"output $o enable"$'\n'; fi
    done
    new+="}"
  fi
  [[ "$new" == "$(cat "$f")" ]] && return
  [[ -s "$f" && ! -f "$f.before-pixelportal" ]] && cp "$f" "$f.before-pixelportal"
  printf '%s\n' "$new" > "$f.new" && mv -f "$f.new" "$f" && log "saved rotation $want for $out in $f"
}
keep_rotated() {
  local want="$1" out now saved=0 end=$(( SECONDS + ${PIXELPORTAL_ROTATE_SECONDS:-120} ))
  while (( SECONDS < end )); do
    read -r out now < <(rotation_now)
    if [[ -n "$out" && $saved -eq 0 ]]; then remember_rotation "$out" "$want"; saved=1; fi
    if [[ -n "$out" && "$now" != "$want" ]]; then
      if wlr-randr --output "$out" --transform "$want" >>"$LOG" 2>&1; then
        log "$out rotated from $now to $want"
      else
        log "couldn't rotate $out to $want"
      fi
    fi
    sleep 2
  done
  [[ -n "$out" ]] || log "rotation: no DSI screen found (see: wlr-randr)"
}
case "${PIXELPORTAL_ROTATE:-}" in
  "") log "no rotation set (bash deploy/install.sh --rotate 90)" ;;
  0|90|180|270)
    if ! command -v wlr-randr >/dev/null; then
      log "rotation: wlr-randr isn't installed: rerun deploy/install.sh"
    else
      WANT="$PIXELPORTAL_ROTATE"; [[ "$WANT" == 0 ]] && WANT=normal
      keep_rotated "$WANT" 9>&- &
    fi ;;
  *) log "rotation: PIXELPORTAL_ROTATE=$PIXELPORTAL_ROTATE isn't 0, 90, 180 or 270" ;;
esac

# A big HDMI monitor makes a Pi 3 draw 2-4x the pixels of the Touch Display 2, so taps get laggy.
# PIXELPORTAL_RESOLUTION=1280x720 in data/kiosk.env runs HDMI screens at that mode (the UI's design size).
if [[ -n "${PIXELPORTAL_RESOLUTION:-}" ]] && command -v wlr-randr >/dev/null; then
  for OUT in $(wlr-randr | awk '/^HDMI/ {print $1}'); do
    if wlr-randr --output "$OUT" --mode "$PIXELPORTAL_RESOLUTION" >>"$LOG" 2>&1; then
      log "$OUT set to $PIXELPORTAL_RESOLUTION"
    else
      log "$OUT doesn't offer $PIXELPORTAL_RESOLUTION (see: wlr-randr)"
    fi
  done
fi

# wait (up to 90 s) for the server
for _ in $(seq 1 90); do
  curl -fs "${URL}api/state" >/dev/null 2>&1 && break
  sleep 1
done

BROWSER=$(command -v chromium || command -v chromium-browser)
if [[ -z "$BROWSER" ]]; then
  log "Chromium not found: rerun deploy/install.sh"
  exit 1
fi
PROFILE="$HOME/.config/pixelportal-kiosk"
FAST_EXITS=0
NO_GPU=0
[[ "${PIXELPORTAL_KIOSK_GPU:-1}" == "0" ]] && NO_GPU=1

while true; do
  # A browser already showing our profile (e.g. left over from an earlier session):
  # wait for it rather than starting another one.
  if pgrep -u "$(id -u)" -f -- "--user-data-dir=$PROFILE" >/dev/null 2>&1; then
    sleep 5
    continue
  fi
  # No browser is using the profile, so any lock files are stale (power cut, or a hostname change,
  # which makes Chromium think another computer has the profile open and quit at once).
  rm -f "$PROFILE"/Singleton{Lock,Socket,Cookie} 2>/dev/null
  # clear "restore pages?" prompts after a power cut
  sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' \
    "$PROFILE/Default/Preferences" 2>/dev/null || true
  EXTRA=()
  (( NO_GPU )) && EXTRA+=(--disable-gpu --disable-gpu-compositing)
  START=$(date +%s)
  log "starting $(basename "$BROWSER")${EXTRA:+ ${EXTRA[*]}}"
  "$BROWSER" --kiosk "$URL" \
    --user-data-dir="$PROFILE" \
    --noerrdialogs --disable-infobars --disable-session-crashed-bubble \
    --disable-translate --no-first-run --password-store=basic \
    --autoplay-policy=no-user-gesture-required \
    --overscroll-history-navigation=0 --disable-pinch \
    --check-for-update-interval=31536000 \
    --ozone-platform-hint=auto "${EXTRA[@]}" >>"$LOG" 2>&1
  CODE=$?
  RAN=$(( $(date +%s) - START ))
  log "browser exited with code $CODE after ${RAN}s"
  if (( RAN < 30 )); then
    FAST_EXITS=$(( FAST_EXITS + 1 ))
  else
    FAST_EXITS=0
  fi
  if (( FAST_EXITS >= 3 && ! NO_GPU )); then
    NO_GPU=1
    log "browser keeps closing: retrying without GPU acceleration"
  fi
  # 2 s normally, slowing to 30 s if it keeps failing
  sleep $(( FAST_EXITS > 0 ? (FAST_EXITS * 5 < 30 ? FAST_EXITS * 5 : 30) : 2 ))
done
