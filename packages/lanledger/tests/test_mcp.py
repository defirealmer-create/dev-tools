from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from lanledger.journal import commit_snapshots
from lanledger.mcp_server import (
    MAX_RPC_BYTES,
    call_what_changed,
    read_request_line,
    run_stdio,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_mcp_what_changed_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANLEDGER_JOURNAL_ROOT", str(tmp_path))
    journal = tmp_path / "journal.jsonl"
    commit_snapshots(
        FIXTURES / "snap_a.json",
        FIXTURES / "snap_b.json",
        journal=journal,
    )
    result = call_what_changed({"since": "365d", "journal": str(journal)})
    assert result["count"] > 0
    assert isinstance(result["events"], list)
    # Ensure JSON-serializable for MCP text content
    json.dumps(result)


def test_mcp_rejects_journal_outside_allowlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LANLEDGER_JOURNAL_ROOT", raising=False)
    secret = tmp_path / "secret.jsonl"
    secret.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="allowlist"):
        call_what_changed({"since": "24h", "journal": str(secret)})


def test_dev_extra_installs_the_mcp_sdk() -> None:
    """A default ``pip install -e '.[dev]'`` must be able to run the SDK test."""
    import tomllib

    data = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    dev = data["project"]["optional-dependencies"]["dev"]
    assert any(req == "mcp>=1.0" or req.startswith("mcp") for req in dev), dev


def test_real_sdk_rejects_non_object_json() -> None:
    """Non-object JSON is -32600 on the SDK path, not a pydantic notification.

    This subprocess is the installed server. It does not turn the SDK off.
    """
    import os
    import subprocess
    import sys

    from lanledger.mcp_server import sdk_server_class

    assert sdk_server_class() is not None, "the mcp SDK must be installed"
    init = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "0"},
            },
        }
    )
    proc = subprocess.run(
        [sys.executable, "-m", "lanledger.cli", "mcp"],
        input='[1]\n"x"\n' + init + "\n",
        text=True,
        capture_output=True,
        timeout=8,
        cwd=Path(__file__).parents[1],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "src")},
    )
    assert proc.returncode == 0, proc.stderr
    assert "validation error" not in proc.stderr.lower()
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    invalid = [line for line in lines if line.get("error", {}).get("code") == -32600]
    assert len(invalid) == 2
    assert all(line["error"]["message"] == "Invalid Request" for line in invalid)
    results = [line["result"] for line in lines if "result" in line]
    assert results, proc.stdout
    caps = results[0].get("capabilities") or {}
    assert any(key in caps for key in ("experimental", "prompts", "resources")), caps


def test_mcp_non_object_json_is_invalid_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sys

    import lanledger.mcp_server as mcp_mod

    monkeypatch.setattr(mcp_mod, "_run_sdk", lambda: False)
    monkeypatch.setattr(sys, "stdin", io.StringIO('[1]\n"x"\n'))
    run_stdio()
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 2
    assert [line["error"]["code"] for line in lines] == [-32600, -32600]
    assert all(line["error"]["message"] == "Invalid Request" for line in lines)


def test_rpc_line_over_limit_is_rejected() -> None:
    payload = "x" * (MAX_RPC_BYTES + 10) + "\n{\"jsonrpc\":\"2.0\"}\n"
    stream = io.StringIO(payload)
    with pytest.raises(ValueError, match="too large"):
        read_request_line(stream)
    # The oversized line was drained, so the next read is the following request.
    nxt = read_request_line(stream)
    assert nxt is not None
    assert "jsonrpc" in nxt
