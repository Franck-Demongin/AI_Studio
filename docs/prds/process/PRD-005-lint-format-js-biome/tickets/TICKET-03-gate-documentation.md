# TICKET-03 — Branchement au gate et clôture

- PRD : PRD-005-lint-format-js-biome
- App / périmètre : process / outillage transverse
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Brancher `npm run lint` au gate `check.sh` avant build/Vitest, documenter la
clôture et passer le gate complet au vert.

## Périmètre

- `check.sh` : dans le bloc frontend `( cd .../console/web )`, exécuter
  `npm run lint` avant `npm run build` et `npm test`.
- Documentation : `AGENTS.md` (mention si nécessaire du lint JS dans la liste
  des outils ? à vérifier), `STATUS.md`, `CHANGELOG.md`, `docs/prds/README.md`,
  PRD-005 (état/journal), tickets T01–T03.
- Vérification : `./check.sh` au vert ; lancer une recette `console-ui-check`
  (`smoke`, `--no-build`) pour confirmer que les scripts amendés fonctionnent.

Hors périmètre : correctifs fonctionnels ; merge vers `main` sans accord
explicite (C-003).

## Critères d'acceptation

- [x] `check.sh` échoue si `biome check` échoue et passe au vert sinon.
- [x] `./check.sh` vert (ruff/format/mypy, lint Biome, build Vite, Vitest,
      pytest).
- [x] Recette `smoke` `console-ui-check` PASS après amendement des scripts.
- [x] `STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md`/PRD-005 à jour ;
      commit référencé `[PRD-005/TICKET-03]`.

## Plan d'attaque

- Ajouter `npm run lint` dans le bloc frontend de `check.sh` (après `npm ci`,
  avant `npm run build`).
- Mettre à jour les docs et le journal du PRD ; lancer `./check.sh` puis
  `console-ui-check --recipe smoke --no-build`.

## Notes / décisions

- T03 ne merge pas : accord explicite du demandeur requis (C-003).
- **Journal (2026-12-25)** : `npm run lint` inséré dans le bloc frontend de
  `check.sh` après `npm ci`, avant `npm run build`/`npm test` ; `AGENTS.md`
  (ordre du gate + description `check.sh`) et `CHANGELOG.md` mis à jour ;
  `PRD-005` état `terminé`, `docs/prds/README.md`/`STATUS.md` à jour. Test négatif
  du gate : fichier JS non conforme temporaire → `npm run lint` sort en code 1
  (fichier supprimé ensuite). `./check.sh` vert (lint Biome + 102 Vitest +
  914 pytest / 1 skipped) ; recette `smoke` `console-ui-check` PASS.
  **Merge en attente d'accord explicite.**
