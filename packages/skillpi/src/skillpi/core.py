"""Skill rack operations: list / show / validate / install / health."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .frontmatter import parse_skill_md

DEFAULT_SKILLS_ROOT = Path.home() / ".skillpi" / "skills"
SKILL_FILENAME = "SKILL.md"


@dataclass
class ValidateResult:
    ok: bool
    path: Path
    name: str | None = None
    description: str | None = None
    errors: list[str] = field(default_factory=list)

    def add(self, message: str) -> None:
        self.errors.append(message)
        self.ok = False


@dataclass
class SkillSummary:
    name: str
    folder: str
    description: str
    path: Path


def resolve_skills_root(root: str | Path | None = None) -> Path:
    """Resolve skills root; create nothing — callers mkdir when needed."""
    if root is None:
        env = os.environ.get("SKILLPI_ROOT")
        if env:
            return Path(env).expanduser().resolve()
        return DEFAULT_SKILLS_ROOT.expanduser().resolve()
    return Path(root).expanduser().resolve()


def ensure_skills_root(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    return root


def _is_inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _has_escaping_symlinks(skill_dir: Path) -> list[str]:
    """Return relative paths of symlinks that resolve outside skill_dir."""
    root = skill_dir.resolve()
    bad: list[str] = []
    for path in skill_dir.rglob("*"):
        if not path.is_symlink():
            continue
        resolved = path.resolve()
        if not _is_inside(root, resolved):
            try:
                rel = path.relative_to(skill_dir).as_posix()
            except ValueError:
                rel = str(path)
            bad.append(rel)
    return bad


def validate_skill(path: str | Path) -> ValidateResult:
    """Basic SKILL.md frontmatter check: name + description + non-empty body."""
    skill_dir = Path(path).expanduser().resolve()
    result = ValidateResult(ok=True, path=skill_dir)

    if not skill_dir.is_dir():
        result.add(f"not a directory: {skill_dir}")
        return result

    skill_md = skill_dir / SKILL_FILENAME
    if not skill_md.is_file():
        result.add(f"{SKILL_FILENAME} is missing")
        return result

    text = skill_md.read_text(encoding="utf-8")
    fm = parse_skill_md(text)
    if fm.error:
        result.add(fm.error)
        return result

    name = fm.fields.get("name")
    description = fm.fields.get("description")
    if not name or not str(name).strip():
        result.add("frontmatter missing required field: name")
    else:
        result.name = str(name).strip()
    if not description or not str(description).strip():
        result.add("frontmatter missing required field: description")
    else:
        result.description = str(description).strip()

    if not fm.body.strip():
        result.add("SKILL.md body is empty (need content after frontmatter)")

    bad = _has_escaping_symlinks(skill_dir)
    for rel in bad:
        result.add(f"symlink escapes skill root: {rel}")

    return result


def _contained_child(skills_root: Path, child: Path) -> Path | None:
    """Return resolved child if it stays inside skills_root; else None.

    Refuses symlink children and any resolve() that escapes the rack root.
    """
    if child.is_symlink():
        return None
    resolved = child.resolve()
    if not _is_inside(skills_root, resolved):
        return None
    return resolved


def list_skills(root: str | Path | None = None) -> list[SkillSummary]:
    """List installed skills under skills root (dirs containing SKILL.md)."""
    skills_root = resolve_skills_root(root)
    if not skills_root.is_dir():
        return []

    found: list[SkillSummary] = []
    for child in sorted(skills_root.iterdir(), key=lambda p: p.name.lower()):
        # Staging and backup dirs (.<name>.skillpi-staging) are not skills.
        if child.name.startswith("."):
            continue
        contained = _contained_child(skills_root, child)
        if contained is None or not contained.is_dir():
            continue
        skill_md = contained / SKILL_FILENAME
        if not skill_md.is_file():
            continue
        vr = validate_skill(contained)
        name = vr.name or contained.name
        description = vr.description or ""
        found.append(
            SkillSummary(
                name=name,
                folder=contained.name,
                description=description,
                path=contained,
            )
        )
    return found


def show_skill(name: str, root: str | Path | None = None) -> tuple[str | None, str | None]:
    """Return (summary_text, error)."""
    skills_root = resolve_skills_root(root)
    # Reject path traversal in the name (no slashes / parent refs).
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        return None, f"invalid skill name: {name!r}"

    # Prefer exact folder match, then frontmatter name match
    candidates = list_skills(skills_root)
    match: SkillSummary | None = None
    for s in candidates:
        if s.folder == name or s.name == name:
            match = s
            break
    if match is None:
        # allow direct folder under root even if validate soft-fails name
        direct = skills_root / name
        contained = _contained_child(skills_root, direct)
        if contained is not None and (contained / SKILL_FILENAME).is_file():
            vr = validate_skill(contained)
            text = _format_show(vr, contained)
            return text, None
        return None, f"skill not found: {name} (root={skills_root})"

    if not _is_inside(skills_root, match.path.resolve()):
        return None, f"skill path escapes skills root: {match.path}"

    vr = validate_skill(match.path)
    return _format_show(vr, match.path), None


def _format_show(vr: ValidateResult, path: Path) -> str:
    lines = [
        f"name: {vr.name or path.name}",
        f"folder: {path.name}",
        f"path: {path}",
        f"description: {vr.description or '(missing)'}",
    ]
    if vr.errors:
        lines.append("validate: FAIL")
        for e in vr.errors:
            lines.append(f"  - {e}")
    else:
        lines.append("validate: ok")
    # Include a short body preview (first non-empty markdown line)
    skill_md = path / SKILL_FILENAME
    if skill_md.is_file():
        fm = parse_skill_md(skill_md.read_text(encoding="utf-8"))
        if not fm.error:
            for line in fm.body.splitlines():
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    lines.append(f"body_preview: {stripped[:160]}")
                    break
                if stripped.startswith("#"):
                    lines.append(f"title: {stripped.lstrip('#').strip()}")
                    break
    return "\n".join(lines)


def install_skill(
    path: str | Path,
    root: str | Path | None = None,
    *,
    force: bool = False,
) -> tuple[Path | None, str | None]:
    """Copy a skill folder into skills root. Refuse escaping symlinks.

    Returns (dest_path, error). Force uses staging+swap (never wipe-first).
    """
    src = Path(path).expanduser().resolve()
    if not src.is_dir():
        return None, f"not a directory: {src}"
    if not (src / SKILL_FILENAME).is_file():
        return None, f"{SKILL_FILENAME} is missing in {src}"

    bad = _has_escaping_symlinks(src)
    if bad:
        return None, f"refusing install: escaping symlink(s): {', '.join(bad)}"

    vr = validate_skill(src)
    if not vr.ok:
        return None, "validate failed: " + "; ".join(vr.errors)

    skills_root = ensure_skills_root(resolve_skills_root(root))
    dest = skills_root / src.name
    # A crash after dest is renamed to the backup and before staging
    # takes its place leaves the skill missing. Finish that swap, or
    # put the backup back, before deciding whether --force is required.
    _recover_interrupted_swap(dest)

    if dest.is_symlink():
        return None, f"refusing install onto symlink destination: {dest}"
    if dest.exists() or dest.is_symlink():
        dest_res = dest.resolve()
        if src == dest_res:
            return None, f"refusing install: source is the destination {dest}"
        try:
            src.relative_to(dest_res)
            return None, f"refusing install: source is inside destination {dest}"
        except ValueError:
            pass
    if dest.exists() and not force:
        return None, f"destination exists (use --force): {dest}"

    staging = skills_root / f".{src.name}.skillpi-staging"
    if staging.exists() or staging.is_symlink():
        if staging.is_symlink() or staging.is_file():
            staging.unlink()
        else:
            shutil.rmtree(staging)
    backup: Path | None = None
    try:
        shutil.copytree(src, staging, symlinks=True)
        if dest.exists() or dest.is_symlink():
            backup = skills_root / f".{src.name}.skillpi-backup"
            if backup.exists() or backup.is_symlink():
                if backup.is_symlink() or backup.is_file():
                    backup.unlink()
                else:
                    shutil.rmtree(backup)
            dest.rename(backup)
            try:
                staging.rename(dest)
            except OSError:
                if not dest.exists() and backup.exists():
                    backup.rename(dest)
                raise
        else:
            staging.rename(dest)
            backup = None
    except OSError as exc:
        if staging.exists() or staging.is_symlink():
            try:
                if staging.is_symlink() or staging.is_file():
                    staging.unlink()
                else:
                    shutil.rmtree(staging)
            except OSError:
                pass
        return None, f"install failed: {exc}"
    # Cleanup is outside the swap. A stranded backup is not a failed install.
    if backup is not None and (backup.exists() or backup.is_symlink()):
        try:
            if backup.is_symlink() or backup.is_file():
                backup.unlink()
            else:
                shutil.rmtree(backup)
        except OSError:
            pass
    return dest, None


def _recover_interrupted_swap(dest: Path) -> None:
    """Close the window between ``dest.rename(backup)`` and ``staging.rename(dest)``.

    Staging that already has ``SKILL.md`` is the new tree and becomes
    ``dest``. Otherwise the backup is restored so the previous install
    is not left missing.
    """
    if dest.exists() or dest.is_symlink():
        return
    parent = dest.parent
    if not parent.is_dir():
        return
    staging = parent / f".{dest.name}.skillpi-staging"
    backup = parent / f".{dest.name}.skillpi-backup"
    staging_ready = (
        staging.is_dir()
        and not staging.is_symlink()
        and (staging / SKILL_FILENAME).is_file()
    )
    if staging_ready:
        staging.rename(dest)
        if backup.exists() or backup.is_symlink():
            try:
                if backup.is_symlink() or backup.is_file():
                    backup.unlink()
                else:
                    shutil.rmtree(backup)
            except OSError:
                pass
        return
    if backup.exists() or backup.is_symlink():
        backup.rename(dest)


def health_payload(
    root: str | Path | None = None,
    *,
    redact_root: bool = False,
) -> dict:
    """JSON health. ok=false when root missing or any listed skill fails validate.

    ``redact_root`` drops the absolute skills path. The HTTP server sets it
    when the bind address is not loopback.
    """
    skills_root = resolve_skills_root(root)
    shown_root = None if redact_root else str(skills_root)
    if not skills_root.is_dir():
        missing = "skills root does not exist"
        if not redact_root:
            missing = f"{missing}: {skills_root}"
        return {
            "ok": False,
            "service": "skillpi",
            "version": __version__,
            "skills_root": shown_root,
            "count": 0,
            "skills": [],
            "errors": [missing],
        }
    skills = list_skills(skills_root)
    errors: list[str] = []
    for s in skills:
        vr = validate_skill(s.path)
        if not vr.ok:
            errors.append(f"{s.folder}: " + "; ".join(vr.errors))
    return {
        "ok": len(errors) == 0,
        "service": "skillpi",
        "version": __version__,
        "skills_root": shown_root,
        "count": len(skills),
        "skills": [s.name for s in skills],
        "errors": errors,
    }


def health_json(root: str | Path | None = None) -> str:
    return json.dumps(health_payload(root), indent=2, sort_keys=True) + "\n"
