# STATUS — AI Studio

> **Point de reprise unique du projet.** Protocole : `AGENTS.md` § « Organisation du
> travail ». Vivier : `BACKLOG.md`. Conventions : `CONVENTIONS.md` (lire avant toute
> modification de code). Dernière mise à jour : 2026-12-26 (agent, `main`).
>
> **Historique** : `git log`, `CHANGELOG.md`, `docs/prds/` (PRD + tickets), index
> `docs/prds/README.md`. Legacy gelé : `docs/LEGACY.md`.
> Gates `main` : **verts** — 936 pytest passed / 2 skipped, ruff/format/mypy
> `--strict` ✓, lint Biome ✓, Vitest + build Vite ✓ ; **v0.2.0 publiée** —
> GitHub Release `v0.2.0` (run Actions `51958782755` vert : gate Linux + Windows,
> build, smoke `pip`, assets wheel/sdist/`SHA256SUMS`).

## État courant

- **PRD-012 — Chargement robuste des secrets `.env`**
  (`docs/prds/core/PRD-012-chargement-env-robuste/`, nature `tech`) :
  **terminé** (2026-12-26 — 3/3 tickets validés, branche `feat/env-robuste`
  non mergée ; release `v0.2.1` à couper après merge) — bug découvert en
  validation IRL de la wheel `v0.2.0` : `load_dotenv()` cherchait `.env` depuis
  `site-packages/` (pas le cwd) ; correctif centralisé (`core/env.py`),
  `.env` du dossier de config utilisateur + cwd, `AI_STUDIO_ENV_FILE` ignoré
  avec avertissement, `.env.example` au premier lancement, Windows, doc.
- **Release `v0.2.0` publiée** (PRD-011 terminé, mergé `2c92466`, 3/3 tickets,
  workflow réel vert) : wheel/sdist/`SHA256SUMS` sur GitHub Release ; validation
  IRL Linux par le demandeur en cours (install `pip` dans venv, chat OK avec
  workaround `set -a; source .env; set +a` ; `v0.2.0` à valider aussi sur le
  post Windows avec `pip`).
- **PRD-010 — Portabilité Windows v1** : terminé, mergé (`9013038`, 6/6) —
  encoding UTF-8, `tzdata`, chemins d'image Windows, sandbox et contrôle
  serveur fail-closed hors Linux.
- **PRD-001→009 + finitions** : clôturés et mergés (socle, Console TheRing,
  outillage) ; **ETUDE-001** portabilité Windows/Linux **validée** (option A
  remote-first ; moteur local hors support + doc Windows dédiée ; USERPROFILE
  conservé ; sandbox fail-closed hors Linux ; `tzdata`).
- **Environnement** : `~/.config/ai-studio/settings.toml` + `.env` en place
  (3 providers validés IRL) ; dépôt GitHub `origin` (`main` + tags uniquement).

## Prochaine action

1. **Clore PRD-012** : merge de `feat/env-robuste` sur `main` (accord explicite),
   préparation release `v0.2.1` (bump `pyproject.toml`, déplacer `[Unreleased]`
   → `[0.2.1]` dans `CHANGELOG.md`), tag annoté `v0.2.1` poussé avec `main`
   (workflow + release auto). Puis valider la wheel `v0.2.0`/`v0.2.1` sur le
   post Windows avec `pip`, documentation Windows PolyStrata et recette visuelle
   durable Hero/désélection (vivier `BACKLOG.md`).

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Socle, Console TheRing, outillage (PRD-001→009, PRD-011) | **clôturés** — mergés, validés IRL |
| PRD-010 portabilité Windows v1 | **clôturé** — 6/6, mergé sur `main` |
| Release `v0.2.0` | **publiée** (workflow vert, GitHub Release) — validation IRL en cours |
| Chantier actif | **PRD-012 chargement `.env` robuste — terminé** (3/3, branche `feat/env-robuste` à merger puis tag `v0.2.1`) |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise ; l'historique complet est dans `git log`,
   `CHANGELOG.md` et `docs/prds/`.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ;
   mettre à jour = **remplacer/synthétiser**, pas empiler : état courant, dernier
   jalon marquant, prochaine action ; le détail va dans les PRD/CHANGELOG/git.
