# TICKET-07 — Console : API FastAPI et replay

- PRD : PRD-001-portage-legacy
- App / périmètre : Console
- Statut : à faire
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

- Journal de reprise à remplir.
