"""Poster integration tests + flock guard tests."""

from __future__ import annotations

import multiprocessing as mp
import os
import time
from pathlib import Path

import pytest
import requests_mock

from morning_dadjoke.dadjoke_poster import (
    LockBusy,
    acquire_post_lock,
    post_dadjoke,
)

# ---- post_dadjoke happy path ---------------------------------------------


def test_post_dadjoke_happy_path_uses_api(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="What's brown and sticky? A stick.")
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        result = post_dadjoke(wired_config)
    assert result.success
    assert result.source_name == "icanhazdadjoke"
    assert result.message == "Good morning! What's brown and sticky? A stick."
    # The mesh POST was actually called
    posted = [r for r in m.request_history if r.method == "POST"]
    assert len(posted) == 1
    assert posted[0].json()["text"] == "Good morning! What's brown and sticky? A stick."


def test_post_dadjoke_falls_through_to_local_pool_on_api_failure(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", status_code=500)
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        result = post_dadjoke(wired_config)
    assert result.success
    assert result.source_name == "local_pool"
    assert result.message and result.message.startswith("Good morning!")


def test_post_dadjoke_skips_joke_thats_too_long(wired_config):
    """If API returns a joke that exceeds max_bytes, we move on rather than truncating."""
    # Budget tuned so the 100-byte API joke fails but the shortest built-in jokes pass.
    # "Good morning! What's brown and sticky? A stick." == 47 bytes.
    wired_config.message.max_bytes = 70
    overlong = "x" * 100  # 100 bytes joke + "Good morning! " = 114 bytes > 70
    # Seed the local-pool RNG so we deterministically get a SHORT built-in joke.
    # We do this by patching the source to use the shortest built-in.
    from morning_dadjoke import joke_source as _js

    short = "What's brown and sticky? A stick."
    monkey_pool = (short,)
    real_pool = _js.BUILTIN_FALLBACK_JOKES
    _js.BUILTIN_FALLBACK_JOKES = monkey_pool
    try:
        with requests_mock.Mocker() as m:
            m.get("https://icanhazdadjoke.com/", text=overlong)
            m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
            result = post_dadjoke(wired_config)
    finally:
        _js.BUILTIN_FALLBACK_JOKES = real_pool
    assert result.success
    assert result.source_name == "local_pool"
    assert len(result.message.encode("utf-8")) <= 70


def test_post_dadjoke_dry_run_does_not_post(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="Dry-run joke.")
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        result = post_dadjoke(wired_config, dry_run=True)
        # No POST should have been issued.
        assert all(r.method != "POST" for r in m.request_history)
    assert result.success
    assert result.joke == "Dry-run joke."


def test_post_dadjoke_returns_failure_when_meshmonitor_fails(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="Joke.")
        m.post("http://meshmonitor.test/api/v1/messages", status_code=500)
        result = post_dadjoke(wired_config)
    assert not result.success
    assert "meshmonitor" in (result.skipped_reason or "")


def test_post_dadjoke_no_sources_returns_failure(wired_config):
    """When all sources yield nothing, we return a clean failure, not a crash."""
    wired_config.joke.sources = ["icanhazdadjoke"]  # only the API, no fallback
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", status_code=500)
        result = post_dadjoke(wired_config)
    assert not result.success
    assert result.skipped_reason


# ---- flock guard ----------------------------------------------------------


def test_acquire_post_lock_blocks_second_holder(tmp_lockfile: Path):
    """Two cooperative callers on the same lockfile: second must raise LockBusy."""
    with (
        acquire_post_lock(tmp_lockfile),
        pytest.raises(LockBusy),
        acquire_post_lock(tmp_lockfile),
    ):
        pytest.fail("second acquire should have blocked")


def test_acquire_post_lock_releases_after_block_exits(tmp_lockfile: Path):
    """After the first holder releases, a second caller acquires cleanly."""
    with acquire_post_lock(tmp_lockfile):
        pass
    # Now should work — previous owner released.
    with acquire_post_lock(tmp_lockfile):
        pass


def _child_hold_lock(path: str, ready_path: str, hold_for: float) -> None:
    """Helper for the multiprocess test below — runs in a fresh process."""
    from morning_dadjoke.dadjoke_poster import acquire_post_lock as _acq

    with _acq(path):
        Path(ready_path).write_text("held")
        time.sleep(hold_for)


def test_flock_blocks_concurrent_process(tmp_path: Path):
    """Real multi-PROCESS test — proves the OS flock is doing the work, not just our in-process state."""
    lock_path = str(tmp_path / "real.lock")
    ready_path = str(tmp_path / "ready.flag")
    proc = mp.Process(target=_child_hold_lock, args=(lock_path, ready_path, 2.0))
    proc.start()
    try:
        # Wait until child has the lock.
        deadline = time.time() + 5
        while not os.path.exists(ready_path) and time.time() < deadline:
            time.sleep(0.05)
        assert os.path.exists(ready_path), "child failed to acquire lock"

        # Now we (parent) try to grab it. Must fail with LockBusy.
        with pytest.raises(LockBusy), acquire_post_lock(lock_path):
            pytest.fail("parent should not have acquired while child holds lock")
    finally:
        proc.join(timeout=5)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=2)


def test_lockfile_directory_auto_created(tmp_path: Path):
    """If the lockfile's parent dir doesn't exist, we create it."""
    deep = tmp_path / "a" / "b" / "c" / "lock"
    with acquire_post_lock(deep):
        assert deep.parent.is_dir()
