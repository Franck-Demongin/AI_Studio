# TICKET-04 — Vérification visuelle, gate et clôture

- PRD : PRD-007-sidebar-repliable
- App / périmètre : TheRing / Console (transverse)
- Statut : validé
- Dépend de : TICKET-01, TICKET-02, TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Vérifier visuellement la sidebar repliable avec `console-ui-check`, passer le
gate final et clore le PRD.

## Périmètre

- Vérification visuelle `console-ui-check` sur Console isolée (fixtures) aux
  largeurs 1440/1024/900 : recettes standard `smoke`, `history`,
  `provider-menu` + recette ponctuelle `sidebar` (supprimée après exécution)
  couvrant :
  - état déplié par défaut : largeur 300 px, widgets Modèle/Run visibles,
    bouton de repli visible ;
  - clic repli : largeur rail ~52 px, transition ease-out mesurée, `main`
    poussé (pas de chevauchement), aucun débordement horizontal, icônes
    Modèle/Run visibles sous le bouton d'ouverture ;
  - persistance : `localStorage` contient l'objet JSON, rechargement →
    sidebar repliée restaurée ; suppression/clé corrompue → dépliée ;
  - pop-up Modèle (thinking) et Run (section équivalente) : ouverture au clic,
    non rognées, une seule à la fois, fermeture `Échap`, clic extérieur,
    re-clic, dépliage ;
  - bottom bar verticale ancrée au bas du viewport (déplié et replié), non
    masquée par le scroll de la sidebar, clic Historique fonctionnel ;
  - styles calculés des boutons d'icône (ouverture/fermeture, Modèle, Run,
    History) : `background` transparent, bordure absente/0, taille ≥ ~34 px ;
  - ≤ 900 px : bouton de repli masqué, sidebar empilée dépliée (préférence
    persistée non écrasée) ;
  - `prefers-reduced-motion` (si mesurable dans Playwright) : pas d'animation ;
  - zéro erreur console.
- Gate final `./check.sh` (lint Biome + build Vite + Vitest + pytest), validation
  IRL du demandeur, journal de clôture dans le PRD, `STATUS.md`,
  `CHANGELOG.md` et `docs/prds/README.md` à jour.

Hors périmètre : nouveaux correctifs fonctionnels hors retours IRL ; refonte
mobile complète.

## Critères d'acceptation

- [ ] Captures/checks `console-ui-check` consignés (chemins, PASS/FAIL,
      largeurs) ; recettes standard vertes.
- [ ] Parcours complet vérifié : déplié → replié → rail/modèle/run/pop-up →
      persistance → bottom bar verticale → icônes → ≤ 900 px.
- [ ] `./check.sh` au vert ; validation IRL consignée ; `PRD.md` état `terminé`,
      `STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md` à jour ; commit
      référencé `[PRD-007/TICKET-04]`.
- [ ] Aucun merge vers `main` sans accord explicite (C-003).

## Plan d'attaque

- Lancer les recettes standard puis une recette ponctuelle sur fixtures
  (supprimée après exécution), comparer captures/mesures, consigner les
  chemins et résultats.
- Corriger les écarts éventuels dans le périmètre (styles/layout), relancer.
- Rédiger le journal de clôture (mesures, validation IRL, gate), mettre à jour
  `PRD.md`/`STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md`.

## Notes / décisions

- Skill : `.agents/skills/console-ui-check/SKILL.md` ; scripts `.cjs` couverts
  par Biome (`npm run lint`).
- Ne pas modifier les serveurs de dev ni les données réelles ; Console isolée
  sur fixtures.
- **Journal (2026-12-25)** :
  - recettes standard PASS sur 7 largeurs : `smoke` 21 checks, `history` 28
    checks, `provider-menu` 49 checks (captures `/tmp/console-ui-prd007-{smoke,
    history,provider}/`) ;
  - recette ponctuelle `sidebar` (supprimée après exécution) : **54 checks
    PASS** aux largeurs 1440/1024/900 — déplié 300 px → replié 52 px +
    `main` poussé, transition 0.2s ease-out, `reduced-motion` 0s, persistance
    `localStorage` au reload, JSON corrompu → déplié, pop-up Modèle/Run
    (non rognées, une seule, Échap/clic extérieur/re-clic/dépliage), icônes
    computed transparent/border 0/34×34, bottom bar `column` sticky (900) en
    déplié et replié, ≤ 900 px bouton masqué/repli ignoré/préférence
    conservée ; captures
    `/tmp/console-ui-prd007-sidebar/sidebar-{1440,1024,900}-*.png` ;
  - **correctif T04** : replié, la bottom bar n'était plus ancrée en bas
    (`bottom=239`) car `.sidebar-scroll { display:none }` supprimait le ressort
    flex → `margin-top: auto` sur `.sidebar-bottom-bar`, re-vérifié
    `bottom=900` en déplié et replié ;
  - **constat ≤ 900 px** : le comportement réel antérieur était une colonne
    sidebar 300 px (règle `@media` d'empilement neutralisée par la cascade
    CSS) — préservé, bouton masqué, repli ignoré, préférence non écrasée ;
  - gate `./check.sh` vert : 117 Vitest, 914 pytest / 1 skipped, lint Biome,
    build Vite, ruff/format, mypy `--strict` ;
  - **en attente** : validation IRL du demandeur (C-003), clôture `PRD.md`
    `terminé`, `CHANGELOG.md`/`STATUS.md`/`docs/prds/README.md` finaux, merge
    `main` interdit sans accord explicite.
  - **Retours IRL (2026-12-25)** — « Très bon boulot ! Reste à corriger » :
    (1) icône d'ouverture/fermeture trop présente → intégrée au fond via
    `color: var(--muted)` + `opacity: 0.55` (opacité 1 au hover/`focus-visible`,
    couleur accent au hover) ; (2) en position ouverte, icône de fermeture
    alignée à droite (`.sidebar-head { justify-content: flex-end }`) ; (3) en
    position ouverte, icône Historique alignée à gauche
    (`.sidebar:not(.collapsed) .sidebar-bottom-bar { align-items: flex-start;
    padding-left: 14px }`, centrée repliée). Vérifié par recette ponctuelle
    `sidebar-irl` (supprimée) : **13 checks PASS** en 1440/1024/900 (toggle
    right=285 pour aside.right=300, history left=14, couleur
    `rgb(139,149,181)`, opacité 0.55, centrage replié, ≤ 900 px bouton masqué
    + History left=14) ; `smoke` 21 checks et `history` 28 checks PASS ;
    captures `/tmp/console-ui-prd007-irl/sidebar-irl-{1440,1024,900}-*.png`.
  - **Ajustements finaux (2026-12-25)** — validés IRL (hors PRD strict, liés
    sidebar/Console) : (1) icônes `Brain`/`Activity` reprises dans les titres
    des cartes Modèle et Run dépliées (et pop-up, composants partagés) ;
    (2) Hero tab Test recentré sur le contenu (`max-width: 600px`, children à
    100 % : titre/lead/form centrés sur `main`, `center=870` pour `main.center=870`
    à 1440) ; (3) en-tête de fiche Test sans padding hérité du `header` global
    (`.scenario-head { padding: 0; border-bottom: 0 }` → titre, sous-titre et
    badges alignés à `tab-content.left=318` au lieu de 336). Vérifié par
    recette ponctuelle (supprimée) : **15 checks PASS** en 1440/1024/900 ;
    `smoke` 21 checks et `history` 28 checks PASS ; captures
    `/tmp/console-ui-prd007-final/measure-{1440,1024,900}-detail-visible.png`.
  - **Validation IRL (2026-12-25)** : « Tests IRL au vert, PRD validé. » —
    clôture effectuée sur la branche ; merge vers `main` effectué le 2026-12-25
    après accord explicite (C-003) — merge commit `60bb1e9`.
