"""CLI tests — surface, version, dry-run, lock-busy exits 0."""

from __future__ import annotations

import requests_mock
from click.testing import CliRunner

from morning_dadjoke.__main__ import cli


def test_cli_version_prints_v0_1_0():
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_cli_help_lists_all_commands():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    for cmd in ("post-dadjoke", "test-format", "doctor", "install-systemd"):
        assert cmd in result.output


def test_cli_test_format_prints_joke(monkeypatch, tmp_path):
    """test-format should fetch + print a joke without posting."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MESHMONITOR_URL", "http://meshmonitor.test")
    monkeypatch.setenv("MESHMONITOR_API_TOKEN", "tok")
    monkeypatch.setenv("JOKE_SOURCES", "icanhazdadjoke")
    monkeypatch.setenv("MESSAGE_PREFIX", "Good morning!")

    runner = CliRunner()
    with requests_mock.Mocker() as m:
        m.get(
            "https://icanhazdadjoke.com/",
            text="Why don't eggs tell jokes? They'd crack each other up.",
        )
        result = runner.invoke(cli, ["test-format"])
    assert result.exit_code == 0, result.output
    assert "Good morning! Why don't eggs tell jokes?" in result.output
    assert "icanhazdadjoke" in result.output


def test_cli_post_dadjoke_dry_run(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MESHMONITOR_URL", "http://meshmonitor.test")
    monkeypatch.setenv("MESHMONITOR_API_TOKEN", "tok")
    monkeypatch.setenv("JOKE_SOURCES", "icanhazdadjoke")
    monkeypatch.setenv("LOCKFILE_PATH", str(tmp_path / "lock"))

    runner = CliRunner()
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="What's brown and sticky? A stick.")
        # MeshMonitor is mocked but should NOT be called in dry-run.
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        result = runner.invoke(cli, ["post-dadjoke", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "OK" in result.output
    assert "stick" in result.output


def test_cli_post_dadjoke_lock_busy_exits_zero(monkeypatch, tmp_path):
    """If the lock is already held, cron should see exit 0 (not an alert)."""
    from morning_dadjoke.dadjoke_poster import acquire_post_lock

    monkeypatch.chdir(tmp_path)
    lock_path = tmp_path / "lock"
    monkeypatch.setenv("MESHMONITOR_URL", "http://meshmonitor.test")
    monkeypatch.setenv("MESHMONITOR_API_TOKEN", "tok")
    monkeypatch.setenv("JOKE_SOURCES", "local_pool")
    monkeypatch.setenv("LOCKFILE_PATH", str(lock_path))

    runner = CliRunner()
    with acquire_post_lock(lock_path):
        result = runner.invoke(cli, ["post-dadjoke"])
    assert result.exit_code == 0, result.output
    assert "skipping" in result.output.lower()
