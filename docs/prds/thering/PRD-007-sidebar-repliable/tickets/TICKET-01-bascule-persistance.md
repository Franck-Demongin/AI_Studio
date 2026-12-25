# TICKET-01 — Sidebar repliable : bascule, persistance localStorage, animation

- PRD : PRD-007-sidebar-repliable
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Rendre la sidebar de la Console repliable/dépliable (dépliée par défaut, état
persisté dans `localStorage` via un objet JSON extensible), avec animation
ease-out, poussée du contenu, et repli masqué sous 900 px.

## Périmètre

- **Préférences UI locales** : nouveau module minimal
  `src/ai_studio/thering/console/web/src/uiPrefs.js` :
  - clé `localStorage` dédiée (proposée `ai-studio.console.ui`) ;
  - objet JSON extensible `{"sidebar":{"collapsed":bool}}` pour accueillir
    d'autres options UI de ce type (pas de bibliothèque d'état, pas de contexte
    React global, pas de schéma/migration versionné) ;
  - `read` sûr : clé absente, JSON invalide, forme inattendue ou `localStorage`
    indisponible/erreur → défauts (`collapsed: false`), jamais de crash ;
  - `write` qui fusionne/écrit l'objet courant sans écraser les autres clés
    futures ;
  - tests dédiés `uiPrefs.test.js` (défauts, lecture, écriture, JSON corrompu,
    `localStorage` indisponible).
- **État et bascule dans `App.jsx`** :
  - état initial `sidebarCollapsed` lu depuis `uiPrefs` (défaut **déplié**) ;
  - bouton d'ouverture/fermeture en **en-tête fixe** de la sidebar (au-dessus de
    la zone scrollable), icône `PanelLeftClose` dépliée / `PanelLeftOpen`
    repliée, `aria-label` « Replier la barre latérale » / « Déplier la barre
    latérale », `aria-expanded` ;
  - au clic : mise à jour de l'état + écriture `uiPrefs` ; rechargement →
    état restauré.
- **Layout animé et poussée du contenu** (`styles.css`) :
  - dépliée : largeur 300 px (inchangé) ; repliée : rail ~52 px ;
  - transition `width`/`grid-template-columns` ~200 ms **ease-out** ; aucune
    animation avec `prefers-reduced-motion: reduce` ;
  - le contenu principal (`main`) est poussé/réajusté sans recouvrement (pas
    d'overlay), aucun débordement horizontal.
- **Responsive ≤ 900 px** : conserver l'empilement actuel ; bouton de repli
  **masqué** et sidebar rendue **dépliée** (état replié ignoré visuellement
  sans écraser la préférence persistée).
- **Tests `App.test.jsx`** : déplié par défaut, clic → replié + `aria-expanded`
  + écriture `localStorage`, rendu initial depuis `localStorage` replié,
  JSON invalide → déplié, comportement ≤ 900 px (selon implémentation retenue,
  `matchMedia` stubé ou couvert par CSS/vérif visuelle T04).

Hors périmètre : icônes Modèle/Run et pop-up (T02), bottom bar verticale et
style sans background/border (T03), vérification visuelle/clôture (T04).

## Critères d'acceptation

- [ ] Sidebar dépliée par défaut (300 px) ; clic sur le bouton → repliée
      (rail ~52 px) / dépliée, animé en ease-out, contenu poussé sans overlay.
- [ ] État persisté dans `localStorage` (objet JSON extensible, clé dédiée) ;
      rechargement → état restauré ; absent/corrompu/indisponible → déplié sans
      crash.
- [ ] `prefers-reduced-motion: reduce` désactive l'animation.
- [ ] ≤ 900 px : empilement actuel conservé, bouton de repli masqué, sidebar
      dépliée, préférence persistée non écrasée.
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-007/TICKET-01]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Créer `uiPrefs.js` (objet defaults + lecture/écriture fusionnées, try/catch)
  et ses tests ; aucune dépendance.
- Ajouter l'état `sidebarCollapsed` dans `App.jsx` (initialisation paresseuse
  depuis `readUiPrefs`) et le bouton toggle en en-tête d'`aside`.
- Piloter le layout par classe d'état sur `aside`/`.body` et transition CSS
  ease-out ; gérer `prefers-reduced-motion` ; média query ≤ 900 px (masquage
  du bouton + sidebar forcée dépliée, ou `matchMedia` pour l'état effectif).
- Adapter les tests App existants si la structure de l'`aside` change (les
  sélecteurs `.sidebar-bottom-bar button[aria-label="Historique"]` restent
  stables).

## Notes / décisions

- PRD §5 point 1 tranché : ouverte par défaut, persistance `localStorage` dans
  une structure JSON extensible sans sur-ingénierie.
- PRD §5 point 2 tranché : ≤ 900 px, comportement actuel conservé, bouton de
  repli masqué.
- Défauts validés : rail ~52 px, animation ~200 ms ease-out, toggle
  `PanelLeftClose`/`PanelLeftOpen`, `prefers-reduced-motion`.
- **Journal (2026-12-25)** : `uiPrefs.js` créé (clé `ai-studio.console.ui`,
  défauts `{sidebar:{collapsed:false}}`, lecture/écriture sûres et fusion
  préservant les clés inconnues) + `uiPrefs.test.js` (5 tests) ; `App.jsx` :
  état `sidebarCollapsed` initialisé depuis `readUiPrefs`, bouton toggle en
  `sidebar-head` (`aria-expanded`, libellés replier/déplier), hook
  `useNarrowViewport` (`matchMedia` ≤ 900 px → rendu déplié, bouton masqué,
  préférence persistée intacte) ; `styles.css` : `.body.sidebar-collapsed`
  (52 px) + transition `grid-template-columns` 0.2s ease-out, `sidebar-head`,
  `.sidebar-toggle`, masquage `.sidebar-scroll` replié, media query ≤ 900 px
  prioritaire, `prefers-reduced-motion` désactive la transition. Tests App :
  bascule + persistance/rechargement, JSON corrompu → dépliée, ≤ 900 px.
  116 Vitest verts, lint Biome 0 diagnostic.
