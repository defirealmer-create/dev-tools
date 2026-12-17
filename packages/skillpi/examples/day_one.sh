#!/usr/bin/env bash
# Day-one transcript: install package, validate, install skill, list/show/health.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m pip install -e ".[dev]" -q
SKILL="$ROOT/tests/fixtures/good-skill"
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

echo "== skillpi validate =="
skillpi validate "$SKILL"
echo "exit:$?"

echo "== skillpi install =="
skillpi install "$SKILL" --root "$TMP_ROOT"
echo "exit:$?"

echo "== skillpi list =="
skillpi list --root "$TMP_ROOT"

echo "== skillpi show =="
skillpi show good-skill --root "$TMP_ROOT"

echo "== skillpi health =="
skillpi health --root "$TMP_ROOT"

echo "== day_one ok =="
