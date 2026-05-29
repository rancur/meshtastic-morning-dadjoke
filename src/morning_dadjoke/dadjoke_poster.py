"""End-to-end "fetch joke, format, post" runner.

This is the function you call from a cron tab, systemd unit, or the CLI's
``post-dadjoke`` subcommand. It walks the configured joke sources in order,
picks the first one that returns a joke fitting the byte budget, formats the
message, and hands it to :class:`MeshMonitorClient`.

If you wrap this in a shell harness, **also wrap that harness in ``flock(2)``**
on ``cfg.lockfile.path``. See README -> "Why is this so paranoid about
double-firing?". Python-side ``fcntl.flock`` is also exposed here via
:func:`acquire_post_lock` for non-shell wrappers (e.g. systemd Type=oneshot).
"""

from __future__ import annotations

import contextlib
import fcntl
import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .config import AppConfig
from .joke_source import JokeSource, fits_in_message, make_sources
from .meshmonitor_client import MeshMonitorClient
from .message_formatter import format_message, message_byte_length

logger = logging.getLogger(__name__)


class LockBusy(Exception):
    """Raised when the flock is already held by another process. NOT a hard error.

    The CLI catches this and exits 0 — a busy lock means "another instance is
    already running", which is exactly what the flock is for. Cron should see
    that as success so the missed run doesn't trigger an alert.
    """


@dataclass
class PostResult:
    success: bool
    joke: str | None
    message: str | None
    source_name: str | None
    skipped_reason: str | None = None


@contextlib.contextmanager
def acquire_post_lock(lockfile_path: str | os.PathLike[str]) -> Iterator[int]:
    """Acquire an exclusive non-blocking flock on ``lockfile_path``.

    Yields the file descriptor. Releases on exit. Raises :class:`LockBusy`
    if another process holds the lock.

    The lock is "advisory" in the Linux kernel sense — only processes that
    also call flock on the same inode see it. Cooperating callers (us +
    ``flock(1)`` from a shell wrapper) both honor it correctly.
    """
    path = Path(lockfile_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_WRONLY, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            os.close(fd)
            raise LockBusy(
                f"another morning-dadjoke instance holds {path} — skipping this run"
            ) from e
        try:
            yield fd
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
    except Exception:
        # On any error before the inner try/finally, make sure we don't leak the fd.
        with contextlib.suppress(OSError):
            os.close(fd)
        raise


def _pick_joke(
    sources: list[JokeSource], prefix: str, max_bytes: int
) -> tuple[str | None, str | None]:
    """Walk sources, return first joke that fits the byte budget (and the source's name).

    Each source gets ONE try per call — a stale-but-cached API response that's too
    long shouldn't burn the next source's attempt. If you want "keep trying the
    same source until it returns a fitting joke", wrap the source itself.
    """
    for src in sources:
        joke = src.fetch()
        if not joke:
            logger.info("source %s returned no joke", src.name)
            continue
        if not fits_in_message(joke, prefix, max_bytes):
            logger.info(
                "source %s joke too long (%d bytes > %d cap); trying next source",
                src.name,
                message_byte_length(format_message(joke, prefix)),
                max_bytes,
            )
            continue
        return joke, src.name
    return None, None


def post_dadjoke(cfg: AppConfig, dry_run: bool = False) -> PostResult:
    """Fetch a joke, format it, and post to MeshMonitor.

    On ``dry_run=True`` the message is logged + returned but NOT posted.

    Does **not** acquire the flock itself — that's the caller's job (CLI or
    shell wrapper), because the flock semantics differ between "ran from cron"
    and "ran from doctor". See :func:`acquire_post_lock`.
    """
    sources = make_sources(cfg)
    joke, source_name = _pick_joke(
        sources,
        cfg.message.prefix,
        cfg.message.max_bytes,
    )
    if joke is None:
        return PostResult(
            success=False,
            joke=None,
            message=None,
            source_name=None,
            skipped_reason="no joke source produced a usable joke",
        )

    message = format_message(joke, cfg.message.prefix)
    logger.info("formatted message (%d bytes): %s", message_byte_length(message), message)

    if dry_run:
        logger.info("dry-run — not posting")
        return PostResult(
            success=True,
            joke=joke,
            message=message,
            source_name=source_name,
        )

    mm = MeshMonitorClient(cfg)
    ok = mm.post_message(message, label="morning dad joke")
    return PostResult(
        success=ok,
        joke=joke,
        message=message,
        source_name=source_name,
        skipped_reason=None if ok else "meshmonitor post failed after all retries",
    )
