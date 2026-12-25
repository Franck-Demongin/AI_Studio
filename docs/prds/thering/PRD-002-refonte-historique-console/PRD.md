# PRD-002 — Refonte de l'Historique de la Console TheRing

> Exigences d'une initiative `feat` (`docs/prds/thering/`). Dossier : `PRD.md` +
> `tickets/TICKET-NN-*.md`.
> État : **terminé (2026-12-25) — 5/5 tickets, validé IRL ; branche
> `feat/refonte-historique-console` prête pour merge (accord explicite requis,
> C-003)**.
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Branche : `feat/refonte-historique-console` (créée depuis `main`).
> Origine : vivier `BACKLOG.md` (« Console — refonte de l'onglet Historique —
> feat — 2026-12-24 »), retours IRL 2026-12-24 ; cadrage et décisions
> D1–D8/A1–A3 tranchés le 2026-12-25 (§5).

## 1. Contexte et objectif

L'Historique de la Console (`RunHistory.jsx`, `GET /api/runs`) liste les runs
archivés. Retours IRL 2026-12-24 : résultats inconsistants (provider/modèle faux),
bandeau passant sur deux lignes sans raison, manque de cohérence et de clarté,
place de l'onglet à réinterroger.

**Constats vérifiés** (code + navigateur Playwright/Firefox, 2026-12-25) :

- **Bandeau** : retour à la ligne à toutes les largeurs testées (1600 → 700 px).
  Cause 1 : `.ghost { width: 100%; margin-bottom: 8px }` s'applique au bouton
  `Rafraîchir` (`className="ghost small"`). Cause 2 : `.history-filters` en
  `flex-wrap: wrap` + `.history-filters .select { flex: 0 1 230px }` donne une
  largeur intrinsèque ~604 px en Firefox (3e filtre à la ligne). Correctif testé :
  bouton en largeur auto + `nowrap` toolbar/filtres → une ligne de 1600 à
  1024 px ; compression des selects jusqu'à ~900 px ; wrap assumé en dessous.
- **Ordre/date** : `_runs()` groupe par `test_id` décroissant puis par run → ordre
  **pas** globalement chronologique (visible : `TEST-001 14:45` après
  `TEST-004 13:28`) ; `runDate()` déduit `Quand` du nom de dossier (regex), pas de
  `started_at`.
- **Provider/modèle** : `GET /api/runs` n'expose ni `provider`, ni `model`, ni
  `inference.agents` pourtant présents dans `meta.json` (`provider`, `model`,
  par agent `provider`/`model`/`requested_model`/`thinking`) ; l'Historique
  n'affiche ni provider ni modèle.
- **Replay / réglages** : `view_from_events` restaure `provider`/`model` par
  agent depuis `meta.inference.agents` (AgentPanel, RunSummaryCard) mais pas
  `thinking` ; le header et ModelSettings affichent la config globale courante
  (`/api/defaults`) ; l'onglet Test affiche la définition TOML courante du
  scénario (`provider`/`model` ou « défaut ») et non les réglages résolus du run.
  Le replay lit les artefacts (aucun appel modèle) mais l'UI peut donc montrer des
  réglages différents de ceux du run, y compris si la config globale a changé ou
  si le modèle a été supprimé.

**Objectif unique et vérifiable** : l'Historique n'est plus un onglet mais une vue
accessible par une **bottom bar sticky** de la sidebar (icône Historique) ; la
liste affiche des données exactes (provider/modèle principal du run avec ellipsis,
ordre chronologique global, date issue de `started_at`), un bandeau de filtres
sur une ligne aux largeurs usuelles, des libellés cohérents et un parcours fiable
(filtrer, Ouvrir en replay, Live/Arrêter, Rafraîchir) ; en replay, les réglages
archivés du run sont restitués en lecture sans dépendre de la config globale ni
de la disponibilité du modèle ; couvert par pytest + Vitest, `./check.sh` au vert,
validé IRL.

## 2. Périmètre

### Inclus

1. **Navigation et bottom bar de la sidebar** (D2)
   - Retirer `Historique` des onglets (`TABS` de `App.jsx`) et retirer le bouton
     `Historique` de la section « Run » de la sidebar.
   - Ajouter une **bottom bar** dans la sidebar : **sticky en bas de la fenêtre**,
     non masquée par le scroll éventuel de la sidebar. Y loger une icône
     `Historique` (icône + libellé accessible/aria + état actif) qui ouvre la vue
     Historique. Les autres icônes d'action (settings) viendront plus tard et sont
     hors périmètre.
   - La vue Historique occupe la zone principale ; `Ouvrir` un run bascule sur
     l'onglet Console (comportement existant) ; les onglets Test, Console, Scène,
     Timeline, Forum restent inchangés et accessibles.
   - Critères observables : plus d'onglet `Historique` ; bottom bar visible en bas
     du viewport et fixe pendant le scroll de la sidebar ; l'icône ouvre la vue
     Historique.

2. **Données exactes de la liste** (D1a, D5, D6)
   - `GET /api/runs` expose depuis `meta.json` les champs réels du run :
     `provider`, `model`, `inference` (provider/modèle/`requested_model`/
     `thinking` par agent, `default_provider`), en plus des champs existants ;
     champs absents → `null` (affichage « — », jamais de défaut courant injecté).
   - Tri **global** par `started_at` décroissant (fallback nom de run).
   - Colonne `Quand` dérivée de `started_at` (format court `JJ/MM HH:MM`, fuseau
     local), fallback nom de dossier.
   - Colonne `Provider / modèle` : **provider/modèle principal du run**
     (`meta.provider`/`meta.model`) affiché avec **ellipsis** si trop long ; si le
     run mobilise plusieurs couples, principal + indication `+N`/`N modèles` avec
     détail par agent en infobulle ; fallback `provider`/`model` de meta, sinon
     « — ».

3. **Tableau, bandeau, libellés et actions** (D4, D7, D8)
   - Bandeau : 3 filtres (test, mode, verdict) + compteur + `Rafraîchir` sur
     **une seule ligne** aux largeurs usuelles (≥ 1024 px), wrap assumé
     uniquement sous ~900 px ; corriger la cause CSS (`.ghost` + flex des
     filtres) ; pas de tri par colonne.
   - Actions par ligne : `Ouvrir` (toujours), `Live` (run actif sans rapport),
     `Arrêter` (run actif) ; `Rafraîchir` global ; aucune suppression, archivage
     ou export.
   - Libellés français cohérents avec la Console ; modes `dry-run`/`live`
     conservés ; badges d'état/verdict alignés sur l'existant (`pass`, `fail`,
     `abort`, `invalid`, `smoke`, `warning`, `not_evaluated`, `en cours`,
     `interrompu`, `terminé`) ; compteur harmonisé sur le terme canonique
     `run(s)` du glossaire.

4. **Replay : réglages archivés du run** (complément D1)
   - En replay d'un run archivé, restituer **en lecture seule** les réglages
     utilisés lors du test depuis les artefacts (`meta.json`) : provider/modèle/
     `thinking` par agent (y compris `requested_model`), provider/modèle par
     défaut du run, `bounds`, `max_tokens_per_turn`, `request_timeout_s`, mode
     d'exécution.
   - Ne jamais dépendre de la config globale courante ni de la disponibilité du
     catalogue : si la config globale a changé ou si le modèle/provider n'existe
     plus, afficher malgré tout les valeurs archivées, sans erreur, sans écrasement
     et **sans modifier la config globale**.
   - Les vues de replay (Console/agents, résumé, Historique) ne présentent pas la
     config courante ni les valeurs « défaut » du scénario courant comme les
     réglages du run ; l'onglet Test en replay affiche les réglages résolus du run
     ou signale que la définition TOML a changé/disparu (fallback meta).
   - Critère observable : ouvrir un run archivé dont `meta.inference`/provider/
     model diffèrent de la config courante (et/ou modèle absent du catalogue) →
     valeurs archivées affichées (dont `thinking`), aucune erreur, config globale
     inchangée ; tests dédiés.

5. **Vérification et qualité**
   - Mesures Playwright/Firefox aux largeurs de référence (1600, 1440, 1280,
     1157, 1024, 900, 800, 700 px — couvrant les zooms 100/133/166 %) pour le
     bandeau sur une ligne et la bottom bar (sticky + scroll sidebar) ;
   - tests Vitest (composants) et pytest (API/observabilité) ; `./check.sh` au
     vert ; validation IRL utilisateur.

### Exclus (hors périmètre)

- Toute mutation de la config globale au replay (la Console reste en **lecture
  seule** des artefacts) et toute forme de relance/ré-exécution depuis
  l'Historique (la relance reste dans « Piloter »).
- Suppression, archivage ou export de runs.
- Tri par colonne, pagination, recherche plein texte, comparaison de runs,
  relance depuis l'Historique.
- Icônes settings de la bottom bar (structure prévue à terme, non implémentée
  ici) ; refonte des autres onglets et du panneau « Piloter ».
- Nouveau design system global ou changement de charte hors retouches ciblées.
- Modification du format des artefacts de run (`meta.json`, `report.json`) :
  l'API/UI s'adaptent aux artefacts existants.

## 3. Contraintes techniques

- **Stack** : Python 3.13 / FastAPI (`thering/console/api`), frontend
  React/Vite + Vitest (`thering/console/web/src`), pas de nouvelle dépendance
  sans justification. Playwright/Firefox est un outil de vérification présent sur
  le poste (hors dépendance du dépôt ; skill à venir, cf. `BACKLOG.md`).
- **Qualité** : ruff + format, mypy `--strict` sur `src/ai_studio/`, Vitest,
  `./check.sh` au vert à chaque ticket (frontend buildé avant pytest).
- **Architecture** : `docs/ARCHITECTURE.md` et `tests/test_architecture.py` ;
  `thering.console` n'importe jamais `katia` ; aucun chemin/nom legacy
  (`docs/LEGACY.md`, C-012).
- **C-001 / C-006** : vérifier la forme réelle des artefacts et des appelants de
  `/api/runs` ; inventorier les patrons existants (`Select.jsx`, `styles.css`,
  panneaux voisins) avant de créer un format nouveau.
- **C-013** : tickets créés uniquement après validation du présent PRD.
- **Gouvernance** : un ticket = un commit référencé `[PRD-002/TICKET-NN]`,
  `STATUS.md` à jour à chaque jalon (C-009), arrêts C-003.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Tri par colonne (date, verdict, test) | écarté pour ce PRD | l'API renvoie les runs triés globalement par date ; réévaluer après usage |
| Pagination de la liste | écarté | volume local faible ; à revoir si la liste devient longue |
| Recherche plein texte sur les runs | écarté | hors périmètre d'une refonte simple |
| Comparaison de deux runs | écarté | idée produit à mûrir |
| Export CSV/JSON de l'historique | écarté | Console en lecture seule ; script dédié possible plus tard |
| Suppression/archivage de runs depuis l'UI | écarté | écriture hors contrat lecture seule |
| Relance d'un run depuis l'Historique | écarté | la relance reste dans « Piloter » |
| Icônes settings dans la bottom bar | écarté | prévu à terme, hors de ce PRD |
| Infobulles natives (`title`) : défaut de bordure/rendu, unification | reporté au vivier | non corrigeable en CSS (rendu Firefox/GTK) ; entrée BACKLOG « Console — Infobulles unifiées » (2026-12-25) |

## 5. Points ouverts et décisions

### Décisions tranchées par le demandeur (2026-12-25)

- **D1** : afficher le provider/modèle du run dans l'Historique (provider/modèle
  principal, ellipsis si besoin) ; vérifier/assurer la restitution des réglages
  archivés en replay.
- **D2** : retirer l'onglet `Historique` des tabs et le bouton de la section
  « Run » ; ajouter une **bottom bar sticky** dans la sidebar (icône Historique,
  autres icônes d'action à terme).
- **D3** : fonctions retenues — filtrer/retrouver, Ouvrir en replay, Live,
  Arrêter (run actif), Rafraîchir ; pas de relance.
- **D4** : bandeau sur une ligne aux largeurs usuelles (≥ 1024 px), wrap sous
  ~900 px ; 3 filtres + compteur + Rafraîchir ; pas de tri par colonne.
- **D5** : tri global par `started_at` décroissant ; `Quand` issu de
  `started_at` (fallback nom de dossier).
- **D6** : affichage provider/modèle compact agrégé, fallback meta puis « — ».
- **D7** : actions `Ouvrir` / `Live` / `Arrêter` / `Rafraîchir`, rien d'autre.
- **D8** : libellés français cohérents, badges alignés, compteur `run(s)`.
- **A1–A3** : exclusions du §2 et §4 ; PRD direct sans étude UX préalable ;
  vérification UI adossée à des mesures Playwright aux largeurs de référence.

### Décision confirmée à la validation (2026-12-25)

1. **« Réglages restaurés en replay »** — confirmé par le demandeur : restitution
   **en lecture seule** des réglages archivés du run depuis `meta.json` (dont
   `thinking` et les modèles disparus du catalogue), sans modifier la config
   globale et sans relance. La ré-application effective à la config globale ou
   une relance avec les réglages du run reste hors périmètre (Console en lecture
   seule ; relance dans « Piloter »).

## 6. Journal de clôture (2026-12-25)

- **T01–T04** implémentés et validés en mode autonome (`5ca9212`, `10e9c90`,
  `c559f67`, `13f8f42`) + retouches IRL sur T03 (bandeau, tableau, actions,
  infobulles, scroll limité au tableau).
- **Validation IRL** utilisateur le 2026-12-25 : bottom bar sticky + ouverture
  Historique, bandeau/filtres, tri chronologique et colonnes, actions
  `Live`/`Arrêter`/`Ouvrir`, replay des réglages archivés, infobulle `Agents`
  (`défaut` si fiche muette) ; mission du PRD remplie.
- **Mesures Playwright finales** : bandeau sur 1 ligne de 1600 à 1024 px
  (34 px), wrap 900/800 ; bottom bar à `bottom = hauteur viewport` (47 px) à
  1440×900, 1440×480 et 1024×600 ; scroll vertical limité au tableau
  (`th` sticky 182 px, toolbar 135–169 px).
- **Hors périmètre reporté** : défaut de rendu de l'infobulle native `title`
  (bordure droite rognée selon la largeur, cas 3 agents en `défaut`) — rendu
  navigateur/GTK non corrigeable en CSS ; entrée BACKLOG « Console — Infobulles
  unifiées » (2026-12-25).
- **Gate final** : `./check.sh` vert (914 pytest / 1 skipped, 93 Vitest,
  ruff/format/mypy ✓).
- **Merge** : non effectué — en attente de l'accord explicite de l'utilisateur
  (C-003).
