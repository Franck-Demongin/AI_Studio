# Changelog

Toutes les évolutions notables d'AI Studio sont consignées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [0.1.0] — 2026-12-25

Version initiale du reboot AI Studio (ETUDE-009, legacy PolyStrata gelé au tag
`legacy-final`) : nouveau dépôt local, socle revu, portage complet du legacy
(PRD-001, T01–T10), validation IRL des deux apps et de la Console.

### Ajouté

- **Bootstrap P1** : projet uv `ai-studio` (paquet `ai_studio`, Python 3.13),
  structure `core/`, `katia/`, `thering/` (`runtime/`, `scenarios/`,
  `console/api/`, `console/web/`), dispatcher `ai-studio`
  (`ai-studio katia`, `ai-studio thering`, `ai-studio thering console`).
- **Core** : contrats de transport (`contracts.py`), settings XDG (`settings.py`,
  `sessions.py`), client HTTP, providers/adaptateurs (`providers*.py`,
  `ollama_native.py`), cycle de vie serveur, tools/filesystem (sandbox, HITL),
  images, Tavily, confirmation.
- **KatIA** : CLI/REPL (`ai-studio katia chat|models|providers`) — streaming,
  raisonnement, outils sandbox, web, sessions, images.
- **TheRing** : harness (`ai-studio thering`), runtime (`thering/runtime/`),
  16 scénarios TOML embarqués dans le paquet, 3 providers validés IRL.
- **Console** : API FastAPI (`thering/console/api/`), replay, frontend
  React/Vite (`thering/console/web/`, 84 tests Vitest) servi par l'API ;
  `ai-studio thering console [--port 8000]`.
- **Garde-fous** : `tests/test_architecture.py` durci (dépendances, zéro
  `sys.path`, zéro nom/chemin legacy), `tests/test_garde_fous.py` (config
  absente → erreur explicite sans fallback, ressources du wheel).
- **Configuration** : `docs/CONFIG.md` + exemple ; settings
  `~/.config/ai-studio/settings.toml`, chats XDG data, runs `~/thering-runs`
  (`AI_STUDIO_RUNS_DIR`), scénarios (`AI_STUDIO_SCENARIOS_DIR`), env
  `AI_STUDIO_*` ; aucun fallback `~/.polystrata/`.
- Procédures et savoir : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-011),
  `GLOSSARY.md` refondu, templates PRD/TICKET/ETUDE, `docs/ARCHITECTURE.md`,
  `docs/LEGACY.md`, `_pending/`, hook `.githooks/pre-commit`, `LICENSE`, brain
  (`SCHEMA.md`, skills `documentaliste` + `relecteur`, 22 sources, 34 notes).

### Modifié

- Gate racine `./check.sh` : frontend Console d'abord (`npm ci`, build Vite,
  Vitest), puis Python (ruff, format, mypy `--strict`, pytest) — ordre imposé
  par le test wheel (`console/web/dist/` est gitignoré).
- `CONVENTIONS.md` : C-012 (références `PRD-NNN`/`ETUDE-NNN` non qualifiées
  dans le code = legacy) ; `docs/ARCHITECTURE.md` : carte du cluster
  `core/providers*`.
- Dépendances dev ajoutées pour les tests/app : `httpx2`, `fastapi`, `uvicorn`.
- Identité client : User-Agent `ai-studio/<version>` ; variable
  `AI_STUDIO_URL` (ex-`POLYSTRATA_URL`).
- `pyproject.toml` : `source-exclude` `**/node_modules/**` (wheel ~0,5 Mo).
- Nettoyage d'identité post-portage : `DEFAULT_MODEL` retiré de
  `core/contracts.py` (le modèle par défaut vient de `[providers.<id>].default_model`
  dans les settings ; `ChatSession.model` vaut `""` par défaut, clé `model`
  omise du payload si vide), façade `core/providers.py` neutralisée (docstrings
  génériques, `switch_polystrata_model` non ré-exporté), libellés KatIA/TheRing
  corrigés (help `ai-studio katia`, titre OpenAPI Console, docs `testfile`/
  `factory`).

### Notes

- Taggé **`v0.1.0`** (annoté) sur `main` le 2026-12-25 — reprise de la
  politique AGENTS.md (« tag initial `v0.1.0` au cutover »).
- Legacy `~/Dev/python/PolyStrata` intact au tag `legacy-final`.
- Validation IRL : KatIA (providers, models par provider, chat sur les 3
  providers, tools date/web/filesystem) et TheRing (scénarios principaux sur
  les 3 providers) — **bilan vert**.

