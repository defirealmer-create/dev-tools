#!/usr/bin/env bash
# Day-one demo: fixture snapshots → commit → what-changed (no live network).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:$PYTHONPATH}"

FIXTURES="${ROOT}/tests/fixtures"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
JOURNAL="${TMP}/journal.jsonl"

python3 -m lanledger.cli commit \
  --prev "${FIXTURES}/snap_a.json" \
  --next "${FIXTURES}/snap_b.json" \
  --journal "${JOURNAL}"

echo
echo "=== what-changed (since 2026-12-06) ==="
python3 -m lanledger.cli what-changed \
  --since "2026-12-06T00:00:00+00:00" \
  --journal "${JOURNAL}"
