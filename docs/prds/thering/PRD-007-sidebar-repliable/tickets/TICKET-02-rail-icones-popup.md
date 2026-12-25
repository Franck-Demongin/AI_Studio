# TICKET-02 — Rail replié : icônes Modèle/Run et pop-up équivalentes

- PRD : PRD-007-sidebar-repliable
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

En état replié, afficher sous le bouton d'ouverture les icônes Modèle et Run,
chacune ouvrant une pop-up (non modale, portail) contenant l'équivalent exact
des widgets actuels de la sidebar.

## Périmètre

- **Rail replié** (`App.jsx`) : sous le bouton d'ouverture, icônes `Brain`
  (Modèle) et `Activity` (Run), `aria-label` + `Tooltip` (« Modèle », « Run »),
  visibles uniquement en état replié (masquées dépliée).
- **Extraction de la section Run** : sortir la section `.selected-run` (« Run »)
  inline de `App.jsx` dans un composant partagé (ex.
  `components/SidebarRunSection.jsx`) rendu à l'identique (mêmes classes
  `.selected-run*`, pilule run actif, run sélectionné avec date/mode/id/réglages
  d'inférence/verdict, ou « Aucun run sélectionné ») ; aucun changement de
  comportement.
- **Pop-up Modèle / Run** :
  - composant popover léger (portal / `position: fixed`, patron
    `Select`/`Tooltip`/`ProviderMenu`) ancré à droite du rail, non rogné par
    `overflow: hidden` de la sidebar ; largeur ~320 px, fond `var(--panel)`,
    bordure `var(--line)`, ombre, `role="dialog"` non modal + `aria-label`
    « Modèle » / « Run » ;
  - contenu **Modèle** = `ModelSettings` existant avec les mêmes props
    (`defaults`, `locked={running}`, `onChanged={setDefaults}`) ;
  - contenu **Run** = `SidebarRunSection` avec les mêmes données
    (`active`, `selected`, `selectedScenario`, `selectedInference`) ;
  - une seule pop-up ouverte à la fois ; fermeture au clic extérieur, à
    `Échap`, au re-clic sur l'icône, et au dépliage de la sidebar ; ouverture
    uniquement en état replié.
- **Tests Vitest** :
  - rail replié : icônes Modèle/Run présentes (absentes dépliée) ;
  - clic Modèle → pop-up avec contenu `ModelSettings` (thinking, verrouillage
    pendant un run, changement de valeur) ; clic Run → contenu section Run
    (run sélectionné / aucun run) ;
  - une seule pop-up à la fois, fermeture `Échap`/clic extérieur/re-clic/
    dépliage ; pop-up non rendue dépliée.

Hors périmètre : bascule/persistance/animation (T01), bottom bar verticale et
style des icônes sans background/border (T03), vérification visuelle/clôture
(T04).

## Critères d'acceptation

- [ ] Repliée, icônes Modèle et Run affichées en haut sous le bouton
      d'ouverture ; masquées déplié.
- [ ] Chaque icône ouvre une pop-up non rognée présentant l'équivalent du widget
      actuel (`ModelSettings` / section Run), données et comportements
      inchangés (verrouillage run inclus).
- [ ] Une seule pop-up à la fois ; fermeture clic extérieur, `Échap`, re-clic,
      dépliage ; aucune pop-up dépliée.
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-007/TICKET-02]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Extraire la section Run dans `SidebarRunSection.jsx` sans changer le markup
  ni les classes ; réutiliser `ModelSettings` tel quel dans la pop-up.
- Créer `SidebarPopover.jsx` (portail, ancrage à partir du rect du bouton ou
  position fixe près du rail, clic extérieur via listener document, `Échap`,
  clamp viewport, patron `Select`/`Tooltip`).
- Gérer dans `App.jsx` l'état `openPopover` (`'model' | 'run' | null`) ;
  fermer au dépliage (effet sur `sidebarCollapsed`).
- Compléter `App.test.jsx` (+ tests de popover si composant dédié).

## Notes / décisions

- PRD §2.2 : pop-up = équivalent des widgets actuels ; non modale, une seule à
  la fois, fermeture clic extérieur/`Échap`/re-clic/dépliage.
- Défauts validés : `Brain` pour Modèle, `Activity` pour Run, pop-up ~320 px
  ancrée à droite du rail en portail.
- **Journal (2026-12-25)** : `SidebarRunSection.jsx` extrait (markup/classes
  `.selected-run*` conservés) ; `SidebarPopover.jsx` créé (portail
  `position: fixed`, ancrage à droite du bouton, clamp viewport, fermeture clic
  extérieur/Échap) ; `App.jsx` : rail `sidebar-rail` (nav, `Brain`/`Activity`,
  `aria-label` + `aria-expanded` + Tooltip), état `openPopover`
  (`model`/`run`/`null`), fermeture au dépliage, widgets du flux conditionnels
  à `!collapsed` (pas de doublon DOM dans les pop-up) ; styles
  `.sidebar-rail`/`.sidebar-icon-btn`/`.sidebar-popover`. Tests App : rail
  replié, pop-up Modèle (thinking) et Run (aucun run), une seule à la fois,
  Échap, clic extérieur, re-clic, dépliage. 117 Vitest verts, lint 0
  diagnostic.
