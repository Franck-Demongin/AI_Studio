# STATUS — AI Studio

> **Point de reprise unique du projet.** Protocole : `AGENTS.md` § « Organisation du
> travail ». Vivier : `BACKLOG.md`. Conventions : `CONVENTIONS.md` (lire avant toute
> modification de code). Dernière mise à jour : 2026-12-25 (agent, `main`).
>
> **Historique** : jalons dans `git log STATUS.md`, les dossiers `docs/prds/`,
> `docs/process/` et `CHANGELOG.md`. Legacy gelé : `docs/LEGACY.md`.
> Gates `main` : **bootstrap P1 vert** (7 pytest, ruff/format/mypy ✓) ; version
> `0.1.0` (tag `v0.1.0` prévu au cutover T10).

## État courant

**Bootstrap P1 en place. PRD-001 (portage legacy) ouvert, 0/10 ticket. En attente
de la config utilisateur (`~/.config/ai-studio/settings.toml` + `.env`).**

- **Dépôt AI Studio créé** (`/home/franck/Dev/python/AI_Studio`, `git init`, `main`,
  `uv init --package --name ai-studio --build-backend uv`) : squelette
  `src/ai_studio/{core,katia,thering}` (+ `thering/runtime`, `thering/scenarios`,
  `thering/console/{api,web}`), dispatcher `ai-studio` (`katia`/`thering` en
  squelettes), `check.sh`, `tests/test_architecture.py` (règles de dépendance, zéro
  `sys.path`, zéro nom/path legacy), `tests/test_cli.py`.
- **Spike packaging F4 validé** : `[tool.uv.build-backend] source-include` embarque
  bien les ressources non-Python (`scenarios/`, `console/web/`) dans le wheel —
  frontend conservé dans `src/`.
- **Procédures et savoir transportés** : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-011
  adaptées), `GLOSSARY.md` (refondu : AI Studio, KatIA, TheRing, Console = UI de
  TheRing, Core, Process = transverse), templates PRD/TICKET/ETUDE,
  `docs/etudes/README.md`, `docs/ARCHITECTURE.md`, `docs/LEGACY.md`,
  `docs/CONFIG.md` + exemple, `_pending/` (README + 2 brouillons),
  `.githooks/pre-commit` (actif via `core.hooksPath`), `LICENSE`, `README.md`,
  `CHANGELOG.md`, `BACKLOG.md` (curé).
- **Brain** : `SCHEMA.md`, skills `documentaliste` + `relecteur` (adaptés),
  `raw/` (22 sources), `notes/` (34 notes), `INDEX.md` régénéré, `LOG.md` (entrée
  `init`), `lint.py` vert.
- **Legacy PolyStrata** (`~/Dev/python/PolyStrata`) : gelé, tag `legacy-final`
  (2026-12-25, commit `9801bb7`), intact — lecture seule.
- **PRD-001 — Portage du legacy vers AI Studio** (nature `tech` →
  `docs/prds/PRD-001-portage-legacy/`, branche `feat/portage-legacy`) : PRD +
  10 tickets T01–T10 (core → KatIA → TheRing → Console → cutover), 0/10 fait.
- **Environnement** : config AI Studio **pas encore créée** —
  `~/.config/ai-studio/settings.toml` et `.env` à créer par l'utilisateur
  (`docs/CONFIG.md`) ; legacy `~/.polystrata/` intact en consultation.

## Prochaine action

1. **Utilisateur** : créer `~/.config/ai-studio/settings.toml` (copie/édition de
   `docs/exemples/settings.toml` ou de `~/.polystrata/settings.toml`) et `.env` à
   la racine (`docs/CONFIG.md`).
2. **Agent** : dérouler PRD-001 sur `feat/portage-legacy` — T01 core contrats &
   config, T02 core providers/client, T03 core outils, T04 KatIA, T05 TheRing
   runtime, T06 TheRing app, T07 Console API, T08 Console web, T09 garde-fous
   étendus, T10 cutover (IRL utilisateur + tag `v0.1.0`).
3. Merge `feat/portage-legacy` → `main` et tag `v0.1.0` : après validation IRL
   utilisateur (accord explicite, C-003).
4. Ensuite : vivier `BACKLOG.md` (UI Console Scène/Historique, performance agents
   parallèles — étude, capture des marqueurs, etc.).

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Bootstrap P1 (structure, procédures, brain) | **terminé** (commit initial + PRD-001) |
| PRD-001 portage legacy (T01–T10) | **ouvert, 0/10** — prêt à démarrer |
| Config utilisateur AI Studio | **à créer** (utilisateur) |
| Legacy PolyStrata | **gelé** (`legacy-final`, 2026-12-25) |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ; y garder
   l'état courant, pas l'historique.
