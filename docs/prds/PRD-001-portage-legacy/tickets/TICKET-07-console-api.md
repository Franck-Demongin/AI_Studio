# TICKET-07 — Console : API FastAPI et replay

- PRD : PRD-001-portage-legacy
- App / périmètre : Console
- Statut : fait
- Dépend de : TICKET-06
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter l'API de la Console (`apps/console/api/*` + `replay.py`) dans
`ai_studio.thering.console`, sans aucun `sys.path`, avec chemins dérivés et tests
oracles.

## Périmètre

- `thering/console/api/{main,config,providers_api,inference,run_manager,scenarios,
  defaults_service}.py` et `thering/console/replay.py`.
- Suppression des injections `sys.path` (legacy `api/__init__.py`, `config.py`,
  `replay.py`) ; plus d'import `polystrata.chat_base` ni `harness.*` top-level :
  tout passe par `ai_studio.core.*` / `ai_studio.thering.*`.
- Chemins dérivés au runtime : lancement TheRing (module `ai_studio.thering.cli`,
  plus `scripts/harness/cli.py`), scénarios, runs, `dist/` du frontend résolu
  depuis `__file__` (message 503 clair si `dist/` absent).
- Tests oracles portés : `test_console_api.py`,
  `test_console_defaults_lifecycle_ui.py`, `test_console_inference.py`,
  `test_console_pilotage.py`, `test_console_providers_ui.py`,
  `test_console_replay.py`.

Hors périmètre : frontend React/Vite et build (T08), `ai-studio thering console`
finalisé (câblage CLI/serving au T08).

## Critères d'acceptation

- [ ] API + replay portés dans `thering/console/`, tests oracles verts,
      `./check.sh` vert ; `console` n'importe jamais `katia`.
- [ ] Zéro `sys.path`, zéro chemin `apps/console`/`scripts/harness`, zéro import
      top-level legacy (vérifié par `tests/test_architecture.py` étendu).
- [ ] Commit référencé `[PRD-001/TICKET-07]`.

## Notes / décisions

- Journal de reprise :
  - Portés : `thering/console/api/{main,config,providers_api,inference,
    run_manager,scenarios,defaults_service}.py` + `thering/console/replay.py`.
    `api/__init__.py` sans `sys.path` ; zéro chemin `apps/console`/`scripts/harness`.
  - `config.py` : `runs_dir()` → `core.settings.runs_dir` (`AI_STUDIO_RUNS_DIR`,
    `~/thering-runs`), `scenarios_dir` → `thering.scenarios.scenarios_dir`,
    `web_dist()` → `console/web/dist` résolu depuis `__file__` ; suppression de
    `ROOT`/`SCRIPTS`. `run_manager` lance `python -m ai_studio.thering.cli`
    (plus de `scripts/harness/cli.py`, plus de `cwd=ROOT`).
  - Tests portés : `tests/console/test_console_*.py` (6 fichiers), env renommés
    `AI_STUDIO_RUNS_DIR`/`AI_STUDIO_SCENARIOS_DIR`, cibles de monkeypatch
    redirigées + test `describe_model`/console différé de T02 — 902 passed,
    1 skipped.
  - Dépendances dev ajoutées via `uv add --dev` : `httpx2` (requis par
    `starlette.testclient`) et `fastapi` (importé par les tests de l'API ;
    l'extra `console` reste la dépendance runtime). Écart assumé au bootstrap
    (« pas de httpx2 inutilisé ») : désormais utilisé par les tests Console.
