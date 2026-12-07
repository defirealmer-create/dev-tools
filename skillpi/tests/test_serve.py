"""stdlib /health server tests."""

from __future__ import annotations

import json
import socket
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from skillpi.core import install_skill
from skillpi.serve import REQUEST_TIMEOUT_S, is_loopback_host, make_handler, serve


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "127.1.2.3", "localhost", "::1", "[::1]", "127.0.0.1."],
)
def test_loopback_hosts(host: str) -> None:
    assert is_loopback_host(host)


@pytest.mark.parametrize(
    "host",
    [
        "127.evil.example",
        "127.0.0.1.nip.io",
        "localhost.evil",
        "0.0.0.0",
        "192.168.1.10",
        "::",
        "127",
    ],
)
def test_non_loopback_hosts_require_public_opt_in(host: str) -> None:
    assert not is_loopback_host(host)


def test_health_endpoint(tmp_skills_root: Path, good_skill: Path) -> None:
    install_skill(good_skill, tmp_skills_root)
    httpd = serve(host="127.0.0.1", port=0, root=tmp_skills_root)
    host, port = httpd.server_address[:2]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        assert resp.status == 200
        payload = json.loads(body)
        assert payload["ok"] is True
        assert payload["count"] == 1
        assert payload["skills"] == ["good-skill"]
        conn.close()

        conn = HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/nope")
        resp = conn.getresponse()
        assert resp.status == 404
        resp.read()
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_health_broken_skill_returns_503(tmp_path: Path) -> None:
    rack = tmp_path / "rack"
    broken = rack / "broken"
    broken.mkdir(parents=True)
    (broken / "SKILL.md").write_text(
        "---\nname: broken\n---\n\nMissing description must fail health.\n",
        encoding="utf-8",
    )
    httpd = serve(host="127.0.0.1", port=0, root=rack)
    host, port = httpd.server_address[:2]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        assert resp.status == 503
        payload = json.loads(body)
        assert payload["ok"] is False
        assert payload["errors"]
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_public_bind_redacts_skills_root(tmp_path: Path) -> None:
    rack = tmp_path / "rack"
    rack.mkdir()
    httpd = serve(host="127.0.0.1", port=0, root=rack, redact_root=True)
    host, port = httpd.server_address[:2]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        payload = json.loads(body)
        assert payload["skills_root"] is None
        assert str(rack) not in body
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_handler_sets_request_timeout(tmp_path: Path) -> None:
    left, right = socket.socketpair()
    try:
        right.sendall(b"GET /health HTTP/1.0\r\nHost: x\r\n\r\n")
        handler = make_handler(tmp_path)
        handler(left, ("127.0.0.1", 0), None)
        assert left.gettimeout() == REQUEST_TIMEOUT_S
    finally:
        left.close()
        right.close()
