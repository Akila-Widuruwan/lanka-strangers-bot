#!/usr/bin/env bash
# One-shot installer for a Debian/Ubuntu VPS.
#
#   sudo bash deploy/install.sh
#
# What it does:
#   1. Installs python3 + venv.
#   2. Creates a dedicated system user (default: lankabot).
#   3. Copies the bot to APP_DIR (default: /opt/lanka-strangers) — WITHOUT .env,
#      the local virtualenv, caches or data.
#   4. Builds a virtualenv and installs requirements.txt.
#   5. Creates .env from .env.example (if missing) and locks it to 600.
#   6. Installs and enables the systemd service (deploy/lanka-strangers.service).
#
# Re-running it updates the code in place and keeps .env and data/bot.db.
#
# Environment overrides:
#   APP_DIR=/opt/lanka-strangers  APP_USER=lankabot  SERVICE_NAME=lanka-strangers

set -euo pipefail

APP_DIR="${APP_DIR:-/opt/lanka-strangers}"
APP_USER="${APP_USER:-lankabot}"
SERVICE_NAME="${SERVICE_NAME:-lanka-strangers}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root:  sudo bash deploy/install.sh" >&2
  exit 1
fi

if [[ ! -f "${REPO_DIR}/bot/__main__.py" ]]; then
  echo "Run this script from a clone of the lanka-strangers-bot repository." >&2
  exit 1
fi

echo "==> Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq "${PYTHON_BIN}" "${PYTHON_BIN}-venv" "${PYTHON_BIN}-pip" >/dev/null

echo "==> Creating system user ${APP_USER}"
if ! id -u "${APP_USER}" >/dev/null 2>&1; then
  useradd --system --create-home --shell /usr/sbin/nologin "${APP_USER}"
fi

echo "==> Copying project to ${APP_DIR}"
install -d -o "${APP_USER}" -g "${APP_USER}" "${APP_DIR}" "${APP_DIR}/data"
rm -rf "${APP_DIR}/bot"
cp -a "${REPO_DIR}/bot" "${APP_DIR}/bot"
cp -a "${REPO_DIR}/assets" "${APP_DIR}/assets"
cp -a "${REPO_DIR}/scripts" "${APP_DIR}/scripts"
cp -a "${REPO_DIR}/requirements.txt" "${APP_DIR}/requirements.txt"
cp -a "${REPO_DIR}/README.md" "${APP_DIR}/README.md"
# Local-only files that must not travel to the server.
rm -f "${APP_DIR}/assets/.profile_photo.sha256"
rm -f "${APP_DIR}/assets/"*.miora

echo "==> Creating virtualenv and installing dependencies"
if [[ ! -x "${APP_DIR}/.venv/bin/python" ]]; then
  "${PYTHON_BIN}" -m venv "${APP_DIR}/.venv"
fi
"${APP_DIR}/.venv/bin/python" -m pip install --quiet --upgrade pip
"${APP_DIR}/.venv/bin/python" -m pip install --quiet -r "${APP_DIR}/requirements.txt"

NEW_ENV=0
if [[ ! -f "${APP_DIR}/.env" ]]; then
  cp "${APP_DIR}/.env.example" "${APP_DIR}/.env"
  NEW_ENV=1
fi

chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"
chmod 600 "${APP_DIR}/.env"

echo "==> Installing systemd service ${SERVICE_NAME}.service"
sed -e "s|@APP_DIR@|${APP_DIR}|g" -e "s|@APP_USER@|${APP_USER}|g" \
  "${REPO_DIR}/deploy/lanka-strangers.service" \
  > "/etc/systemd/system/${SERVICE_NAME}.service"
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}.service" >/dev/null

echo
if [[ "${NEW_ENV}" -eq 1 ]]; then
  echo "Next: put your BOT_TOKEN, GEMINI_API_KEYS and ADMIN_IDS in ${APP_DIR}/.env"
  echo "      (nano ${APP_DIR}/.env), then start the bot:"
else
  echo "Next: start or restart the bot:"
fi
echo "      systemctl restart ${SERVICE_NAME}"
echo "      systemctl status ${SERVICE_NAME}"
echo "      journalctl -u ${SERVICE_NAME} -f"
