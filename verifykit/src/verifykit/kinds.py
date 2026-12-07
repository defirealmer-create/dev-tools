"""Scaffold kind definitions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    name: str
    description: str
    skill_md: str
    verify_filename: str
    verify_body: str
    extra_files: dict[str, str]


KINDS: dict[str, Kind] = {}


def _reg(kind: Kind) -> None:
    KINDS[kind.name] = kind


_reg(
    Kind(
        name="file-exists",
        description="Assert required paths exist under the skill root",
        skill_md="""---
name: file-exists
description: >
  Exit nonzero unless listed paths exist. Use after an agent edit that must
  leave specific files behind. Paper only — investigate, not buy.
---

# Verify: file exists

Run `scripts/verify.py`. Exit 0 only if every required path is a non-empty file.
A directory at that path does not count.

Default required paths: `SKILL.md`, `scripts/verify.py`, `expected/marker.txt`.
Edit `REQUIRED` in the script for your artifact list.
""",
        verify_filename="verify.py",
        verify_body='''#!/usr/bin/env python3
"""file-exists verify — required paths must be non-empty files."""
from __future__ import annotations
import os
import sys
from pathlib import Path

REQUIRED = (
    "SKILL.md",
    "scripts/verify.py",
    "expected/marker.txt",
)

def main() -> int:
    skill_dir = Path(
        os.environ.get("VERIFYKIT_SKILL_DIR", Path(__file__).resolve().parents[1])
    ).resolve()
    missing = []
    empty = []
    escaped = []
    for rel in REQUIRED:
        candidate = (skill_dir / rel)
        try:
            resolved = candidate.resolve()
            resolved.relative_to(skill_dir)
        except ValueError:
            escaped.append(rel)
            continue
        # A directory (mkdir marker.txt) is not a marker file.
        if not candidate.is_file():
            missing.append(rel)
            continue
        if candidate.stat().st_size == 0:
            empty.append(rel)
    if escaped:
        print("FAIL: paths escape skill root:", file=sys.stderr)
        for rel in escaped:
            print(f"  - {rel}", file=sys.stderr)
        return 1
    if missing or empty:
        print("FAIL: required paths must be non-empty files:", file=sys.stderr)
        for rel in missing:
            print(f"  - missing or not a file: {rel}", file=sys.stderr)
        for rel in empty:
            print(f"  - empty file: {rel}", file=sys.stderr)
        return 1
    print(f"PASS: {len(REQUIRED)} required paths present")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
''',
        extra_files={"expected/marker.txt": "verifykit-file-exists-marker\n"},
    )
)

_reg(
    Kind(
        name="cli-assert",
        description="Assert a command exits 0 and stdout matches a needle",
        skill_md="""---
name: cli-assert
description: >
  Run a command and exit nonzero unless the exit code is 0 and an expected token
  appears in stdout. Paper only — investigate, not buy.
---

# Verify: CLI assert

`scripts/verify.sh` runs a known command and asserts exit code + stdout.
Edit the script to point at your real command under test.
""",
        verify_filename="verify.sh",
        verify_body='''#!/usr/bin/env bash
# cli-assert verify — exit code plus a stdout needle.
set -euo pipefail

EXPECTED="VERIFYKIT_CLI_OK"
CMD=(python3 -c 'print("VERIFYKIT_CLI_OK")')

set +e
OUT="$("${CMD[@]}" 2>&1)"
STATUS=$?
set -e

if [[ "$STATUS" -ne 0 ]]; then
  echo "FAIL: command exited $STATUS" >&2
  echo "$OUT" >&2
  exit 1
fi

if [[ "$OUT" != *"$EXPECTED"* ]]; then
  echo "FAIL: stdout missing expected token: $EXPECTED" >&2
  echo "stdout was:" >&2
  echo "$OUT" >&2
  exit 1
fi

echo "PASS: cli-assert saw $EXPECTED"
exit 0
''',
        extra_files={},
    )
)

_reg(
    Kind(
        name="web-smoke",
        description="Assert a local HTML fixture still contains markers (no network)",
        skill_md="""---
name: web-smoke
description: >
  Exit nonzero unless a local HTML fixture still contains expected markers.
  Fixture-based — no browser cloud, no network. Paper only — investigate, not buy.
---

# Verify: web smoke

Checks `fixtures/smoke.html` for fixed markers via `scripts/verify.py`.
""",
        verify_filename="verify.py",
        verify_body='''#!/usr/bin/env python3
"""web-smoke verify — local HTML fixture markers. No network."""
from __future__ import annotations
import os
import sys
from pathlib import Path

REQUIRED_MARKERS = (
    'data-verifykit="web-smoke"',
    "<title>Verifykit Smoke</title>",
)

def main() -> int:
    skill_dir = Path(
        os.environ.get("VERIFYKIT_SKILL_DIR", Path(__file__).resolve().parents[1])
    )
    fixture = skill_dir / "fixtures" / "smoke.html"
    if not fixture.is_file():
        print(f"FAIL: missing fixture {fixture}", file=sys.stderr)
        return 1
    text = fixture.read_text(encoding="utf-8")
    missing = [m for m in REQUIRED_MARKERS if m not in text]
    if missing:
        print("FAIL: fixture missing markers:", file=sys.stderr)
        for m in missing:
            print(f"  - {m}", file=sys.stderr)
        return 1
    print("PASS: web-smoke fixture markers present")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
''',
        extra_files={
            "fixtures/smoke.html": (
                "<!DOCTYPE html>\n"
                '<html lang="en">\n'
                "<head>\n"
                '  <meta charset="utf-8"/>\n'
                "  <title>Verifykit Smoke</title>\n"
                "</head>\n"
                '<body data-verifykit="web-smoke">\n'
                "  <h1>Verifykit local smoke fixture</h1>\n"
                "  <p>No network. Paper only — investigate, not buy.</p>\n"
                "</body>\n"
                "</html>\n"
            )
        },
    )
)


def list_kinds() -> list[Kind]:
    return [KINDS[k] for k in sorted(KINDS)]
