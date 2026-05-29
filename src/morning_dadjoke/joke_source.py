"""Pluggable dad-joke sources.

Two sources are bundled:

- ``IcanhazdadjokeSource`` — calls https://icanhazdadjoke.com/ (free, no auth).
  Requests ``Accept: text/plain`` so the response IS the joke (no JSON parsing).
- ``LocalPoolSource`` — reads a YAML file with a top-level ``jokes`` list and
  picks one at random. Used as fallback when the API is unreachable, or as the
  primary source for fully-offline deployments.

Both implement :class:`JokeSource`. Add a new source by subclassing it and
registering in :func:`make_sources`.

The poster runs sources in the order configured. The first one to yield a
non-empty joke that fits ``message_max_bytes`` wins. This means you can put
``local_pool`` *first* to publish from a curated list, and only fall through
to the API if your YAML pool is empty.
"""

from __future__ import annotations

import logging
import random
from abc import ABC, abstractmethod
from pathlib import Path

import requests
import yaml

from .config import AppConfig

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Bundled fallback pool — used as the last-resort source when nothing else
# yields a joke. These are the same family-friendly classics shipped in the
# original ``meshtastic-morning.sh`` shell script and lifted unchanged so
# that a brand-new install posts a real joke even with zero network + zero
# user-provided YAML.
# ---------------------------------------------------------------------------
BUILTIN_FALLBACK_JOKES: tuple[str, ...] = (
    "Why don't skeletons fight each other? They don't have the guts.",
    "What do you call fake spaghetti? An impasta.",
    "Why did the scarecrow win an award? Because he was outstanding in his field.",
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Did you hear about the cheese factory that exploded? There was nothing left but de-brie.",
    "What do you call cheese that isn't yours? Nacho cheese.",
    "Why don't scientists trust atoms? Because they make up everything.",
    "I used to play piano by ear, but now I use my hands.",
    "Why did the bicycle fall over? Because it was two-tired.",
    "What do you call a bear with no teeth? A gummy bear.",
    "I told my wife she was drawing her eyebrows too high. She looked surprised.",
    "Why don't eggs tell jokes? They'd crack each other up.",
    "What's brown and sticky? A stick.",
    "I'm on a seafood diet. I see food and I eat it.",
    "Why did the math book look sad? Because it had too many problems.",
    "What did one wall say to the other? I'll meet you at the corner.",
    "How do you organize a space party? You planet.",
    "Why don't oysters share their pearls? Because they're shellfish.",
    "I would tell you a construction joke but I'm still working on it.",
    "What did the ocean say to the shore? Nothing, it just waved.",
    "Why did the coffee file a police report? It got mugged.",
    "I don't trust stairs. They're always up to something.",
    "What do you call a fish wearing a crown? Your royal hi-ness.",
    "Why did the cookie go to the doctor? Because it was feeling crummy.",
    "How do you make a tissue dance? Put a little boogie in it.",
    "What do you call a sleeping bull? A bulldozer.",
    "Why did the golfer wear two pairs of pants? In case he got a hole in one.",
    "Why don't programmers like nature? It has too many bugs.",
    "I'd tell you a chemistry joke but I know I wouldn't get a reaction.",
)


class JokeSource(ABC):
    """A source that returns a single joke string (or None on failure)."""

    name: str = "abstract"

    @abstractmethod
    def fetch(self) -> str | None:
        """Return one joke as a string, or None if the source can't produce one."""


class IcanhazdadjokeSource(JokeSource):
    """Fetch a single joke from icanhazdadjoke.com.

    The API returns plain text when ``Accept: text/plain`` is sent — no JSON
    parsing required. We deliberately keep the dependency surface small.
    """

    name = "icanhazdadjoke"

    def __init__(self, cfg: AppConfig, session: requests.Session | None = None):
        self.url = cfg.joke.icanhazdadjoke_url
        self.user_agent = cfg.joke.icanhazdadjoke_user_agent
        self.timeout = cfg.joke.icanhazdadjoke_timeout_seconds
        self.session = session or requests.Session()

    def fetch(self) -> str | None:
        try:
            resp = self.session.get(
                self.url,
                headers={
                    "Accept": "text/plain",
                    "User-Agent": self.user_agent,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            joke = resp.text.strip()
            if not joke:
                logger.warning("icanhazdadjoke returned empty body")
                return None
            return joke
        except requests.RequestException as exc:
            logger.warning("icanhazdadjoke fetch failed: %s", exc)
            return None


class LocalPoolSource(JokeSource):
    """Pick a random joke from a local YAML pool.

    YAML format::

        jokes:
          - "Why don't skeletons fight each other? They don't have the guts."
          - "What do you call fake spaghetti? An impasta."
          - ...

    If the path is empty or the file is missing/malformed, this source falls
    back to the bundled ``BUILTIN_FALLBACK_JOKES`` so the bot still posts.
    Set the path explicitly if you want hard-fail when your pool is empty
    (we don't — silence on the morning broadcast is worse than a built-in).
    """

    name = "local_pool"

    def __init__(self, cfg: AppConfig, rng: random.Random | None = None):
        self.path = cfg.joke.local_pool_path
        self.rng = rng or random.Random()
        self._cached_pool: list[str] | None = None

    def _load_pool(self) -> list[str]:
        if self._cached_pool is not None:
            return self._cached_pool

        if self.path:
            p = Path(self.path)
            if p.is_file():
                try:
                    with open(p) as f:
                        loaded = yaml.safe_load(f) or {}
                    if isinstance(loaded, dict) and isinstance(loaded.get("jokes"), list):
                        pool = [str(j) for j in loaded["jokes"] if str(j).strip()]
                        if pool:
                            self._cached_pool = pool
                            return pool
                        logger.warning("local pool %s parsed but contained no jokes", p)
                    else:
                        logger.warning(
                            "local pool %s missing top-level 'jokes' list; using built-in", p
                        )
                except (OSError, yaml.YAMLError) as exc:
                    logger.warning("local pool %s unreadable: %s", p, exc)
            else:
                logger.warning("local pool %s does not exist; using built-in", p)

        self._cached_pool = list(BUILTIN_FALLBACK_JOKES)
        return self._cached_pool

    def fetch(self) -> str | None:
        pool = self._load_pool()
        if not pool:
            return None
        return self.rng.choice(pool)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_REGISTRY: dict[str, type[JokeSource]] = {
    IcanhazdadjokeSource.name: IcanhazdadjokeSource,
    LocalPoolSource.name: LocalPoolSource,
}


class UnknownJokeSourceError(ValueError):
    """Raised when config references a joke source name we don't recognize."""


def make_sources(cfg: AppConfig) -> list[JokeSource]:
    """Instantiate JokeSource objects in the order declared in ``cfg.joke.sources``.

    Unknown source names raise immediately rather than silently dropping —
    a typo in your YAML should be loud.
    """
    if not cfg.joke.sources:
        raise UnknownJokeSourceError("joke.sources is empty; configure at least one source")
    out: list[JokeSource] = []
    for name in cfg.joke.sources:
        cls = _REGISTRY.get(name)
        if cls is None:
            raise UnknownJokeSourceError(
                f"unknown joke source {name!r}; available: {sorted(_REGISTRY)}"
            )
        out.append(cls(cfg))
    return out


def fits_in_message(joke: str, prefix: str, max_bytes: int) -> bool:
    """Return True if ``<prefix> <joke>`` fits within ``max_bytes`` of UTF-8.

    We're strict on byte length (not character length) because Meshtastic's
    payload limits are measured in bytes — a joke full of em-dashes can be
    longer than it looks.
    """
    full = f"{prefix} {joke}".strip().encode("utf-8") if prefix else joke.encode("utf-8")
    return len(full) <= max_bytes
