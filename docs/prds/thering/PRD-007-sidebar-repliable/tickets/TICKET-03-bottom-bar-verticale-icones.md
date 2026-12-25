# TICKET-03 — Bottom bar verticale sticky et icônes sans background/border

- PRD : PRD-007-sidebar-repliable
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : TICKET-01, TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Rendre la bottom bar de la sidebar verticale et toujours sticky en bas du
viewport, et donner aux icônes (ouverture/fermeture, Modèle, Run, History) un
rendu sans background ni bordure tout en conservant une zone d'action
équivalente.

## Périmètre

- **Bottom bar verticale** (`styles.css`, `SidebarBottomBar.jsx` si structure) :
  - `.sidebar-bottom-bar` en colonne (`flex-direction: column`), centrée sur la
    largeur de la sidebar/rail, padding/gap resserrés (~6–8 px) ;
  - ancrée en bas du viewport de la sidebar et jamais masquée par le scroll de
    `.sidebar-scroll` (état déplié et replié) — équivalent `sticky bottom: 0`
    ou flex-none en pied de colonne sidebar ;
  - conserve l'icône `Historique` : `aria-label="Historique"`, état actif `.on`
    / `aria-current="page"`, action `setTab('history')`, classe
    `.sidebar-bar-btn` et sélecteur `.sidebar-bottom-bar button[aria-label=
    "Historique"]` (tests + recettes `smoke`/`history`) ;
  - structure verticale prête pour de futures icônes (aucune n'est ajoutée).
- **Icônes sans background ni bordure** (toggle T01, Modèle/Run T02, History) :
  - fond transparant, `border: 0` (aucune bordure visible au repos) ;
  - zone d'action équivalente ~34–36 px (boutons carrés, `padding: 0`,
    centrage de l'icône) ;
  - hover par couleur/opacité uniquement (pas de fond ni de bordure) ;
  - `:focus-visible` conservé (outline accent) pour l'accessibilité ;
  - neutraliser les règles globales `button` / `button:hover` (fond
    `var(--panel)`, bordure `var(--line)`) sur ces boutons ;
  - `Tooltip`/`aria-label` conservés.
- **Tests** :
  - adapter `SidebarBottomBar.test.jsx` si le markup/classes évoluent (état
    actif, callback, libellé accessible inchangés) ;
  - `App.test.jsx` : icônes présentes dans les deux états (bottom bar), aucune
    régression de navigation Historique ;
  - vérification des styles calculés en Playwright prévue au T04 (Vitest jsdom
    ne charge pas les feuilles CSS).

Hors périmètre : ajout de nouvelles icônes dans la bottom bar, bascule/
pop-up (T01/T02), refonte du widget Historique.

## Critères d'acceptation

- [ ] `.sidebar-bottom-bar` verticale (icônes empilées), ancrée en bas du
      viewport sidebar dans les états déplié et replié, non masquée par le
      scroll de la sidebar.
- [ ] Icône Historique : libellé accessible, état actif et navigation
      inchangés ; sélecteurs des tests/recettes conservés.
- [ ] Boutons d'icône ouverture/fermeture, Modèle, Run, History : fond
      transparent, aucune bordure, zone d'action ≥ ~34 px, hover par couleur,
      `:focus-visible` visible, tooltips/`aria-label` présents.
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-007/TICKET-03]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Modifier `.sidebar-bottom-bar` en colonne (largeur rail/expand, alignement
  centré) en conservant le positionnement sticky en pied d'`aside`.
- Introduire une classe commune d'icône sidebar (ex. `.sidebar-icon-btn`,
  conservée en complément de `.sidebar-bar-btn` pour History) : fond
  transparent, border 0, taille 34×34/36×36, hover couleur seule,
  `:focus-visible` outline accent ; surcharger le hover global `button:hover`.
- Vérifier visuellement en T04 (styles calculés via Playwright) et adapter les
  tests de composant si nécessaire.

## Notes / décisions

- Demande du demandeur : bottom bar verticale, toujours sticky en bas ; icônes
  ouverture/fermeture, Modèle, Run, History sans background ni border mais avec
  zone d'action équivalente.
- PRD §3 : conserver `.sidebar-bottom-bar`, `.sidebar-bar-btn` et
  `button[aria-label="Historique"]` pour les tests et recettes existants.
- **Journal (2026-12-25)** : `.sidebar-bottom-bar` en colonne centrée
  (`flex-direction: column`, gap 6, padding 6px 0, sticky bottom conservé) ;
  règle commune `.sidebar-toggle, .sidebar-icon-btn, .sidebar-bar-btn` :
  34×34, fond transparent, `border: 0`, `border-radius: 8px`, hover couleur
  accent sans fond/bordure (spécificité supérieure au hover global), outline
  `focus-visible` accent, état actif `.on` par couleur seule ; styles
  dupliqués supprimés. Tests App : classes `sidebar-toggle`,
  `sidebar-icon-btn`, `sidebar-bar-btn` vérifiées. 117 Vitest verts, lint 0
  diagnostic ; styles calculés à vérifier en T04 (Playwright).
