"""Capture LAN neighbor tables without packet capture."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Overridable in tests. Production reads the kernel ARP table.
ARP_PATH = Path("/proc/net/arp")

_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_MAC_RE = re.compile(r"^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$")
_DEV_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,32}$")
_STATE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


@dataclass(frozen=True)
class Neighbor:
    ip: str
    mac: str | None
    dev: str | None
    state: str | None = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _strip_controls(value: str) -> str:
    return _CTRL.sub("", value).strip()


def _clean_ip(raw: str) -> str | None:
    text = _strip_controls(raw)
    if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", text):
        if all(0 <= int(part) <= 255 for part in text.split(".")):
            return text
        return None
    if ":" in text and re.fullmatch(r"[0-9A-Fa-f:.]{2,64}", text):
        return text
    return None


def _clean_mac(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = _strip_controls(raw).lower()
    if text in {"", "00:00:00:00:00:00"}:
        return None
    if _MAC_RE.fullmatch(text):
        return text
    return None


def _clean_dev(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = _strip_controls(raw)
    if _DEV_RE.fullmatch(text):
        return text
    return None


def _clean_state(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = _strip_controls(raw)
    if _STATE_RE.fullmatch(text):
        return text
    return None


def parse_ip_neigh(text: str) -> list[Neighbor]:
    """Parse `ip neigh show` output.

    Control characters are stripped from ip, mac, dev, and state. A field
    that is not a plausible token after that is dropped (the whole row is
    dropped when the IP is not).
    """
    rows: list[Neighbor] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        ip = _clean_ip(parts[0])
        if ip is None:
            continue
        mac = None
        dev = None
        state = _clean_state(parts[-1] if parts else None)
        if "dev" in parts:
            i = parts.index("dev")
            if i + 1 < len(parts):
                dev = _clean_dev(parts[i + 1])
        if "lladdr" in parts:
            i = parts.index("lladdr")
            if i + 1 < len(parts):
                mac = _clean_mac(parts[i + 1])
        rows.append(Neighbor(ip=ip, mac=mac, dev=dev, state=state))
    return rows


def parse_proc_net_arp(text: str) -> list[Neighbor]:
    """Parse /proc/net/arp (fallback)."""
    rows: list[Neighbor] = []
    lines = text.splitlines()
    if not lines:
        return rows
    for line in lines[1:]:
        parts = line.split()
        if len(parts) < 6:
            continue
        ip_raw, _hwtype, flags, mac, _mask, dev = parts[:6]
        ip = _clean_ip(ip_raw)
        if ip is None:
            continue
        rows.append(
            Neighbor(
                ip=ip,
                mac=_clean_mac(mac),
                dev=_clean_dev(dev),
                state=_clean_state(flags),
            )
        )
    return rows


class CaptureError(RuntimeError):
    """Neighbor table could not be read (tools failed — not a quiet LAN)."""


def capture_neighbors() -> list[Neighbor]:
    """Prefer `ip neigh show`; fall back to /proc/net/arp.

    A successful read may return an empty list (quiet LAN). If both `ip neigh`
    and `/proc/net/arp` are unavailable or fail, raises CaptureError so callers
    do not journal a false blank baseline.

    Root is not required when the calling user can read the local neighbor
    table (common on Linux for the host's own interfaces). CAP_NET_ADMIN /
    root may be needed only when the kernel or network namespace hides neigh
    entries from unprivileged readers — see README and docs/ARCHITECTURE.md.
    """
    ip_err: str | None = None
    try:
        proc = subprocess.run(
            ["ip", "neigh", "show"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            # Empty stdout is a valid quiet table — do not fall through.
            return parse_ip_neigh(proc.stdout)
        ip_err = f"ip neigh exited {proc.returncode}"
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        ip_err = str(exc)

    if ARP_PATH.is_file():
        detail = ip_err or "ip neigh unavailable"
        print(
            f"warning: ip neigh failed ({detail}); using /proc/net/arp",
            file=sys.stderr,
        )
        return parse_proc_net_arp(
            ARP_PATH.read_text(encoding="utf-8", errors="replace")
        )
    detail = ip_err or "ip neigh unavailable"
    raise CaptureError(
        f"neighbor capture failed ({detail}); /proc/net/arp missing"
    )


def build_snapshot(
    neighbors: list[Neighbor] | None = None,
    *,
    captured_at: str | None = None,
) -> dict[str, Any]:
    neigh = neighbors if neighbors is not None else capture_neighbors()
    return {
        "schema": "lanledger.snapshot.v1",
        "captured_at": captured_at or _utc_now(),
        "neighbors": [asdict(n) for n in neigh],
    }


def default_snapshot_path(
    *,
    when: datetime | None = None,
    directory: Path | None = None,
) -> Path:
    """Second-resolution name. ``write_snapshot(..., unique=True)`` adds a counter.

    The base name is still ``%Y%m%dT%H%M%SZ``. Callers that pass ``unique``
    publish with ``os.link``, so a second capture in the same second gets
    ``<stamp>-1.json`` instead of clobbering the first file.
    """
    when = when or datetime.now(timezone.utc)
    stamp = when.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = directory or (Path.home() / ".lanledger" / "snapshots")
    return directory / f"{stamp}.json"


def _publish_unique(tmp_name: str, path: Path) -> Path:
    """Place ``tmp_name`` at ``path`` or ``path`` with a numeric suffix.

    ``os.link`` fails with ``FileExistsError`` when the name is taken, so
    two captures in the same second do not clobber each other.
    """
    import os

    for n in range(0, 10000):
        candidate = path if n == 0 else path.with_name(f"{path.stem}-{n}{path.suffix}")
        try:
            os.link(tmp_name, candidate)
        except FileExistsError:
            continue
        os.unlink(tmp_name)
        return candidate
    raise OSError(f"could not allocate a unique snapshot name near {path}")


def write_snapshot(
    path: Path,
    snapshot: dict[str, Any] | None = None,
    *,
    unique: bool = False,
) -> Path:
    """Write snapshot via temp file + fsync.

    ``unique=False`` (explicit ``--out``) replaces that path.
    ``unique=True`` (default stamp names) uses ``os.link`` and a counter
    so a second file in the same second is kept.
    """
    import os
    import tempfile

    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = snapshot if snapshot is not None else build_snapshot()
    payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        if unique:
            published = _publish_unique(tmp_name, path)
        else:
            os.replace(tmp_name, path)
            published = path
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return published.resolve()


def load_snapshot(path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("snapshot must be a JSON object")
    if data.get("schema") != "lanledger.snapshot.v1":
        raise ValueError(f"unsupported snapshot schema: {data.get('schema')!r}")
    if "neighbors" not in data or not isinstance(data["neighbors"], list):
        raise ValueError("snapshot missing neighbors list")
    return data


def parse_since(value: str, *, now: datetime | None = None) -> datetime:
    """Parse ISO timestamp or simple durations like 24h, 7d, 30m, 90s."""
    now = now or datetime.now(timezone.utc)
    raw = value.strip()
    if len(raw) >= 2 and raw[-1] in "hdms" and raw[:-1].isdigit():
        n = int(raw[:-1])
        unit = raw[-1]
        seconds = {"s": n, "m": n * 60, "h": n * 3600, "d": n * 86400}[unit]
        try:
            return now - timedelta(seconds=seconds)
        except OverflowError as exc:
            raise ValueError(f"invalid --since value: {value!r}") from exc
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid --since value: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
