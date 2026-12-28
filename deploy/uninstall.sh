#!/usr/bin/env bash
# Removes the Pixel Portal service, kiosk autostart, sudoers rule and power-button setup. Leaves the folder and data/.
set -u
APP_USER="${SUDO_USER:-$USER}"
APP_HOME="$(getent passwd "$APP_USER" | cut -d: -f6)"
sudo systemctl disable --now pixelportal.service 2>/dev/null
[[ -d /usr/share/plymouth/themes/pixelportal ]] && bash "$(dirname "${BASH_SOURCE[0]}")/splash.sh" off
sudo rm -f /etc/systemd/system/pixelportal.service /etc/sudoers.d/pixelportal
sudo systemctl daemon-reload
sed -i '/deploy\/kiosk.sh/d' "$APP_HOME/.config/labwc/autostart" 2>/dev/null
rm -f "$APP_HOME/.config/autostart/pixelportal.desktop" "$APP_HOME/.local/share/applications/pixelportal.desktop" "$APP_HOME/Desktop/pixelportal.desktop"
bash "$(dirname "${BASH_SOURCE[0]}")/wallpaper.sh" off
sudo nmcli con delete pixelportal-switch >/dev/null 2>&1
sudo rm -f /etc/udev/rules.d/99-pixelportal-backlight.rules
for cfg in /boot/firmware/config.txt /boot/config.txt; do
  [[ -f "$cfg" ]] && sudo sed -i '/^# Pixel Portal power button (GPIO3 \/ pin 5 to ground)$/d' "$cfg"
  [[ -f "$cfg" ]] && sudo sed -i '/^dtoverlay=gpio-key,gpio=3,active_low=1,gpio_pull=up,keycode=148$/d' "$cfg"
done
echo "Pixel Portal removed from startup. Delete the folder to remove it completely."
