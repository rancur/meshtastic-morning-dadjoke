"""Configuration schema + loader for meshtastic-morning-dadjoke.

Loads from a YAML file, then overlays environment variables. Pydantic validates
the shape and surfaces actionable error messages on missing / wrong-typed fields.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

_ENV_VAR_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _expand_env(value: object) -> object:
    """Recursively replace ${VAR} occurrences in strings with os.environ values."""
    if isinstance(value, str):

        def repl(match: re.Match[str]) -> str:
            return os.environ.get(match.group(1), "")

        return _ENV_VAR_PATTERN.sub(repl, value)
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    return value


class MeshMonitorConfig(BaseModel):
    url: str = "http://localhost:8080"
    api_token: str = ""
    channel_index: int = 0
    retry_max_attempts: int = 3
    retry_sleep_seconds: int = 30
    retry_timeout_seconds: int = 15


class JokeConfig(BaseModel):
    sources: list[str] = Field(default_factory=lambda: ["icanhazdadjoke", "local_pool"])
    icanhazdadjoke_url: str = "https://icanhazdadjoke.com/"
    icanhazdadjoke_user_agent: str = (
        "meshtastic-morning-dadjoke (https://github.com/rancur/meshtastic-morning-dadjoke)"
    )
    icanhazdadjoke_timeout_seconds: int = 10
    local_pool_path: str = ""


class MessageConfig(BaseModel):
    prefix: str = "Good morning!"
    max_bytes: int = 220


class LockfileConfig(BaseModel):
    path: str = "/var/lock/morning-dadjoke.lock"


class LoggingConfig(BaseModel):
    level: str = "INFO"


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meshmonitor: MeshMonitorConfig = Field(default_factory=MeshMonitorConfig)
    joke: JokeConfig = Field(default_factory=JokeConfig)
    message: MessageConfig = Field(default_factory=MessageConfig)
    lockfile: LockfileConfig = Field(default_factory=LockfileConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


def _apply_env_overrides(cfg: AppConfig) -> AppConfig:
    """Environment variables override YAML — rotate tokens without editing files."""
    env = os.environ

    # MeshMonitor
    if "MESHMONITOR_URL" in env:
        cfg.meshmonitor.url = env["MESHMONITOR_URL"]
    if "MESHMONITOR_API_TOKEN" in env:
        cfg.meshmonitor.api_token = env["MESHMONITOR_API_TOKEN"]
    if "MESHMONITOR_CHANNEL_INDEX" in env:
        cfg.meshmonitor.channel_index = int(env["MESHMONITOR_CHANNEL_INDEX"])

    # Jokes
    if "JOKE_SOURCES" in env and env["JOKE_SOURCES"]:
        cfg.joke.sources = [s.strip() for s in env["JOKE_SOURCES"].split(",") if s.strip()]
    if "ICANHAZDADJOKE_URL" in env:
        cfg.joke.icanhazdadjoke_url = env["ICANHAZDADJOKE_URL"]
    if "ICANHAZDADJOKE_USER_AGENT" in env:
        cfg.joke.icanhazdadjoke_user_agent = env["ICANHAZDADJOKE_USER_AGENT"]
    if "LOCAL_JOKE_POOL_PATH" in env:
        cfg.joke.local_pool_path = env["LOCAL_JOKE_POOL_PATH"]

    # Message
    if "MESSAGE_PREFIX" in env:
        cfg.message.prefix = env["MESSAGE_PREFIX"]
    if "MESSAGE_MAX_BYTES" in env:
        cfg.message.max_bytes = int(env["MESSAGE_MAX_BYTES"])

    # Lockfile
    if "LOCKFILE_PATH" in env:
        cfg.lockfile.path = env["LOCKFILE_PATH"]

    if "MORNING_DADJOKE_LOG_LEVEL" in env:
        cfg.logging.level = env["MORNING_DADJOKE_LOG_LEVEL"]

    return cfg


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load + validate config from yaml + env overlay.

    If ``path`` is None and ``config.yaml`` does not exist, returns defaults +
    env overlay only — useful for "env-only" deployments (Docker, cron tab).
    """
    raw: dict = {}
    if path is None:
        for candidate in ("config.yaml", "config.yml"):
            if Path(candidate).is_file():
                path = candidate
                break
    if path is not None and Path(path).is_file():
        with open(path) as f:
            loaded = yaml.safe_load(f) or {}
        raw = _expand_env(loaded)  # type: ignore[assignment]

    cfg = AppConfig(**raw)
    return _apply_env_overrides(cfg)
