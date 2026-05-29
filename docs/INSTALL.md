# Install

## TL;DR

```bash
git clone https://github.com/rancur/meshtastic-morning-dadjoke.git
cd meshtastic-morning-dadjoke
./scripts/install.sh
```

The interactive installer:

1. Creates a `.venv` and installs the `morning-dadjoke` CLI.
2. Prompts for the bare minimum config: MeshMonitor URL + token, channel, joke sources, lockfile path.
3. Runs `morning-dadjoke doctor` (verifies sources + MeshMonitor + posts a one-line **TEST** broadcast — humans on your channel will see it).
4. Asks how you want to schedule:
   - **systemd timer** (recommended) — installs `morning-dadjoke.service` + `morning-dadjoke.timer`, default fire `07:00` daily local.
   - **cron** — prints a flock-wrapped cron line for you to paste into `crontab -e`.
   - **skip** — wire up your own scheduler.

## Requirements

- Python 3.10+
- A reachable MeshMonitor instance (https://github.com/Yeraze/meshmonitor) with `MM_API_TOKEN` set.
- Either internet access (for `icanhazdadjoke`), or a local YAML joke pool — or both.

## Manual install (no `install.sh`)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"

cp config.example.yaml config.yaml
cp .env.example .env
# edit .env to set MESHMONITOR_URL, MESHMONITOR_API_TOKEN, etc.

morning-dadjoke doctor
morning-dadjoke post-dadjoke --dry-run
```

## Scheduling — cron

The flock guard is built into the CLI itself, so the cron line is one-liner-clean:

```cron
0 7 * * * /path/to/.venv/bin/morning-dadjoke post-dadjoke >> /var/log/morning-dadjoke.log 2>&1
```

If you want a defense-in-depth second guard at the cron layer (recommended on hosts that have multiple `morning-dadjoke` checkouts):

```cron
0 7 * * * /usr/bin/flock -n /var/lock/morning-dadjoke-cron.lock /path/to/.venv/bin/morning-dadjoke post-dadjoke >> /var/log/morning-dadjoke.log 2>&1
```

## Scheduling — systemd

```bash
sudo morning-dadjoke install-systemd --working-dir "$PWD" --on-calendar "*-*-* 07:00:00"
```

This drops `morning-dadjoke.service` + `morning-dadjoke.timer` into `/etc/systemd/system/`, runs `daemon-reload`, enables the timer, and starts it.

Override the schedule anytime with `--on-calendar` (any [systemd OnCalendar expression](https://www.freedesktop.org/software/systemd/man/systemd.time.html) works).

## Uninstall

```bash
sudo systemctl disable --now morning-dadjoke.timer
sudo rm /etc/systemd/system/morning-dadjoke.*
sudo systemctl daemon-reload
```

Or for the cron flavor: remove the cron line and delete the lockfile.
