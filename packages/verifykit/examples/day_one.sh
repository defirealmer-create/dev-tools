#!/usr/bin/env bash
# Day-one transcript: install, list kinds, scaffold, check (pass), nonzero-exit demo.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m pip install -e ".[dev]" -q
VK=(python3 -m verifykit.cli)

WORK="$(mktemp -d "${TMPDIR:-/tmp}/verifykit-dayone.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

echo "== verifykit list-kinds =="
"${VK[@]}" list-kinds

for KIND in web-smoke cli-assert file-exists; do
  echo "== scaffold $KIND =="
  "${VK[@]}" scaffold "$KIND" --out "$WORK/$KIND"
  echo "== check $KIND (expect pass) =="
  "${VK[@]}" check "$WORK/$KIND"
  echo "exit:$?"
done

echo "== check --record =="
RECORD="$WORK/record"
"${VK[@]}" check "$WORK/file-exists" --record "$RECORD"
test -f "$RECORD/stdout.txt"
test -f "$RECORD/stderr.txt"
test -f "$RECORD/exit_code.txt"
echo "record_ok"

echo "== remove marker, expect nonzero =="
rm -f "$WORK/file-exists/expected/marker.txt"
set +e
"${VK[@]}" check "$WORK/file-exists"
STATUS=$?
set -e
if [[ "$STATUS" -eq 0 ]]; then
  echo "error: expected nonzero exit after removing marker" >&2
  exit 1
fi
echo "nonzero_ok:exit:$STATUS"

echo "== day_one complete =="
