# STATUS — AI Studio

> **Point de reprise unique du projet.** Protocole : `AGENTS.md` § « Organisation du
> travail ». Vivier : `BACKLOG.md`. Conventions : `CONVENTIONS.md` (lire avant toute
> modification de code). Dernière mise à jour : 2026-12-26 (agent, `main`).
>
> **Historique** : `git log`, `CHANGELOG.md`, `docs/prds/` (PRD + tickets), index
> `docs/prds/README.md`. Legacy gelé : `docs/LEGACY.md`.
> Gates `main` : **verts** — 914 pytest / 1 skipped, ruff/format/mypy `--strict` ✓,
> lint Biome ✓, 127 Vitest + build Vite ✓ ; version `0.1.0` **tagguée `v0.1.0`**
> (annoté, `main`).

## État courant

- **PRD-009 — Possession serveur et message de confirmation (Console TheRing)**
  (`docs/prds/thering/PRD-009-possession-serveur-console/`, nature `tech`,
  périmètre `thering`) : **validé** (2026-12-26) — points §5 tranchés
  (possession par endpoint pour les providers `polystrata` partageant
  `127.0.0.1:8080`, aucune modale sur serveur possédé — choix A, confirmation
  réservée au vrai serveur externe avec message par endpoint/port) ;
  **T01–T03 validés** (possession/plan par endpoint, message externe par
  endpoint/port, modale de chargement du modèle avec spinner — retour IRL) —
  **validation IRL du demandeur attendue**, aucun merge.
- **Étude ETUDE-001 — Portabilité Windows/Linux**
  (`docs/etudes/ETUDE-001-portabilite-windows-linux/ETUDE.md`) : **brouillon**
  (2026-12-26) — §1 rédigé ; **recherches brain/web reportées à demain** (§2
  prévoit l'ordre brain → web → code, amorce statique consignée) ; aucune
  décision ni implémentation.
- **Socle AI Studio opérationnel** : portage legacy PRD-001 clôturé (10/10,
  mergé, validé IRL) ; structure `core/` / `katia/` / `thering/` (Console
  incluse), dispatcher `ai-studio`, wheel (~0,5 Mo) avec scénarios et
  `console/web/dist`.
- **Console TheRing** : refonte UI livrée et validée IRL (PRD-002, 004, 005,
  006, 007, 008 clôturés et mergés) + finitions désélection test/fiche Test et
  placeholders adaptés (merge `1d8a8d6`, 2026-12-25) ; état stable.
- **Procédures et savoir** : `CONVENTIONS.md` (C-001…C-013), `GLOSSARY.md`,
  `docs/ARCHITECTURE.md`, `docs/LEGACY.md`, templates PRD/TICKET/ETUDE,
  `.githooks/pre-commit`, brain (`brain/`, `INDEX.md`, `LOG.md`), skills
  `console-ui-check`, `documentaliste`, `relecteur`.
- **Environnement** : `~/.config/ai-studio/settings.toml` + `.env` en place
  (3 providers validés IRL) ; legacy `~/.polystrata/` intact en consultation,
  dépôt moteur `~/Dev/PolyStrata` gelé (`legacy-final`, lecture seule).

## Prochaine action

1. **PRD-009 en attente de validation IRL** (branche
   `feat/possession-serveur-console`, T01–T03 validés, gate et recette visuelle
   verts) : après retour du demandeur, clôture puis merge sur `main` (accord
   explicite C-003 requis).
2. **Reprendre ETUDE-001 (brouillon)** : recherches brain via
   `documentaliste` puis web/code, compléter §2–§4, laisser §5 ouvert pour
   arbitrage demandeur. Aucun chantier de code actif ; vivier : `BACKLOG.md`
   (candidates immédiates : release `0.2.0` à couper, recette visuelle durable
   Hero/désélection).

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Socle AI Studio (portage legacy, cutover, `v0.1.0`) | **clôturé** — 10/10, validé IRL, mergé |
| Console TheRing (Historique, tooltips, Biome, UI, sidebar, Hero, finitions) | **clôturé** — PRD-002→008 + finitions mergés, validés IRL |
| Chantier actif | **PRD-009 possession serveur Console — T01–T03 validés, validation IRL attendue** ; **Étude ETUDE-001 portabilité Windows/Linux — brouillon** (recherches brain/web demain) |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise ; l'historique complet est dans `git log`,
   `CHANGELOG.md` et `docs/prds/`.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ;
   mettre à jour = **remplacer/synthétiser**, pas empiler : état courant, dernier
   jalon marquant, prochaine action ; le détail va dans les PRD/CHANGELOG/git.
