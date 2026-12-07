#!/usr/bin/env bash
# Day-one transcript: install, lint a good skill, show paths, dry-run map.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m pip install -e ".[dev]" -q
SKILL="$ROOT/tests/fixtures/good-skill"

echo "== crosspack check =="
set +e
crosspack check "$SKILL"
rc=$?
set -e
echo "exit:$rc"

echo "== crosspack paths =="
crosspack paths "$SKILL"

echo "== crosspack map (dry-run) =="
set +e
crosspack map "$SKILL" --host claude
rc=$?
set -e
echo "exit:$rc"
