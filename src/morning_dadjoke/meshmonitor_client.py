"""MeshMonitor HTTP API client.

MeshMonitor (https://github.com/Yeraze/meshmonitor) exposes a small HTTP API:

- ``POST /api/v1/messages`` — submit text to a channel.

Backend choice (Postgres vs SQLite) is invisible to this client — MeshMonitor
abstracts that internally, and ``POST /api/v1/messages`` returns the same
envelope shape regardless of how the messages are persisted on the other side.
"""

from __future__ import annotations

import logging
import time

import requests

from .config import AppConfig

logger = logging.getLogger(__name__)


class MeshMonitorError(Exception):
    """Raised when MeshMonitor is unreachable or returns an error envelope."""


class MeshMonitorClient:
    """Thin client over MeshMonitor's HTTP API + a retry envelope."""

    def __init__(self, config: AppConfig, session: requests.Session | None = None):
        self.config = config
        self.session = session or requests.Session()
        self.url = config.meshmonitor.url.rstrip("/")
        self.token = config.meshmonitor.api_token
        self.max_attempts = config.meshmonitor.retry_max_attempts
        self.sleep_seconds = config.meshmonitor.retry_sleep_seconds
        self.timeout_seconds = config.meshmonitor.retry_timeout_seconds

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def post_message(
        self,
        text: str,
        channel_index: int | None = None,
        label: str = "message",
    ) -> bool:
        """Post text to MeshMonitor with retry. Returns True on success."""
        if not self.token:
            raise MeshMonitorError("MESHMONITOR_API_TOKEN is required to post messages")
        ch = channel_index if channel_index is not None else self.config.meshmonitor.channel_index
        payload = {"text": text, "channel": ch}

        last_exc: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            logger.info(
                "Sending %s (attempt %d/%d) -> %s",
                label,
                attempt,
                self.max_attempts,
                f"{self.url}/api/v1/messages",
            )
            try:
                resp = self.session.post(
                    f"{self.url}/api/v1/messages",
                    headers=self._headers,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                try:
                    resp.raise_for_status()
                    body = resp.json()
                except (ValueError, requests.HTTPError) as e:
                    logger.warning(
                        "Attempt %d non-2xx or non-JSON: %s; raw=%s",
                        attempt,
                        e,
                        resp.text[:200],
                    )
                    body = None

                if body and body.get("success") is True:
                    logger.info("OK: %s sent on attempt %d", label, attempt)
                    return True

                logger.warning("Attempt %d failed: body=%s", attempt, body)
            except requests.RequestException as e:
                last_exc = e
                logger.warning("Attempt %d exception: %s", attempt, e)

            if attempt < self.max_attempts:
                logger.info(
                    "Sleeping %ds before retry (likely transient MeshMonitor disconnect)",
                    self.sleep_seconds,
                )
                time.sleep(self.sleep_seconds)

        logger.error(
            "FAIL: all %d attempts failed; giving up on %s (last=%s)",
            self.max_attempts,
            label,
            last_exc,
        )
        return False

    def ping(self) -> bool:
        """Verify MeshMonitor is reachable. Returns True if /api/v1/nodes is 2xx.

        Used by the ``doctor`` subcommand. Does not require an auth token to be
        useful — if your token is wrong you'll get a 401 here and we'll surface it.
        """
        try:
            resp = self.session.get(
                f"{self.url}/api/v1/nodes",
                headers=self._headers,
                timeout=10,
            )
        except requests.RequestException as e:
            raise MeshMonitorError(f"MeshMonitor unreachable: {e}") from e
        if resp.status_code == 401:
            raise MeshMonitorError(
                "MeshMonitor returned 401 — check MESHMONITOR_API_TOKEN matches "
                "the value MeshMonitor was started with (MM_API_TOKEN env var)."
            )
        resp.raise_for_status()
        return True
