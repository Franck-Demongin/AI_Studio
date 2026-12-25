#!/usr/bin/env bash
#
# Gate racine d'AI Studio : Python puis frontend Console (PRD-001, T08).
#
# Usage : ./check.sh
#
set -euo pipefail
cd "$(dirname "$0")"

echo "== ruff check =="
uv run ruff check .

echo "== ruff format --check =="
uv run ruff format --check .

echo "== mypy --strict =="
uv run mypy --strict src/ai_studio

echo "== pytest =="
uv run pytest

echo "== frontend console =="
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Erreur : node et npm sont requis pour le gate frontend (console)." >&2
  exit 1
fi
(
  cd src/ai_studio/thering/console/web
  npm ci --silent
  npm run build --silent
  npm test
)
