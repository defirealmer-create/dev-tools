"""Verifykit tests — no network required."""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path

import pytest

from verifykit.check import check_skill, find_verify_script
from verifykit.cli import main
from verifykit.kinds import list_kinds
from verifykit.scaffold import scaffold


# Each of these used to exit 0. The positive evidence rule must reject the
# whole class, not a two-pattern blacklist of the literal text.
EVASIONS = [
    ("verify.sh", "true\n"),
    ("verify.sh", ":\n"),
    ("verify.sh", "echo ok\n"),
    ("verify.sh", "if false; then exit 1; fi\n"),
    ("verify.sh", "set -e\nexit 0\n"),
    ("verify.py", "import sys\nsys.exit(0)\n"),
    ("verify.py", "assert True\n"),
    ("verify.py", "print(1)\n"),
    # Same class, not the original literals: tautological compare and a dead raise.
    ("verify.py", "assert 1 == 1\n"),
    ("verify.py", "if False:\n    raise SystemExit(1)\n"),
    ("verify.py", "def unused():\n    return 1\nimport sys\nsys.exit(0)\n"),
    ("verify.sh", "unused() { exit 1; }\nexit 0\n"),
]


def test_list_kinds_has_three() -> None:
    names = {k.name for k in list_kinds()}
    assert names == {"file-exists", "cli-assert", "web-smoke"}


def test_scaffold_file_exists_and_check(tmp_path: Path) -> None:
    dest = scaffold("file-exists", tmp_path / "v-file")
    result = check_skill(dest)
    assert result.ok, result.stderr


def test_check_fails_closed_when_marker_removed(tmp_path: Path) -> None:
    dest = scaffold("file-exists", tmp_path / "v-miss")
    (dest / "expected" / "marker.txt").unlink()
    result = check_skill(dest)
    assert not result.ok


def test_check_fails_closed_when_script_missing(tmp_path: Path) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    result = check_skill(bare)
    assert not result.ok
    assert "fail:" in result.stderr.lower()
    assert "fail closed" not in result.stderr.lower()


def test_cli_assert_ok(tmp_path: Path) -> None:
    dest = scaffold("cli-assert", tmp_path / "v-cli")
    assert (dest / "scripts" / "verify.sh").is_file()
    assert find_verify_script(dest).name == "verify.sh"
    assert check_skill(dest).ok


def test_web_smoke_ok(tmp_path: Path) -> None:
    dest = scaffold("web-smoke", tmp_path / "v-web")
    assert (dest / "fixtures" / "smoke.html").is_file()
    assert check_skill(dest).ok


def test_web_smoke_fails_without_marker(tmp_path: Path) -> None:
    dest = scaffold("web-smoke", tmp_path / "v-web2")
    (dest / "fixtures" / "smoke.html").write_text("<html></html>", encoding="utf-8")
    assert not check_skill(dest).ok


def test_record_artifacts(tmp_path: Path) -> None:
    dest = scaffold("cli-assert", tmp_path / "v-rec")
    rec = tmp_path / "rec"
    result = check_skill(dest, record_dir=rec)
    assert result.ok
    assert result.recorded_to == rec.resolve()
    assert (rec / "stdout.txt").is_file()
    assert (rec / "stderr.txt").is_file()
    assert (rec / "exit_code.txt").read_text(encoding="utf-8").strip() == "0"
    assert (rec / "meta.txt").is_file()


def test_record_on_failure(tmp_path: Path) -> None:
    bare = tmp_path / "no-script"
    bare.mkdir()
    rec = tmp_path / "fail-rec"
    result = check_skill(bare, record_dir=rec)
    assert not result.ok
    assert (rec / "exit_code.txt").read_text(encoding="utf-8").strip() == "1"


def test_cli_list_kinds(capsys) -> None:
    assert main(["list-kinds"]) == 0
    out = capsys.readouterr().out
    assert "web-smoke" in out
    assert "cli-assert" in out
    assert "file-exists" in out


def test_cli_scaffold_and_check(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["scaffold", "cli-assert", "--out", str(out)]) == 0
    assert main(["check", str(out)]) == 0


def test_cli_check_fail_closed(tmp_path: Path) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    assert main(["check", str(bare)]) != 0


def test_unknown_kind_rejected() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["scaffold", "nope"])
    assert exc.value.code != 0


def test_scaffold_force_overwrites(tmp_path: Path) -> None:
    dest = tmp_path / "force-me"
    scaffold("file-exists", dest)
    (dest / "stale.txt").write_text("x", encoding="utf-8")
    scaffold("file-exists", dest, force=True)
    assert not (dest / "stale.txt").exists()
    assert check_skill(dest).ok


def test_trivial_script_fail_closed(tmp_path: Path) -> None:
    dest = scaffold("cli-assert", tmp_path / "v-triv")
    script = dest / "scripts" / "verify.sh"
    if not script.is_file():
        script = dest / "scripts" / "verify.py"
    script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    assert not check_skill(dest).ok


def test_empty_script_fail_closed(tmp_path: Path) -> None:
    dest = scaffold("file-exists", tmp_path / "v-empty")
    (dest / "README.md").write_text("x\n", encoding="utf-8")
    script = dest / "scripts" / "verify.py"
    script.write_text("\n", encoding="utf-8")
    assert not check_skill(dest).ok


def _bare_skill(tmp_path: Path, filename: str, body: str) -> Path:
    skill = tmp_path / "skill"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: skill\ndescription: evasion fixture\n---\n\n# x\n",
        encoding="utf-8",
    )
    (skill / "scripts" / filename).write_text(body, encoding="utf-8")
    return skill


@pytest.mark.parametrize("filename,body", EVASIONS)
def test_trivial_evasion_has_no_assertion_evidence(
    tmp_path: Path, filename: str, body: str
) -> None:
    skill = _bare_skill(tmp_path, filename, body)
    result = check_skill(skill)
    assert not result.ok
    assert result.returncode != 0
    assert "assertion evidence" in result.stderr


def test_real_assert_is_evidence(tmp_path: Path) -> None:
    body = "import os\nassert os.environ.get('VERIFYKIT_SKILL_DIR')\n"
    skill = _bare_skill(tmp_path, "verify.py", body)
    result = check_skill(skill)
    assert result.ok, result.stderr


def test_file_exists_rejects_directory_marker(tmp_path: Path) -> None:
    dest = scaffold("file-exists", tmp_path / "v-dir")
    marker = dest / "expected" / "marker.txt"
    marker.unlink()
    marker.mkdir()
    result = check_skill(dest)
    assert not result.ok
    assert result.returncode != 0


def test_file_exists_rejects_empty_marker(tmp_path: Path) -> None:
    dest = scaffold("file-exists", tmp_path / "v-empty-marker")
    (dest / "expected" / "marker.txt").write_text("", encoding="utf-8")
    result = check_skill(dest)
    assert not result.ok


def test_both_scripts_run_and_either_failure_fails(tmp_path: Path) -> None:
    dest = scaffold("cli-assert", tmp_path / "v-both")
    (dest / "scripts" / "verify.py").write_text(
        "import sys\nsys.stderr.write('py-failed\\n')\nsys.exit(3)\n",
        encoding="utf-8",
    )
    result = check_skill(dest)
    assert not result.ok
    assert result.returncode != 0
    assert "py-failed" in result.stderr


def test_timeout_kills_process_group(tmp_path: Path) -> None:
    skill = tmp_path / "v-timeout"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: v-timeout\ndescription: timeout fixture\n---\n\n# x\n",
        encoding="utf-8",
    )
    script = skill / "scripts" / "verify.sh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        "sleep 30 &\n"
        "echo $! > \"$VERIFYKIT_SKILL_DIR/sleeper.pid\"\n"
        "[[ -n \"${VERIFYKIT_SKILL_DIR}\" ]] || exit 1\n"
        "exit 0\n",
        encoding="utf-8",
    )
    started = time.monotonic()
    result = check_skill(skill, timeout=1)
    elapsed = time.monotonic() - started
    assert result.returncode == 124
    assert not result.ok
    assert elapsed < 8
    pid_path = skill / "sleeper.pid"
    assert pid_path.is_file()
    pid = int(pid_path.read_text(encoding="utf-8").strip())
    # The child may be a zombie for a moment after SIGKILL, until init
    # reaps it. A zombie is not running. A live sleep is state S or R.
    deadline = time.monotonic() + 2
    while True:
        if _sleeper_stopped(pid):
            break
        if time.monotonic() >= deadline:
            raise AssertionError(f"background sleep {pid} was still running")
        time.sleep(0.05)


def _sleeper_stopped(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    try:
        stat = stat_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return True
    # comm is inside parentheses and may contain spaces; state follows ") ".
    state = stat.rsplit(")", 1)[-1].split()[0]
    return state == "Z"


def test_force_refuses_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "SKILL.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    with pytest.raises(ValueError, match="current directory"):
        scaffold("file-exists", Path("."), force=True)


def test_force_refuses_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(tmp_path)
    (home / "SKILL.md").write_text("x\n", encoding="utf-8")
    (home / "scripts").mkdir()
    (home / "keep.txt").write_text("stay\n", encoding="utf-8")
    with pytest.raises(ValueError, match="home"):
        scaffold("file-exists", home, force=True)
    assert (home / "keep.txt").read_text(encoding="utf-8") == "stay\n"


def test_force_refuses_parent_of_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    (tmp_path / "SKILL.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "keep.txt").write_text("stay\n", encoding="utf-8")
    with pytest.raises(ValueError, match="parent"):
        scaffold("file-exists", tmp_path, force=True)
    assert (tmp_path / "keep.txt").read_text(encoding="utf-8") == "stay\n"


def test_force_refuses_directory_without_sentinel(tmp_path: Path) -> None:
    dest = tmp_path / "random"
    dest.mkdir()
    (dest / "keep.txt").write_text("stay\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SKILL.md"):
        scaffold("file-exists", dest, force=True)
    assert (dest / "keep.txt").read_text(encoding="utf-8") == "stay\n"


def test_cli_force_dot_no_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    rc = main(["scaffold", "file-exists", "--out", ".", "--force"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "error:" in captured.err
    assert "Traceback" not in captured.err
    assert "Traceback" not in captured.out


def test_cli_symlink_dest_no_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    rc = main(["scaffold", "file-exists", "--out", str(link), "--force"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "error:" in captured.err
    assert "Traceback" not in captured.err


# blocked=True: the heuristic rejects the script and the check fails.
# blocked=False: the script mentions a token the heuristic trusts, then
# exits 0. These are the documented bypasses. Do not delete a row to
# make a README claim look stronger.
HEURISTIC_SURFACE = [
    ("verify.sh", "true\n", True),
    ("verify.sh", ":\n", True),
    ("verify.sh", "echo ok\n", True),
    ("verify.sh", "exit 0\n", True),
    ("verify.py", "pass\n", True),
    ("verify.py", "assert True\n", True),
    ("verify.py", "print('no check')\n", True),
    ("verify.sh", "case x in y) exit 1;; esac\nexit 0\n", False),
    ("verify.sh", "true || exit 1\n", False),
    ("verify.sh", 'echo "assert ok"\n', False),
    ("verify.sh", "exit 0\nexit 1\n", False),
]


@pytest.mark.parametrize("filename,body,blocked", HEURISTIC_SURFACE)
def test_heuristic_surface(tmp_path: Path, filename: str, body: str, blocked: bool) -> None:
    skill = tmp_path / "surface"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: surface\ndescription: heuristic fixture\n---\n\n# x\n",
        encoding="utf-8",
    )
    (skill / "scripts" / filename).write_text(body, encoding="utf-8")
    result = check_skill(skill)
    if blocked:
        assert not result.ok
        assert "assertion evidence" in result.stderr
    else:
        assert result.ok, result.stderr


def test_architecture_heading_matches_the_exit_code_gate() -> None:
    arch = (Path(__file__).parents[1] / "docs" / "ARCHITECTURE.md").read_text(
        encoding="utf-8"
    )
    assert "## Exit-code gate contract" in arch
    assert "Fail-closed contract" not in arch


def test_readme_states_the_heuristic_limit() -> None:
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    lowered = readme.lower()
    assert "fail-closed" not in lowered
    assert "fail closed" not in lowered
    assert "semantic" not in lowered
    assert "actually asserts" not in lowered
    assert "Exit-code gate for verify skills, with a trivial-script heuristic and a 60s process-group timeout." in readme
    for sample in (
        "case x in y) exit 1;; esac",
        "true || exit 1",
        'echo "assert ok"',
        "exit 0",
    ):
        assert sample in readme


def test_signal_death_maps_to_128_plus_n(tmp_path: Path) -> None:
    skill = tmp_path / "v-signal"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: v-signal\ndescription: signal fixture\n---\n\n# x\n",
        encoding="utf-8",
    )
    (skill / "scripts" / "verify.py").write_text(
        "import os, signal\n"
        "assert os.environ.get('VERIFYKIT_SKILL_DIR')\n"
        "os.kill(os.getpid(), signal.SIGTERM)\n",
        encoding="utf-8",
    )
    result = check_skill(skill)
    assert result.returncode == 128 + signal.SIGTERM
    assert not result.ok


def test_record_unwritable_is_an_error_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = scaffold("file-exists", tmp_path / "v-file")
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o555)
    try:
        rc = main(["check", str(dest), "--record", str(blocked / "out")])
        captured = capsys.readouterr()
    finally:
        blocked.chmod(0o755)
    assert rc == 1
    assert "error:" in captured.err
    assert "Traceback" not in captured.err
    assert "Traceback" not in captured.out


def test_cli_description_does_not_promise_pr_color() -> None:
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with pytest.raises(SystemExit) as exc:
        with redirect_stdout(buf):
            main(["--help"])
    assert exc.value.code == 0
    help_text = buf.getvalue()
    assert "stay red" not in help_text
    assert "exit-code gate" in help_text.lower()
