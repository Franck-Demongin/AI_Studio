#!/usr/bin/env bash
#
# Gate racine d'AI Studio (Python). Frontend console ajouté au portage (PRD-001, T08).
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
