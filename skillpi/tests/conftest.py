"""Shared fixtures for Skillpi tests."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def good_skill(fixtures_dir: Path) -> Path:
    return fixtures_dir / "good-skill"


@pytest.fixture
def tmp_skills_root(tmp_path: Path) -> Path:
    root = tmp_path / "skills"
    root.mkdir()
    return root
