# TICKET-03 — Lien discret « Afficher le test » sous Lancer

- PRD : `PRD-008-hero-ecran-accueil`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Le Hero propose sous `Lancer` un lien discret « Afficher le test » ouvrant
l'onglet Test sur la fiche du test sélectionné, sans lancer de run.

## Périmètre

- `Hero.jsx` : prop `onShowTest` ; bouton-lien `Afficher le test` sous le bouton
  `Lancer`, désactivé si `!form.test_id || running`.
- `App.jsx` : handler `showTest` → `setHeroVisible(false)` + `setTab('test')`,
  sans appel `POST /api/runs`.
- `styles.css` : `.hero-form .form-actions` en colonne centrée ; style
  `.hero-show-test` discret (sans fond ni bordure, `--muted`, underline discret,
  hover/focus `--accent`, disabled atténué).
- `Hero.test.jsx` : lien présent, désactivé sans test, actif après sélection,
  clic appelle `onShowTest` sans `onLaunch`.
- `App.test.jsx` : test parcours Hero → sélection → « Afficher le test » → fiche
  Test affichée, toolbar visible, aucun `POST /api/runs`.

Hors périmètre : lancement, modification des réglages, navigation URL.

## Critères d'acceptation

- [ ] Le lien est sous le bouton `Lancer`, style lien texte discret, focus
      clavier visible.
- [ ] Désactivé tant qu'aucun test n'est sélectionné ; actif ensuite.
- [ ] Clic ouvre la fiche du test sélectionné dans l'onglet Test, sans
      `POST /api/runs`.
- [ ] Tests Hero + App verts ; `./check.sh` au vert ; commit
      `[PRD-008/TICKET-03]`.

## Plan d'attaque

— (ticket local UI/tests).

## Notes / décisions

Point §5.2 PRD-008 : libellé « Afficher le test », visible et désactivé sans
test sélectionné.

- Implémenté le 2026-12-25 : bouton-lien `Afficher le test` sous `Lancer`
  (`onShowTest`, désactivé sans test/`running`), `.form-actions` en colonne
  centrée, style `.hero-show-test` discret (muted, underline, focus-visible,
  disabled) ; `showTest` ferme l'accueil + ouvre Test sans `POST /api/runs`.
  Tests Hero (5) et App (16) ; `./check.sh` vert (121 Vitest, 914 pytest /
  1 skipped).
