# LEGACY — l'ancien dépôt PolyStrata (gelé)

> **Pointeur unique vers le legacy.** Règle : rien n'entre du legacy dans AI Studio
> sans décision tracée (ticket du PRD-001 ou décision documentée).

## Identité du legacy

| Champ | Valeur |
| --- | --- |
| Chemin | `/home/franck/Dev/python/PolyStrata` |
| Rôle | Ancien projet PolyStrata : chatbot CLI, harness, console web, procédures, brain, PRD/études |
| État | **GELÉ** — plus aucune modification (code ni docs) |
| Tag de gel | **`legacy-final`** (annoté), posé sur `main` legacy le **2026-12-25**, commit `9801bb7` |
| Dernière release legacy | `v0.11.0` (2026-12-23) |
| Oracle au gel | **907 pytest / 3 skipped**, **84 Vitest** + build Vite ✓, ruff/format/mypy ✓ |
| Étude de reboot | `docs/etudes/ETUDE-009-reboot-socle-deux-apps/ETUDE.md` (arbitrée 2026-12-25) |

**Ne pas confondre** avec le **moteur d'inférence PolyStrata**, dépôt distinct
`/home/franck/Dev/PolyStrata` (amont, `simplexai-labs/PolyStrata`), qui n'est ni
gelé ni renommé : il reste la cible du provider `kind = "polystrata"`.

## Règle de non-import / non-modification

- Le legacy est **lecture seule** : on ne le modifie pas, on ne le renomme pas, on
  ne le déplace pas. Son `.venv` et son historique Git sont conservés.
- **Aucun import implicite** de son code : le portage se fait famille par famille,
  par tickets atomiques du PRD-001 (`docs/prds/core/PRD-001-portage-legacy/`), avec les
  tests legacy comme **oracle** (mêmes assertions, cibles de monkeypatch
  redirigées) et validation IRL aux jalons.
- Les entrées historiques citées par le brain **ou par un commentaire/docstring
  de code** (`PRD-NNN`, `ETUDE-NNN` non qualifiés) désignent les dossiers du
  legacy, consultables sur place. La numérotation AI Studio (neuve, depuis
  `PRD-001`) réutilisera des numéros déjà employés là-bas : en cas
  d'ambiguïté, la référence non qualifiée dans le code est legacy (cf. C-012).
- Toute exception (correction urgente, besoin ponctuel) serait décidée
  explicitement et tracée ici.

## Commandes de lancement du legacy (consultation / oracle)

```bash
cd /home/franck/Dev/python/PolyStrata

# Gates legacy (référence oracle)
uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src/polystrata/ && uv run pytest

# Chatbot legacy (config ~/.polystrata/settings.toml, inchangée)
uv run polystrata chat "…"
uv run polystrata models --provider ollama
uv run polystrata providers

# Harness legacy
uv run python scripts/harness/cli.py run --test scripts/harness/scenarios/smoke.toml --dry-run

# Console legacy (extra console + build front apps/console/web)
uv run --extra console uvicorn apps.console.api.main:app --port 8000
```

## Ce qui reste dans le legacy (non copié)

- PRD/études/CHANGELOG historiques (`docs/prds/`, `docs/process/`, `docs/etudes/`
  ETUDE-001..008, `docs/revue-externe/`), `CHANGELOG.md` historique.
- Scripts historiques (`scripts/one_shot.py`, `scripts/long_context_test.py`,
  `scripts/check_pi_models.py`) et PoC gelé (`scripts/forum_poc/run.py`,
  `autonomous.py`, `autonomous_tasks.py`, `__init__.py`, tests associés).
  Note : `presentation.py` a été porté (T05) car `test_forum_poc.py` (oracle)
  couvre `render_run_dir` ; `autonomous_tools.py`, `persistence.py` aussi.
- **Tests legacy non portés (explicites)** : `tests/test_autonomous.py` (PoC
  autonome gelé) et `tests/test_live_server.py` (sondes opt-in contre un serveur
  réel, `POLYSTRATA_LIVE_TESTS=1`). Politique de skip conservée sur le test live
  `test_server_lifecycle` (1 skipped dans le gate AI Studio).
- Données : settings `~/.polystrata/`, chats, runs `~/polystrata-forum-runs/`,
  sandbox `~/Bureau/sandbox_polystrata` — laissés en place (migration manuelle
  éventuelle par l'utilisateur).
- Le paquet legacy `polystrata.*` et ses tests : oracle de parité.

## Ce qui a été transporté (adapté) dans AI Studio

- Procédures : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-011), `GLOSSARY.md` (refondu),
  templates PRD/TICKET/ETUDE, `docs/etudes/README.md`, `_pending/` (2 brouillons),
  hook `.githooks/pre-commit`, `LICENSE`.
- Brain : `SCHEMA.md`, skills `documentaliste` + `relecteur`, `raw/` (22 sources
  immuables), `notes/` (34 notes), `INDEX.md`/`LOG.md` régénérés.
- Vivier `BACKLOG.md` (entrées vivantes) et PRD-001 (portage P2–P6).
