# TICKET-02 — Toolbar : switch Lancer/Arrêter et Reload sur la ligne des onglets

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Remplacer les options à droite des onglets (pills/tags de cycle de vie) par un
switch `Lancer`/`Arrêter` unique, en conservant `Reload` (SSE) sur cette même
ligne à côté du switch.

## Périmètre

- `App.jsx` (`.toolbar`) : retirer `fieldset.toolbar-lifecycle` (pill lancement,
  pill run actif, tag verdict, cause — repris par `RunInfoBar` T01) ; conserver
  `Reload` (rattachement SSE) à côté du switch ; ajouter **un contrôle
  bouton/badge avec switch `Lancer`/`Arrêter`** à droite des onglets :
  - `Lancer` : désactivé sans test sélectionné ou pendant un run/démarrage ;
    déclenche `launch()`;
  - `Arrêter` : état run actif, déclenche `stopRun()` ; disabled pendant
    `launching`/sans active (sémantique actuelle) ;
  - hors vue Historique (pas d'onglet) : masquer le switch ; `Reload` selon
    logique actuelle (run actif).
- Styles toolbar associés dans `styles.css` (bouton/badge switch, alignement
  ligne onglets ; cohérent thème/charte).
- Tests `App.test.jsx` : remplacer les assertions `.toolbar-lifecycle` par les
  assertions sur le switch (`Lancer`/`Arrêter`, disabled/enabled, appels
  launch/stop) ; vérifier `Reload` présent à côté quand run actif.

Hors périmètre : ligne d'infos (T01), Hero (T03), fiche/ligne sélection (T04),
option « onglet de destination » (reportée au vivier).

## Critères d'acceptation

- [ ] Plus de pills/tags de cycle de vie à droite des onglets ; switch unique
      Lancer/Arrêter + Reload conservé sur la ligne.
- [ ] États disabled/actifs conformes (pas de test → Lancer désactivé ; run
      actif → Arrêter actif ; lancement en cours → pas de double lancement).
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-006/TICKET-02]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Extraire le contrôle switch dans un petit composant local ou dédié
  (`RunSwitch` dans `App.jsx` ou `components/`) avec props
  `running`/`active`/`launching`/`onLaunch`/`onStop`/`disabled`.
- Réutiliser les classes `primary`/`danger` ou un style switch unique ; vérifier
  libellés accessibles (`aria-label`, état).
- Adapter les tests App existants et vérifier la barre aux largeurs usuelles
  (le test visuel complet est en T05).

## Notes / décisions

- PRD §5 point 3 tranché : Reload reste sur la ligne des onglets, près du
  switch (pas dans la ligne d'infos).
- PRD §5 point 2 : le lancement bascule toujours sur Console (via
  `selectRun`).
- **Journal (2026-12-25)** : `App.jsx` — suppression de
  `fieldset.toolbar-lifecycle` (pills/tags de cycle de vie) ; ajout d'un unique
  `.run-switch` à droite des onglets (`Arrêter` si run actif, sinon `Lancer`
  avec spinner pendant `launching`, désactivé sans test/run en cours ; masqué
  en vue Historique) ; `Reload` (SSE) conservé à côté sur la même ligne ;
  déclarations `verdict`/`runStatus` devenues inutiles retirées ; CSS
  `.toolbar-lifecycle` remplacé par `.run-switch`. Tests `App.test.jsx` adaptés
  (ciblage du switch de toolbar, lignes d'infos pour verdict/cause, spinner de
  lancement). Note transitoire : la carte « Piloter » (sidebar) portait encore
  son bouton `Lancer` jusqu'à T04 d'où le ciblage `.at(-1)`/`getAll` dans les
  tests. 102 Vitest verts, `npm run lint` 0 diagnostic.
