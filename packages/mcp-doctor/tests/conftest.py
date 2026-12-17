"""Pytest configuration for mcp-doctor.

Fixture-path rendering
----------------------
The fixture configs (``mcp.json``, ``claude_desktop_config.json``) reference
``healthy_server.py`` by an absolute path, but we cannot bake that path into
the committed JSON -- it has to resolve to wherever the repo sits at test
time. We chose the single-file placeholder approach: the committed JSON
contains the literal token ``{FIXTURE_DIR}`` and ``rendered_mcp_json`` /
``rendered_claude_desktop_config`` substitute the real fixtures directory
into a copy written to ``tmp_path`` before handing the path to the test.
A reviewer opening ``mcp.json`` sees the three cases plainly; no second
``.tmpl`` file needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

#: Absolute path to ``tests/fixtures/``. Tests import this directly when they
#: need to reach for a fixture without going through a rendering fixture.
FIXTURE_DIR: Path = Path(__file__).parent / "fixtures"


def _render(template_path: Path, tmp_path: Path, out_name: str) -> Path:
    raw = template_path.read_text(encoding="utf-8")
    rendered = raw.replace("{FIXTURE_DIR}", str(FIXTURE_DIR))
    out = tmp_path / out_name
    out.write_text(rendered, encoding="utf-8")
    return out


@pytest.fixture
def rendered_mcp_json(tmp_path: Path) -> Path:
    """Return a ready-to-read ``.mcp.json`` with ``{FIXTURE_DIR}`` resolved."""
    return _render(FIXTURE_DIR / "mcp.json", tmp_path, "mcp.json")


@pytest.fixture
def rendered_claude_desktop_config(tmp_path: Path) -> Path:
    """Return a ready-to-read ``claude_desktop_config.json`` with paths resolved."""
    return _render(
        FIXTURE_DIR / "claude_desktop_config.json",
        tmp_path,
        "claude_desktop_config.json",
    )
