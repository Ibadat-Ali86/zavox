#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${HOME}/.local/share/zavox"
EXT_UUID="zavox@ibadat-ali86.github.io"
EXT_SRC="${REPO_ROOT}/extension/${EXT_UUID}"
EXT_DST="${HOME}/.local/share/gnome-shell/extensions/${EXT_UUID}"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

require_cmd() {
    if ! command -v "$1" >/dev/null 2>&1; then
        echo "Error: required command '$1' is not installed." >&2
        exit 1
    fi
}

require_cmd uv
require_cmd parecord
require_cmd glib-compile-schemas
require_cmd gnome-extensions
require_cmd systemctl

if ! id -nG "${USER}" | tr ' ' '\n' | grep -qx "input"; then
    echo "Warning: user '${USER}' is not in the 'input' group." >&2
    echo "Global hotkey detection requires: sudo usermod -aG input ${USER} (then log out/in)." >&2
fi

# Clean up pre-rebrand whisper-ptt installation if present so evdev listeners do not collide.
if systemctl --user list-unit-files whisper-ptt.service >/dev/null 2>&1; then
    systemctl --user disable --now whisper-ptt.service 2>/dev/null || true
    rm -f "${SYSTEMD_DIR}/whisper-ptt.service"
fi
if [ -d "${HOME}/.local/share/gnome-shell/extensions/whisper-ptt@ibadat-ali86.github.io" ]; then
    gnome-extensions disable whisper-ptt@ibadat-ali86.github.io 2>/dev/null || true
    rm -rf "${HOME}/.local/share/gnome-shell/extensions/whisper-ptt@ibadat-ali86.github.io"
fi

echo "==> Installing Python daemon into ${APP_DIR}"
mkdir -p "${APP_DIR}"
cp -f "${REPO_ROOT}/pyproject.toml" "${REPO_ROOT}/.python-version" "${REPO_ROOT}/README.md" "${APP_DIR}/"
if [ -f "${REPO_ROOT}/uv.lock" ]; then
    cp -f "${REPO_ROOT}/uv.lock" "${APP_DIR}/"
fi
rm -rf "${APP_DIR}/daemon"
cp -r "${REPO_ROOT}/daemon" "${APP_DIR}/daemon"

(
    cd "${APP_DIR}"
    uv sync --no-dev
)

echo "==> Installing GNOME Shell extension (${EXT_UUID})"
mkdir -p "$(dirname "${EXT_DST}")"
rm -rf "${EXT_DST}"
cp -r "${EXT_SRC}" "${EXT_DST}"
glib-compile-schemas --strict "${EXT_DST}/schemas/"

echo "==> Installing and starting systemd --user service"
mkdir -p "${SYSTEMD_DIR}"
cp -f "${REPO_ROOT}/systemd/zavox.service" "${SYSTEMD_DIR}/zavox.service"
systemctl --user daemon-reload
systemctl --user enable zavox.service
systemctl --user restart zavox.service

echo "==> Enabling GNOME Shell extension"
if gnome-extensions info "${EXT_UUID}" >/dev/null 2>&1; then
    gnome-extensions enable "${EXT_UUID}" || true
    echo "Extension enabled."
else
    echo "Extension files installed to ${EXT_DST}."
    echo "On GNOME Wayland, log out and log back in once so GNOME Shell discovers the new extension,"
    echo "then run: gnome-extensions enable ${EXT_UUID}"
fi

echo "==> Done! Hold Right Alt to dictate, release to translate & paste."
