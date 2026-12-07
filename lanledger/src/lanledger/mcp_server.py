"""Stdio MCP server exposing tool what_changed.

Uses the optional `mcp` SDK when installed (`pip install lanledger[mcp]`).
Falls back to a narrow JSON-RPC loop (initialize / tools/list / tools/call)
so `lanledger mcp` still works without the extra.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .journal import default_journal_path, what_changed


TOOL_NAME = "what_changed"
# Fallback JSON-RPC reads one request at a time and refuses anything larger.
MAX_RPC_BYTES = 65536


def journal_allow_roots() -> list[Path]:
    """Directories an MCP caller may point ``journal`` at.

    The default ledger lives under ``~/.lanledger``. Operators can add one
    more root with ``LANLEDGER_JOURNAL_ROOT`` (used by tests and a local
    agent that keeps the file outside the home directory).
    """
    roots = [Path.home() / ".lanledger"]
    extra = os.environ.get("LANLEDGER_JOURNAL_ROOT")
    if extra:
        roots.append(Path(extra).expanduser())
    return roots


def resolve_journal_path(path: Path) -> Path:
    """Return ``path`` if it stays inside an allowlisted root."""
    resolved = path.expanduser().resolve()
    for root in journal_allow_roots():
        root_resolved = root.expanduser().resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            continue
        return resolved
    raise ValueError(
        "journal path is outside the allowlist "
        "(~/.lanledger or LANLEDGER_JOURNAL_ROOT)"
    )


def _tool_list() -> dict[str, Any]:
    return {
        "tools": [
            {
                "name": TOOL_NAME,
                "description": (
                    "Return LAN neighbor change events from the Lanledger append-only "
                    "journal (appeared, disappeared, mac_changed, ip_moved, "
                    "port_or_dev_changed)."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "since": {
                            "type": "string",
                            "description": "ISO timestamp or duration like 24h, 7d (default 24h)",
                            "default": "24h",
                        },
                        "journal": {
                            "type": "string",
                            "description": "Optional path to journal.jsonl",
                        },
                    },
                },
            }
        ]
    }


def call_what_changed(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    since = str(args.get("since") or "24h")
    if args.get("journal"):
        journal = resolve_journal_path(Path(str(args["journal"])))
    else:
        journal = resolve_journal_path(default_journal_path())
    events = what_changed(since=since, journal=journal)
    return {"events": events, "count": len(events), "journal": str(journal)}


def read_request_line(stream, limit: int = MAX_RPC_BYTES) -> str | None:
    """Read one line, or None at EOF.

    A line longer than ``limit`` is drained through the next newline and
    raises ValueError so the caller can answer and keep reading.
    """
    chunks: list[str] = []
    total = 0
    while True:
        ch = stream.read(1)
        if ch == "":
            if not chunks:
                return None
            break
        chunks.append(ch)
        total += len(ch.encode("utf-8"))
        if ch == "\n":
            break
        if total > limit:
            while True:
                extra = stream.read(1)
                if extra in {"", "\n"}:
                    break
            raise ValueError("request too large")
    return "".join(chunks)


def sdk_server_class():
    """The installed MCP server class, or None when the extra is absent.

    mcp 1 names it FastMCP. mcp 2 names it MCPServer and the old import
    raises. Either class is the real SDK path.
    """
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        FastMCP = None  # type: ignore[assignment,misc]
    if FastMCP is not None:
        return FastMCP
    try:
        from mcp.server.mcpserver import MCPServer
    except ImportError:
        return None
    return MCPServer


class _ObjectOnlyBuffer(io.RawIOBase):
    """Feed the SDK only JSON objects. Anything else is -32600 on stdout.

    The SDK parser turns a JSON array or string into an internal-error
    notification. This buffer answers those lines itself, then forwards
    object lines on the stream FastMCP and MCPServer actually read.
    """

    def __init__(self, source: io.BufferedIOBase) -> None:
        self._source = source
        self._pending = bytearray()
        self._eof = False

    def readable(self) -> bool:
        return True

    def readinto(self, b: bytearray) -> int:  # type: ignore[override]
        data = self.read(len(b))
        n = len(data)
        b[:n] = data
        return n

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunks: list[bytes] = []
            while True:
                block = self._read_some(65536)
                if not block:
                    break
                chunks.append(block)
            return b"".join(chunks)
        out = bytearray()
        while len(out) < size:
            block = self._read_some(size - len(out))
            if not block:
                break
            out += block
        return bytes(out)

    def read1(self, size: int = -1) -> bytes:
        return self.read(size if size and size > 0 else 65536)

    def _read_some(self, n: int) -> bytes:
        while not self._pending and not self._eof:
            line = self._source.readline()
            if line == b"":
                self._eof = True
                break
            self._keep_or_reject(line)
        if not self._pending:
            return b""
        take = bytes(self._pending[:n])
        del self._pending[:n]
        return take

    def _keep_or_reject(self, line: bytes) -> None:
        stripped = line.strip()
        if not stripped:
            return
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            self._pending += line if line.endswith(b"\n") else line + b"\n"
            return
        if isinstance(parsed, dict):
            self._pending += line if line.endswith(b"\n") else line + b"\n"
            return
        sys.stdout.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Invalid Request"},
                }
            )
            + "\n"
        )
        sys.stdout.flush()


def _guard_stdio_for_sdk() -> None:
    """Point the SDK at a filtered stdin and a stdout it does not divert.

    mcp 2 claims fd 0 and fd 1, then points fd 1 at stderr. Rejected lines
    are written to the stdout we keep, which is a duplicate of the original
    pipe, so both the -32600 replies and the SDK replies stay on the wire.
    """
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return
    sys.stdin = io.TextIOWrapper(
        _ObjectOnlyBuffer(buffer),
        encoding="utf-8",
        errors="replace",
        line_buffering=True,
    )
    try:
        out_fd = sys.stdout.fileno()
    except (AttributeError, OSError, ValueError):
        return
    private = os.dup(out_fd)
    sys.stdout = io.TextIOWrapper(
        os.fdopen(private, "wb", closefd=False),
        encoding="utf-8",
        errors="replace",
        line_buffering=True,
    )


def _run_sdk() -> bool:
    """Return True if the optional mcp SDK handled the server."""
    server_cls = sdk_server_class()
    if server_cls is None:
        return False
    try:
        mcp = server_cls("lanledger")
    except Exception:
        return False

    @mcp.tool(name=TOOL_NAME)
    def what_changed_tool(since: str = "24h", journal: str | None = None) -> str:
        """Query the Lanledger journal for neighbor changes since a time."""
        args: dict[str, Any] = {"since": since}
        if journal:
            args["journal"] = journal
        return json.dumps(call_what_changed(args), indent=2)

    _guard_stdio_for_sdk()
    mcp.run(transport="stdio")
    return True


def run_stdio() -> None:
    """Run MCP over stdio (SDK if available, else minimal fallback)."""
    if _run_sdk():
        return

    while True:
        try:
            raw = read_request_line(sys.stdin)
        except ValueError as exc:
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32000, "message": str(exc)},
                    }
                ),
                flush=True,
            )
            continue
        if raw is None:
            break
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"ok": False, "error": "invalid json"}), flush=True)
            continue
        if not isinstance(req, dict):
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid Request"},
                    }
                ),
                flush=True,
            )
            continue
        method = req.get("method")
        _id = req.get("id")
        if method == "tools/list":
            resp: dict[str, Any] = {"jsonrpc": "2.0", "id": _id, "result": _tool_list()}
        elif method == "tools/call":
            params = req.get("params") or {}
            if not isinstance(params, dict):
                print(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": _id,
                            "error": {"code": -32600, "message": "Invalid Request"},
                        }
                    ),
                    flush=True,
                )
                continue
            name = params.get("name")
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {}
            if name != TOOL_NAME:
                resp = {
                    "jsonrpc": "2.0",
                    "id": _id,
                    "error": {"code": -32601, "message": f"unknown tool: {name}"},
                }
            else:
                try:
                    result = call_what_changed(arguments)
                    resp = {
                        "jsonrpc": "2.0",
                        "id": _id,
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(result, indent=2)}
                            ]
                        },
                    }
                except (OSError, ValueError) as exc:
                    resp = {
                        "jsonrpc": "2.0",
                        "id": _id,
                        "error": {"code": -32000, "message": str(exc)},
                    }
        elif method in {"initialize", "notifications/initialized"}:
            if method.startswith("notifications/"):
                continue
            resp = {
                "jsonrpc": "2.0",
                "id": _id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "lanledger", "version": __version__},
                },
            }
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": _id,
                "error": {"code": -32601, "message": f"unknown method: {method}"},
            }
        if _id is None and method and str(method).startswith("notifications/"):
            continue
        print(json.dumps(resp), flush=True)


def main() -> None:
    run_stdio()


if __name__ == "__main__":
    main()
