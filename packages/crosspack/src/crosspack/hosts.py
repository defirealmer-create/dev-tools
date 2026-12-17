"""Host destination paths for Agent Skills (Claude, Codex, Grok, Cursor)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

HOSTS = ("claude", "codex", "grok", "cursor")


@dataclass(frozen=True)
class Destination:
    """One install target for a skill."""

    host: str
    scope: str  # project | user
    relative_or_home: str  # project-relative or ~/...
    shared: bool = False
    label: str = ""

    def resolve(self, skill_name: str, project_root: Path | None = None) -> Path:
        """Return an absolute destination directory for skill_name.

        Resolves parent directories only so a final symlink destination node
        is not followed (install replaces the node, not the link target).
        """
        filled = self.relative_or_home.replace("<name>", skill_name)
        if filled.startswith("~/"):
            base = Path.home() / filled[2:]
        else:
            root = project_root if project_root is not None else Path.cwd()
            base = root / filled
        return base.parent.resolve() / base.name

    def display_path(self, skill_name: str) -> str:
        """Stable printable path (tilde preserved for user scope)."""
        return self.relative_or_home.replace("<name>", skill_name)


def destinations_for(
    host: str,
    *,
    cursor_path: str = "shared",
) -> list[Destination]:
    """Return project + user destinations for one host.

    cursor_path:
      - "shared" (default): project .agents/skills/<name>/
      - "cursor-native": project .cursor/skills/<name>/
    """
    if host == "claude":
        return [
            Destination("claude", "project", ".claude/skills/<name>/"),
            Destination("claude", "user", "~/.claude/skills/<name>/"),
        ]
    if host == "codex":
        return [
            Destination(
                "codex",
                "project",
                ".agents/skills/<name>/",
                shared=True,
                label="shared",
            ),
            Destination(
                "codex",
                "user",
                "~/.agents/skills/<name>/",
                shared=True,
                label="shared",
            ),
        ]
    if host == "grok":
        return [
            Destination("grok", "project", ".grok/skills/<name>/"),
            Destination("grok", "user", "~/.grok/skills/<name>/"),
        ]
    if host == "cursor":
        if cursor_path == "cursor-native":
            project = Destination("cursor", "project", ".cursor/skills/<name>/")
        else:
            project = Destination(
                "cursor",
                "project",
                ".agents/skills/<name>/",
                shared=True,
                label="shared",
            )
        return [
            project,
            Destination("cursor", "user", "~/.cursor/skills/<name>/"),
            Destination(
                "cursor",
                "user",
                "~/.agents/skills/<name>/",
                shared=True,
                label="shared",
            ),
        ]
    raise ValueError(f"unknown host: {host}")


def all_destinations(*, cursor_path: str = "shared") -> list[Destination]:
    """Default map targets for all four hosts."""
    out: list[Destination] = []
    for host in HOSTS:
        out.extend(destinations_for(host, cursor_path=cursor_path))
    return out


def format_paths_row(dest: Destination, skill_name: str) -> str:
    """host | scope | destination (+ shared label when applicable)."""
    path = dest.display_path(skill_name)
    if dest.shared or dest.label == "shared":
        return f"{dest.host} | {dest.scope} | {path} | shared"
    return f"{dest.host} | {dest.scope} | {path}"
