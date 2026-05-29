"""Config loader + env-overlay tests."""

from __future__ import annotations

import pytest

from morning_dadjoke.config import AppConfig, load_config


def test_defaults_have_sane_values():
    cfg = AppConfig()
    assert cfg.meshmonitor.url == "http://localhost:8080"
    assert cfg.meshmonitor.channel_index == 0
    assert cfg.joke.sources == ["icanhazdadjoke", "local_pool"]
    assert cfg.message.prefix == "Good morning!"
    assert cfg.message.max_bytes == 220
    assert cfg.lockfile.path == "/var/lock/morning-dadjoke.lock"


def test_load_config_returns_defaults_when_no_yaml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Strip env overrides that might leak in from the surrounding shell.
    for key in (
        "MESHMONITOR_URL",
        "MESHMONITOR_API_TOKEN",
        "JOKE_SOURCES",
        "MESSAGE_PREFIX",
        "LOCKFILE_PATH",
    ):
        monkeypatch.delenv(key, raising=False)
    cfg = load_config()
    assert cfg.meshmonitor.url == "http://localhost:8080"
    assert cfg.joke.sources == ["icanhazdadjoke", "local_pool"]


def test_load_config_from_yaml(write_config_yaml, monkeypatch):
    p = write_config_yaml(
        "meshmonitor:\n"
        "  url: http://elsewhere:9090\n"
        "  api_token: yaml-token\n"
        "joke:\n"
        "  sources: [local_pool]\n"
        "message:\n"
        '  prefix: "Howdy partner!"\n'
    )
    # Make sure env vars do NOT leak in for this test.
    for key in ("MESHMONITOR_URL", "MESHMONITOR_API_TOKEN", "JOKE_SOURCES", "MESSAGE_PREFIX"):
        monkeypatch.delenv(key, raising=False)
    cfg = load_config(p)
    assert cfg.meshmonitor.url == "http://elsewhere:9090"
    assert cfg.meshmonitor.api_token == "yaml-token"
    assert cfg.joke.sources == ["local_pool"]
    assert cfg.message.prefix == "Howdy partner!"


def test_env_overrides_yaml(write_config_yaml, monkeypatch):
    p = write_config_yaml("meshmonitor:\n  url: http://from-yaml:8080\n  api_token: yaml-token\n")
    monkeypatch.setenv("MESHMONITOR_URL", "http://from-env:9999")
    monkeypatch.setenv("MESHMONITOR_API_TOKEN", "env-token")
    cfg = load_config(p)
    assert cfg.meshmonitor.url == "http://from-env:9999"
    assert cfg.meshmonitor.api_token == "env-token"


def test_env_var_substitution_inside_yaml(write_config_yaml, monkeypatch):
    monkeypatch.setenv("MY_LOCAL_TOKEN", "from-env-substitution")
    p = write_config_yaml('meshmonitor:\n  api_token: "${MY_LOCAL_TOKEN}"\n')
    cfg = load_config(p)
    assert cfg.meshmonitor.api_token == "from-env-substitution"


def test_joke_sources_env_var_csv(monkeypatch):
    monkeypatch.setenv("JOKE_SOURCES", "local_pool, icanhazdadjoke")
    cfg = AppConfig()
    from morning_dadjoke.config import _apply_env_overrides

    _apply_env_overrides(cfg)
    assert cfg.joke.sources == ["local_pool", "icanhazdadjoke"]


def test_extra_keys_in_yaml_are_rejected(write_config_yaml):
    p = write_config_yaml("totally_made_up_section:\n  foo: bar\n")
    with pytest.raises(Exception) as exc_info:
        load_config(p)
    # Pydantic ValidationError contains "Extra inputs are not permitted"
    assert "Extra" in str(exc_info.value) or "extra" in str(exc_info.value)
