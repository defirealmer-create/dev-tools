"""Tests for ``mcp_doctor.probe.probe``."""

from __future__ import annotations

from pathlib import Path

from mcp_doctor.config import read
from mcp_doctor.probe import probe


def _spec(rendered_mcp_json: Path, name: str):
    return next(s for s in read(rendered_mcp_json) if s.name == name)


def test_probe_spawn_failed(rendered_mcp_json: Path) -> None:
    result = probe(_spec(rendered_mcp_json, "broken-spawn"))

    assert result.name == "broken-spawn"
    assert result.ok is False
    assert result.failure == "spawn_failed"


def test_probe_timeout(rendered_mcp_json: Path) -> None:
    result = probe(_spec(rendered_mcp_json, "slow"), timeout=0.5)

    assert result.name == "slow"
    assert result.ok is False
    assert result.failure == "init_timeout"
