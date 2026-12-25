# TICKET-05 — Vérification visuelle, gate et clôture

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console (transverse)
- Statut : validé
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

- [x] Captures/checks `console-ui-check` consignés (chemins, PASS/FAIL,
      largeurs).
- [x] Parcours complet vérifié : Hero → sélection → fiche/ligne/pop-up →
      Lancer → Console + ligne d'infos + switch → états disabled.
- [x] `./check.sh` au vert ; validation IRL consignée ; `PRD.md` état `terminé`,
      `STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md` à jour ; commit
      référencé `[PRD-006/TICKET-05]`.
- [x] Aucun merge vers `main` sans accord explicite (C-003).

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
  - **Premier bilan IRL (2026-12-25)** : « presque parfait », aucun défaut
    fonctionnel ; deux retours UI à corriger : (1) badges sur la ligne du titre
    trop encombrants → les déplacer **sous le sous-titre, alignés à gauche** ;
    (2) **Hero modernisé** — pas de fond ni bordure, typo plus grosse et
    contrastée en graisses, sélecteur plus travaillé/gros avec plus de padding
    et `border-radius: 100%`, bouton d'action en gros badge pill accrocheur.
  - **Corrections appliquées (2026-12-25)** :
    - `SCENARIO_HEAD` (fiche Test) : `.scenario-head` en colonne, tags
      `.scenario-head-tags` sous le sous-titre et alignés à gauche
      (`tagsLeft=titleLeft=336`, `tagsTop=199 >= subBottom=195`) ;
    - `RunInfoBar` : titre/id sur `.run-info-head`, badges sur
      `.run-info-badges` en dessous alignés à gauche (`left=332`, `top=164 >=
      headBottom=160`) — variantes console et compactes ;
    - CSS Hero : fond transparent (`rgba(0,0,0,0)`), bordure `0px`,
      `h2` `clamp(30px, 4vw, 44px)` / `font-weight: 800`, lead `16px`/`300`,
      `.select-trigger` pill `padding: 16px 22px`, `border-radius: 999px`,
      bouton `Lancer` pill `padding: 16px 34px`, `border-radius: 999px`,
      `font-weight: 800`, dégradé accent + ombre, états hover/active/disabled.
    - Mesures Playwright recette ponctuelle `ui-reorg-tweaks` (supprimée) :
      **21 checks PASS** (7 × 1440/1024/900), 0 erreur console ; captures
      `/tmp/console-ui-prd006-tweaks/ui-reorg-tweaks-{1440,1024,900}-{hero,fiche}.png`.
  - **2e bilan IRL (2026-12-25)** : « c'est bien, on est dans l'esprit » —
    corrections demandées : centrer le bouton `Lancer` ; revoir l'intégration
    des flèches des champs numériques (tranchent avec le polish).
  - **Corrections 2e passe (2026-12-25)** : `.hero-form .form-actions` centré
    (`justify-content: center`) ; `RunSettings.jsx` remplace les flèches
    natives par un stepper pill `.number-field` (boutons `Minus`/`Plus` ronds,
    `aria-label` « Diminuer/Augmenter … », `appearance: textfield` + spinners
    WebKit masqués, clamps min, pas 0.01/1) partagé Hero + pop-up options ;
    styles `.number-field`/`.num-step` (pill `999px`, focus accent).
    Vérification Playwright recette ponctuelle `ui-reorg-stepper` (supprimée) :
    **12 checks PASS** (4 × 1440/1024/900) — `buttonCenter === formCenter`
    (770/770, 598/598), `fieldRadius=999px`, `appearance=textfield`, 2 boutons
    26×26 px, `+` → `1.01` ; captures
    `/tmp/console-ui-prd006-tweaks/ui-reorg-stepper-{1440,1024,900}.png`.
    109 Vitest verts (nouveau test stepper), lint 0 diagnostic.
  - **3e passe (2026-12-25)** : demande « déplacer la ligne de séparation sous
    dry-run et avant le bouton d'action » — `.hero-form .form-section` sans
    bordure (`margin-top: 2px`, `padding-top: 0`), `.hero-form .form-actions`
    porte `border-top: 1px solid rgba(42,51,82,.7)` + `padding-top: 14px`.
    Vérifié Playwright (recette ponctuelle `ui-reorg-line`, 6 checks PASS aux
    3 largeurs : `sectionBorder=0px`, `actionsBorder=1px`,
    `actionsTop >= sectionBottom`, `buttonTop >= actionsTop` ; captures
    `/tmp/console-ui-prd006-tweaks/ui-reorg-line-{1440,1024,900}.png`).
  - **4e passe (2026-12-25)** : régression signalée — « on a perdu le superbe
    effet au survol (et le curseur ne change pas) ». Cause : `button.primary:hover`
    (global) réinitialisait `background` en shorthand et effaçait le dégradé du
    bouton `Lancer`. Correctif : `.hero-form .form-actions button:hover`
    redéclare `background: linear-gradient(...)`, `border-color`, `color`,
    `filter: brightness(1.08) saturate(1.1)`, `transform: translateY(-1px)
    scale(1.02)`, ombre `0 16px 38px`, `cursor: pointer` ; `cursor: pointer`
    explicite sur sélecteur et stepper actifs, `cursor: not-allowed` sur le
    bouton désactivé. Vérifié Playwright (recette `hover-probe` supprimée,
    3 checks PASS : `bgImage` dégradé conservé au hover, `cursor=pointer`,
    border accent au hover du select, stepper pointer ; capture
    `/tmp/console-ui-hover/hover-probe-1440.png`).
  - **Validation IRL finale (2026-12-25)** : demandeur — « Validé, clôture le
    PRD ». Clôture effectuée : `PRD.md` `terminé`, `CHANGELOG.md`/`STATUS.md`/
    `docs/prds/README.md` à jour ; **merge vers `main` en attente d'accord
    explicite (C-003)**.
