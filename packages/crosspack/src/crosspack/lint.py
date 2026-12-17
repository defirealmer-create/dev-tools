"""Lint an Agent Skill directory. Never executes skill scripts."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_NAME = 64
MAX_DESCRIPTION = 1024
RESOURCE_DIRS = ("scripts", "references", "assets")

# Paths declared in body under scripts/ | references/ | assets/
_PATH_RE = re.compile(
    r"(?:scripts|references|assets)/[^\s`)'\"<>\]]+"
)


@dataclass
class LintResult:
    """Outcome of linting one skill directory."""

    ok: bool
    skill_dir: Path
    name: str | None = None
    description: str | None = None
    errors: list[str] = field(default_factory=list)

    def add(self, message: str) -> None:
        self.errors.append(message)
        self.ok = False


def _split_frontmatter(text: str) -> tuple[str | None, str | None, str | None]:
    """Return (yaml_text, body, error). error set on structural failure."""
    if not text.startswith("---"):
        return None, None, "SKILL.md must start with YAML frontmatter (---)"
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, None, "SKILL.md must start with YAML frontmatter (---)"
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None, None, "SKILL.md frontmatter not properly closed with ---"
    yaml_text = "\n".join(lines[1:end])
    body = "\n".join(lines[end + 1 :])
    return yaml_text, body, None


def _is_inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _declared_resource_paths(body: str) -> list[str]:
    """Collect relative resource paths mentioned in the Markdown body."""
    found: list[str] = []
    seen: set[str] = set()
    for m in _PATH_RE.finditer(body):
        rel = m.group(0).rstrip(".,;:)")
        if rel not in seen:
            seen.add(rel)
            found.append(rel)
    return found


def _check_path_escape(skill_dir: Path, rel: str, result: LintResult) -> None:
    if ".." in Path(rel).parts:
        result.add(
            f"declared path escapes skill root: {rel}"
        )
        return
    target = (skill_dir / rel).resolve()
    if not _is_inside(skill_dir, target):
        result.add(f"declared path escapes skill root: {rel}")
        return
    # Path must exist when declared (missing is a lint error for portability)
    if not target.exists():
        result.add(f"declared path does not exist: {rel}")


def _scan_skill_tree(skill_dir: Path, result: LintResult) -> None:
    """Reject any symlink (or path) that resolves outside the skill root.

    Scans the *entire* skill tree — not only scripts/references/assets —
    so root-level or nested escape links cannot pass check then leak via map.
    """
    root = skill_dir.resolve()
    for path in skill_dir.rglob("*"):
        try:
            rel = path.relative_to(skill_dir)
        except ValueError:
            result.add(f"path escapes skill root: {path}")
            continue
        if path.is_symlink():
            raw = os.readlink(path)
            # resolve(strict=False) follows the link target
            resolved = path.resolve()
            if not _is_inside(root, resolved):
                result.add(f"symlink escapes skill root: {rel.as_posix()}")
                continue
            # An absolute link that stays inside the source still points at
            # the source tree after copy, so it is not portable.
            if Path(raw).is_absolute():
                result.add(f"absolute symlink is not portable: {rel.as_posix()}")
            continue
        if path.is_file() or path.is_dir():
            if not _is_inside(root, path):
                result.add(f"path escapes skill root: {rel.as_posix()}")


def check_skill(skill_dir: Path) -> LintResult:
    """Lint skill_dir. Does not execute any scripts under the skill."""
    skill_dir = skill_dir.resolve()
    result = LintResult(ok=True, skill_dir=skill_dir)

    if not skill_dir.is_dir():
        result.add(f"not a directory: {skill_dir}")
        return result

    folder_name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        result.add("SKILL.md is missing")
        return result

    try:
        text = skill_md.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        result.add(f"SKILL.md is not valid UTF-8: {exc}")
        return result
    yaml_text, body, fm_err = _split_frontmatter(text)
    if fm_err:
        result.add(fm_err)
        return result
    assert yaml_text is not None and body is not None

    try:
        data = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        result.add(f"YAML frontmatter parse error: {exc}")
        return result

    if data is None:
        data = {}
    if not isinstance(data, dict):
        result.add("YAML frontmatter must be a mapping")
        return result

    # name
    if "name" not in data:
        result.add("frontmatter missing required field: name")
    else:
        name = data["name"]
        if not isinstance(name, str) or not name.strip():
            result.add("name must be a non-blank string")
        else:
            name = name.strip()
            result.name = name
            if len(name) > MAX_NAME:
                result.add(f"name exceeds {MAX_NAME} characters")
            if not NAME_RE.match(name):
                result.add(
                    "name must match ^[a-z0-9]+(-[a-z0-9]+)*$ "
                    "(lowercase, digits, single hyphens; no leading hyphen; no --)"
                )
            if name != folder_name:
                result.add(
                    f"name {name!r} must equal folder name {folder_name!r}"
                )

    # description
    if "description" not in data:
        result.add("frontmatter missing required field: description")
    else:
        desc = data["description"]
        if not isinstance(desc, str) or not desc.strip():
            result.add("description must be a non-blank string")
        else:
            result.description = desc
            if len(desc) > MAX_DESCRIPTION:
                result.add(f"description exceeds {MAX_DESCRIPTION} characters")

    # Markdown body after frontmatter
    if body.strip() == "":
        result.add("SKILL.md must have Markdown body after frontmatter")

    # Declared resource paths + full-tree symlink/path scan (never execute)
    for rel in _declared_resource_paths(body):
        _check_path_escape(skill_dir, rel, result)
    _scan_skill_tree(skill_dir, result)

    return result
