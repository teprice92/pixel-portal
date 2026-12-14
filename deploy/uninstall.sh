#!/usr/bin/env bash
# Removes the Pixel Portal service, kiosk autostart and sudoers rule. Leaves the folder and data/.
set -u
APP_USER="${SUDO_USER:-$USER}"
APP_HOME="$(getent passwd "$APP_USER" | cut -d: -f6)"
sudo systemctl disable --now pixelportal.service 2>/dev/null
sudo rm -f /etc/systemd/system/pixelportal.service /etc/sudoers.d/pixelportal
sudo systemctl daemon-reload
sed -i '/deploy\/kiosk.sh/d' "$APP_HOME/.config/labwc/autostart" 2>/dev/null
rm -f "$APP_HOME/.config/autostart/pixelportal.desktop"
sudo nmcli con delete pixelportal-switch >/dev/null 2>&1
echo "Pixel Portal removed from startup. Delete the folder to remove it completely."
