#!/usr/bin/env bash
# HDMI switch cabled straight into the Pi's Ethernet port; Wi-Fi keeps doing Alexa, the lights and updates.
#
#   bash deploy/switch-lan.sh [switch address]   # default: the address in Pixel Portal's settings (192.168.1.10)
#   bash deploy/switch-lan.sh off                # Ethernet back to normal
#
# Only traffic for the switch itself goes over the cable (a /32 route), so this also works when the home
# network uses the same 192.168.1.x range as the switch.
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CON=pixelportal-switch
ETH="${PIXELPORTAL_ETH:-eth0}"
PY="$APP_DIR/.venv/bin/python"; [[ -x "$PY" ]] || PY=python3

command -v nmcli >/dev/null || { echo "NetworkManager (nmcli) not found: set a static address on $ETH by hand (see README)."; exit 1; }

if [[ "${1:-}" == off ]]; then
  sudo nmcli con delete "$CON" >/dev/null 2>&1 || true
  sudo nmcli -w 5 device connect "$ETH" >/dev/null 2>&1 || true
  echo "Ethernet is back to normal."
  exit 0
fi

SWITCH="${1:-}"
if [[ -z "$SWITCH" ]]; then
  SWITCH=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["switch"]["host"])' "$APP_DIR/data/config.json" 2>/dev/null || true)
fi
SWITCH="${SWITCH:-192.168.1.10}"
[[ "$SWITCH" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || { echo "'$SWITCH' isn't an address like 192.168.1.10"; exit 1; }
[[ -e "/sys/class/net/$ETH" ]] || { echo "No Ethernet port called $ETH."; exit 1; }

# Everything else needs another connection. Don't cut off a Pi that's only on Ethernet.
HOME_IF=$(ip -4 route show default | awk -v e="$ETH" '{for (i=1;i<NF;i++) if ($i=="dev" && $(i+1)!=e) {print $(i+1); exit}}')
[[ -n "$HOME_IF" ]] || { echo "The Pi isn't on Wi-Fi yet. Connect it to Wi-Fi first (network icon at the top right of the desktop), then run this again."; exit 1; }

# An address for the Pi next to the switch's that nothing at home is using
NET="${SWITCH%.*}"; MINE=""
answers() { ping -c1 -W1 -I "$HOME_IF" "$1" >/dev/null 2>&1; }
MINE_NOW=$(nmcli -g ipv4.addresses con show "$CON" 2>/dev/null | cut -d/ -f1 || true)
if [[ "${MINE_NOW%.*}" == "$NET" && "$MINE_NOW" != "$SWITCH" ]]; then MINE="$MINE_NOW"; fi
SAME=0; [[ -n "$(ip -4 -o addr show dev "$HOME_IF" | grep -F " $NET." || true)" ]] && SAME=1
for n in 20 240 241 242 243 244; do
  [[ -z "$MINE" ]] || break
  [[ "$NET.$n" == "$SWITCH" ]] && continue
  ip -4 -o addr show | grep -qF " $NET.$n/" && continue
  if (( SAME )) && answers "$NET.$n"; then continue; fi
  MINE="$NET.$n"
done
[[ -n "$MINE" ]] || { echo "Couldn't find a free address next to $SWITCH."; exit 1; }
if (( SAME )) && [[ -z "$MINE_NOW" ]] && answers "$SWITCH"; then
  echo "Note: something on your home network answers at $SWITCH already. If that's the switch itself, it's plugged into"
  echo "your router and needs no cable to the Pi. If it's another device, the Pi won't be able to reach that one."
fi

sudo nmcli con delete "$CON" >/dev/null 2>&1 || true
sudo nmcli con add type ethernet ifname "$ETH" con-name "$CON" autoconnect yes connection.autoconnect-priority 100 \
  ipv4.method manual ipv4.addresses "$MINE/32" ipv4.routes "$SWITCH/32 src=$MINE" ipv4.never-default yes \
  ipv6.method ignore >/dev/null
if ! sudo nmcli con up "$CON" >/dev/null 2>&1; then
  echo "Saved. $ETH has no link yet: plug the switch's LAN port into the Pi and turn the switch on. It connects by itself."
  exit 0
fi

echo "Ethernet ($ETH): only for the switch at $SWITCH (the Pi is $MINE there)"
echo "$HOME_IF: everything else (Alexa, lights, phone, updates)"
sleep "${PIXELPORTAL_SETTLE:-2}"
if timeout 5 bash -c "exec 3<>/dev/tcp/$SWITCH/5000" 2>/dev/null; then
  echo "✓ The switch answers at $SWITCH port 5000."
else
  echo "✗ No answer from $SWITCH port 5000. Check the cable goes to the switch's LAN port, that the switch is on, and its address."
fi
