# TICKET-03 — Hero du tab Test (point d'entrée vide)

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console
- Statut : à faire
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Au démarrage de l'app, afficher le tab Test vide avec un Hero (objectif de
TheRing, sélecteur de test, réglages de lancement, bouton `Lancer`) et basculer
sur la fiche du test dès qu'un test est sélectionné.

## Périmètre

- `App.jsx` : supprimer la présélection automatique du premier scénario
  (`refresh()` ne remplit plus `form.test_id` par défaut → vide au démarrage) ;
  le tab Test reste l'onglet par défaut.
- Composant `Hero` (dans `App.jsx` ou `components/Hero.jsx`) affiché quand
  `form.test_id` est vide (aucun run/test sélectionné) :
  - 2–3 phrases résumant l'objectif de TheRing (contenu à rédiger) ;
  - sélecteur de test (réutilise `Select` + `scenarioOptions`, libellé court) ;
  - réglages de lancement issus de « Piloter » : `réveil` (s), `dry-run`,
    `durée dry-run` (s, conditionnel si dry-run actif) ;
  - bouton d'action **Lancer** (disabled sans test sélectionné ; appelle
    `launch()`).
  - Dès qu'un test est sélectionné (form.test_id non vide), le Hero disparaît
    au profit de la fiche du test (T04), la ligne sélection/options apparaît.
- Styles Hero dans `styles.css` (thème existant, lisible aux largeurs
  1440/1024/900).
- Tests Vitest : démarrage sans présélection (Hero visible, sélecteur vide) ;
  sélection d'un test → bascule fiche ; réglages conditionnels + bouton Lancer
  désactivé/actif.

Hors périmètre : ligne sélection/options de la fiche (T04), toolbar/switch
(T02), ligne d'infos (T01).

## Critères d'acceptation

- [ ] Au chargement, aucun test présélectionné et Hero visible dans le tab Test.
- [ ] Hero : texte d'objectif (2–3 phrases), sélecteur, `réveil`, `dry-run`,
      `durée dry-run` conditionnelle, bouton `Lancer` fonctionnel.
- [ ] Sélection d'un test → Hero masqué, fiche affichée ; `form` partagé entre
      Hero et fiche (pas de perte de valeur).
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-006/TICKET-03]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Retirer la ligne de présélection dans `refresh()` (vérifier les usages de
  `form.test_id` : `headerTitle/headerSubtitle`, fetch `scenarioDetail`,
  `launch`, `selectRun`).
- Extraire les champs de réglage (réveil/dry-run/durée) dans un composant
  partagé réutilisable Hero / pop-up d'options (T04), avec `disabled={running}`
  et mêmes ids/contraintes.
- Rédiger le texte du Hero (2–3 phrases factuelles sur TheRing : tester des
  scénarios multi-agents en local, observer les runs en live/replay).

## Notes / décisions

- PRD §5 point 1 : `form.test_id` vide au démarrage ; sélection → fiche
  (Hero masqué).
- PRD §5 point 2 : `Lancer` bascule sur Console après création du run.
