#!/usr/bin/env bash
# Pixel Portal installer for Raspberry Pi OS (Bookworm or newer, desktop edition).
#
#   cd ~/pixel-portal && bash deploy/install.sh               # normal install
#   bash deploy/install.sh --direct-switch                     # also set up eth0 for a switch cabled straight to the Pi
#   bash deploy/install.sh --rotate 90                         # rotate the Touch Display 2 (0/90/180/270)
#
# Safe to run again (e.g. after moving the folder). What it does:
#   1. installs system packages (git, python venv, chromium, wlr-randr)
#   2. creates .venv and installs Python requirements
#   3. installs the pixelportal systemd service (starts on boot, restarts on crash/update)
#   4. lets the app reboot/shut down the Pi (narrow sudoers rule)
#   5. autostarts the full-screen kiosk browser on the touch screen at login
#   6. turns on desktop auto-login and turns off screen blanking
#   7. sets up the power button on GPIO3 (pin 5) and lets the app switch the screen off
#   8. sets the Pixel Portal wallpaper (seen briefly before the kiosk opens), unless you picked your own
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_USER="${SUDO_USER:-$USER}"
APP_HOME="$(getent passwd "$APP_USER" | cut -d: -f6)"
ROTATE=""
DIRECT_SWITCH=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rotate) ROTATE="$2"; shift 2 ;;
    --direct-switch) DIRECT_SWITCH=1; shift ;;
    *) echo "unknown option $1"; exit 1 ;;
  esac
done

case "$ROTATE" in ""|0|90|180|270) ;; *) echo "--rotate must be 0, 90, 180 or 270"; exit 1 ;; esac

if [[ "$APP_USER" == "root" ]]; then
  echo "Run this as your normal user (it uses sudo when needed), not as root."; exit 1
fi

say() { printf '\n\033[1;35m▶ %s\033[0m\n' "$*"; }

say "Installing system packages"
sudo apt-get update -y
CHROME_PKG=chromium
apt-cache show chromium >/dev/null 2>&1 || CHROME_PKG=chromium-browser
# fonts-noto-color-emoji + fonts-symbola: the UI's button icons (🌈 🎨 ⏻ ...); Raspberry Pi OS has no emoji font
sudo apt-get install -y git python3-venv python3-pip "$CHROME_PKG" wlr-randr curl fonts-noto-color-emoji
sudo apt-get install -y fonts-symbola 2>/dev/null || true

say "Python environment"
cd "$APP_DIR"
[[ -d .venv ]] || python3 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q
mkdir -p data

say "Boot service (pixelportal.service)"
sudo tee /etc/systemd/system/pixelportal.service >/dev/null <<EOF
[Unit]
Description=Pixel Portal retro game hub
Wants=network-online.target
After=network-online.target
# keep retrying forever (no "start limit hit"); after 3 failed starts the app itself
# drops into safe mode, see server/pixelportal/safety.py
StartLimitIntervalSec=0

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
Environment=PYTHONPATH=$APP_DIR/server
Environment=PIXELPORTAL_PORT=8080
ExecStart=$APP_DIR/.venv/bin/python -m pixelportal
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable pixelportal.service
sudo systemctl restart pixelportal.service

say "Allow the app to reboot / shut down the Pi"
SUDOERS=/etc/sudoers.d/pixelportal
TMP=$(mktemp)
echo "$APP_USER ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff, /bin/systemctl reboot, /bin/systemctl poweroff" > "$TMP"
sudo visudo -cf "$TMP" >/dev/null && sudo install -m 0440 "$TMP" "$SUDOERS"
rm -f "$TMP"

say "Allow the app to join Wi-Fi networks (Settings → Wi-Fi)"
if [[ -d /etc/polkit-1/rules.d ]] || sudo test -d /etc/polkit-1/rules.d; then
  sudo tee /etc/polkit-1/rules.d/50-pixelportal-wifi.rules >/dev/null <<EOF
polkit.addRule(function(action, subject) {
  if (subject.user == "$APP_USER" && ["network-control", "enable-disable-wifi", "wifi.scan", "settings.modify.system"]
      .some(function(a) { return action.id == "org.freedesktop.NetworkManager." + a; })) return polkit.Result.YES;
});
EOF
  sudo chmod 644 /etc/polkit-1/rules.d/50-pixelportal-wifi.rules
fi

say "Kiosk browser on login"
chmod +x "$APP_DIR/deploy/kiosk.sh"
KIOSK_LINE="$APP_DIR/deploy/kiosk.sh &"
# Wayland / labwc (Raspberry Pi OS default since late 2024)
mkdir -p "$APP_HOME/.config/labwc"
touch "$APP_HOME/.config/labwc/autostart"
sed -i '/deploy\/kiosk.sh/d' "$APP_HOME/.config/labwc/autostart"
echo "$KIOSK_LINE" >> "$APP_HOME/.config/labwc/autostart"
# Older Wayfire images
if [[ -f "$APP_HOME/.config/wayfire.ini" ]] && ! grep -q kiosk.sh "$APP_HOME/.config/wayfire.ini"; then
  printf '\n[autostart]\npixelportal = %s/deploy/kiosk.sh\n' "$APP_DIR" >> "$APP_HOME/.config/wayfire.ini"
fi
# X11 / LXDE images
mkdir -p "$APP_HOME/.config/autostart"
cat > "$APP_HOME/.config/autostart/pixelportal.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Pixel Portal kiosk
Exec=$APP_DIR/deploy/kiosk.sh
X-GNOME-Autostart-enabled=true
EOF
if [[ -n "$ROTATE" ]]; then
  touch "$APP_DIR/data/kiosk.env"   # keep any other settings in there
  sed -i '/^PIXELPORTAL_ROTATE=/d' "$APP_DIR/data/kiosk.env"
  echo "PIXELPORTAL_ROTATE=$ROTATE" >> "$APP_DIR/data/kiosk.env"
fi
chown -R "$APP_USER": "$APP_HOME/.config" "$APP_DIR/data"

say "Desktop auto-login + no screen blanking"
if command -v raspi-config >/dev/null; then
  sudo raspi-config nonint do_boot_behaviour B4 || true   # desktop, auto-login
  sudo raspi-config nonint do_blanking 1 || true          # disable blanking
fi

say "Desktop wallpaper"
# as the desktop user, so the settings files stay theirs; never worth stopping the install for
if [[ "$(id -un)" == "$APP_USER" ]]; then bash "$APP_DIR/deploy/wallpaper.sh" || true
else sudo -u "$APP_USER" -H bash "$APP_DIR/deploy/wallpaper.sh" || true; fi

if [[ $DIRECT_SWITCH -eq 1 ]]; then
  say "Ethernet for a switch cabled straight to the Pi"
  bash "$APP_DIR/deploy/switch-lan.sh" || true
fi

say "Power button (GPIO3 / pin 5 to ground) + screen on/off"
BOOT_CFG=/boot/firmware/config.txt
[[ -f "$BOOT_CFG" ]] || BOOT_CFG=/boot/config.txt
NEED_REBOOT=0
if [[ -f "$BOOT_CFG" ]]; then
  # The kernel reports the button as key KEY_PROG1 (148), which only Pixel Portal acts on.
  # GPIO3 also wakes a shut-down Pi in firmware, so the same button turns it back on.
  if ! grep -q "^dtoverlay=gpio-key,gpio=3" "$BOOT_CFG"; then
    # [all]: config.txt often ends inside a model-specific section like [cm5]
    printf '\n[all]\n# Pixel Portal power button (GPIO3 / pin 5 to ground)\ndtoverlay=gpio-key,gpio=3,active_low=1,gpio_pull=up,keycode=148\n' \
      | sudo tee -a "$BOOT_CFG" >/dev/null
    NEED_REBOOT=1
  fi
  if grep -q "^dtparam=i2c_arm=on" "$BOOT_CFG"; then
    echo "  ! I2C is on (dtparam=i2c_arm=on). GPIO3 is also I2C SCL, so the power button can't share it."
  fi
fi
sudo usermod -aG input,video,dialout "$APP_USER"
# Let the app (running as $APP_USER) switch the Touch Display backlight off and on.
echo 'SUBSYSTEM=="backlight", ACTION=="add", RUN+="/bin/chgrp video /sys%p/bl_power /sys%p/brightness", RUN+="/bin/chmod g+w /sys%p/bl_power /sys%p/brightness"' \
  | sudo tee /etc/udev/rules.d/99-pixelportal-backlight.rules >/dev/null
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=backlight --action=add || true
sudo systemctl restart pixelportal.service   # pick up the new groups

IP=$(hostname -I | awk '{print $1}')
say "Done!"
echo "  • The hub is running:  http://$IP:8080   (open it from your phone too)"
echo "  • Reboot to see the kiosk screen:  sudo reboot"
if [[ $NEED_REBOOT -eq 1 ]]; then echo "  • The power button starts working after that reboot"; fi
echo "  • Logs:  journalctl -u pixelportal -f"
