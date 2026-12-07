"""Deterministic diff of two neighbor snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def _norm_mac(mac: Any) -> str | None:
    if mac is None:
        return None
    text = str(mac).strip().lower()
    return text or None


def _stable_id(row: dict[str, Any]) -> str:
    """Prefer MAC as stable id when present, else IP."""
    mac = _norm_mac(row.get("mac"))
    if mac:
        return f"mac:{mac}"
    return f"ip:{row.get('ip') or ''}"


def _row_copy(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "ip": row.get("ip"),
        "mac": _norm_mac(row.get("mac")),
        "dev": row.get("dev"),
        "state": row.get("state"),
    }


def _event(
    etype: str,
    *,
    at: str,
    prev: dict[str, Any] | None = None,
    nxt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    primary = nxt or prev or {}
    ev: dict[str, Any] = {
        "type": etype,
        "at": at,
        "id": _stable_id(primary),
        "ip": primary.get("ip"),
        "mac": _norm_mac(primary.get("mac")),
        "dev": primary.get("dev"),
        "state": primary.get("state"),
    }
    if prev is not None:
        ev["prev"] = _row_copy(prev)
    if nxt is not None:
        ev["next"] = _row_copy(nxt)
    if etype == "ip_moved" and prev is not None:
        ev["prev_ip"] = prev.get("ip")
    if etype == "mac_changed" and prev is not None:
        ev["prev_mac"] = _norm_mac(prev.get("mac"))
    if etype == "port_or_dev_changed" and prev is not None:
        ev["prev_dev"] = prev.get("dev")
    return ev


def _sort_key(ev: dict[str, Any]) -> tuple[str, str, str]:
    order = {
        "disappeared": "0",
        "appeared": "1",
        "ip_moved": "2",
        "mac_changed": "3",
        "port_or_dev_changed": "4",
    }
    return (order.get(ev["type"], "9"), ev.get("id") or "", str(ev.get("ip") or ""))


def _require_captured_at(snap: dict[str, Any], label: str) -> str:
    at = snap.get("captured_at")
    if not isinstance(at, str) or not at.strip():
        raise ValueError(f"{label} snapshot missing captured_at")
    try:
        datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(
            f"{label} snapshot captured_at is not ISO-8601: {at!r}"
        ) from exc
    return at


def diff_snapshots(prev: dict[str, Any], nxt: dict[str, Any]) -> list[dict[str, Any]]:
    """Diff two snapshots into event dicts (journal wraps with schema).

    Matching:
      1. Prefer MAC as stable identity when present on both sides.
      2. Match remaining rows by IP.
      3. Unmatched prev → disappeared; unmatched next → appeared.

    On matched pairs emit ip_moved / mac_changed / port_or_dev_changed as needed.
    """
    if not isinstance(prev, dict) or not isinstance(nxt, dict):
        raise ValueError("snapshots must be JSON objects")
    _require_captured_at(prev, "prev")
    at = _require_captured_at(nxt, "next")
    prev_rows = [r for r in (prev.get("neighbors") or []) if isinstance(r, dict)]
    next_rows = [r for r in (nxt.get("neighbors") or []) if isinstance(r, dict)]

    prev_by_mac: dict[str, dict[str, Any]] = {}
    next_by_mac: dict[str, dict[str, Any]] = {}
    for row in prev_rows:
        mac = _norm_mac(row.get("mac"))
        if mac:
            prev_by_mac[mac] = row
    for row in next_rows:
        mac = _norm_mac(row.get("mac"))
        if mac:
            next_by_mac[mac] = row

    prev_by_ip = {str(r.get("ip")): r for r in prev_rows if r.get("ip")}
    next_by_ip = {str(r.get("ip")): r for r in next_rows if r.get("ip")}

    matched_prev: set[int] = set()
    matched_next: set[int] = set()
    events: list[dict[str, Any]] = []

    # Pass 1 — MAC identity (stable device)
    for mac in sorted(set(prev_by_mac) & set(next_by_mac)):
        old = prev_by_mac[mac]
        new = next_by_mac[mac]
        matched_prev.add(id(old))
        matched_next.add(id(new))
        if old.get("ip") != new.get("ip"):
            events.append(_event("ip_moved", at=at, prev=old, nxt=new))
        if (old.get("dev") or "") != (new.get("dev") or ""):
            events.append(_event("port_or_dev_changed", at=at, prev=old, nxt=new))

    # Pass 2 — IP identity for leftovers (covers MAC swap on same IP)
    for ip in sorted(set(prev_by_ip) & set(next_by_ip)):
        old = prev_by_ip[ip]
        new = next_by_ip[ip]
        if id(old) in matched_prev or id(new) in matched_next:
            continue
        matched_prev.add(id(old))
        matched_next.add(id(new))
        om = _norm_mac(old.get("mac"))
        nm = _norm_mac(new.get("mac"))
        if om != nm and (om is not None or nm is not None):
            events.append(_event("mac_changed", at=at, prev=old, nxt=new))
        if (old.get("dev") or "") != (new.get("dev") or ""):
            events.append(_event("port_or_dev_changed", at=at, prev=old, nxt=new))

    for row in prev_rows:
        if id(row) not in matched_prev:
            events.append(_event("disappeared", at=at, prev=row))

    for row in next_rows:
        if id(row) not in matched_next:
            events.append(_event("appeared", at=at, nxt=row))

    events.sort(key=_sort_key)
    return events
