"""MeshMonitor client tests — send + retry + ping."""

from __future__ import annotations

import pytest
import requests_mock

from morning_dadjoke.meshmonitor_client import MeshMonitorClient, MeshMonitorError


def test_post_message_success(wired_config):
    with requests_mock.Mocker() as m:
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        mm = MeshMonitorClient(wired_config)
        ok = mm.post_message("hello mesh")
    assert ok is True
    assert m.last_request.json() == {"text": "hello mesh", "channel": 0}


def test_post_message_explicit_channel(wired_config):
    with requests_mock.Mocker() as m:
        m.post("http://meshmonitor.test/api/v1/messages", json={"success": True})
        MeshMonitorClient(wired_config).post_message("hi", channel_index=3)
        assert m.last_request.json()["channel"] == 3


def test_post_message_retries_then_succeeds(wired_config):
    responses = [
        {"status_code": 500, "text": "boom"},
        {"json": {"success": False}},
        {"json": {"success": True}},
    ]
    with requests_mock.Mocker() as m:
        m.post("http://meshmonitor.test/api/v1/messages", responses)
        ok = MeshMonitorClient(wired_config).post_message("hello", label="retry-test")
        assert ok is True
        assert m.call_count == 3


def test_post_message_gives_up_after_max_attempts(wired_config):
    with requests_mock.Mocker() as m:
        m.post("http://meshmonitor.test/api/v1/messages", status_code=500)
        ok = MeshMonitorClient(wired_config).post_message("never sends")
        assert ok is False
        assert m.call_count == wired_config.meshmonitor.retry_max_attempts


def test_post_message_requires_token(wired_config):
    wired_config.meshmonitor.api_token = ""
    mm = MeshMonitorClient(wired_config)
    with pytest.raises(MeshMonitorError, match="MESHMONITOR_API_TOKEN"):
        mm.post_message("x")


def test_ping_ok(wired_config):
    with requests_mock.Mocker() as m:
        m.get("http://meshmonitor.test/api/v1/nodes", json={"data": []})
        assert MeshMonitorClient(wired_config).ping() is True


def test_ping_surfaces_401_as_meshmonitor_error(wired_config):
    with requests_mock.Mocker() as m:
        m.get("http://meshmonitor.test/api/v1/nodes", status_code=401, text="unauthorized")
        mm = MeshMonitorClient(wired_config)
        with pytest.raises(MeshMonitorError, match="401"):
            mm.ping()


def test_ping_surfaces_connection_error(wired_config):
    import requests as _r

    with requests_mock.Mocker() as m:
        m.get("http://meshmonitor.test/api/v1/nodes", exc=_r.exceptions.ConnectionError("nope"))
        mm = MeshMonitorClient(wired_config)
        with pytest.raises(MeshMonitorError, match="unreachable"):
            mm.ping()
