"""Tests for ``mcp_doctor.config.read``."""

from __future__ import annotations

from pathlib import Path

from mcp_doctor.config import ServerSpec, read


def test_read_returns_three_specs_sorted_by_name(rendered_mcp_json: Path) -> None:
    specs = read(rendered_mcp_json)

    assert len(specs) == 3
    assert [s.name for s in specs] == ["broken-spawn", "healthy", "slow"]
    assert all(isinstance(s, ServerSpec) for s in specs)
    assert all(s.kind == "stdio" for s in specs)


def test_broken_spawn_command_is_just_the_binary(rendered_mcp_json: Path) -> None:
    specs = read(rendered_mcp_json)
    broken = next(s for s in specs if s.name == "broken-spawn")

    assert broken.command == ["/does/not/exist/mcp-server-xyz"]
    assert broken.url is None
