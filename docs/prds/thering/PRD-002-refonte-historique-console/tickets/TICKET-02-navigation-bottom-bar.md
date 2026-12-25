# TICKET-02 — Navigation : sortir Historique des onglets et bottom bar sticky de la sidebar

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (frontend)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Retirer `Historique` des onglets et le bouton de la section « Run », et ajouter une
bottom bar sticky dans la sidebar portant une icône `Historique` qui ouvre la vue
Historique.

## Périmètre

- `App.jsx` : retirer `['history', 'Historique']` de `TABS` ; retirer le bouton
  `Historique` de la section « Run » ; conserver la vue Historique accessible via
  la bottom bar (`headerTitle`/`headerSubtitle` et rendu `RunHistory` inchangés
  sur le fond) ; `Ouvrir` un run bascule sur Console (existant).
- Nouveau composant bottom bar (ex. `components/SidebarBottomBar.jsx`) + styles :
  barre en bas de la sidebar, **sticky en bas du viewport**, non masquée par le
  scroll de la sidebar ; icône `History` (lucide), `aria-label`/`title`
  « Historique », état actif ; structure prête pour d'autres icônes (settings plus
  tard, non implémentées).
- Layout sidebar : `aside` en colonne flex avec zone de contenu scrollable et
  bottom bar `flex: none` en bas (`styles.css`) — la barre reste visible quand le
  contenu de la sidebar défile.
- Tests Vitest (`App.test.jsx`) : plus d'onglet `Historique` dans la toolbar ;
  bouton de la bottom bar ouvre la vue Historique ; `Ouvrir` un run bascule sur
  Console ; état actif.

Hors périmètre : contenu/refonte du tableau (T03), replay (T04), icônes settings.

## Critères d'acceptation

- [ ] Plus d'onglet `Historique` ; plus de bouton `Historique` dans la section
      « Run ».
- [ ] Bottom bar sticky en bas du viewport, non masquée par le scroll sidebar
      (vérification Playwright/Firefox à hauteur réduite) ; icône ouvre la vue
      Historique.
- [ ] Tests Vitest verts ; `./check.sh` au vert ; commit référencé
      `[PRD-002/TICKET-02]`.
- [ ] `STATUS.md` mis à jour (C-009).

## Plan d'attaque

- `styles.css` : `.body`/`aside`/`main` verrouillent le viewport (`height: 100vh`),
  `aside` est en flex colonne `overflow: hidden` → envelopper le contenu de la
  sidebar dans une zone scrollable (`flex: 1; min-height: 0; overflow-y: auto`)
  et placer la bottom bar en dernier enfant (`flex: none`), + `position: sticky;
  bottom: 0` si nécessaire.
- Réutiliser l'icône `History` de lucide-react (déjà importée dans `App.jsx`).
- Adapter les tests existants qui cliquent sur
  `getAllByRole('button', { name: 'Historique' })[0]` (`App.test.jsx:77,190`).

## Notes / décisions

- Décision D2 : l'Historique ne concerne pas le run en cours (contrairement aux
  onglets) ; bottom bar prévue pour des icônes d'action (settings à terme).
- **Journal (2026-12-25)** : `SidebarBottomBar.jsx` créé (icône `History`,
  `aria-label`/`title` Historique, état actif `aria-current=page`) ; `TABS` sans
  `Historique`, bouton de la section Run retiré ; sidebar restructurée
  (`aside` flex colonne, `.sidebar-scroll` défilant, bottom bar `flex:none` +
  `sticky bottom:0`). Vérifié Playwright/Firefox : 1440×900, 1440×480
  (sidebar scrollable) et 1024×600 → barre à `bottom = hauteur viewport` (47 px)
  avant/après scroll, onglets `Test/Console/Scène/Timeline/Forum`, clic icône →
  vue Historique + état actif. Gate : `./check.sh` vert (913 pytest / 1 skipped,
  86 Vitest, ruff/format/mypy ✓).
