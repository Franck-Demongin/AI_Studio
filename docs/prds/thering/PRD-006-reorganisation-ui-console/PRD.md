# PRD-006 — Réorganisation de l'UI Console (tab Test point d'entrée)

> Exigences d'une initiative `feat` (`docs/prds/thering/`). Dossier : `PRD.md` +
> `tickets/TICKET-NN-*.md`.
> État : **terminé** (2026-12-25 — 5/5 tickets, validé IRL, **mergé sur `main`**
> (merge `9c2bba9`)).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Origine : vivier `BACKLOG.md` — entrée prioritaire « Réorganisation de l'UI
> Console » (2026-12-25, demande explicite du demandeur) ; cadrage 2026-12-25.

## 1. Contexte et objectif

Refonte de parcours/UI de la Console TheRing **sans changement de fond**
(logique/API inchangées) : revue de la sidebar et redéfinition du **tab Test**
comme point d'entrée du site.

**Constats vérifiés** (code `console/web/src`, 2026-12-25) :

- `tab` est déjà initialisé à `'test'` (`App.jsx`), **mais** `refresh()`
  présélectionne automatiquement le premier scénario (`form.test_id` ←
  `nextScenarios[0].test_id`), donc le tab Test n'est jamais vide au démarrage ;
  `ScenarioDetail` s'affiche dès qu'un scénario est chargé.
- **Sidebar** (`App.jsx`) : `section.pilot` (« Piloter ») porte le formulaire de
  lancement (`test`, `réveil`, `dry-run`, `durée dry-run`, `Lancer`/`Arrêter`,
  statut de lancement) ; suivie de `ModelSettings`, `section.selected-run`
  (« Run ») et `SidebarBottomBar` (Historique). Styles `.pilot*` dédiés.
- **Toolbar onglets** (`main > .toolbar`) : onglets `Test/Console/Scène/Timeline/
  Forum`, puis un spacer, puis `Reload` (rattachement SSE, Tooltip) et
  `fieldset.toolbar-lifecycle` (pill lancement, pill run actif, tag verdict, cause).
- **Lancement** : `launch()` POST `/api/runs` puis `selectRun(run, true)` qui
  force `setTab('console')` ; `selectRun` (aussi utilisé par l'Historique)
  force également `console`.
- **Fiche Test** : `ScenarioDetail` rend `<header className="scenario-head">`
  (nom + `test_id · study · date` + tags) puis le contenu (Objectif/Monde/
  Agents/Script/Vérification) ; en replay, `runMeta` ajoute « réglages du run
  archivé »/« définition TOML modifiée » (Tooltips).
- **Bandeaux de run** : `ConsoleRecap` (onglet Console) porte identité, mode,
  état, verdict + objectif (`short(..., 120)`) et métriques (agents, infér.,
  temps/tokens) — **Tooltips sur le nom et l'objectif** ; `RunStatusStrip`
  (Scène + Timeline) porte une ligne « TEST TERMINÉ/EN COURS… », cause, verdict
  et chrono ; **Forum n'a aucun bandeau**. `RunSummaryCard` reste sous Console.
- **Tests** : 102 Vitest (dont `App.test.jsx` sur Piloter/Toolbar, tests
  `ConsoleRecap`/`RunStatusStrip`) ; gate `check.sh` avec lint Biome ; recettes
  `console-ui-check` (`smoke`, `history`, `provider-menu`).

**Objectif unique et vérifiable** : au lancement de l'app, le tab Test est
affiché par défaut et **vide** avec un **Hero** (2–3 phrases sur l'objectif de
TheRing, sélecteur de test, réglages de lancement issus de « Piloter », bouton
`Lancer`) ; la sidebar n'a plus la carte « Piloter » active (code conservé en
commentaire) ; une fois un test sélectionné/lancé, la fiche du test s'affiche
avec une ligne de sélection (sélecteur + bouton `option` → pop-up `réveil`/
`dry-run`/`durée dry-run`) entre le titre et le contenu ; les onglets ont pour
seul contrôle à droite un switch `Lancer`/`Arrêter` ; les onglets Console, Scène,
Timeline et Forum partagent une même ligne d'infos (titre, état, mode, verdict +
cause, enrichie de l'objectif en Console) ; champs verrouillés pendant un run ;
`./check.sh` vert + vérification visuelle.

## 2. Périmètre

### Inclus

1. **Tab Test = point d'entrée (Hero)**
   - Au démarrage, **aucun test présélectionné** (`form.test_id` vide) : tab
     Test par défaut, vide, affichant un **Hero** : 2–3 phrases résumant
     l'objectif de TheRing, sélecteur de test, réglages de lancement (ceux de
     « Piloter » : `réveil`, `dry-run`, `durée dry-run` si actif) et bouton
     d'action **Lancer** (désactivé sans test sélectionné).
   - Dès qu'un test est sélectionné, la zone Test passe sur la **fiche du test**
     (voir 2) ; le Hero n'est plus affiché.
   - Critères observables : démarrage → Hero visible, aucun scénario présélectionné ;
     sélection dans le Hero → fiche du test ; bouton Lancer lance le test.

2. **Fiche Test + ligne de sélection/options**
   - La fiche reste `ScenarioDetail` comme actuellement (titre, tags, contenu).
   - **Ligne intercalée entre le titre du test et le contenu** : sélecteur de
     tests + **bouton `option`** ouvrant une **pop-up** avec les options
     `réveil` (s), `dry-run` (case) et `durée dry-run` (s, affichée si `dry-run`
     est actif).
   - Les champs de sélection/réglage sont **inactifs pendant un run**
     (`active || launching`), comportement actuel de « Piloter » conservé.
   - Critères observables : ligne présente entre `<header>` du test et contenu ;
     pop-up s'ouvre/ferme (clic extérieur, Échap) ; `durée dry-run` conditionnelle ;
     champs `disabled` pendant le run.

3. **Sidebar revue et allégée**
   - `section.pilot` (« Piloter ») **mise en commentaire dans le code, sans
     suppression** (le temps des tests) ; la sidebar conserve `ModelSettings`,
     `section.selected-run` (« Run ») et `SidebarBottomBar` (Historique).
   - Styles `.pilot*` conservés tant que le code est commenté.
   - Critère observable : plus de carte « Piloter » rendue ; le code du
     formulaire reste présent en commentaire dans `App.jsx`.

4. **Toolbar onglets : switch Lancer/Arrêter**
   - Retirer les options à droite des onglets (`Reload` SSE et
     `fieldset.toolbar-lifecycle` pills/tags) et les remplacer par **un
     bouton/badge avec switch `Lancer`/`Arrêter`** (cible : point décision §5).
   - `Lancer` désactivé sans test sélectionné ou pendant un run ; `Arrêter`
     actif pour le run en cours (sémantique actuelle).
   - Critère observable : plus de `Reload`/pills à droite des tabs ; switch
     unique reflétant l'état et déclenchant `launch`/`stopRun`.

5. **Ligne d'infos commune Console / Scène / Timeline / Forum**
   - Une même ligne (composant partagé) sur les 4 onglets : **titre du test**,
     **badge d'état** (en cours / terminé), **badge de mode** (`live` /
     `dry-run`), **badge de verdict** (quand terminé) **avec la cause**.
   - En **Console**, la ligne s'enrichit d'un **paragraphe sur l'objectif du
     test en cours** (comme actuellement), **sans tooltip superflu sur le titre
     ou la description** ; les métriques actuelles du bandeau (agents, infér.,
     temps/tokens) sont conservées (modalité : point décision §5).
   - Critères observables : ligne identique sur les 4 onglets (mêmes champs),
     objectif en Console sans `Tooltip` sur titre/objectif ; Forum en dispose
     aussi.

6. **Tests et vérification visuelle**
   - Vitest : adapter les tests existants (`App.test.jsx` Piloter → Hero /
     ligne d'options / switch ; `ConsoleRecap`/`RunStatusStrip` selon le
     composant partagé) et couvrir les nouveaux comportements (Hero, pop-up
     options, disabled pendant run, switch, ligne commune).
   - Vérification visuelle `console-ui-check` (recettes `smoke`, `history`,
     `provider-menu` + recette ponctuelle Hero/fiche/ligne d'infos, largeurs
     1440/1024/900) et `./check.sh` vert (incl. lint Biome).

### Exclus (hors périmètre)

- Toute modification de fond : API (`/api/runs`, `/api/scenarios`, `/api/active`,
  `/api/launch`), runtime, scénarios, protocole SSE, logique de lancement.
- Suppression physique du code « Piloter » (commenté seulement, réversible).
- Refonte du design system global / de la charte ; refonte des composants
  `AgentPanel`, `Scene2D`, `RunHistory`, `ModelSettings`, `ProviderMenu`.
- Nouveaux réglages de lancement ou persistance de `form` au-delà de l'existant.
- Historique (vue hors onglets) : pas de refonte de ses filtres/actions.

## 3. Contraintes techniques

- **Stack** : React/Vite + Vitest (`thering/console/web/src`), aucune nouvelle
  dépendance ; Biome (`npm run lint`) + `./check.sh` vert à chaque ticket.
- **Architecture** : `docs/ARCHITECTURE.md` / `tests/test_architecture.py` ;
  aucun nom/chemin legacy (C-012).
- **C-001/C-006** : faits vérifiés ci-dessus ; réutiliser les patrons existants
  (`Select`/`Tooltip` portail, `ScenarioDetail`, `ConsoleRecap`/`RunStatusStrip`,
  styles `styles.css`) plutôt que d'inventer.
- **Gouvernance** : un ticket = un commit `[PRD-006/TICKET-NN]`, `STATUS.md` à
  jour (C-009), arrêts C-003 ; aucun merge vers `main` sans accord explicite.
- **C-013** : aucun ticket avant validation du présent PRD.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Persister les réglages de lancement (localStorage / config) | écarté | non demandé ; état `form` inchangé |
| Animer la transition Hero → fiche | écarté | pas d'animation superflue |
| Refonte de la vue Historique | écarté | hors périmètre |
| Supprimer définitivement le code Piloter | écarté | demandé : commenter sans retirer |
| Option « onglet de destination au lancement » | reporté (vivier) | demandé hors refonte actuelle (2026-12-25) : par défaut bascule Console |

## 5. Points ouverts

### Bloquants

1. **Hero → fiche** — proposition : `form.test_id` vide au démarrage (plus de
   présélection auto du 1er scénario) ; sélectionner un test dans le Hero
   bascule directement sur la fiche du test (Hero masqué), la ligne
   sélecteur/options reste visible entre le titre et le contenu. À confirmer.
2. **Après lancement** — **tranché** : bascule sur **Console** conservée (comme
   aujourd'hui via `selectRun`). Une option permettant de choisir l'onglet de
   destination au lancement est notée au §4 (hors refonte actuelle).
3. **Suite du bouton Reload (SSE)** — **tranché** : conservé **sur la ligne des
   onglets**, à côté du switch `Lancer`/`Arrêter` (pas dans la ligne d'infos).
4. **Ligne d'infos commune** — **tranché** : composant partagé (`RunInfoBar`)
   sur Console/Scène/Timeline/Forum, **remplaçant** `RunStatusStrip` et
   l'en-tête de `ConsoleRecap` ; **distinction Console / autres onglets** :
   - en **Console**, la ligne affiche le **résumé du test** (paragraphe objectif
     complet sans tooltip sur titre/objectif + métriques actuelles agents,
     infér., temps/tokens) ;
   - sur **Scène, Timeline, Forum** : bloc/ligne compact des mêmes infos clés ;
   - **aspect reflétant l'état du run** (couleur/tone du bloc) : en pause/attente
     (neutre), en cours (`running`), terminé — succès (`pass`, vert), warning
     (`warning`/`not_evaluated`/`smoke`/`interrupted`, orange), erreurs/échecs
     (`fail`/`abort`/`invalid`, rouge) ; états existants de `runStatusInfo`
     réutilisés (aucun état « pause » dédié backend : interprété comme
     lancement/attente ou run sans rapport, ton neutre — à préciser si autre
     sens) ;
   - `RunSummaryCard` inchangée sous Console.

### Non bloquants (défauts proposés, veto-ables)

- Sidebar : `ModelSettings` + section `Run` + `SidebarBottomBar` conservées ;
  seule `section.pilot` est commentée dans `App.jsx` (styles `.pilot*` gardés).
- Pop-up `option` : composant léger en portail (patron `Select`/`Tooltip`),
  ancré au bouton `option`, fermeture clic extérieur/Échap, mêmes identifiants
  de champs (`wake-interval`, `dry-run`, `dry-timebox`) et contraintes
  (`min`, `step`) que « Piloter ».
- Switch Lancer/Arrêter : contrôle unique à droite des onglets (hors vue
  Historique) ; `Lancer` désactivé sans test sélectionné/run en cours ;
  `Arrêter` suit `active` (comme aujourd'hui, désactivé pendant `launching`) ;
  le lancement en cours reste signalé dans la ligne d'infos/statut.
- Ligne d'infos : titre = nom du test/scénario (fallback `test_id`), badges
  état/mode/verdict + cause ; chrono timebox conservé quand actif ; la cause
  s'affiche avec le verdict. En Console, objectif sans troncature `short(..., 120)`
  ni Tooltip superflus.
- Tests : nouveaux cas dédiés + adaptation des 102 Vitest existants ; recettes
  `console-ui-check` étendues ponctuellement (supprimées ou conservées selon
  valeur, décision au ticket).

### Validation (2026-12-25)

- Point 1 confirmé (« ok ») : Hero → fiche à la sélection, `form.test_id` vide
  au démarrage.
- Point 2 tranché : **bascule Console après lancement** ; option d'onglet de
  destination reportée au vivier (§4).
- Point 3 tranché : **Reload conservé sur la ligne des onglets**, à côté du
  switch `Lancer`/`Arrêter`.
- Point 4 confirmé avec précision : **Console = résumé du test** (objectif +
  métriques) ; autres onglets = ligne compacte ; **aspect du bloc reflétant
  l'état du run** (pause/attente neutre, en cours, terminé succès/warning/
  erreurs-échecs) ; réutiliser les variantes de `runStatusInfo`.
- Défauts non bloquants validés.
- **Précision T03 (2026-12-25)** : le Hero reste affiché quand un test est
  sélectionné mais pas encore lancé (sinon son bouton `Lancer` serait toujours
  désactivé) ; la fiche du test (avec la ligne sélecteur/options) s'affiche
  après lancement (bascule Console puis retour Test) ou en replay/historique.
- **Retours IRL T05 (2026-12-25)** : « presque parfait » — corrections UI :
  badges déplacés **sous le sous-titre, alignés à gauche** (fiche Test
  `.scenario-head-tags` et `RunInfoBar` `.run-info-badges`) ; **Hero modernisé**
  (fond/bordure supprimés, typographie agrandie et graisses contrastées
  h2 30–44 px/800 vs lead 300, sélecteur et bouton `Lancer` en gros pills
  `border-radius: 999px`, padding généreux, bouton dégradé accent + ombre).
  Vérifié par mesures Playwright (21 checks PASS aux 3 largeurs).
- **Retours IRL T05 — 2e passe (2026-12-25)** : « c'est bien, on est dans
  l'esprit » — bouton `Lancer` **centré** dans le Hero ; **flèches des champs
  numériques** reprises en stepper pill `−`/`+` stylé (flèches natives
  masquées, `appearance: textfield`, boutons ronds 26 px dans le Hero /
  22 px dans la pop-up, focus accent) ; vérifié Playwright (12 checks PASS).
- **Retour IRL T05 — 3e passe (2026-12-25)** : ligne de séparation déplacée
  **sous dry-run et avant le bouton d'action** dans le Hero (retirée du haut de
  `.form-section`, portée par le haut de `.form-actions`, padding 14 px) ;
  vérifié Playwright (6 checks PASS aux 3 largeurs).
- **Correction survol Hero (2026-12-25)** : le hover global
  `button.primary:hover` (shorthand `background`) écrasait le dégradé du bouton
  `Lancer` ; le hover du Hero redéclare le dégradé + `filter: brightness/saturate`
  + `translateY(-1px) scale(1.02)` + ombre renforcée, avec `cursor: pointer`
  explicite (sélecteur/stepper/bouton actif) et `not-allowed` sur le bouton
  désactivé ; vérifié Playwright (3 checks PASS).

### Arbitrage (tranché par l'agent, signalé)

- Branche `feat/reorganisation-ui-console` ; périmètre `thering/` (Console).
- Le Hero réutilise les mêmes champs/état `form` que l'ancien « Piloter »
  (aucun nouveau state ni API).
- `selectRun` garde sa bascule Console (lancement ET Historique) ;
  l'option « onglet de destination » est hors périmètre.

## 6. Journal de clôture (2026-12-25)

- **T01–T05 validés** (`17e68b3`, `bc3b6ea`, `165a540`, `65f7561`, `c04db61`,
  `b406056`, `faeb3a1`, `ef011bf`, `ff582e6`) sur la branche
  `feat/reorganisation-ui-console` :
  - `RunInfoBar` partagé Console/Scène/Timeline/Forum (Console = résumé enrichi
    objectif + métriques ; autres = ligne compacte ; tons par état
    running/paused/pass/fail/warning/interrupted) ;
  - toolbar : switch unique `Lancer`/`Arrêter` + `Reload` conservé sur la ligne
    des onglets, pills/tags lifecycle retirées ;
  - Hero tab Test (plus de présélection auto, objectif TheRing, sélecteur,
    réglages, `Lancer` centré, pills 999px, stepper −/+ sans flèches natives,
    ligne de séparation sous dry-run/avant le bouton, hover dégradé + lift) ;
  - sidebar « Piloter » commentée dans le code (styles conservés), ModelSettings
    + Run + bottom bar ;
  - fiche Test : ligne sélecteur + bouton `option` entre titre et contenu,
    pop-up réveil/dry-run/durée conditionnelle (portail, Échap/clic extérieur),
    champs verrouillés pendant un run ;
  - badges déplacés sous le sous-titre alignés à gauche (fiche Test + RunInfoBar).
- **Vérification visuelle** : `smoke`/`history`/`provider-menu` PASS +
  recettes ponctuelles (39 checks réorg, 21 checks tweaks, 12 checks
  stepper/centrage, 6 checks ligne de séparation, 3 checks hover) ; captures
  `/tmp/console-ui-prd006/`, `/tmp/console-ui-prd006-tweaks/`,
  `/tmp/console-ui-hover/`.
- **Validation IRL demandeur (2026-12-25)** : « presque parfait » puis retours
  intégrés (badges sous sous-titre, Hero modernisé, `Lancer` centré, stepper
  numérique, ligne de séparation, hover/cursor) ; validation finale « Validé,
  clôture le PRD » — mission remplie.
- **Gate final** : `./check.sh` vert (109 Vitest, 914 pytest / 1 skipped,
  ruff/format/mypy ✓, lint Biome ✓, build Vite ✓).
- **Hors périmètre / vivier** : option « onglet de destination au lancement »
  reportée (§4).
- **Merge** : effectué sur `main` le 2026-12-25 après accord explicite (C-003) —
  merge commit `9c2bba9`.
