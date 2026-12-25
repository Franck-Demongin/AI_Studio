# TICKET-05 — Vérification visuelle, gate et clôture

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console (transverse)
- Statut : en cours
- Dépend de : TICKET-01, TICKET-02, TICKET-03, TICKET-04
- Dernière maj : 2026-12-25

## Objectif (atomique)

Vérifier visuellement la Console réorganisée avec `console-ui-check` (Hero,
fiche + ligne sélection/pop-up, toolbar switch/Reload, ligne d'infos commune et
ses états), passer le gate final et clore le PRD.

## Périmètre

- Vérification visuelle `console-ui-check` sur Console isolée (fixtures) aux
  largeurs 1440/1024/900 (≈ 100/133/166 %) : recettes `smoke`, `history`,
  `provider-menu` + recette ponctuelle (non conservée) couvrant :
  - Hero au chargement (aucun test présélectionné) ;
  - fiche Test + ligne sélecteur/options + pop-up `option` (durée dry-run
    conditionnelle) ;
  - toolbar : switch `Lancer`/`Arrêter` + `Reload` sur la ligne des onglets,
    plus de pills/tags de cycle de vie ;
  - ligne d'infos commune sur Console/Scène/Timeline/Forum (variantes
    compacte/enrichie, états running/pass/warning/fail) ;
  - champs désactivés pendant un run ; plus de carte « Piloter » dans la
    sidebar.
- Gate final `./check.sh` (lint Biome + build Vite + Vitest + pytest),
  validation IRL du demandeur, journal de clôture dans le PRD, `STATUS.md` et
  `CHANGELOG.md` à jour.

Hors périmètre : nouveaux correctifs fonctionnels hors retours IRL ;
option « onglet de destination » (reportée au vivier).

## Critères d'acceptation

- [ ] Captures/checks `console-ui-check` consignés (chemins, PASS/FAIL,
      largeurs).
- [ ] Parcours complet vérifié : Hero → sélection → fiche/ligne/pop-up →
      Lancer → Console + ligne d'infos + switch → états disabled.
- [ ] `./check.sh` au vert ; validation IRL consignée ; `PRD.md` état `terminé`,
      `STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md` à jour ; commit
      référencé `[PRD-006/TICKET-05]`.
- [ ] Aucun merge vers `main` sans accord explicite (C-003).

## Plan d'attaque

- Lancer les recettes standard puis une recette ponctuelle sur fixtures
  (supprimée après exécution), comparer captures/measures, consigner.
- Vérifier le rendu des états de la ligne d'infos (run actif + run terminé
  pass/fail/warning sur fixtures ou données réelles en copie `--real-config`).
- Rédiger le journal de clôture (mesures, validation IRL, gate).

## Notes / décisions

- Skill : `.agents/skills/console-ui-check/SKILL.md` ; scripts `.cjs` couverts
  par Biome (`npm run lint`).
- **Journal (2026-12-25)** : vérification visuelle sur Console isolée (fixtures),
  largeurs 1440/1024/900, sortie `/tmp/console-ui-prd006/` :
  - recettes standard `smoke` (9 checks), `history` (12), `provider-menu` (14) :
    PASS, 0 erreur console ;
  - recette ponctuelle `ui-reorg-check` (supprimée après exécution) : **39
    checks PASS** (13 × 3 largeurs) — Hero par défaut sans présélection
    (`testValue=""`), sidebar sans `.pilot`, switch `Lancer` seul sans
    lifecycle/Reload ; Hero conserve la sélection (`TEST-101`) avec `Lancer`
    actif + `durée dry-run` conditionnelle ; fiche : `.test-selection-bar`
    entre `.scenario-head` et contenu, pop-up `dialog` « Options du test »
    (réveil/dry-run/durée conditionnelle, dans le viewport, Échap ferme) ;
    `RunInfoBar` : tons `interrupted`/`paused`/`pass`/`fail`/`interrupted`
    constatés sur 5 runs, variante Console avec objectif+metrics, variantes
    compactes Scène/Timeline/Forum sans objectif/metrics ; run actif mocké
    (`/api/active`) : `.run-info-bar.console.running` « en cours », switch
    `Arrêter`, `Reload` présent, combobox + bouton `option` désactivés ;
    - captures : `ui-reorg-check-{1440,1024,900}-{hero,fiche-options}.png`.
  - **Reste à faire** : validation IRL utilisateur (parcours Hero → sélection →
    Lancer → Console/onglets → fiche/pop-up/verrouillage), puis journal de
    clôture, `PRD.md` `terminé`, `CHANGELOG.md`/`STATUS.md` et accord merge
    explicite (C-003).
