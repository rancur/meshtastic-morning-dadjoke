#!/usr/bin/env bash
# meshtastic-morning-dadjoke installer.
# Idempotent. Safe to re-run. Asks the bare minimum and writes config.yaml + .env.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

green() { printf "\033[32m%s\033[0m\n" "$*"; }
red()   { printf "\033[31m%s\033[0m\n" "$*"; }
bold()  { printf "\033[1m%s\033[0m\n" "$*"; }
ask() {
  # ask <prompt> <var-name> [default]
  local prompt="$1" var="$2" default="${3:-}"
  local val
  if [[ -n "$default" ]]; then
    read -rp "$prompt [$default]: " val
    val="${val:-$default}"
  else
    read -rp "$prompt: " val
  fi
  printf -v "$var" '%s' "$val"
}

bold "meshtastic-morning-dadjoke — interactive installer"
echo "Repo root: $REPO_ROOT"
echo

# --- 1. Python venv -----------------------------------------------------------
PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  red "python3 not found on PATH; install Python 3.10+ first."
  exit 2
fi

if [[ ! -d .venv ]]; then
  echo "Creating .venv via $PYTHON -m venv..."
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --quiet --upgrade pip
echo "Installing package + deps..."
pip install --quiet -e ".[dev]"

green "  -> .venv ready, morning-dadjoke CLI available"

# --- 2. config / env ---------------------------------------------------------
if [[ -f .env ]]; then
  echo
  bold "Detected existing .env — keeping it. Edit by hand or delete to re-run prompts."
else
  echo
  bold "Let's collect the bare minimum config. (You can edit .env later for everything else.)"

  ask "MeshMonitor URL" MESHMONITOR_URL "http://localhost:8080"
  ask "MeshMonitor API token (Yeraze/meshmonitor MM_API_TOKEN)" MESHMONITOR_API_TOKEN
  ask "Default channel index (0 = primary)" MESHMONITOR_CHANNEL_INDEX 0

  echo
  bold "Joke sources — order matters (first to succeed wins):"
  echo "  - icanhazdadjoke   (free API, no auth, internet required)"
  echo "  - local_pool       (YAML file you provide, offline-safe)"
  ask "Joke sources (comma-separated)" JOKE_SOURCES "icanhazdadjoke,local_pool"
  ask "Local joke pool path (optional, YAML with top-level 'jokes:' list)" LOCAL_JOKE_POOL_PATH ""

  echo
  ask "Message prefix" MESSAGE_PREFIX "Good morning!"
  ask "Max message bytes (Meshtastic safe cap)" MESSAGE_MAX_BYTES 220

  echo
  ask "Lockfile path (flock guard; see README)" LOCKFILE_PATH "/var/lock/morning-dadjoke.lock"

  cat > .env <<EOF
MESHMONITOR_URL=${MESHMONITOR_URL}
MESHMONITOR_API_TOKEN=${MESHMONITOR_API_TOKEN}
MESHMONITOR_CHANNEL_INDEX=${MESHMONITOR_CHANNEL_INDEX}

JOKE_SOURCES=${JOKE_SOURCES}
ICANHAZDADJOKE_URL=https://icanhazdadjoke.com/
ICANHAZDADJOKE_USER_AGENT=meshtastic-morning-dadjoke (https://github.com/rancur/meshtastic-morning-dadjoke)
LOCAL_JOKE_POOL_PATH=${LOCAL_JOKE_POOL_PATH}

MESSAGE_PREFIX=${MESSAGE_PREFIX}
MESSAGE_MAX_BYTES=${MESSAGE_MAX_BYTES}

LOCKFILE_PATH=${LOCKFILE_PATH}

MORNING_DADJOKE_LOG_LEVEL=INFO
EOF
  chmod 600 .env
  green "  -> wrote .env (permissions 600). Edit any time."
fi

if [[ ! -f config.yaml ]]; then
  cp config.example.yaml config.yaml
  green "  -> wrote config.yaml from example. Override anything via .env."
fi

# --- 3. doctor check ----------------------------------------------------------
echo
bold "Running 'morning-dadjoke doctor' to verify joke source + MeshMonitor connectivity..."
echo "(Will post a one-line TEST broadcast to your mesh — humans on your channel will see it.)"
read -rp "Run doctor now? [Y/n]: " run_doctor
run_doctor="${run_doctor:-Y}"
if [[ "$run_doctor" =~ ^[Yy]$ ]]; then
  set -a; source .env; set +a
  morning-dadjoke doctor || { red "doctor failed — fix the errors above before continuing."; exit 1; }
fi

# --- 4. optional schedule ----------------------------------------------------
echo
bold "How do you want to schedule the daily post?"
echo "  1) systemd timer (recommended on Pi / Linux servers)"
echo "  2) cron line you'll add yourself (we'll print one with flock wrapping)"
echo "  3) skip — I'll wire it up later"
read -rp "Choice [1/2/3]: " sched_choice
sched_choice="${sched_choice:-1}"

case "$sched_choice" in
  1)
    ask "OnCalendar time (systemd syntax)" ON_CAL "*-*-* 07:00:00"
    if [[ "$EUID" -ne 0 ]]; then
      echo "Re-running install as sudo for systemd..."
      sudo -E env "PATH=$PATH" morning-dadjoke install-systemd \
        --working-dir "$REPO_ROOT" --on-calendar "$ON_CAL"
    else
      morning-dadjoke install-systemd --working-dir "$REPO_ROOT" --on-calendar "$ON_CAL"
    fi
    ;;
  2)
    LOCKFILE_PATH_FROM_ENV="$(grep '^LOCKFILE_PATH=' .env | cut -d= -f2-)"
    LOCKFILE_PATH_FROM_ENV="${LOCKFILE_PATH_FROM_ENV:-/var/lock/morning-dadjoke.lock}"
    BIN_PATH="$(command -v morning-dadjoke || echo morning-dadjoke)"
    echo
    bold "Add this to your crontab (crontab -e):"
    echo
    echo "# Daily 07:00 dad joke (flock-wrapped to prevent double-fire)"
    echo "0 7 * * * /usr/bin/flock -n ${LOCKFILE_PATH_FROM_ENV} ${BIN_PATH} post-dadjoke >> /var/log/morning-dadjoke.log 2>&1"
    echo
    ;;
  *)
    echo "Skipping schedule. You can run 'morning-dadjoke install-systemd' later."
    ;;
esac

echo
green "Done. Try: morning-dadjoke post-dadjoke --dry-run"
