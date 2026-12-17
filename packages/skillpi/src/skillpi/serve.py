"""Tiny stdlib HTTP server exposing /health for cron / probes."""

from __future__ import annotations

import ipaddress
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from .core import health_payload

# Bound on a single request so a client that never sends headers cannot
# hold a worker forever.
REQUEST_TIMEOUT_S = 10


def is_loopback_host(host: str) -> bool:
    """True for localhost and a parsed loopback address.

    ``127.evil.example`` is a hostname, not 127.0.0.0/8. A prefix check
    would treat it as loopback and skip ``--allow-public``. ``0.0.0.0``
    is not loopback.
    """
    text = host.strip().lower().rstrip(".")
    if text in {"localhost"}:
        return True
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return bool(address.is_loopback)


def make_handler(
    skills_root: Path,
    *,
    redact_root: bool = False,
) -> type[BaseHTTPRequestHandler]:
    """Build a request handler closed over skills_root."""

    class HealthHandler(BaseHTTPRequestHandler):
        def setup(self) -> None:  # noqa: N802
            self.request.settimeout(REQUEST_TIMEOUT_S)
            super().setup()

        def log_message(self, fmt: str, *args) -> None:  # noqa: A003
            # Quiet default access log noise; still print errors via stderr path.
            if self.command != "GET" or not str(args[0] if args else "").startswith("200"):
                super().log_message(fmt, *args)

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/health", "/health/"):
                payload = health_payload(skills_root, redact_root=redact_root)
                body = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode(
                    "utf-8"
                )
                code = 200 if payload.get("ok") else 503
                self._send(code, body, "application/json; charset=utf-8")
                return
            if parsed.path in ("/", "/index.html"):
                msg = (
                    "skillpi - headless skill rack\n"
                    "GET /health for JSON status\n"
                ).encode("utf-8")
                self._send(200, msg, "text/plain; charset=utf-8")
                return
            self._send(404, b'{"error":"not found"}\n', "application/json; charset=utf-8")

    return HealthHandler


def serve(
    host: str = "127.0.0.1",
    port: int = 8787,
    root: str | Path | None = None,
    *,
    server_factory: Callable[..., ThreadingHTTPServer] | None = None,
    redact_root: bool | None = None,
) -> ThreadingHTTPServer:
    """Start serving /health. Blocks when called via serve_forever from CLI.

    A non-loopback bind redacts ``skills_root`` unless the caller passes
    ``redact_root=False``. The CLI refuses that bind without ``--allow-public``.
    """
    from .core import resolve_skills_root

    skills_root = resolve_skills_root(root)
    if redact_root is None:
        redact_root = not is_loopback_host(host)
    handler = make_handler(skills_root, redact_root=redact_root)
    factory = server_factory or ThreadingHTTPServer
    httpd = factory((host, port), handler)
    return httpd
