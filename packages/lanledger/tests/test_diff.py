from __future__ import annotations

import json
from pathlib import Path

import pytest

from lanledger.diff import diff_snapshots
from lanledger.journal import commit_snapshots, what_changed
from lanledger.snapshot import parse_ip_neigh, parse_proc_net_arp, parse_since

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_parse_ip_neigh_basic() -> None:
    text = (FIXTURES / "ip_neigh_sample.txt").read_text(encoding="utf-8")
    rows = parse_ip_neigh(text)
    assert rows[0].mac == "aa:bb:cc:dd:ee:01"
    assert rows[0].dev == "eth0"
    assert rows[1].mac is None
    assert rows[1].state == "FAILED"


def test_parse_proc_net_arp() -> None:
    text = (FIXTURES / "proc_net_arp_sample.txt").read_text(encoding="utf-8")
    rows = parse_proc_net_arp(text)
    assert rows[0].mac == "aa:bb:cc:dd:ee:01"
    assert rows[1].mac is None


def test_diff_all_event_types() -> None:
    events = diff_snapshots(_load("snap_a.json"), _load("snap_b.json"))
    by_type: dict[str, list] = {}
    for ev in events:
        by_type.setdefault(ev["type"], []).append(ev)

    assert "appeared" in by_type
    assert any(e["ip"] == "192.168.1.60" for e in by_type["appeared"])

    assert "disappeared" in by_type
    assert any(e.get("mac") == "aa:bb:cc:dd:ee:04" for e in by_type["disappeared"])

    assert "ip_moved" in by_type
    moved = by_type["ip_moved"][0]
    assert moved["mac"] == "aa:bb:cc:dd:ee:02"
    assert moved["ip"] == "192.168.1.21"
    assert moved["prev_ip"] == "192.168.1.20"

    assert "mac_changed" in by_type
    swapped = by_type["mac_changed"][0]
    assert swapped["ip"] == "192.168.1.30"
    assert swapped["mac"] == "aa:bb:cc:dd:ee:99"
    assert swapped["prev_mac"] == "aa:bb:cc:dd:ee:03"

    assert "port_or_dev_changed" in by_type
    port = by_type["port_or_dev_changed"][0]
    assert port["mac"] == "aa:bb:cc:dd:ee:05"
    assert port["dev"] == "br0"
    assert port["prev_dev"] == "eth0"


def test_diff_deterministic_order() -> None:
    a = _load("snap_a.json")
    b = _load("snap_b.json")
    assert diff_snapshots(a, b) == diff_snapshots(a, b)


def test_commit_appends_and_refuses_the_same_pair(tmp_path: Path) -> None:
    journal = tmp_path / "journal.jsonl"
    events = commit_snapshots(
        FIXTURES / "snap_a.json",
        FIXTURES / "snap_b.json",
        journal=journal,
    )
    assert events
    first = journal.read_text(encoding="utf-8")
    # One commit record follows the diff events. The prefix is never rewritten.
    lines = [ln for ln in first.splitlines() if ln.strip()]
    assert len(lines) == len(events) + 1
    assert all(json.loads(line)["schema"] == "lanledger.event.v1" for line in lines)
    with pytest.raises(ValueError, match="already recorded"):
        commit_snapshots(
            FIXTURES / "snap_a.json",
            FIXTURES / "snap_b.json",
            journal=journal,
        )
    assert journal.read_text(encoding="utf-8") == first


def test_what_changed_since_filter(tmp_path: Path) -> None:
    journal = tmp_path / "journal.jsonl"
    commit_snapshots(
        FIXTURES / "snap_a.json",
        FIXTURES / "snap_b.json",
        journal=journal,
    )
    # Events stamped 2026-12-07T08:00:00+00:00
    recent = what_changed(since="2026-12-07T00:00:00+00:00", journal=journal)
    assert recent
    older = what_changed(since="2026-12-08T00:00:00+00:00", journal=journal)
    assert older == []


def test_parse_since_duration() -> None:
    from datetime import datetime, timezone

    now = datetime(2026, 12, 7, tzinfo=timezone.utc)
    assert parse_since("24h", now=now).day == 6
    assert parse_since("30m", now=now).hour == 23
