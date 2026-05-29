"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from morning_dadjoke.config import AppConfig


@pytest.fixture
def minimal_config() -> AppConfig:
    """A fully-defaulted config; tweak fields in individual tests."""
    return AppConfig()


@pytest.fixture
def wired_config() -> AppConfig:
    """A config wired to a fake MeshMonitor + a known joke source order."""
    cfg = AppConfig()
    cfg.meshmonitor.url = "http://meshmonitor.test"
    cfg.meshmonitor.api_token = "mm-test-token"
    cfg.meshmonitor.channel_index = 0
    cfg.meshmonitor.retry_sleep_seconds = 0  # no test delays
    cfg.joke.sources = ["icanhazdadjoke", "local_pool"]
    cfg.message.prefix = "Good morning!"
    cfg.message.max_bytes = 220
    cfg.lockfile.path = "/tmp/morning-dadjoke-test.lock"
    return cfg


@pytest.fixture
def write_config_yaml(tmp_path: Path):
    """Factory: write a config.yaml in tmp_path and return its path."""

    def _write(body: str) -> Path:
        p = tmp_path / "config.yaml"
        p.write_text(body)
        return p

    return _write


@pytest.fixture
def tmp_lockfile(tmp_path: Path) -> Path:
    return tmp_path / "morning-dadjoke.lock"


@pytest.fixture
def local_pool_yaml(tmp_path: Path) -> Path:
    """Write a tiny YAML joke pool and return its path."""
    p = tmp_path / "jokes.yaml"
    p.write_text(
        "jokes:\n"
        '  - "Why did the chicken cross the playground? To get to the other slide."\n'
        '  - "What do you call a pile of cats? A meowtain."\n'
        '  - "Why did the bicycle fall over? Because it was two-tired."\n'
    )
    return p
