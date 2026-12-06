#!/usr/bin/env bash
set -euo pipefail

EXT_UUID="zavox@ibadat-ali86.github.io"
APP_DIR="${HOME}/.local/share/zavox"
EXT_DST="${HOME}/.local/share/gnome-shell/extensions/${EXT_UUID}"
SERVICE_FILE="${HOME}/.config/systemd/user/zavox.service"

echo "==> Disabling GNOME Shell extension"
gnome-extensions disable "${EXT_UUID}" 2>/dev/null || true
rm -rf "${EXT_DST}"

echo "==> Stopping and removing systemd --user service"
systemctl --user disable --now zavox.service 2>/dev/null || true
rm -f "${SERVICE_FILE}"
systemctl --user daemon-reload

echo "==> Removing daemon virtual environment"
rm -rf "${APP_DIR}"

echo "==> Uninstalled zavox. (User config at ~/.config/zavox preserved.)"
