"""Core rack operations: validate / list / show / install / health."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from skillpi import __version__
from skillpi.core import (
    health_payload,
    install_skill,
    list_skills,
    resolve_skills_root,
    show_skill,
    validate_skill,
)


def test_validate_good(good_skill: Path) -> None:
    result = validate_skill(good_skill)
    assert result.ok
    assert result.name == "good-skill"
    assert result.description
    assert not result.errors


def test_validate_folded_description(fixtures_dir: Path) -> None:
    result = validate_skill(fixtures_dir / "folded-description")
    assert result.ok
    assert result.name == "folded-description"
    assert "investigate mode" in (result.description or "")


@pytest.mark.parametrize(
    "folder,fragment",
    [
        ("missing-name", "name"),
        ("missing-description", "description"),
        ("empty-body", "body"),
        ("no-frontmatter", "frontmatter"),
    ],
)
def test_validate_failures(fixtures_dir: Path, folder: str, fragment: str) -> None:
    result = validate_skill(fixtures_dir / folder)
    assert not result.ok
    joined = " ".join(result.errors).lower()
    assert fragment in joined


def test_validate_missing_skill_md(tmp_path: Path) -> None:
    d = tmp_path / "empty-dir"
    d.mkdir()
    result = validate_skill(d)
    assert not result.ok
    assert any("missing" in e.lower() for e in result.errors)


def test_list_and_show(tmp_skills_root: Path, good_skill: Path) -> None:
    dest, err = install_skill(good_skill, tmp_skills_root)
    assert err is None
    assert dest is not None

    skills = list_skills(tmp_skills_root)
    assert len(skills) == 1
    assert skills[0].name == "good-skill"

    text, show_err = show_skill("good-skill", tmp_skills_root)
    assert show_err is None
    assert text is not None
    assert "name: good-skill" in text
    assert "validate: ok" in text


def test_show_missing(tmp_skills_root: Path) -> None:
    text, err = show_skill("nope", tmp_skills_root)
    assert text is None
    assert err is not None
    assert "not found" in err


def test_install_refuses_escaping_symlink(
    tmp_skills_root: Path, tmp_path: Path, good_skill: Path
) -> None:
    # Build a skill copy with a symlink pointing outside
    src = tmp_path / "escape-skill"
    # copytree manually
    import shutil

    shutil.copytree(good_skill, src)
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    (src / "leak").symlink_to(outside)

    dest, err = install_skill(src, tmp_skills_root)
    assert dest is None
    assert err is not None
    assert "escaping symlink" in err.lower()
    assert list_skills(tmp_skills_root) == []


def test_install_force(tmp_skills_root: Path, good_skill: Path) -> None:
    dest1, err1 = install_skill(good_skill, tmp_skills_root)
    assert err1 is None
    dest2, err2 = install_skill(good_skill, tmp_skills_root)
    assert dest2 is None
    assert err2 is not None
    assert "exists" in err2.lower()

    dest3, err3 = install_skill(good_skill, tmp_skills_root, force=True)
    assert err3 is None
    assert dest3 == dest1


def test_install_requires_validate(tmp_skills_root: Path, fixtures_dir: Path) -> None:
    dest, err = install_skill(fixtures_dir / "missing-name", tmp_skills_root)
    assert dest is None
    assert err is not None
    assert "validate failed" in err.lower()


def test_health_payload(tmp_skills_root: Path, good_skill: Path) -> None:
    install_skill(good_skill, tmp_skills_root)
    payload = health_payload(tmp_skills_root)
    assert payload["ok"] is True
    assert payload["service"] == "skillpi"
    assert payload["version"] == __version__
    assert payload["count"] == 1
    assert payload["skills"] == ["good-skill"]
    assert payload["skills_root"] == str(tmp_skills_root.resolve())
    # Must be JSON-serializable
    json.dumps(payload)


def test_resolve_skills_root_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom = tmp_path / "custom-root"
    monkeypatch.setenv("SKILLPI_ROOT", str(custom))
    assert resolve_skills_root() == custom.resolve()
    monkeypatch.delenv("SKILLPI_ROOT", raising=False)

def test_show_rejects_path_traversal(tmp_path: Path) -> None:
    from skillpi.core import show_skill

    rack = tmp_path / "rack"
    rack.mkdir()
    text, err = show_skill("../etc", rack)
    assert text is None
    assert err and "invalid" in err


def test_list_skips_symlink_child(tmp_path: Path) -> None:
    from skillpi.core import list_skills

    rack = tmp_path / "rack"
    rack.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "SKILL.md").write_text(
        "---\nname: outside\ndescription: "
        "Should not appear via symlink child under rack.\n---\n\n# X\n",
        encoding="utf-8",
    )
    (rack / "leak").symlink_to(outside)
    assert list_skills(rack) == []


def test_health_ok_false_missing_root(tmp_path: Path) -> None:
    payload = health_payload(tmp_path / "no-such-root")
    assert payload["ok"] is False
    assert payload["errors"]


def test_health_broken_skill_is_not_ok(tmp_path: Path) -> None:
    rack = tmp_path / "rack"
    broken = rack / "broken"
    broken.mkdir(parents=True)
    (broken / "SKILL.md").write_text(
        "---\nname: broken\n---\n\nMissing description must fail health.\n",
        encoding="utf-8",
    )
    payload = health_payload(rack)
    assert payload["ok"] is False
    assert payload["errors"]
    assert any("broken" in err for err in payload["errors"])


def test_force_copy_failure_leaves_previous_install(
    tmp_skills_root: Path, good_skill: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import skillpi.core as core

    dest, err = install_skill(good_skill, tmp_skills_root)
    assert err is None and dest is not None
    original = (dest / "SKILL.md").read_text(encoding="utf-8")

    def boom(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise OSError("simulated copy failure")

    monkeypatch.setattr(core.shutil, "copytree", boom)
    again, failed = install_skill(good_skill, tmp_skills_root, force=True)
    assert again is None
    assert failed is not None and "install failed" in failed
    assert (dest / "SKILL.md").read_text(encoding="utf-8") == original
    names = [path.name for path in tmp_skills_root.iterdir()]
    assert not any("skillpi-staging" in name or "skillpi-backup" in name for name in names)


def test_backup_cleanup_failure_still_installs(
    tmp_skills_root: Path, good_skill: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import skillpi.core as core

    dest, err = install_skill(good_skill, tmp_skills_root)
    assert err is None and dest is not None
    real_rmtree = core.shutil.rmtree

    def boom(path, *args, **kwargs):  # type: ignore[no-untyped-def]
        if "skillpi-backup" in str(path):
            raise OSError("cleanup failed")
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(core.shutil, "rmtree", boom)
    again, failed = install_skill(good_skill, tmp_skills_root, force=True)
    assert failed is None
    assert again == dest
    assert (dest / "SKILL.md").is_file()


def test_crash_between_backup_and_swap_restores_dest(
    tmp_skills_root: Path, good_skill: Path
) -> None:
    dest, err = install_skill(good_skill, tmp_skills_root)
    assert err is None and dest is not None
    original = (dest / "SKILL.md").read_text(encoding="utf-8")
    backup = dest.with_name(f".{dest.name}.skillpi-backup")
    dest.rename(backup)
    assert not dest.exists()

    again, failed = install_skill(good_skill, tmp_skills_root)
    assert again is None
    assert failed is not None and "destination exists" in failed
    assert (dest / "SKILL.md").read_text(encoding="utf-8") == original
    assert not backup.exists()


def test_crash_with_finished_staging_completes_the_swap(
    tmp_skills_root: Path, good_skill: Path
) -> None:
    import shutil

    dest, err = install_skill(good_skill, tmp_skills_root)
    assert err is None and dest is not None
    backup = dest.with_name(f".{dest.name}.skillpi-backup")
    staging = dest.with_name(f".{dest.name}.skillpi-staging")
    dest.rename(backup)
    shutil.copytree(good_skill, staging)
    (staging / "recovered.txt").write_text("yes\n", encoding="utf-8")

    again, failed = install_skill(good_skill, tmp_skills_root)
    assert again is None
    assert failed is not None and "destination exists" in failed
    assert (dest / "recovered.txt").read_text(encoding="utf-8") == "yes\n"
    assert not staging.exists()


def test_list_skips_dot_directories(tmp_skills_root: Path, good_skill: Path) -> None:
    import shutil

    install_skill(good_skill, tmp_skills_root)
    staging = tmp_skills_root / ".good-skill.skillpi-staging"
    shutil.copytree(good_skill, staging)
    names = [item.folder for item in list_skills(tmp_skills_root)]
    assert names == ["good-skill"]
