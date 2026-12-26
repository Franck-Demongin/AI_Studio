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

- **PRD-009 — Possession serveur et message de confirmation (Console TheRing)**
  (`docs/prds/thering/PRD-009-possession-serveur-console/`, nature `tech`,
  périmètre `thering`) : **terminé** (2026-12-26 — 3/3 tickets validés, validé
  IRL, **mergé sur `main`** (merge `1912d83`, branche
  `feat/possession-serveur-console`)).
- **PRD-010 — Portabilité Windows v1** (`docs/prds/core/PRD-010-portabilite-windows-v1/`,
  nature `tech`) : **terminé** (2026-12-26 — 6/6 tickets validés, gate vert,
  **mergé sur `main`** (merge `9013038`, branche `feat/portabilite-windows-v1`)) — encoding UTF-8
  des sous-processus, `tzdata`, chemins d'image Windows, sandbox et contrôle
  serveur fail-closed hors Linux ; validation IRL Windows restant à faire via
  la future release.
- **PRD-011 — CI GitHub Actions et diffusion des releases**
  (`docs/prds/process/PRD-011-ci-github-actions-releases/`, nature `process`) :
  **terminé** (2026-12-26 — 3/3 tickets validés, **mergé sur `main`** (merge
  `2c92466`, branche `feat/ci-github-actions-releases`), **workflow réel vert**
  au tag `v0.2.0` : run `51958782755`, GitHub Release publiée) — workflow sur
  tag `v*` poussé sur `main`, gate Linux + Windows, build frontend + wheel/sdist,
  GitHub Release, smoke install `pip`, notes auto (commits) sauf 1re release
  descriptive (`docs/releases/v0.2.0.md`).
- **Étude ETUDE-001 — Portabilité Windows/Linux**
  (`docs/etudes/ETUDE-001-portabilite-windows-linux/ETUDE.md`) : **validée**
  (v1 arbitrée — option A remote-first ; moteur local PolyStrata hors support
  + documentation Windows dédiée ; `USERPROFILE` conservé ; sandbox fail-closed
  hors Linux ; `tzdata` inconditionnel).
- **Socle AI Studio opérationnel** : portage legacy PRD-001 clôturé (10/10,
  mergé, validé IRL) ; structure `core/` / `katia/` / `thering/` (Console
  incluse), dispatcher `ai-studio`, wheel (~0,5 Mo) avec scénarios et
  `console/web/dist`.
- **Console TheRing** : refonte UI livrée et validée IRL (PRD-002→009
  clôturés et mergés) + finitions ; état stable.
- **Environnement** : `~/.config/ai-studio/settings.toml` + `.env` en place
  (3 providers validés IRL) ; dépôt GitHub `origin` (branches : `main` seule).

## Prochaine action

1. **Valider la wheel `v0.2.0` sur le post Windows** (sans `uv`) :
   `pip install ai_studio-0.2.0-py3-none-any.whl[console]` depuis la GitHub
   Release, puis `ai-studio --help` / `ai-studio katia chat` (message sandbox
   WSL2) / `ai-studio thering ... --dry-run` (refus explicite WSL2). Ensuite :
   documentation Windows PolyStrata + recette visuelle durable
   Hero/désélection (vivier `BACKLOG.md`).

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Socle AI Studio (portage legacy, cutover, `v0.1.0`) | **clôturé** — 10/10, validé IRL, mergé |
| Console TheRing (Historique, tooltips, Biome, UI, sidebar, Hero, possession serveur, finitions) | **clôturé** — PRD-002→009 + finitions mergés, validés IRL |
| PRD-010 portabilité Windows v1 | **clôturé** — 6/6, mergé sur `main` |
| Chantier actif | **Release `v0.2.0` publiée** (workflow vert, GitHub Release avec wheel/sdist/`SHA256SUMS`) — validation Windows via `pip` à faire |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise ; l'historique complet est dans `git log`,
   `CHANGELOG.md` et `docs/prds/`.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ;
   mettre à jour = **remplacer/synthétiser**, pas empiler : état courant, dernier
   jalon marquant, prochaine action ; le détail va dans les PRD/CHANGELOG/git.
