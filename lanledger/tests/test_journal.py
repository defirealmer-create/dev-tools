"""Journal chain, torn tail, idempotency, and the snapshot guards around it."""

from __future__ import annotations

import json
import os
import stat
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from lanledger.journal import (
    append_events,
    commit_snapshots,
    iter_events,
    verify_journal,
)
from lanledger.snapshot import (
    load_snapshot,
    parse_ip_neigh,
    parse_since,
    write_snapshot,
    default_snapshot_path,
)
from lanledger.diff import diff_snapshots

FIXTURES = Path(__file__).parent / "fixtures"


def _event(ip: str) -> dict:
    return {
        "type": "appeared",
        "at": "2026-12-06T22:00:00+00:00",
        "ip": ip,
        "mac": "aa:bb:cc:dd:ee:10",
        "dev": "eth0",
        "state": "REACHABLE",
    }


def test_append_fsyncs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import lanledger.journal as journal_mod

    calls: list[int] = []
    real = os.fsync

    def spy(fd: int) -> None:
        calls.append(fd)
        real(fd)

    monkeypatch.setattr(journal_mod.os, "fsync", spy)
    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    assert calls
    assert verify_journal(journal) == []


def test_concurrent_appends_keep_a_single_chain(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    barrier = threading.Barrier(8)

    def worker(n: int) -> None:
        barrier.wait()
        append_events(journal, [_event(f"10.0.0.{n}")])

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert verify_journal(journal) == []
    seqs = [ev["seq"] for ev in iter_events(journal)]
    assert seqs == list(range(1, 9))


def test_torn_tail_is_quarantined_not_raised(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    with journal.open("a", encoding="utf-8") as fh:
        fh.write('{"seq":2,"partial"')
    events = list(iter_events(journal))
    assert len(events) == 1
    assert events[0]["ip"] == "10.0.0.1"
    quarantine = Path(str(journal) + ".quarantine")
    assert "partial" in quarantine.read_text(encoding="utf-8")
    assert "partial" not in journal.read_text(encoding="utf-8")
    assert verify_journal(journal) == []


def test_readonly_journal_can_be_read_and_verified(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    before = journal.read_bytes()
    journal.chmod(0o444)
    try:
        events = list(iter_events(journal))
        assert len(events) == 1
        assert events[0]["ip"] == "10.0.0.1"
        assert verify_journal(journal) == []
        assert journal.read_bytes() == before
        assert not Path(str(journal) + ".quarantine").exists()
    finally:
        journal.chmod(0o644)


def test_owned_mode_444_is_tightened_and_torn_tail_quarantined(tmp_path: Path) -> None:
    """A mode-444 file we own is tightened to 0600, so the torn tail can be moved."""
    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    with journal.open("ab") as fh:
        fh.write(b'{"seq":2,"partial"')
    journal.chmod(0o444)
    events = list(iter_events(journal))
    assert len(events) == 1
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600
    assert "partial" not in journal.read_text(encoding="utf-8")
    assert "partial" in Path(str(journal) + ".quarantine").read_text(encoding="utf-8")


def test_chmod_failure_still_reads_a_mode_444_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lanledger.journal as journal_mod

    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    with journal.open("ab") as fh:
        fh.write(b'{"seq":2,"partial"')
    before = journal.read_bytes()
    journal.chmod(0o444)

    def refuse(*_args, **_kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(journal_mod.os, "chmod", refuse)
    events = list(iter_events(journal))
    assert len(events) == 1
    assert journal.read_bytes() == before
    assert not Path(str(journal) + ".quarantine").exists()


def test_journal_is_created_owner_only(tmp_path: Path) -> None:
    journal = tmp_path / "ledger" / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600
    assert stat.S_IMODE(journal.parent.stat().st_mode) == 0o700


def test_default_ledger_dir_is_tightened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lanledger.journal as journal_mod

    home = tmp_path / "home"
    ledger = home / ".lanledger"
    ledger.mkdir(parents=True)
    ledger.chmod(0o755)
    monkeypatch.setattr(journal_mod.Path, "home", lambda: home)
    journal = ledger / "journal.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600
    assert stat.S_IMODE(ledger.stat().st_mode) == 0o700


def test_user_supplied_parent_keeps_its_mode(tmp_path: Path) -> None:
    """A journal file is owner-only. Its existing parent is not retightened."""
    journal = tmp_path / "j.jsonl"
    journal.parent.chmod(0o755)
    append_events(journal, [_event("10.0.0.1")])
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600
    assert stat.S_IMODE(journal.parent.stat().st_mode) == 0o755
    journal.chmod(0o644)
    list(iter_events(journal))
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600
    assert stat.S_IMODE(journal.parent.stat().st_mode) == 0o755


def test_tail_truncation_still_verifies_and_is_documented(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    append_events(
        journal,
        [_event("10.0.0.1"), _event("10.0.0.2"), _event("10.0.0.3"), _event("10.0.0.4")],
    )
    lines = journal.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4
    journal.write_text("\n".join(lines[:3]) + "\n", encoding="utf-8")
    assert verify_journal(journal) == []
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    assert (
        "detects in-place edits and torn writes; "
        "does NOT detect tail truncation or file deletion."
    ) in readme


def test_corrupt_middle_line_still_raises(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    journal.write_text('{"a": 1}\nNOTJSON\n{"b": 2}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt journal line 2"):
        list(iter_events(journal))


def test_tamper_breaks_verify(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    append_events(journal, [_event("10.0.0.1")])
    lines = journal.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[0])
    obj["ip"] = "1.2.3.4"
    lines[0] = json.dumps(obj)
    journal.write_text("\n".join(lines) + "\n", encoding="utf-8")
    errors = verify_journal(journal)
    assert errors
    assert any("hash" in err for err in errors)


def test_commit_is_idempotent_and_rejects_same_path(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    prev = FIXTURES / "snap_a.json"
    nxt = FIXTURES / "snap_b.json"
    first = commit_snapshots(prev, nxt, journal=journal)
    assert first
    assert verify_journal(journal) == []
    with pytest.raises(ValueError, match="already recorded"):
        commit_snapshots(prev, nxt, journal=journal)
    # The refused commit must not add another copy of the events.
    assert list(iter_events(journal))
    with pytest.raises(ValueError, match="different files"):
        commit_snapshots(prev, prev, journal=journal)


def test_identical_bytes_at_two_paths_commit_once(tmp_path: Path) -> None:
    journal = tmp_path / "j.jsonl"
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    raw = (FIXTURES / "snap_a.json").read_bytes()
    a.write_bytes(raw)
    b.write_bytes(raw)
    assert commit_snapshots(a, b, journal=journal) == []
    with pytest.raises(ValueError, match="already recorded"):
        commit_snapshots(a, b, journal=journal)


def test_bad_captured_at_rejected() -> None:
    prev = json.loads((FIXTURES / "snap_a.json").read_text(encoding="utf-8"))
    nxt = json.loads((FIXTURES / "snap_b.json").read_text(encoding="utf-8"))
    nxt["captured_at"] = "not-a-date"
    with pytest.raises(ValueError, match="ISO-8601"):
        diff_snapshots(prev, nxt)


def test_since_overflow_is_valueerror() -> None:
    with pytest.raises(ValueError, match="invalid --since"):
        parse_since("99999999999999999d")


def test_non_dict_snapshot_is_valueerror(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("[1, 2, 3]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        load_snapshot(path)


def test_control_chars_do_not_survive_parse() -> None:
    text = "192.168.1.9\x00 dev eth0\x1b lladdr aa:bb:cc:dd:ee:ff\x07 REACHABLE\n"
    rows = parse_ip_neigh(text)
    assert len(rows) == 1
    assert rows[0].ip == "192.168.1.9"
    assert rows[0].mac == "aa:bb:cc:dd:ee:ff"
    assert rows[0].dev == "eth0"
    assert "\x00" not in rows[0].ip
    assert "\x1b" not in (rows[0].dev or "")
    garbage = "192.168.1.1\x1b[31m dev eth0 lladdr aa:bb:cc:dd:ee:ff REACHABLE\n"
    assert parse_ip_neigh(garbage) == []


def test_same_second_snapshots_do_not_clobber(tmp_path: Path) -> None:
    when = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)
    base = default_snapshot_path(when=when, directory=tmp_path)
    snap = {
        "schema": "lanledger.snapshot.v1",
        "captured_at": "2026-12-07T12:00:00+00:00",
        "neighbors": [],
    }
    first = write_snapshot(base, snap, unique=True)
    second = write_snapshot(base, snap, unique=True)
    assert first != second
    assert first.is_file() and second.is_file()
    assert json.loads(first.read_text(encoding="utf-8"))["schema"]
    assert json.loads(second.read_text(encoding="utf-8"))["schema"]


def test_arp_fallback_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lanledger import snapshot as snap_mod

    arp = tmp_path / "arp"
    arp.write_text(
        "IP address HW type Flags HW address Mask Device\n"
        "192.168.1.1 0x1 0x2 aa:bb:cc:dd:ee:ff * eth0\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(snap_mod, "ARP_PATH", arp)

    class _Proc:
        returncode = 1
        stdout = ""
        stderr = "fail"

    monkeypatch.setattr(snap_mod.subprocess, "run", lambda *a, **k: _Proc())
    rows = snap_mod.capture_neighbors()
    assert rows and rows[0].ip == "192.168.1.1"
    err = capsys.readouterr().err
    assert "warning:" in err
    assert "ip neigh failed" in err
