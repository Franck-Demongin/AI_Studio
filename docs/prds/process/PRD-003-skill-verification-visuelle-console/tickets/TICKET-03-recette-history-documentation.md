# TICKET-03 — Recette `history`, `SKILL.md` et documentation

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Ajouter la recette `history` (invariants PRD-002), documenter le skill
`console-ui-check` dans `SKILL.md`, le pointer dans `AGENTS.md` et consigner
l'ajout au `CHANGELOG`.

## Périmètre

- `.agents/skills/console-ui-check/scripts/recipes/history.cjs` :
  - navigation : ouvrir la Console, cliquer l'entrée `Historique` de la bottom
    bar (`button[aria-label="Historique"]`), attendre le tableau ;
  - checks aux largeurs par défaut : bandeau de filtres sur **une ligne** à
    `width >= 1024`, **wrap** (`> 1` ligne) à `width <= 900`, bottom bar sticky
    (`bottom = hauteur viewport`), scroll vertical interne du tableau
    (`.history-table-wrap` défile et l'en-tête sticky reste visible), zéro
    erreur console/page ;
  - mesures lisibles par largeur (hauteurs/positions du bandeau, bottom bar,
    tableau) et captures par largeur via le probe.
- `.agents/skills/console-ui-check/SKILL.md` : frontmatter `name:
  console-ui-check`, description française (« Vérificateur visuel de la Console
  (Playwright) »), mission unique, déclencheurs, prérequis (Playwright global
  1.64.0, Firefox via `playwright install firefox`, extra console),
  commandes/exemples, recettes `smoke`/`history`, format de réponse directe et
  captures, limites (pas CI, dépendance nvm, CommonJS/`NODE_PATH`, `--json`
  debug), dépannage et ajout d'une recette.
- `AGENTS.md` : ajouter le skill dans « Fichiers ressources » (skills projet) ;
  `CHANGELOG.md` (`[Unreleased]`) : consigner le skill et la convention de
  nommage anglais explicite ; `STATUS.md` : jalon du PRD-003.

Hors périmètre : autres recettes/écrans, CI, modification de l'UI ou des tests
Vitest/pytest existants.

## Critères d'acceptation

- [x] `run_check.py --recipe history` sur la Console actuelle passe aux largeurs
      par défaut (stdout direct lisible, captures, code 0) et les mesures
      confirment les invariants PRD-002 (bandeau 1 ligne ≥ 1024 px, wrap ≤ 900 px,
      bottom bar sticky, scroll interne du tableau).
- [x] Un check `history` en échec produit bien un `FAIL` et un code de sortie 1
      (cas d'échec vérifié, par exemple largeur/assertion adaptée).
- [x] `SKILL.md` est complet, en français, frontmatter valide et nom
      `console-ui-check` ; il documente les limites et le dépannage (nvm,
      Playwright/Firefox, `--json`).
- [x] `AGENTS.md` pointe le skill ; `CHANGELOG.md` et `STATUS.md` à jour.
- [x] `./check.sh` au vert ; commit référencé `[PRD-003/TICKET-03]`.

## Plan d'attaque

1. Reprendre les mesures `/tmp/check-history-layout.js`,
   `/tmp/check-history-scroll.js`, `/tmp/check-t05*` du PRD-002 pour les
   sélecteurs et seuils (C-006), sans chemins hôte en dur.
2. Écrire `history.cjs` sur le contrat de recette de T02 ; vérifier passage
   réel et cas d'échec.
3. Rédiger `SKILL.md` à partir du patron `.agents/skills/documentaliste/`
   (frontmatter, workflows, limites) ; mettre à jour `AGENTS.md`, `CHANGELOG.md`,
   `STATUS.md`.

## Notes / décisions

- Référence des mesures PRD-002 (2026-12-25) : bandeau 1 ligne 1600→1024 px
  (34 px), wrap 900/800 ; bottom bar 47 px ancrée en bas ; `th` sticky 182 px.
- La convention de nommage des skills (`console-ui-check`, anglais kebab-case)
  et le renvoi du renommage des deux skills existants au `BACKLOG.md` sont
  actés au PRD-003 §5/N1.
- **Journal (2026-12-25)** : `recipes/history.cjs` + `SKILL.md` + pointage
  `AGENTS.md`/`CHANGELOG.md`/`STATUS.md`. Fixtures complétées de 12 runs
  génériques (17 au total) pour que le tableau dépasse réellement la hauteur à
  900 px et exerce le scroll interne. Vérifié sur largeurs par défaut
  (1600→700, build par défaut) : **PASS 7 largeurs / 28 checks / 0 échec** —
  bandeau 1 ligne à 1600→1024 (34 px), wrap 3 lignes à 900 / 4 à 800-700,
  bottom bar `bottom=900` (899 à ≤ 900, height 47), scroll interne
  (`thSticky=true`, `outerScroll=0`, ex. 1440 : 483/483). Cas d'échec vérifié
  via recette temporaire inversant un check : `FAIL` + code 1 (recette
  supprimée).
