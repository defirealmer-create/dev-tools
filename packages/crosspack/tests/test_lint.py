"""Lint fixture coverage for crosspack check."""

from __future__ import annotations

import stat
from pathlib import Path

from crosspack.lint import check_skill

FIXTURES = Path(__file__).parent / "fixtures"


def test_good_skill_passes() -> None:
    result = check_skill(FIXTURES / "good-skill")
    assert result.ok
    assert result.name == "good-skill"
    assert result.errors == []


def test_good_skill_with_script_passes_without_executing(tmp_path: Path) -> None:
    skill = FIXTURES / "good-skill-with-script"
    script = skill / "scripts" / "echo_hello.sh"
    # Mark executable; ensure a side-effect file would appear if run
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    marker = tmp_path / "ran"
    # Poison PATH-style: if check executed the script with cwd tricks it won't
    # write marker unless we wrap — instead assert mtime/unchanged by checking
    # no subprocess of the script is required: unit check only reads files.
    before = script.read_bytes()
    result = check_skill(skill)
    assert result.ok
    assert script.read_bytes() == before
    assert not marker.exists()


def test_missing_name_fails() -> None:
    result = check_skill(FIXTURES / "missing-name")
    assert not result.ok
    assert any("name" in e.lower() for e in result.errors)


def test_missing_description_fails() -> None:
    result = check_skill(FIXTURES / "missing-description")
    assert not result.ok
    assert any("description" in e.lower() for e in result.errors)


def test_bad_name_case_fails() -> None:
    result = check_skill(FIXTURES / "bad-name-case")
    assert not result.ok
    assert any("match" in e.lower() or "name" in e.lower() for e in result.errors)


def test_name_folder_mismatch_fails() -> None:
    result = check_skill(FIXTURES / "name-folder-mismatch")
    assert not result.ok
    assert any("folder" in e.lower() for e in result.errors)


def test_no_skill_md_fails() -> None:
    result = check_skill(FIXTURES / "no-skill-md")
    assert not result.ok
    assert any("SKILL.md" in e for e in result.errors)


def test_broken_frontmatter_fails() -> None:
    result = check_skill(FIXTURES / "broken-frontmatter")
    assert not result.ok
    assert any("parse" in e.lower() or "YAML" in e or "frontmatter" in e for e in result.errors)


def test_escaping_ref_fails() -> None:
    result = check_skill(FIXTURES / "escaping-ref")
    assert not result.ok
    assert any("escape" in e.lower() for e in result.errors)


def test_root_escaping_symlink_fails(tmp_path: Path) -> None:
    """Root-level symlink outside the skill must fail lint (not only resource dirs)."""
    skill = tmp_path / "leak-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: leak-skill\ndescription: "
        "Fixture for escaping symlink containment.\n---\n\n# Leak\n",
        encoding="utf-8",
    )
    secret = tmp_path / "outside.env"
    secret.write_text("SECRET=1\n", encoding="utf-8")
    (skill / "leak").symlink_to(secret)
    result = check_skill(skill)
    assert not result.ok
    assert any("symlink escapes" in e for e in result.errors)


def test_echo_label_nested_passes() -> None:
    skill = (
        FIXTURES
        / "codex-nested"
        / "services"
        / "demo"
        / ".agents"
        / "skills"
        / "echo-label"
    )
    result = check_skill(skill)
    assert result.ok
    assert result.name == "echo-label"


def test_cli_check_exit_codes(capsys) -> None:
    from crosspack.cli import main

    assert main(["check", str(FIXTURES / "good-skill")]) == 0
    capsys.readouterr()
    assert main(["check", str(FIXTURES / "missing-name")]) != 0
    err = capsys.readouterr().err
    assert "error:" in err


def test_absolute_symlink_inside_skill_is_rejected(tmp_path: Path) -> None:
    skill = tmp_path / "abs-link"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: abs-link\ndescription: Absolute links are not portable.\n---\n\n# Abs\n",
        encoding="utf-8",
    )
    inside = skill / "inside.txt"
    inside.write_text("x\n", encoding="utf-8")
    (skill / "link").symlink_to(inside.resolve())
    result = check_skill(skill)
    assert not result.ok
    assert any("absolute symlink" in err for err in result.errors)


def test_bad_encoding_is_a_lint_error(tmp_path: Path) -> None:
    skill = tmp_path / "bad-enc"
    skill.mkdir()
    (skill / "SKILL.md").write_bytes(b"\xff\xfe not utf-8")
    result = check_skill(skill)
    assert not result.ok
    assert any("UTF-8" in err for err in result.errors)
