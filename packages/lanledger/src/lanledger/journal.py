"""JSONL neighbor-change journal with a hash chain.

Each line carries ``seq``, ``prev_hash``, and ``hash`` (SHA-256 of the
canonical line without the ``hash`` field). ``lanledger verify`` walks
that chain. A crash that leaves a partial last line is quarantined and
does not poison later reads. Concurrent appends take an exclusive flock
and fsync before the lock is released.

This detects a torn write and an edit that does not recompute the tail.
It is not an HMAC: someone who can rewrite the file and recompute every
hash can still forge a chain.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from .diff import diff_snapshots
from .snapshot import load_snapshot, parse_since


DEFAULT_JOURNAL = Path.home() / ".lanledger" / "journal.jsonl"
GENESIS = "0" * 64
JOURNAL_MODE = 0o600
JOURNAL_DIR_MODE = 0o700


def default_journal_path() -> Path:
    return DEFAULT_JOURNAL


def _canonical(body: dict[str, Any]) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def _digest(body: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


def _seal(seq: int, prev_hash: str, event: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "schema": "lanledger.event.v1",
        "seq": seq,
        "prev_hash": prev_hash,
    }
    for key, value in event.items():
        if key in {"schema", "seq", "prev_hash", "hash"}:
            continue
        body[key] = value
    body["hash"] = _digest(body)
    return body


def _split_torn_tail(text: str) -> tuple[str, str]:
    """Return (complete text ending in newline, unparseable tail fragment).

    A last line with no trailing newline that still parses as JSON is
    treated as complete. An unparseable fragment is the torn tail.
    """
    if text == "":
        return "", ""
    if text.endswith("\n"):
        return text, ""
    head, sep, tail = text.rpartition("\n")
    if sep:
        try:
            parsed = json.loads(tail)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            return head + "\n" + tail + "\n", ""
        return (head + "\n") if head else "", tail
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        return text + "\n", ""
    return "", text


def _is_default_ledger_dir(path: Path) -> bool:
    try:
        return path.expanduser().resolve() == (Path.home() / ".lanledger").resolve()
    except OSError:
        return False


def _created_ancestors(path: Path) -> list[Path]:
    """Directories that do not exist yet, nearest last."""
    missing: list[Path] = []
    cursor = path
    while not cursor.exists():
        missing.append(cursor)
        if cursor.parent == cursor:
            break
        cursor = cursor.parent
    missing.reverse()
    return missing


def _chmod_dir(path: Path) -> None:
    try:
        if path.is_dir() and not path.is_symlink():
            os.chmod(path, JOURNAL_DIR_MODE)
    except OSError:
        pass


def _tighten_journal(journal: Path, *, created_dirs: list[Path] | None = None) -> None:
    """Owner-only journal file. Directory mode is not a side effect.

    0700 applies to directories this call created, and to the default
    ``~/.lanledger`` location. A directory the caller already had, including
    the working directory or ``/tmp``, keeps the mode they set. The journal
    file itself is 0600. ``chmod`` is best-effort.
    """
    for path in created_dirs or []:
        _chmod_dir(path)
    if _is_default_ledger_dir(journal.parent):
        _chmod_dir(journal.parent)
    try:
        if journal.exists() or journal.is_symlink():
            os.chmod(journal, JOURNAL_MODE)
    except OSError:
        pass


def _quarantine(journal: Path, fragment: str) -> None:
    path = Path(str(journal) + ".quarantine")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(fragment)
        if not fragment.endswith("\n"):
            fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())


def _parse_complete_lines(text: str, journal: Path) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"corrupt journal line {line_no} in {journal}: {exc}"
            ) from exc
        if not isinstance(raw, dict):
            raise ValueError(
                f"corrupt journal line {line_no} in {journal}: not an object"
            )
        parsed.append(raw)
    return parsed


def _tip(parsed: list[dict[str, Any]]) -> tuple[int, str]:
    if not parsed:
        return 0, GENESIS
    last = parsed[-1]
    seq = last.get("seq")
    prev = last.get("hash")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        seq = len(parsed)
    if not isinstance(prev, str) or len(prev) != 64:
        prev = GENESIS
    return seq, prev


def _locked_read(fh, journal: Path) -> tuple[str, list[dict[str, Any]]]:
    """Under the caller's flock: quarantine a torn tail and return records."""
    fh.seek(0)
    text = fh.read()
    complete, torn = _split_torn_tail(text)
    if torn:
        _quarantine(journal, torn)
        fh.seek(0)
        fh.truncate()
        fh.write(complete)
        fh.flush()
        os.fsync(fh.fileno())
        text = complete
    elif complete != text:
        # Parsed tail was missing its newline. Normalize so the next
        # append cannot glue a new line onto it.
        fh.seek(0)
        fh.truncate()
        fh.write(complete)
        fh.flush()
        os.fsync(fh.fileno())
        text = complete
    return text, _parse_complete_lines(text, journal)


def append_events(
    journal: Path,
    events: Iterable[dict[str, Any]],
    *,
    guard: Callable[[list[dict[str, Any]]], None] | None = None,
) -> int:
    """Append sealed events under an exclusive flock. fsync before unlock.

    ``guard`` runs inside the lock, after the torn tail is quarantined
    and before any new line is written. Commit idempotency uses it so
    two writers cannot both pass a check-then-append race.
    """
    pending = list(events)
    journal = journal.expanduser().resolve()
    created = _created_ancestors(journal.parent)
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.touch(exist_ok=True)
    _tighten_journal(journal, created_dirs=created)
    with journal.open("r+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            _text, parsed = _locked_read(fh, journal)
            if guard is not None:
                guard(parsed)
            seq, prev_hash = _tip(parsed)
            fh.seek(0, os.SEEK_END)
            n = 0
            for ev in pending:
                seq += 1
                rec = _seal(seq, prev_hash, ev)
                fh.write(_canonical(rec) + "\n")
                prev_hash = str(rec["hash"])
                n += 1
            fh.flush()
            os.fsync(fh.fileno())
            return n
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _pair_guard(
    prev_sha: str, next_sha: str
) -> Callable[[list[dict[str, Any]]], None]:
    def guard(parsed: list[dict[str, Any]]) -> None:
        for ev in parsed:
            if (
                ev.get("type") == "commit"
                and ev.get("prev_sha256") == prev_sha
                and ev.get("next_sha256") == next_sha
            ):
                raise ValueError(
                    "commit already recorded for this prev/next pair"
                )

    return guard


def commit_snapshots(
    prev_path: Path,
    next_path: Path,
    *,
    journal: Path | None = None,
) -> list[dict[str, Any]]:
    """Diff two snapshots and append the events plus a commit record.

    Refuses ``--prev`` and ``--next`` that resolve to the same file, and
    refuses a pair whose bytes were already committed to this journal.
    """
    prev_path = prev_path.expanduser().resolve()
    next_path = next_path.expanduser().resolve()
    if prev_path == next_path:
        raise ValueError("--prev and --next must be different files")
    prev = load_snapshot(prev_path)
    nxt = load_snapshot(next_path)
    events = diff_snapshots(prev, nxt)
    prev_sha = hashlib.sha256(prev_path.read_bytes()).hexdigest()
    next_sha = hashlib.sha256(next_path.read_bytes()).hexdigest()
    marker = {
        "type": "commit",
        "prev_sha256": prev_sha,
        "next_sha256": next_sha,
        "event_count": len(events),
        "at": nxt.get("captured_at"),
    }
    path = journal or default_journal_path()
    append_events(
        path,
        [*events, marker],
        guard=_pair_guard(prev_sha, next_sha),
    )
    return events


def _read_parsed(path: Path) -> list[dict[str, Any]]:
    """Read sealed lines. A read-only journal is not opened for write.

    ``iter_events`` and ``verify`` used to open ``r+`` and take an
    exclusive flock so they could quarantine a torn tail. That made
    ``chmod 444`` fail with ``Errno 13`` on an intact ledger. Writers
    still quarantine under ``LOCK_EX``. A reader that cannot write
    skips a torn fragment in memory and leaves the file untouched.
    """
    _tighten_journal(path)
    if os.access(path, os.W_OK):
        with path.open("r+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                _text, parsed = _locked_read(fh, path)
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return parsed
    with path.open("r", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
        try:
            text = fh.read()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    complete, _torn = _split_torn_tail(text)
    return _parse_complete_lines(complete, path)


def iter_events(journal: Path | None = None) -> Iterator[dict[str, Any]]:
    """Yield journal objects. A torn tail is quarantined, not raised.

    A corrupt line that already ends in a newline is not a torn tail
    and still raises ValueError. A journal the caller cannot write is
    still readable: the torn fragment is skipped and the file is not
    rewritten.
    """
    path = (journal or default_journal_path()).expanduser().resolve()
    if not path.is_file():
        return
        yield  # pragma: no cover
    yield from _read_parsed(path)


def read_events(journal: Path | None = None) -> list[dict[str, Any]]:
    return list(iter_events(journal))


def verify_journal(journal: Path | None = None) -> list[str]:
    """Walk seq + prev_hash + hash. Return a list of problems (empty if intact).

    A missing file is an error. Dropping a valid tail still looks intact:
    this walk detects in-place edits and torn writes, not truncation.
    """
    path = (journal or default_journal_path()).expanduser()
    if not path.is_file():
        return [f"journal does not exist: {path}"]
    try:
        events = read_events(path)
    except (ValueError, OSError) as exc:
        return [str(exc)]
    errors: list[str] = []
    prev_hash = GENESIS
    expect = 1
    for ev in events:
        seq = ev.get("seq")
        got_prev = ev.get("prev_hash")
        got_hash = ev.get("hash")
        body = {k: v for k, v in ev.items() if k != "hash"}
        recomputed = _digest(body)
        where = f"seq {seq!r}"
        if seq != expect:
            errors.append(f"{where}: expected seq {expect}")
        if got_prev != prev_hash:
            errors.append(f"{where}: prev_hash does not match the previous line")
        if got_hash != recomputed:
            errors.append(f"{where}: hash does not match the line contents")
        prev_hash = got_hash if isinstance(got_hash, str) else ""
        expect += 1
    return errors


def what_changed(
    *,
    since: str = "24h",
    journal: Path | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    cutoff = parse_since(since, now=now)
    kept: list[dict[str, Any]] = []
    for ev in iter_events(journal):
        if ev.get("type") == "commit":
            continue
        at = ev.get("at")
        if not at:
            continue
        try:
            dt = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt.astimezone(timezone.utc) >= cutoff:
            kept.append(ev)
    return kept
