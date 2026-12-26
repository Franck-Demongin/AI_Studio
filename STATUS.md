# STATUS — AI Studio

> **Point de reprise unique du projet.** Protocole : `AGENTS.md` § « Organisation du
> travail ». Vivier : `BACKLOG.md`. Conventions : `CONVENTIONS.md` (lire avant toute
> modification de code). Dernière mise à jour : 2026-12-26 (agent, `main`).
>
> **Historique** : `git log`, `CHANGELOG.md`, `docs/prds/` (PRD + tickets), index
> `docs/prds/README.md`. Legacy gelé : `docs/LEGACY.md`.
> Gates `main` : **verts** — 920 pytest / 1 skipped, ruff/format/mypy `--strict` ✓,
> lint Biome ✓, 128 Vitest + build Vite ✓ ; version `0.1.0` **tagguée `v0.1.0`**
> (annoté, `main`).

## État courant

- **PRD-009 — Possession serveur et message de confirmation (Console TheRing)**
  (`docs/prds/thering/PRD-009-possession-serveur-console/`, nature `tech`,
  périmètre `thering`) : **terminé** (2026-12-26 — 3/3 tickets validés, validé
  IRL, **mergé sur `main`** (merge `1912d83`, branche
  `feat/possession-serveur-console`)) — possession par endpoint, message
  externe par endpoint/port, modale de chargement du modèle avec spinner.
- **Étude ETUDE-001 — Portabilité Windows/Linux**
  (`docs/etudes/ETUDE-001-portabilite-windows-linux/ETUDE.md`) : **brouillon**
  (2026-12-26) — §2–§4 rédigés : recherches brain/web/code (5 sources ingérées
  dans `brain/raw/`, 3 notes créées), inventaire statique des surfaces, matrice
  de faisabilité, 3 options (remote-first, natif complet, WSL2). **§5 ouvert** :
  8 questions à arbitrer par le demandeur ; aucune décision ni implémentation.
- **Socle AI Studio opérationnel** : portage legacy PRD-001 clôturé (10/10,
  mergé, validé IRL) ; structure `core/` / `katia/` / `thering/` (Console
  incluse), dispatcher `ai-studio`, wheel (~0,5 Mo) avec scénarios et
  `console/web/dist`.
- **Console TheRing** : refonte UI livrée et validée IRL (PRD-002→009
  clôturés et mergés) + finitions désélection test/fiche Test et placeholders
  adaptés (merge `1d8a8d6`, 2026-12-25) ; état stable.
- **Procédures et savoir** : `CONVENTIONS.md` (C-001…C-013), `GLOSSARY.md`,
  `docs/ARCHITECTURE.md`, `docs/LEGACY.md`, templates PRD/TICKET/ETUDE,
  `.githooks/pre-commit`, brain (`brain/`, `INDEX.md`, `LOG.md`), skills
  `console-ui-check`, `documentaliste`, `relecteur`.
- **Environnement** : `~/.config/ai-studio/settings.toml` + `.env` en place
  (3 providers validés IRL) ; legacy `~/.polystrata/` intact en consultation,
  dépôt moteur `~/Dev/PolyStrata` gelé (`legacy-final`, lecture seule).

## Prochaine action

1. **Arbitrer ETUDE-001 (§5)** : niveau de support Windows, moteur local
   PolyStrata, chemins config/état, sandbox, CI/outillage — puis suites §7
   (PRD éventuels). Aucun chantier de code actif ; vivier : `BACKLOG.md`
   (candidates immédiates : release `0.2.0` à couper, recette visuelle durable
   Hero/désélection).

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Socle AI Studio (portage legacy, cutover, `v0.1.0`) | **clôturé** — 10/10, validé IRL, mergé |
| Console TheRing (Historique, tooltips, Biome, UI, sidebar, Hero, possession serveur, finitions) | **clôturé** — PRD-002→009 + finitions mergés, validés IRL |
| Chantier actif | **Étude ETUDE-001 portabilité Windows/Linux — brouillon** (§2–§4 rédigés, §5 en attente d'arbitrage) ; aucun chantier code |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise ; l'historique complet est dans `git log`,
   `CHANGELOG.md` et `docs/prds/`.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ;
   mettre à jour = **remplacer/synthétiser**, pas empiler : état courant, dernier
   jalon marquant, prochaine action ; le détail va dans les PRD/CHANGELOG/git.
