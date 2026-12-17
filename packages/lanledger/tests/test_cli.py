from __future__ import annotations

import json
from pathlib import Path

import pytest

from lanledger.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_commit_and_what_changed(tmp_path: Path, capsys) -> None:
    journal = tmp_path / "j.jsonl"
    rc = main(
        [
            "commit",
            "--prev",
            str(FIXTURES / "snap_a.json"),
            "--next",
            str(FIXTURES / "snap_b.json"),
            "--journal",
            str(journal),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "appended" in out
    assert journal.is_file()

    rc = main(
        [
            "what-changed",
            "--since",
            "365d",
            "--journal",
            str(journal),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, list)
    assert payload


def test_cli_snapshot_writes_file(tmp_path: Path, monkeypatch, capsys) -> None:
    from lanledger import snapshot as snap_mod

    monkeypatch.setattr(
        snap_mod,
        "capture_neighbors",
        lambda: snap_mod.parse_ip_neigh(
            "192.168.1.1 dev eth0 lladdr aa:bb:cc:dd:ee:ff REACHABLE\n"
        ),
    )
    out = tmp_path / "snap.json"
    rc = main(["snapshot", "--out", str(out)])
    assert rc == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema"] == "lanledger.snapshot.v1"
    assert data["neighbors"][0]["ip"] == "192.168.1.1"


def test_cli_verify_and_rejects_duplicate_commit(tmp_path: Path, capsys) -> None:
    journal = tmp_path / "j.jsonl"
    rc = main(
        [
            "commit",
            "--prev",
            str(FIXTURES / "snap_a.json"),
            "--next",
            str(FIXTURES / "snap_b.json"),
            "--journal",
            str(journal),
        ]
    )
    assert rc == 0
    capsys.readouterr()
    rc = main(["verify", "--journal", str(journal)])
    assert rc == 0
    assert "chain intact" in capsys.readouterr().out
    rc = main(
        [
            "commit",
            "--prev",
            str(FIXTURES / "snap_a.json"),
            "--next",
            str(FIXTURES / "snap_b.json"),
            "--journal",
            str(journal),
        ]
    )
    assert rc == 1
    assert "already recorded" in capsys.readouterr().err


def test_verify_missing_journal_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "no-such.jsonl"
    rc = main(["verify", "--journal", str(missing)])
    captured = capsys.readouterr()
    assert rc != 0
    assert "journal does not exist" in captured.err
    assert "chain intact" not in captured.out


def test_verify_help_states_truncation_limit(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["verify", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert (
        "detects in-place edits and torn writes; "
        "does NOT detect tail truncation or file deletion."
    ) in help_text


def test_cli_snapshot_fails_when_capture_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    from lanledger import snapshot as snap_mod
    from lanledger.cli import main

    def boom():
        raise snap_mod.CaptureError("neighbor capture failed (simulated)")

    monkeypatch.setattr(snap_mod, "capture_neighbors", boom)
    out = tmp_path / "snap.json"
    rc = main(["snapshot", "--out", str(out)])
    assert rc == 1
    assert not out.exists()
    assert "error:" in capsys.readouterr().err
