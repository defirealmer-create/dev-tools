"""Map dry-run / write / force behavior."""

from __future__ import annotations

import hashlib
import stat
from pathlib import Path
import pytest

from crosspack.map import map_skill

FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = FIXTURES / "map-source"


@pytest.fixture
def fake_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def _fingerprint(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            rel = path.relative_to(root).as_posix()
            h.update(rel.encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def test_dry_run_does_not_write(tmp_path: Path, fake_home: Path) -> None:
    before = _fingerprint(SOURCE)
    result = map_skill(
        SOURCE,
        host="claude",
        write=False,
        project_root=tmp_path,
    )
    assert result.ok
    assert result.rows
    project = [r for r in result.rows if r.scope == "project"]
    user = [r for r in result.rows if r.scope == "user"]
    assert project and all(r.action == "would_copy" for r in project)
    assert user and all(r.action == "skip" for r in user)
    assert _fingerprint(SOURCE) == before
    assert not (tmp_path / ".claude").exists()
    assert not (fake_home / ".claude").exists()


def test_write_copies_without_mutating_source(tmp_path: Path, fake_home: Path) -> None:
    before = _fingerprint(SOURCE)
    script = SOURCE / "scripts" / "label.sh"
    script.chmod(script.stat().st_mode | stat.S_IXUSR)

    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        project_root=tmp_path,
    )
    assert result.ok
    project = [r for r in result.rows if r.scope == "project"]
    user = [r for r in result.rows if r.scope == "user"]
    assert project and all(r.action == "copied" for r in project)
    assert user and all(r.action == "skip" for r in user)
    assert _fingerprint(SOURCE) == before

    dest = tmp_path / ".claude" / "skills" / "map-source"
    assert (dest / "SKILL.md").is_file()
    assert (dest / "references" / "label.txt").read_text() == "map-source-label\n"
    copied_script = dest / "scripts" / "label.sh"
    assert copied_script.stat().st_mode & stat.S_IXUSR
    assert not (fake_home / ".claude").exists()


def test_refuse_overwrite_without_force(tmp_path: Path, fake_home: Path) -> None:
    dest = tmp_path / ".claude" / "skills" / "map-source"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("occupied\n", encoding="utf-8")

    dry = map_skill(
        SOURCE,
        host="claude",
        write=False,
        project_root=tmp_path,
    )
    assert any(r.action == "conflict" for r in dry.rows)
    assert not dry.ok

    written = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=False,
        project_root=tmp_path,
    )
    assert not written.ok
    assert any(r.action == "conflict" for r in written.rows)
    assert (dest / "SKILL.md").read_text(encoding="utf-8") == "occupied\n"


def test_force_overwrites(tmp_path: Path, fake_home: Path) -> None:
    dest = tmp_path / ".claude" / "skills" / "map-source"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("occupied\n", encoding="utf-8")

    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert result.ok
    project = [r for r in result.rows if r.scope == "project"]
    assert project and all(r.action == "copied" for r in project)
    text = (dest / "SKILL.md").read_text(encoding="utf-8")
    assert "name: map-source" in text


def test_force_failed_copy_keeps_previous_dest(
    tmp_path: Path, fake_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Staging failure must not leave a wiped destination."""
    from crosspack import map as map_mod

    dest = tmp_path / ".claude" / "skills" / "map-source"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("keep-me\n", encoding="utf-8")

    real_copytree = map_mod.shutil.copytree

    def boom(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise OSError("simulated copy failure")

    monkeypatch.setattr(map_mod.shutil, "copytree", boom)
    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert not result.ok
    assert dest.is_dir()
    assert (dest / "SKILL.md").read_text(encoding="utf-8") == "keep-me\n"
    # restore for other tests in same process (monkeypatch undoes)
    monkeypatch.setattr(map_mod.shutil, "copytree", real_copytree)


def test_cursor_native_path(tmp_path: Path, fake_home: Path) -> None:
    result = map_skill(
        SOURCE,
        host="cursor",
        write=True,
        cursor_path="cursor-native",
        project_root=tmp_path,
    )
    assert result.ok
    project_rows = [r for r in result.rows if r.scope == "project"]
    assert len(project_rows) == 1
    assert ".cursor/skills/map-source" in project_rows[0].destination_path.replace(
        "\\", "/"
    )
    assert (tmp_path / ".cursor" / "skills" / "map-source" / "SKILL.md").is_file()


def test_map_row_format_stable(tmp_path: Path, fake_home: Path) -> None:
    result = map_skill(SOURCE, host="grok", write=False, project_root=tmp_path)
    line = result.rows[0].format()
    parts = [p.strip() for p in line.split("|")]
    assert len(parts) == 5
    assert parts[0] == "grok"
    assert parts[3] == "would_copy"
    assert parts[4] == "map-source"


def test_map_rejects_bad_skill(tmp_path: Path, fake_home: Path) -> None:
    result = map_skill(
        FIXTURES / "missing-name",
        host="claude",
        write=False,
        project_root=tmp_path,
    )
    assert not result.ok
    assert result.rows == []


def test_host_all_write_coalesces_shared_agents_skills(
    tmp_path: Path, fake_home: Path
) -> None:
    """Codex + Cursor share .agents/skills — second host row is shared_ok, not conflict."""
    before = _fingerprint(SOURCE)
    result = map_skill(
        SOURCE,
        host="all",
        write=True,
        project_root=tmp_path,
    )
    assert result.ok, result.errors
    assert _fingerprint(SOURCE) == before
    shared_project = [
        r
        for r in result.rows
        if r.scope == "project" and ".agents/skills/map-source" in r.destination_path.replace("\\", "/")
    ]
    assert len(shared_project) == 2  # codex + cursor
    actions = {r.host: r.action for r in shared_project}
    assert actions["codex"] == "copied"
    assert actions["cursor"] == "shared_ok"
    assert (tmp_path / ".agents" / "skills" / "map-source" / "SKILL.md").is_file()
    assert (tmp_path / ".claude" / "skills" / "map-source" / "SKILL.md").is_file()
    assert (tmp_path / ".grok" / "skills" / "map-source" / "SKILL.md").is_file()


def test_host_all_dry_run_marks_shared_ok(tmp_path: Path, fake_home: Path) -> None:
    result = map_skill(SOURCE, host="all", write=False, project_root=tmp_path)
    assert result.ok
    assert any(r.action == "shared_ok" for r in result.rows)
    assert not (tmp_path / ".agents").exists()


def test_map_write_blocked_by_root_escaping_symlink(
    tmp_path: Path, fake_home: Path
) -> None:
    skill = tmp_path / "leak-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: leak-skill\ndescription: "
        "Escaping symlink must block map write.\n---\n\n# Leak\n",
        encoding="utf-8",
    )
    secret = tmp_path / "outside.env"
    secret.write_text("SECRET=1\n", encoding="utf-8")
    (skill / "leak").symlink_to(secret)
    result = map_skill(skill, host="claude", write=True, project_root=tmp_path)
    assert not result.ok
    assert result.rows == []
    assert not (tmp_path / ".claude").exists()


def test_force_overwrites_symlink_dest(tmp_path: Path, fake_home: Path) -> None:
    """Destination that is a symlink must still force-replace cleanly."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    real = tmp_path / "real-old"
    real.mkdir()
    (real / "SKILL.md").write_text("old\n", encoding="utf-8")
    dest = skills / "map-source"
    dest.symlink_to(real)

    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert result.ok
    assert dest.is_dir() and not dest.is_symlink()
    text = (dest / "SKILL.md").read_text(encoding="utf-8")
    assert "name: map-source" in text
    # The symlink node was replaced. The old target directory is untouched.
    assert (real / "SKILL.md").read_text(encoding="utf-8") == "old\n"


def test_user_scope_requires_opt_in(tmp_path: Path, fake_home: Path) -> None:
    skipped = map_skill(SOURCE, host="claude", write=True, project_root=tmp_path)
    assert skipped.ok
    assert not (fake_home / ".claude").exists()
    opted = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        include_user=True,
        project_root=tmp_path,
    )
    assert opted.ok
    assert (fake_home / ".claude" / "skills" / "map-source" / "SKILL.md").is_file()


def test_source_inside_destination_is_refused(tmp_path: Path, fake_home: Path) -> None:
    import shutil

    nested = tmp_path / ".claude" / "skills" / "map-source" / "map-source"
    shutil.copytree(SOURCE, nested)
    result = map_skill(
        nested,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert not result.ok
    assert any("inside destination" in err for err in result.errors)
    assert (nested / "SKILL.md").is_file()


def test_mkdir_failure_is_a_result_not_a_traceback(
    tmp_path: Path, fake_home: Path
) -> None:
    (tmp_path / ".claude").write_text("not a directory\n", encoding="utf-8")
    result = map_skill(SOURCE, host="claude", write=True, project_root=tmp_path)
    assert not result.ok
    assert result.errors
    assert any("not a directory" in err.lower() for err in result.errors)


def test_backup_cleanup_failure_still_reports_copied(
    tmp_path: Path, fake_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from crosspack import map as map_mod

    dest = tmp_path / ".claude" / "skills" / "map-source"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("old\n", encoding="utf-8")
    real_remove = map_mod._remove_path

    def flaky(path: Path) -> None:
        if ".crosspack-backup" in path.name and (path.exists() or path.is_symlink()):
            raise OSError("cleanup failed")
        real_remove(path)

    monkeypatch.setattr(map_mod, "_remove_path", flaky)
    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert result.ok, result.errors
    assert any(r.action == "copied" and r.scope == "project" for r in result.rows)
    assert "name: map-source" in (dest / "SKILL.md").read_text(encoding="utf-8")
    backups = [
        path
        for path in dest.parent.iterdir()
        if path.name.startswith(".map-source.crosspack-backup-")
    ]
    assert len(backups) == 1
    assert backups[0].is_dir()


def test_stranded_fixed_backup_does_not_false_conflict(
    tmp_path: Path, fake_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A leftover fixed-name backup that cannot be removed is not a conflict.

    The next --force used to call _remove_path on that name inside the
    swap try, so PermissionError became action=conflict.
    """
    from crosspack import map as map_mod

    dest = tmp_path / ".claude" / "skills" / "map-source"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("old\n", encoding="utf-8")
    stranded = dest.with_name(".map-source.crosspack-backup")
    stranded.mkdir()
    (stranded / "keep").write_text("leave me\n", encoding="utf-8")
    real_remove = map_mod._remove_path

    def refuse_legacy(path: Path) -> None:
        if path.name == ".map-source.crosspack-backup":
            raise PermissionError("denied")
        real_remove(path)

    monkeypatch.setattr(map_mod, "_remove_path", refuse_legacy)
    result = map_skill(
        SOURCE,
        host="claude",
        write=True,
        force=True,
        project_root=tmp_path,
    )
    assert result.ok, result.errors
    assert any(r.action == "copied" for r in result.rows)
    assert "name: map-source" in (dest / "SKILL.md").read_text(encoding="utf-8")
    assert (stranded / "keep").read_text(encoding="utf-8") == "leave me\n"


def test_host_all_without_user_hints_to_pass_the_flag(
    tmp_path: Path, fake_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from crosspack.cli import main

    result = map_skill(SOURCE, host="all", write=False, project_root=tmp_path)
    assert result.ok
    assert any(r.action == "skip" and r.scope == "user" for r in result.rows)
    assert any("pass --user" in note for note in result.notes)

    rc = main(["map", str(SOURCE), "--host", "all", "--project-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "hint: user-home destinations skipped; pass --user" in captured.err


def test_paths_missing_dir_prints_no_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from crosspack.cli import main

    missing = tmp_path / "no-such-skill"
    rc = main(["paths", str(missing)])
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.out == ""
    assert "error:" in captured.err
