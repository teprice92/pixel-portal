#!/usr/bin/env bash
# Pixel Portal desktop wallpaper (Raspberry Pi OS desktop). Run as the desktop user; install.sh does it for you.
#
#   bash deploy/wallpaper.sh          # turn it on (a picture you chose yourself is left alone)
#   bash deploy/wallpaper.sh off      # back to how it was
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PICTURE="$APP_DIR/deploy/wallpaper.png"
SYSTEM="${PIXELPORTAL_XDG:-/etc/xdg}/pcmanfm"      # overridable for tests
USERS="${XDG_CONFIG_HOME:-$HOME/.config}/pcmanfm"
BACKUP=before-pixelportal
MODE="${1:-on}"
[[ "$MODE" == on || "$MODE" == off ]] || { echo "usage: bash deploy/wallpaper.sh [on|off]"; exit 1; }
shopt -s nullglob

picture_of() { sed -n 's/^wallpaper=//p' "$1" | tail -1; }
set_key() {  # file key value: replace the line, or add it under [*]
  if grep -q "^$2=" "$1"; then sed -i "s|^$2=.*|$2=$3|" "$1"; else sed -i "/^\[\*\]/a $2=$3" "$1"; fi
}

CHANGED=0; KEPT=0
# The desktop's settings are in a folder per profile (LXDE-pi on Raspberry Pi OS), a file per screen.
PROFILES=(LXDE-pi)
for d in "$SYSTEM"/*/ "$USERS"/*/; do PROFILES+=("$(basename "$d")"); done
while read -r profile; do
  dir="$USERS/$profile"
  if [[ "$MODE" == off ]]; then
    for f in "$dir"/desktop-items-*.conf; do
      [[ "$(picture_of "$f")" == */deploy/wallpaper.png ]] || continue
      if [[ -f "$f.$BACKUP" ]]; then mv -f "$f.$BACKUP" "$f"; else rm "$f"; fi
      CHANGED=1
    done
    continue
  fi
  own=""
  for f in "$dir"/desktop-items-*.conf; do
    now="$(picture_of "$f")"
    case "$now" in ""|/usr/share/*|*/deploy/wallpaper.png) ;; *) own="$now" ;; esac
  done
  if [[ -n "$own" ]]; then echo "  keeping your own wallpaper: $own"; KEPT=1; continue; fi
  mkdir -p "$dir"
  for f in "$dir"/desktop-items-{0,1}.conf "$dir"/desktop-items-*.conf; do
    if [[ -f "$f" ]]; then
      now="$(picture_of "$f")"
      [[ "$now" == "$PICTURE" ]] && continue
      [[ "$now" == */deploy/wallpaper.png ]] || cp "$f" "$f.$BACKUP"
      grep -q '^\[\*\]' "$f" || printf '\n[*]\n' >> "$f"
    elif [[ -f "$SYSTEM/$profile/desktop-items-0.conf" ]]; then
      cp "$SYSTEM/$profile/desktop-items-0.conf" "$f"
    else
      printf '[*]\n' > "$f"
    fi
    set_key "$f" wallpaper "$PICTURE"
    set_key "$f" wallpaper_mode fit
    set_key "$f" wallpaper_common 1
    set_key "$f" desktop_bg "#000000"
    CHANGED=1
  done
done < <(printf '%s\n' "${PROFILES[@]}" | sort -u)

# Change it right away if this is run from the desktop itself
if [[ "$MODE" == on && $CHANGED -eq 1 && $KEPT -eq 0 && -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]] && command -v pcmanfm >/dev/null; then
  timeout 10 pcmanfm --set-wallpaper "$PICTURE" --wallpaper-mode=fit >/dev/null 2>&1 || true
fi
if [[ $CHANGED -eq 1 ]]; then echo "Wallpaper $MODE. You'll see it after a reboot at the latest."; else echo "Wallpaper: nothing to change."; fi
