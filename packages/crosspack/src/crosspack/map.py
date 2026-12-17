"""Map a skill directory onto host destinations (dry-run by default)."""

from __future__ import annotations

import os
import secrets
import shutil
import stat
from dataclasses import dataclass, field
from pathlib import Path

from .hosts import HOSTS, Destination, all_destinations, destinations_for
from .lint import LintResult, check_skill


@dataclass(frozen=True)
class MapRow:
    host: str
    scope: str
    destination_path: str
    action: str  # would_copy | copied | shared_ok | conflict | skip
    skill_name: str

    def format(self) -> str:
        return (
            f"{self.host} | {self.scope} | {self.destination_path} | "
            f"{self.action} | {self.skill_name}"
        )


@dataclass
class MapResult:
    ok: bool
    rows: list[MapRow]
    lint: LintResult
    errors: list[str]
    notes: list[str] = field(default_factory=list)


def _reject_escaping_symlinks(src: Path) -> None:
    """Fail closed: any symlink whose target leaves src is refused before copy."""
    root = src.resolve()
    for path in src.rglob("*"):
        if not path.is_symlink():
            continue
        resolved = path.resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            rel = path.relative_to(src).as_posix()
            raise ValueError(
                f"refusing to copy escaping symlink: {rel} → {resolved}"
            ) from exc


def _remove_path(path: Path) -> None:
    """Remove a file, symlink, or directory tree (symlink-safe)."""
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    shutil.rmtree(path)


def _copy_skill(src: Path, dest: Path) -> None:
    """Copy skill tree to dest. Preserve execute bits. Never mutate src.

    Does not follow symlinks into the destination (copies link nodes as links).
    Escaping symlink targets are rejected before any write.

    Overwrites use a sibling staging dir + replace so a failed copy never
    leaves a wiped destination with no replacement. Removing the backup is
    outside that try: a cleanup failure after a successful swap is not a
    failed copy (the backup directory may be left behind).
    """
    _reject_escaping_symlinks(src)
    staging = dest.with_name(f".{dest.name}.crosspack-staging")
    _remove_path(staging)
    backup: Path | None = None
    # symlinks=True: preserve link nodes; do not dereference outside content.
    try:
        shutil.copytree(src, staging, symlinks=True, copy_function=shutil.copy2)
        scripts = staging / "scripts"
        if scripts.is_dir():
            for path in scripts.rglob("*"):
                if path.is_file() and not path.is_symlink():
                    mode = path.stat().st_mode
                    src_peer = src / path.relative_to(staging)
                    if src_peer.exists() and not src_peer.is_symlink():
                        src_mode = src_peer.stat().st_mode
                        if src_mode & (
                            stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
                        ):
                            path.chmod(mode | stat.S_IXUSR)
        # Swap only after staging is complete.
        if dest.exists() or dest.is_symlink():
            # A previous run may have left the fixed backup name behind
            # when cleanup hit PermissionError. Removing it is best-effort
            # and must not turn this copy into a conflict. The backup for
            # this run has a unique name so a stranded directory cannot
            # make dest.rename fail.
            legacy = dest.with_name(f".{dest.name}.crosspack-backup")
            try:
                _remove_path(legacy)
            except OSError:
                pass
            backup = dest.with_name(
                f".{dest.name}.crosspack-backup-{os.getpid()}-{secrets.token_hex(4)}"
            )
            dest.rename(backup)
            try:
                staging.rename(dest)
            except OSError:
                # Roll dest back if rename of staging failed.
                if not dest.exists() and not dest.is_symlink() and backup.exists():
                    backup.rename(dest)
                raise
        else:
            staging.rename(dest)
            backup = None
    except Exception:
        if staging.exists() or staging.is_symlink():
            try:
                _remove_path(staging)
            except OSError:
                pass
        raise
    if backup is not None and (backup.exists() or backup.is_symlink()):
        try:
            _remove_path(backup)
        except OSError:
            # The new tree is already in place. Leave the backup stranded.
            pass


def _destinations(
    host: str,
    *,
    cursor_path: str,
) -> list[Destination]:
    if host == "all":
        return all_destinations(cursor_path=cursor_path)
    return destinations_for(host, cursor_path=cursor_path)


def map_skill(
    skill_dir: Path,
    *,
    host: str = "all",
    write: bool = False,
    force: bool = False,
    cursor_path: str = "shared",
    project_root: Path | None = None,
    include_user: bool = False,
) -> MapResult:
    """Plan or apply copies of skill_dir to host destinations.

    Dry-run (write=False) never writes. Source is never mutated.
    """
    skill_dir = skill_dir.resolve()
    lint = check_skill(skill_dir)
    errors: list[str] = list(lint.errors)
    if not lint.ok or not lint.name:
        return MapResult(ok=False, rows=[], lint=lint, errors=errors)

    skill_name = lint.name
    root = project_root.resolve() if project_root else Path.cwd().resolve()
    rows: list[MapRow] = []
    notes: list[str] = []
    ok = True
    user_skipped = False
    # Codex + Cursor share .agents/skills — one physical path, many host rows.
    # Track abs destinations already handled in this run so --host all does not
    # false-conflict on our own copy.
    seen_abs: set[Path] = set()

    try:
        dests = _destinations(host, cursor_path=cursor_path)
    except ValueError as exc:
        return MapResult(ok=False, rows=[], lint=lint, errors=[str(exc)])

    for dest in dests:
        abs_dest = dest.resolve(skill_name, project_root=root)
        display = str(abs_dest)
        # User homes (~/.claude, ~/.agents, ~/.cursor, ~/.grok) are opt-in.
        if dest.scope == "user" and not include_user:
            user_skipped = True
            rows.append(
                MapRow(dest.host, dest.scope, display, "skip", skill_name)
            )
            continue
        # Never mutate source: if destination is the skill itself, skip
        if abs_dest == skill_dir or abs_dest.resolve() == skill_dir:
            rows.append(
                MapRow(dest.host, dest.scope, display, "skip", skill_name)
            )
            continue
        # Refuse when source lives inside the destination tree (wipe would
        # delete the skill being copied).
        try:
            skill_dir.relative_to(abs_dest.resolve() if abs_dest.exists() else abs_dest)
            ok = False
            errors.append(
                f"refusing map: skill source is inside destination {display}"
            )
            rows.append(
                MapRow(dest.host, dest.scope, display, "conflict", skill_name)
            )
            continue
        except ValueError:
            pass

        if abs_dest.is_symlink() and write and force:
            # Replace the symlink node itself (handled in _copy_skill); do not
            # follow into the link target as the install path.
            pass
        elif abs_dest.is_symlink() and write and not force:
            ok = False
            errors.append(f"refusing to overwrite symlink without --force: {display}")
            rows.append(
                MapRow(dest.host, dest.scope, display, "conflict", skill_name)
            )
            continue

        if abs_dest in seen_abs:
            rows.append(
                MapRow(dest.host, dest.scope, display, "shared_ok", skill_name)
            )
            continue

        exists = abs_dest.exists() or abs_dest.is_symlink()
        if exists and not force:
            # Conflict is a failed headline claim even on dry-run.
            ok = False
            errors.append(
                f"refusing to overwrite without --force: {display}"
            )
            rows.append(
                MapRow(dest.host, dest.scope, display, "conflict", skill_name)
            )
            continue

        if not write:
            seen_abs.add(abs_dest)
            rows.append(
                MapRow(dest.host, dest.scope, display, "would_copy", skill_name)
            )
            continue

        try:
            abs_dest.parent.mkdir(parents=True, exist_ok=True)
            _copy_skill(skill_dir, abs_dest)
        except (ValueError, OSError) as exc:
            ok = False
            errors.append(str(exc))
            rows.append(
                MapRow(dest.host, dest.scope, display, "conflict", skill_name)
            )
            continue
        seen_abs.add(abs_dest)
        rows.append(
            MapRow(dest.host, dest.scope, display, "copied", skill_name)
        )

    if user_skipped:
        notes.append(
            "user-home destinations skipped; pass --user to write them"
        )
    return MapResult(
        ok=ok and lint.ok, rows=rows, lint=lint, errors=errors, notes=notes
    )


# Re-export for callers / tests
__all__ = ["MapRow", "MapResult", "map_skill", "HOSTS"]
