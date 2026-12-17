from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .config import ServerSpec

INIT_REQUEST = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "mcp-doctor", "version": "0.1.0"},
    },
}


@dataclass
class ProbeResult:
    name: str
    ok: bool
    failure: Optional[str] = None
    hint: Optional[str] = None
    elapsed_ms: int = 0


def probe(spec: ServerSpec, timeout: float = 5.0) -> ProbeResult:
    if spec.kind == "stdio":
        return _probe_stdio(spec, timeout)
    if spec.kind == "http":
        return _probe_http(spec, timeout)
    return ProbeResult(
        name=spec.name,
        ok=False,
        failure="init_error",
        hint=f"unknown transport: {spec.kind!r}",
    )


def _probe_stdio(spec: ServerSpec, timeout: float) -> ProbeResult:
    start = time.monotonic()
    assert spec.command, "stdio spec requires command"
    env = {**os.environ, **spec.env}

    try:
        proc = subprocess.Popen(
            spec.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
    except FileNotFoundError:
        return ProbeResult(
            name=spec.name,
            ok=False,
            failure="spawn_failed",
            hint=f"`{spec.command[0]}` is not on PATH or does not exist; give an absolute path in the config",
            elapsed_ms=_ms(start),
        )
    except PermissionError:
        return ProbeResult(
            name=spec.name,
            ok=False,
            failure="spawn_failed",
            hint=f"`{spec.command[0]}` is not executable; chmod +x or point at the right file",
            elapsed_ms=_ms(start),
        )

    try:
        assert proc.stdin is not None and proc.stdout is not None
        try:
            proc.stdin.write(json.dumps(INIT_REQUEST) + "\n")
            proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

        line_holder: list[str] = []

        def _read():
            try:
                assert proc.stdout is not None
                line = proc.stdout.readline()
                line_holder.append(line)
            except Exception:
                line_holder.append("")

        reader = threading.Thread(target=_read, daemon=True)
        reader.start()
        reader.join(timeout)

        if reader.is_alive():
            return ProbeResult(
                name=spec.name,
                ok=False,
                failure="init_timeout",
                hint=f"no response to initialize within {timeout}s; confirm the command implements MCP stdio and writes JSON-RPC on stdout",
                elapsed_ms=_ms(start),
            )

        line = line_holder[0] if line_holder else ""
        if not line:
            proc.wait(timeout=1)
            stderr_tail = (proc.stderr.read() if proc.stderr else "").strip().splitlines()[-3:]
            tail = " | ".join(stderr_tail) if stderr_tail else "no stderr output"
            return ProbeResult(
                name=spec.name,
                ok=False,
                failure="init_error",
                hint=f"process exited {proc.returncode} without responding; last stderr: {tail}",
                elapsed_ms=_ms(start),
            )

        try:
            resp = json.loads(line)
        except json.JSONDecodeError:
            return ProbeResult(
                name=spec.name,
                ok=False,
                failure="init_error",
                hint="server wrote non-JSON on stdout (is it logging to stdout instead of stderr?)",
                elapsed_ms=_ms(start),
            )

        if "result" in resp:
            return ProbeResult(name=spec.name, ok=True, elapsed_ms=_ms(start))
        err = resp.get("error", {}) if isinstance(resp.get("error"), dict) else {}
        return ProbeResult(
            name=spec.name,
            ok=False,
            failure="init_error",
            hint=f"server returned error: {err.get('message', 'unknown')}",
            elapsed_ms=_ms(start),
        )
    finally:
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass


def _probe_http(spec: ServerSpec, timeout: float) -> ProbeResult:
    start = time.monotonic()
    assert spec.url
    try:
        req = urllib.request.Request(spec.url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
    except urllib.error.HTTPError as e:
        return ProbeResult(
            name=spec.name,
            ok=False,
            failure="http_error",
            hint=f"GET {spec.url} returned HTTP {e.code}; check the URL and auth",
            elapsed_ms=_ms(start),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return ProbeResult(
            name=spec.name,
            ok=False,
            failure="http_error",
            hint=f"could not reach {spec.url}: {e.reason if hasattr(e, 'reason') else e}",
            elapsed_ms=_ms(start),
        )
    if 200 <= status < 400:
        return ProbeResult(name=spec.name, ok=True, elapsed_ms=_ms(start))
    return ProbeResult(
        name=spec.name,
        ok=False,
        failure="http_error",
        hint=f"GET {spec.url} returned HTTP {status}",
        elapsed_ms=_ms(start),
    )


def _ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)
