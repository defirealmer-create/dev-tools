"""Host destination table tests."""

from __future__ import annotations

from pathlib import Path

from crosspack.hosts import (
    HOSTS,
    all_destinations,
    destinations_for,
    format_paths_row,
)
from crosspack.lint import check_skill

FIXTURES = Path(__file__).parent / "fixtures"


def test_hosts_tuple() -> None:
    assert HOSTS == ("claude", "codex", "grok", "cursor")


def test_claude_paths() -> None:
    dests = destinations_for("claude")
    assert [d.display_path("x") for d in dests] == [
        ".claude/skills/x/",
        "~/.claude/skills/x/",
    ]
    assert all(not d.shared for d in dests)


def test_codex_paths_labeled_shared() -> None:
    dests = destinations_for("codex")
    assert dests[0].relative_or_home == ".agents/skills/<name>/"
    assert dests[0].shared is True
    assert "shared" in format_paths_row(dests[0], "x")


def test_grok_default_paths() -> None:
    dests = destinations_for("grok")
    assert [d.display_path("x") for d in dests] == [
        ".grok/skills/x/",
        "~/.grok/skills/x/",
    ]


def test_cursor_default_uses_shared_agents() -> None:
    dests = destinations_for("cursor")
    project = dests[0]
    assert project.relative_or_home == ".agents/skills/<name>/"
    assert project.shared is True
    user_paths = [d.display_path("x") for d in dests if d.scope == "user"]
    assert "~/.cursor/skills/x/" in user_paths
    assert "~/.agents/skills/x/" in user_paths


def test_cursor_native_project_path() -> None:
    dests = destinations_for("cursor", cursor_path="cursor-native")
    assert dests[0].relative_or_home == ".cursor/skills/<name>/"
    assert dests[0].shared is False


def test_all_destinations_include_four_hosts() -> None:
    dests = all_destinations()
    hosts = {d.host for d in dests}
    assert hosts == set(HOSTS)


def test_paths_cli_labels_shared(capsys) -> None:
    from crosspack.cli import main

    skill = FIXTURES / "good-skill"
    assert check_skill(skill).ok
    code = main(["paths", str(skill)])
    assert code == 0
    out = capsys.readouterr().out
    assert "codex | project | .agents/skills/good-skill/ | shared" in out
    assert "cursor | project | .agents/skills/good-skill/ | shared" in out
    assert "claude | project | .claude/skills/good-skill/" in out
    assert "grok | project | .grok/skills/good-skill/" in out


def test_paths_prints_lint_errors_when_name_present(capsys, tmp_path: Path) -> None:
    """Bugbot: paths must print error: lines even when frontmatter name parses."""
    from crosspack.cli import main

    skill = tmp_path / "ok-name"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: ok-name\ndescription: "
        "Long enough description for frontmatter validation to pass name.\n"
        "---\n\n# Body\n",
        encoding="utf-8",
    )
    secret = tmp_path / "outside.env"
    secret.write_text("x\n", encoding="utf-8")
    (skill / "leak").symlink_to(secret)
    code = main(["paths", str(skill)])
    assert code == 1
    err = capsys.readouterr().err
    assert "error:" in err
    assert "escapes" in err
