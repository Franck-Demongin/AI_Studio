#!/usr/bin/env bash
#
# Gate racine d'AI Studio : frontend Console puis Python (PRD-001, T08).
#
# Ordre assumé : le test wheel (`tests/test_garde_fous.py`) exige
# `console/web/dist/` dans le wheel — or `dist/` est gitignoré. Sur un clone
# frais, le build frontend doit précéder pytest, sinon le gate échoue.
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

echo "== frontend console =="
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Erreur : node et npm sont requis pour le gate frontend (console)." >&2
  exit 1
fi
(
  cd src/ai_studio/thering/console/web
  npm ci --silent
  npm run lint
  npm run build --silent
  npm test
)

echo "== pytest =="
uv run pytest
