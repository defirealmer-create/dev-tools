"""Create verify skill folders from kinds."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from verifykit.kinds import KINDS, Kind


def _remove_path(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    shutil.rmtree(path)


def _same_or_ancestor(ancestor: Path, child: Path) -> bool:
    try:
        child.resolve().relative_to(ancestor.resolve())
    except ValueError:
        return False
    return True


def _assert_force_target_safe(dest: Path) -> None:
    """``--force`` may replace a verify skill, not an arbitrary directory.

    Refuses the working directory, ``$HOME``, filesystem root, and any
    ancestor of those. The target must already contain ``SKILL.md`` and
    ``scripts/`` so a typo cannot wipe a project tree.
    """
    resolved = dest.resolve()
    cwd = Path.cwd().resolve()
    home = Path.home().resolve()
    anchor = Path(resolved.anchor)
    if resolved == cwd:
        raise ValueError(f"refusing --force on the current directory: {dest}")
    if resolved == home:
        raise ValueError(f"refusing --force on the home directory: {dest}")
    if resolved == anchor:
        raise ValueError(f"refusing --force on a filesystem root: {dest}")
    if resolved != cwd and _same_or_ancestor(resolved, cwd):
        raise ValueError(
            f"refusing --force on a parent of the working directory: {dest}"
        )
    if resolved != home and _same_or_ancestor(resolved, home):
        raise ValueError(
            f"refusing --force on a parent of the home directory: {dest}"
        )
    if not (resolved / "SKILL.md").is_file() or not (resolved / "scripts").is_dir():
        raise ValueError(
            "refusing --force: destination is not a verify skill "
            "(need an existing SKILL.md and scripts/ directory)"
        )


def scaffold(kind_name: str, dest: Path, *, force: bool = False) -> Path:
    if kind_name not in KINDS:
        raise KeyError(
            f"unknown kind: {kind_name}. Known: {', '.join(sorted(KINDS))}"
        )
    kind: Kind = KINDS[kind_name]
    dest = Path(dest)
    if dest.is_symlink():
        raise ValueError(f"refusing to scaffold onto symlink destination: {dest}")
    if dest.exists():
        if not force:
            raise FileExistsError(f"destination exists: {dest}")
        if not dest.is_dir():
            raise ValueError(f"destination exists and is not a directory: {dest}")
        _assert_force_target_safe(dest)

    # Build into a sibling staging dir, then swap — never wipe dest first.
    parent = dest.parent if dest.parent != Path("") else Path(".")
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{dest.name}.verifykit-staging-", dir=str(parent))
    )
    try:
        (staging / "SKILL.md").write_text(kind.skill_md, encoding="utf-8")
        scripts = staging / "scripts"
        scripts.mkdir()
        verify = scripts / kind.verify_filename
        verify.write_text(kind.verify_body, encoding="utf-8")
        verify.chmod(verify.stat().st_mode | 0o111)
        for rel, content in kind.extra_files.items():
            path = staging / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        if dest.exists():
            backup = dest.with_name(f".{dest.name}.verifykit-backup")
            _remove_path(backup)
            dest.rename(backup)
            try:
                os.replace(staging, dest)
            except OSError:
                if not dest.exists() and backup.exists():
                    backup.rename(dest)
                raise
            _remove_path(backup)
        else:
            os.replace(staging, dest)
    except Exception:
        _remove_path(staging)
        raise
    return dest.resolve()
