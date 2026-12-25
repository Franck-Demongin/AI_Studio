# PRD-007 — Sidebar repliable de la Console TheRing

> Exigences d'une initiative `feat` (`docs/prds/thering/`). Dossier : `PRD.md` +
> `tickets/TICKET-NN-*.md`.
> État : **terminé** (2026-12-25 — 4/4 tickets validés, validé IRL, **mergé sur
> `main`** (merge `60bb1e9`, branche `feat/sidebar-repliable`)).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Origine : vivier `BACKLOG.md` — « Console — sidebar repliable » (2026-12-25,
> demande explicite du demandeur) ; cadrage 2026-12-25.

## 1. Contexte et objectif

La sidebar de la Console TheRing est aujourd'hui **fixe et toujours affichée**.
Le demandeur souhaite une sidebar **escamotable** pour libérer de l'espace au
contenu principal tout en gardant les actions accessibles repliée.

**Constats vérifiés** (code `console/web/src`, 2026-12-25) :

- **Layout** (`App.jsx`, `styles.css`) : `<div className="body">` est une grille
  `grid-template-columns: 300px 1fr` (surcharge finale du `280px` initial) ;
  `<aside>` contient un `.sidebar-scroll` (flex 1, `overflow-y: auto`) puis
  `SidebarBottomBar`. Aucun état ni bouton de repli n'existe.
- **Contenu de la sidebar** : `ModelSettings` (section `.model-settings`,
  réglage `thinking`) + section `.selected-run` (« Run » : pilule run actif,
  run sélectionné, réglages d'inférence, verdict, ou « Aucun run sélectionné »).
  La section « Piloter » est commentée dans `App.jsx` (PRD-006).
- **Bottom bar** : `.sidebar-bottom-bar` est horizontale (`display: flex`,
  `gap: 8px`), `position: sticky; bottom: 0`, fond `var(--bg)`, bordure haute,
  et contient l'icône `Historique` (`SidebarBottomBar.jsx`). `.sidebar-bar-btn`
  (34×30) hérite du fond `var(--panel)` et de la bordure `var(--line)` du
  bouton global.
- **Icônes** : `lucide-react` est déjà dépendancié et centralisé dans
  `icons.js` (`History` exportée ; `Brain` et `Activity` déjà utilisées ailleurs).
- **Tests et outil visuel** : 109 Vitest (dont `SidebarBottomBar.test.jsx`,
  `App.test.jsx` qui cible `.sidebar-bottom-bar button[aria-label="Historique"]`) ;
  recettes `console-ui-check` `smoke` (présence `aside` + bottom bar) et
  `history` (bottom bar ancrée au bas du viewport, cliquable).

**Objectif unique et vérifiable** : la sidebar de la Console est repliable par un
bouton d'ouverture/fermeture ; l'ouverture et la fermeture sont animées en
ease-out ; son état est **persisté dans `localStorage`** (objet JSON extensible,
sidebar **dépliée par défaut**) ; dépliée elle pousse le contenu (largeur
300 px) et montre les widgets actuels ; repliée elle forme un rail d'icônes
étroit avec, sous le bouton d'ouverture, les icônes **Modèle** et **Run**
ouvrant des pop-up présentant l'équivalent des widgets actuels ; la bottom bar
est verticale et toujours sticky en bas ; les icônes (ouverture/fermeture,
Modèle, Run, History) n'ont ni background ni border mais conservent une zone
d'action équivalente ; aux largeurs ≤ 900 px le comportement empilé actuel est
conservé (bouton de repli masqué) ; `./check.sh` vert + vérification visuelle.

## 2. Périmètre

### Inclus

1. **Bascule dépliée / repliée et persistance**
   - Bouton d'ouverture/fermeture en haut de la sidebar, toujours visible en
     desktop (icône dédiée, `aria-label` explicite, état `aria-expanded`).
   - Dépliée : largeur actuelle (300 px), contenu actuel de la sidebar
     (`ModelSettings`, section « Run », bottom bar) inchangé sur le fond.
   - Repliée : rail étroit (~52 px, cible à confirmer §5), les widgets ne sont
     plus rendus dans le flux ; seules les icônes sont visibles.
   - **Pousse le contenu** : la largeur de la sidebar dans le layout est animée
     et le contenu principal se réajuste sans recouvrement (pas de tiroir
     overlay).
   - Animation d'ouverture/fermeture en **ease-out** ; mouvement désactivé si
     `prefers-reduced-motion: reduce`.
   - **Persistance locale** : l'état replié/déplié est enregistré dans
     `localStorage` sous une clé dédiée, dans un **objet JSON extensible** pour
     accueillir d'autres préférences UI de ce type (ex.
     `{"sidebar":{"collapsed":true}}`), sans framework générique ni
     sur-ingénierie ; **dépliée par défaut** si clé absente, JSON invalide,
     forme inattendue ou `localStorage` indisponible (aucun crash, fallback
     silencieux).
   - **Responsive ≤ 900 px** : comportement actuel conservé (sidebar en colonne
     300 px — la règle d'empilement `@media` antérieure était neutralisée par
     la cascade CSS, comportement réel constaté et préservé), bouton de repli
     **masqué** et sidebar rendue dépliée (état replié ignoré visuellement sans
     écraser la préférence persistée).
   - Critères observables : clic sur le bouton → largeur de la sidebar et zone
     principale animées en ease-out ; aucune superposition du contenu ; aucun
     débordement horizontal ; rechargement → état replié restauré depuis
     `localStorage` ; clé absente/corrompue → dépliée ; ≤ 900 px → empilement
     actuel, pas de bouton de repli.

2. **Rail replié : icônes Modèle et Run + pop-up**
   - Repliée, sous le bouton d'ouverture : icônes **Modèle** et **Run**.
   - Chaque icône ouvre une **pop-up** (non modale) présentant l'équivalent du
     widget actuel :
     - **Modèle** → contenu de `ModelSettings` (config globale courante,
       réglage `thinking`, effectif, erreurs/confirmation) avec les mêmes
       données, verrouillage pendant un run et comportement (`onChanged`) ;
     - **Run** → contenu de la section « Run » (pilule run actif, run
       sélectionné avec date/mode/id/réglages/verdict, ou « Aucun run
       sélectionné »).
   - Une seule pop-up ouverte à la fois ; fermeture au clic extérieur, à
     `Échap`, au re-clic sur l'icône ou au dépliage de la sidebar ; ancrage à
     droite du rail sans être rognée par `overflow: hidden` de la sidebar
     (patron portail `Select`/`Tooltip`/`ProviderMenu`).
   - Critères observables : repliée, clic icône Modèle/Run → pop-up avec le
     contenu widget équivalent ; `Échap`/clic extérieur → fermeture ; une seule
     pop-up à la fois ; aucune régression de fonctionnalité (thinking, run
     sélectionné).

3. **Bottom bar verticale et toujours sticky en bas**
   - `.sidebar-bottom-bar` passe en colonne verticale (`flex-direction: column`),
     ancrée en bas du viewport de la sidebar et jamais masquée par le scroll de
     `.sidebar-scroll` (état déplié comme replié).
   - Conserve l'icône `Historique` (même `aria-label`, même état actif
     `.on`/`aria-current="page"`, même action `setTab('history')`), structure
     prête pour de futures icônes.
   - Critères observables : icônes empilées verticalement ; bottom bar au bas du
     viewport dans les deux états ; défilement du contenu sidebar sans déplacer
     la bottom bar ; clic Historique toujours fonctionnel.

4. **Style des icônes sans background ni border**
   - Icônes d'ouverture/fermeture, Modèle, Run et History : fond transparent,
     aucune bordure visible au repos, **zone d'action équivalente** (même
     surface cliquable ~34–36 px). Retour visuel au survol/focus par la couleur
     ou l'opacité (sans fond ni bordure), outline `focus-visible` conservé pour
     l'accessibilité.
   - Critères observables : styles calculés (`background` transparent, `border`
     absent/0) sur les 4 boutons d'icône ; surface d'action ≥ ~34 px ; tooltips
     existants (`Tooltip`) conservés.

5. **Tests et vérification**
   - Vitest : adapter les tests existants touchés (`App.test.jsx`,
     `SidebarBottomBar.test.jsx`) et couvrir : bascule + `aria-expanded` +
     classes d'état, persistance `localStorage` (lecture/écriture, JSON
     invalide/absent → défauts), rendu des icônes repliées, ouverture/fermeture
     des pop-up Modèle/Run (contenu équivalent, une seule à la fois,
     `Échap`/clic extérieur, fermeture au dépliage), bottom bar
     verticale/sticky, boutons d'icône sans bordure/fond, verrouillage pendant
     un run, comportement ≤ 900 px.
   - `console-ui-check` : recettes `smoke` et `history` maintenues vertes
     (sélecteurs bottom bar conservés) + recette ponctuelle sidebar (mesure de
     la largeur animée, poussée du contenu, persistance au rechargement,
     absence de débordement horizontal, pop-up Modèle/Run, bottom bar sticky,
     styles d'icônes, ≤ 900 px bouton masqué) aux largeurs 1440/1024/900.
   - `./check.sh` vert (lint Biome, build Vite, Vitest, pytest, mypy strict,
     ruff/format).

### Exclus (hors périmètre)

- Toute modification de fond : API, runtime, scénarios, protocole SSE, logique
  de lancement ou de run.
- Refonte du contenu ou du comportement interne de `ModelSettings`, de la
  section « Run », de l'Historique, des onglets, du `Header`/`ProviderMenu` ou
  des vues Console/Scène/Timeline/Forum.
- Tiroir en overlay (la sidebar pousse le contenu) ; nouvelle dépendance JS.
- Refonte mobile/responsive complète : sous 900 px le comportement actuel
  empilé est conservé et le bouton de repli est masqué.
- Changement du design system global / de la charte.
- Suppression du code « Piloter » commenté (PRD-006) ou réactivation.
- Persistance serveur / config : aucune nouvelle clé de configuration serveur ;
  les préférences UI restent locales au navigateur (`localStorage`).

## 3. Contraintes techniques

- **Stack** : React/Vite + Vitest (`thering/console/web/src`), `lucide-react`
  déjà présent ; Biome (`npm run lint`) + `./check.sh` vert à chaque ticket.
- **Architecture** : `docs/ARCHITECTURE.md` / `tests/test_architecture.py` ;
  aucun nom/chemin legacy (C-012).
- **C-001/C-006** : faits vérifiés ci-dessus ; réutiliser les patrons existants
  (portail `Select`/`Tooltip`/`ProviderMenu`, `Tooltip`, styles `styles.css`)
  plutôt que d'inventer. La section « Run » inline dans `App.jsx` peut être
  extraite en composant partagé si nécessaire pour être rendue à l'identique
  dans la pop-up.
- **Sélecteurs stables** : conserver `.sidebar-bottom-bar`,
  `button[aria-label="Historique"]`, `.sidebar-bar-btn` pour les tests et
  recettes existants.
- **Préférences UI** : module client unique et minimal (ex. `uiPrefs.js`)
  encapsulant la clé `localStorage` (proposée `ai-studio.console.ui`), la
  lecture sûre (try/catch, fallback défauts) et l'écriture d'un objet JSON
  extensible `{"sidebar":{"collapsed":bool}}` ; pas de contexte React
  global ni de bibliothèque d'état ; ajouter une préférence = ajouter une clé
  dans l'objet et un défaut.
- **Gouvernance** : un ticket = un commit `[PRD-007/TICKET-NN]`, `STATUS.md` à
  jour (C-009), arrêts C-003 ; aucun merge vers `main` sans accord explicite.
- **C-013** : aucun ticket avant validation du présent PRD.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Tiroir en overlay (sidebar flottante par-dessus le contenu) | écarté | demandé : la sidebar pousse le contenu |
| Raccourci clavier global de repli | écarté | non demandé ; à réévaluer après usage |
| Réorganisation/refonte des widgets Modèle et Run | écarté | pop-up = équivalent des widgets actuels |
| Icônes supplémentaires dans la bottom bar (settings, etc.) | écarté | structure prête, hors périmètre |
| Refonte mobile complète de la Console | écarté | ≤ 900 px : comportement empilé actuel conservé, repli masqué |
| Bibliothèque/framework de préférences UI (schéma versionné, migration, store global) | écarté | objet JSON `localStorage` minimal et extensible, sans sur-ingénierie |

## 5. Points ouverts

### Bloquants

1. **État initial et persistance** — **tranché (2026-12-25)** : sidebar
   **ouverte/dépliée par défaut** ; état persisté dans `localStorage` via une
   **structure JSON extensible** pour les options UI de ce type, sans
   sur-ingénierie (clé et forme proposées en §3 ; fallback silencieux aux
   défauts si absent/corrompu/indisponible).
2. **Largeurs ≤ 900 px** — **tranché (2026-12-25)** : conserver le comportement
   actuel et **masquer le bouton de repli** sous 900 px (sidebar rendue
   dépliée, sans écraser la préférence persistée) ; vérification visuelle
   ciblée 1440/1024/900. Constat T04 : le comportement réel était une colonne
   sidebar 300 px (règle `@media` d'empilement neutralisée par la cascade CSS) —
   préservé tel quel, bouton masqué, repli ignoré.

### Non bloquants (défauts proposés, veto-ables)

> **Validés par le demandeur (2026-12-25)** : « Ok pour le reste. »

- **Largeurs et animation** : dépliée 300 px (inchangé), repliée ~52 px ;
  transition `width`/`grid-template-columns` ~200 ms `ease-out` ; aucune
  animation si `prefers-reduced-motion: reduce`.
- **Bouton d'ouverture** : en-tête fixe de la sidebar (hors zone scrollable),
  icône `PanelLeftClose` dépliée / `PanelLeftOpen` repliée (ou
  `ChevronLeft`/`ChevronRight`), `aria-expanded` + `aria-label` « Replier la
  barre latérale » / « Déplier la barre latérale ».
- **Icônes du rail** : `Brain` pour Modèle, `Activity` pour Run (déjà utilisées
  dans le projet), `History` pour la bottom bar ; tooltips `Modèle` / `Run` /
  `Historique`.
- **Pop-up** : panneau ~320 px ancré à droite du rail, hors flux, portail /
  positionnement fixe (non rogné), fond `var(--panel)`, bordure `var(--line)`,
  ombre ; `role="dialog"` non modal (ou `aria-label`), titres « Modèle » /
  « Run » ; ne s'ouvre qu'en état replié ; fermées au dépliage.
- **Zone d'action des icônes** : boutons ~34×34 px (36×36 proposé), fond
  `transparent`, `border: 0`, `border-radius` conservé pour le focus ; hover par
  couleur (`--accent`/`--text`) sans fond ; `:focus-visible` outline accent.
- **Bottom bar verticale** : padding/gap resserrés (~6–8 px), largeur du rail,
  `border-top` conservée en séparateur horizontal ; positionnement équivalent
  `sticky bottom: 0` (ou flex-none en pied de colonne sidebar) garantissant le
  maintien en bas du viewport pendant le scroll.
- **Extraction** : si la section « Run » est extraite dans un composant
  (`SidebarRunSection` ou équivalent), aucun changement de markup/classes
  `.selected-run*` afin de préserver tests et styles.

### Arbitrage (tranché par l'agent, signalé)

- Branche `feat/sidebar-repliable` ; périmètre `thering/` (Console).
- Les identifiants/classes existants de la bottom bar et le sélecteur
  `button[aria-label="Historique"]` sont conservés pour ne pas casser les
  recettes `smoke`/`history`.

## 6. Validation

- **Validation du demandeur (2026-12-25)** :
  - Point 1 : « ouverte par défaut, persistance de l'état dans localStorage
    (prévoir une structure JSON extensible pour stocker les options de ce type,
    sans over-engineering) » → intégré §2.1, §3 et TICKET-01.
  - Point 2 : « ok » → comportement ≤ 900 px conservé, bouton de repli masqué.
  - « Ok pour le reste » → défauts non bloquants validés.
- **Tickets créés (2026-12-25)** : T01–T04 (aucun code avant validation,
  C-013 respecté).

## 6 bis. Journal T04 — vérification et clôture

- **Implémentation (2026-12-25, branche `feat/sidebar-repliable`)** :
  - T01 `19c940d` : `uiPrefs.js` + bascule repli/déplié, persistance
    `localStorage` JSON extensible, transition `grid-template-columns` 0.2s
    ease-out, poussée du contenu, ≤ 900 px bouton masqué/repli ignoré.
  - T02 `a33d980` : `SidebarRunSection` extrait, `SidebarPopover` portail
    ancré au rail, icônes `Brain` (Modèle) / `Activity` (Run), pop-up
    équivalentes `ModelSettings`/Run, fermeture extérieur/Échap/re-clic/
    dépliage, une seule pop-up.
  - T03 `cb4a37e` : bottom bar verticale sticky, icônes transparentes sans
    bordure 34×34 (hover couleur, `focus-visible` accent).
- **Vérification visuelle `console-ui-check`** (Console isolée fixtures,
  largeur 1440/1024/900 + largeurs standard) :
  - `smoke` : PASS — 7 largeurs, 21 checks, captures
    `/tmp/console-ui-prd007-smoke/`.
  - `history` : PASS — 7 largeurs, 28 checks (bottom bar sticky à toutes les
    largeurs), captures `/tmp/console-ui-prd007-history/`.
  - `provider-menu` : PASS — 7 largeurs, 49 checks, captures
    `/tmp/console-ui-prd007-provider/`.
  - recette ponctuelle `sidebar` (supprimée après exécution) : PASS — 54 checks
    aux largeurs 1440/1024/900 (largeurs 300↔52 px, transition ease-out 0.2s,
    poussée `main`, persistance/rechargement, JSON corrompu → déplié,
    `prefers-reduced-motion` transition 0s, pop-up Modèle/Run non rognées et
    fermetures, icônes computed `rgba(0,0,0,0)`/`border 0px`/34×34, bottom bar
    `column` sticky à 900, ≤ 900 px bouton masqué/repli ignoré/préférence
    conservée) ; captures
    `/tmp/console-ui-prd007-sidebar/sidebar-{1440,1024,900}-*.png`.
- **Correctif découvert en T04** : replié, la bottom bar n'était plus ancrée en
  bas du viewport (`bottom=239`) car `.sidebar-scroll { display:none }`
  supprimait le ressort flex ; ajout `margin-top: auto` sur
  `.sidebar-bottom-bar` → `bottom=900` en déplié et replié (1440/1024),
  re-vérifié PASS.
- **Gate final** : `./check.sh` vert (lint Biome, build Vite, 117 Vitest,
  ruff/format, mypy `--strict`, 914 pytest / 1 skipped).
- **Retours IRL (2026-12-25)** : icône d'ouverture/fermeture adoucie
  (`--muted`, opacité 0.55, hover/focus accent+opacité 1) ; dépliée, icône de
  fermeture alignée à droite et icône Historique alignée à gauche (centrées
  repliées) — vérifié `sidebar-irl` 13 checks PASS (1440/1024/900) + `smoke` /
  `history` PASS, captures `/tmp/console-ui-prd007-irl/`.
- **Ajustements finaux (2026-12-25, validés IRL)** : icônes `Brain`/`Activity`
  reprises dans les cartes Modèle/Run dépliées (et pop-up) ; Hero tab Test
  recentré sur le contenu (`max-width: 600px`, titre/lead/form centrés sur
  `main`) ; en-tête de fiche Test débarrassé du padding hérité du `header`
  global (`.scenario-head { padding: 0; border-bottom: 0 }`) — recette
  ponctuelle 15 checks PASS (1440/1024/900) + `smoke`/`history` PASS, captures
  `/tmp/console-ui-prd007-final/`.
- **Validation IRL** : **validée par le demandeur (2026-12-25)** — « Tests IRL
  au vert, PRD validé. » Clôture effectuée sur la branche ; **merge vers `main`
  effectué le 2026-12-25 après accord explicite** (C-003) — merge commit
  `60bb1e9`.
