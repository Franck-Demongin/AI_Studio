# TICKET-04 — Fiche Test : ligne sélection/options et pop-up

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Intercaler dans la fiche Test une ligne entre le titre et le contenu (sélecteur
de tests + bouton `option` ouvrant la pop-up des réglages) et verrouiller ces
champs pendant un run.

## Périmètre

- Fiche Test (`App.jsx` / `ScenarioDetail.jsx`) : ligne placée entre
  `<header>` (titre du test) et le contenu :
  - sélecteur de tests (mêmes `scenarioOptions`, `form.test_id`, disabled
    `running = active || launching`) ;
  - **bouton `option`** ouvrant une **pop-up** contenant `réveil` (s),
    `dry-run` (case) et `durée dry-run` (s, affichée si dry-run actif), mêmes
    contraintes (`min`/`step`) et mêmes ids que « Piloter » ; fermeture clic
    extérieur/Échap ; pattern portail (type `Select`/`Tooltip`).
  - Les champs (sélecteur + options) sont **inactifs pendant un run**
    (`active || launching`).
- Tests Vitest : ligne présente entre titre et contenu ; pop-up ouvre/ferme
  (clic extérieur, Échap), `durée dry-run` conditionnelle ; champs disabled
  pendant run.
- Note : la sidebar (« Piloter » commentée) a été traitée en T03 (dépendance
  des champs partagés) ; `form`/`launch()`/`stopRun()` inchangés.

Hors périmètre : Hero (T03), toolbar (T02), ligne d'infos (T01), refonte de
`ScenarioDetail` (contenu inchangé).

## Critères d'acceptation

- [ ] Ligne sélecteur + bouton `option` intercalée entre `<header>` du test et
      contenu de la fiche.
- [ ] Pop-up options conforme (réveil, dry-run, durée conditionnelle,
      fermeture extérieur/Échap) ; valeurs partagées avec `form`.
- [ ] Champs sélection/réglage désactivés pendant `active || launching`.
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-006/TICKET-04]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Réutiliser le composant de champs de réglage extrait en T03 (Hero) pour la
  pop-up ; wrapper `OptionPopover` en portail avec `position: fixed` clampé
  (patron `Select`).
- Insérer la ligne de sélection dans la fiche Test (au-dessus du contenu,
  sous `scenario-head`) sans casser le rendu replay (`runMeta`) ni le cas
  « définition introuvable ».
- Vérifier `App.test.jsx` (ligne sélecteur/options + pop-up) et ajouter les
  tests dédiés.

## Notes / décisions

- PRD §5 point 1 : sélection dans le Hero → fiche avec ligne
  sélecteur/options.
- Demande demandeur : « la carte Piloter devient superflue, on la met en
  commentaire (sans la retirer du code) le temps des tests » — fait en T03.
- **Journal (2026-12-25)** : `TestSelectionBar.jsx` créé (sélecteur
  `Select` + bouton `option` ; pop-up portail `position: fixed` clampée,
  fermeture clic extérieur/Échap ; `RunSettings` partagé ; tout disabled sous
  `running`/`disabled`). `ScenarioDetail` accepte `controls` rendu entre
  `<header className="scenario-head">` et le contenu ; `App.jsx` passe la ligne
  dans la fiche et dans le fallback « définition introuvable ». Styles
  `.test-selection-bar`/`.option-popover` ajoutés. Tests :
  `TestSelectionBar.test.jsx` (3 tests) + `App.test.jsx` (ordre ligne entre
  titre et contenu, combobox `TEST-OLD`/option « scénario introuvable »,
  verrouillage des champs pendant run actif). 108 Vitest verts, lint 0
  diagnostic.
