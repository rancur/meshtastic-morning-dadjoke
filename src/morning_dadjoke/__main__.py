"""``morning-dadjoke`` CLI."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

import click

from . import __version__
from .config import load_config
from .dadjoke_poster import LockBusy, acquire_post_lock, post_dadjoke
from .joke_source import make_sources
from .meshmonitor_client import MeshMonitorClient, MeshMonitorError
from .message_formatter import format_message, message_byte_length


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@click.group()
@click.option(
    "--config",
    "config_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to config.yaml. Defaults to ./config.yaml if present, else env-only.",
)
@click.version_option(version=__version__, prog_name="morning-dadjoke")
@click.pass_context
def cli(ctx: click.Context, config_path: Path | None) -> None:
    """Daily dad-joke broadcast to your Meshtastic mesh via MeshMonitor."""
    cfg = load_config(config_path)
    _setup_logging(cfg.logging.level)
    ctx.ensure_object(dict)
    ctx.obj["config"] = cfg


@cli.command("post-dadjoke")
@click.option("--dry-run", is_flag=True, help="Format + print only; do not send.")
@click.option(
    "--no-lock",
    is_flag=True,
    help="Skip the flock guard. Only use if you know what you're doing.",
)
@click.pass_context
def post_dadjoke_cmd(ctx: click.Context, dry_run: bool, no_lock: bool) -> None:
    """One-shot: fetch a dad joke and post it to MeshMonitor.

    Default behavior takes an exclusive flock on the configured lockfile so
    two simultaneous cron firings cannot both broadcast. If the lock is busy,
    exits 0 with a "skipping" log line — cron then sees a clean exit.
    """
    cfg = ctx.obj["config"]

    def _run_and_report() -> None:
        result = post_dadjoke(cfg, dry_run=dry_run)
        if not result.success:
            click.echo(f"failed: {result.skipped_reason}", err=True)
            sys.exit(1)
        click.echo(f"OK source={result.source_name} message={result.message!r}")

    if no_lock:
        _run_and_report()
        return

    try:
        with acquire_post_lock(cfg.lockfile.path):
            _run_and_report()
    except LockBusy as exc:
        click.echo(f"skipping: {exc}")
        sys.exit(0)


@cli.command("test-format")
@click.pass_context
def test_format_cmd(ctx: click.Context) -> None:
    """Fetch + format ONE joke and print it. Does NOT post and does NOT take the lock."""
    cfg = ctx.obj["config"]
    sources = make_sources(cfg)
    for src in sources:
        joke = src.fetch()
        if joke:
            msg = format_message(joke, cfg.message.prefix)
            click.echo(f"source: {src.name}")
            click.echo(f"bytes:  {message_byte_length(msg)}")
            click.echo(f"output: {msg}")
            return
    click.echo("no source produced a joke", err=True)
    sys.exit(1)


@cli.command("doctor")
@click.pass_context
def doctor_cmd(ctx: click.Context) -> None:
    """Sanity-check config: joke source(s) reachable, MeshMonitor reachable + test post."""
    cfg = ctx.obj["config"]
    problems: list[str] = []

    click.echo(click.style("=== morning-dadjoke doctor ===", bold=True))
    click.echo(f"Joke sources: {cfg.joke.sources}")
    click.echo(f"MeshMonitor:  {cfg.meshmonitor.url}")
    click.echo(f"Lockfile:     {cfg.lockfile.path}")
    click.echo()

    # Sources
    click.echo("[1/3] Probing joke source(s)...")
    sources = make_sources(cfg)
    any_source_ok = False
    for src in sources:
        joke = src.fetch()
        if joke:
            click.echo(click.style(f"  OK — {src.name}: {joke[:80]}", fg="green"))
            any_source_ok = True
        else:
            click.echo(click.style(f"  WARN — {src.name} returned nothing", fg="yellow"))
    if not any_source_ok:
        problems.append("no joke source returned a joke")

    # MeshMonitor reachability
    click.echo("[2/3] Probing MeshMonitor...")
    mm = MeshMonitorClient(cfg)
    try:
        mm.ping()
        click.echo(click.style("  OK — MeshMonitor reachable", fg="green"))
    except (MeshMonitorError, Exception) as e:  # noqa: BLE001
        click.echo(click.style(f"  FAIL — {e}", fg="red"))
        problems.append(f"meshmonitor: {e}")

    # Test post
    click.echo("[3/3] Posting a one-line test broadcast...")
    test_msg = "TEST: morning-dadjoke doctor — please ignore"
    try:
        ok = mm.post_message(test_msg, label="doctor-test")
        if ok:
            click.echo(click.style("  OK — test broadcast accepted", fg="green"))
        else:
            click.echo(click.style("  FAIL — MeshMonitor refused the post", fg="red"))
            problems.append("meshmonitor post returned failure")
    except Exception as e:  # noqa: BLE001
        click.echo(click.style(f"  FAIL — {e}", fg="red"))
        problems.append(f"meshmonitor post: {e}")

    click.echo()
    if problems:
        click.echo(click.style(f"{len(problems)} problem(s) found:", fg="red", bold=True))
        for p in problems:
            click.echo(f"  - {p}")
        sys.exit(1)
    click.echo(click.style("all checks passed", fg="green", bold=True))


@cli.command("install-systemd")
@click.option(
    "--prefix",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("/etc/systemd/system"),
    help="Where to copy the unit files.",
)
@click.option(
    "--user",
    default="dadjoke",
    help="User the units will run as.",
)
@click.option(
    "--working-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="WorkingDirectory for the units (where config.yaml lives).",
)
@click.option(
    "--on-calendar",
    default="*-*-* 07:00:00",
    help="systemd OnCalendar expression for the timer (default: 07:00 daily local).",
)
@click.option("--no-enable", is_flag=True, help="Copy but don't enable/start.")
def install_systemd_cmd(
    prefix: Path,
    user: str,
    working_dir: Path,
    on_calendar: str,
    no_enable: bool,
) -> None:
    """Render + install systemd units. Requires root (or sudo)."""
    src_dir = Path(__file__).resolve().parent.parent.parent / "systemd"
    if not src_dir.is_dir():
        click.echo(f"systemd templates dir not found at {src_dir}", err=True)
        sys.exit(2)

    binary = shutil.which("morning-dadjoke") or sys.executable + " -m morning_dadjoke"

    units = [
        "morning-dadjoke.service",
        "morning-dadjoke.timer",
    ]
    for unit in units:
        src = src_dir / unit
        if not src.exists():
            click.echo(f"missing template {src}", err=True)
            sys.exit(2)
        rendered = src.read_text().format(
            user=user,
            working_dir=str(working_dir),
            binary=binary,
            on_calendar=on_calendar,
        )
        dst = prefix / unit
        dst.write_text(rendered)
        click.echo(f"wrote {dst}")

    if no_enable:
        return
    for action, unit in [
        ("daemon-reload", None),
        ("enable", "morning-dadjoke.timer"),
        ("start", "morning-dadjoke.timer"),
    ]:
        cmd = ["systemctl", action]
        if unit:
            cmd.append(unit)
        click.echo("$ " + " ".join(cmd))
        subprocess.run(cmd, check=False)


def main() -> None:  # pragma: no cover
    cli(obj={})


if __name__ == "__main__":  # pragma: no cover
    main()
