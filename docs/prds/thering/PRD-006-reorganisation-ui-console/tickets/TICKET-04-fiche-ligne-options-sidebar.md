# TICKET-04 — Fiche Test : ligne sélection/options, pop-up, sidebar « Piloter » commentée

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console
- Statut : à faire
- Dépend de : TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Intercaler dans la fiche Test une ligne entre le titre et le contenu (sélecteur
de tests + bouton `option` ouvrant la pop-up des réglages), verrouiller ces
champs pendant un run, et mettre la carte « Piloter » de la sidebar en
commentaire sans la supprimer.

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
- **Sidebar** (`App.jsx`) : mettre `section.pilot` (« Piloter ») **en
  commentaire dans le code, sans suppression** ; conserver `ModelSettings`,
  section `Run` et `SidebarBottomBar` ; styles `.pilot*` conservés.
  L'état `form` et `launch()`/`stopRun()` restent inchangés (déclenchés par
  Hero/switch).
- Tests Vitest : ligne présente entre titre et contenu ; pop-up ouvre/ferme
  (clic extérieur, Échap), `durée dry-run` conditionnelle ; champs disabled
  pendant run ; plus de carte « Piloter » rendue ; code commenté présent
  (revue).

Hors périmètre : Hero (T03), toolbar (T02), ligne d'infos (T01), refonte de
`ScenarioDetail` (contenu inchangé).

## Critères d'acceptation

- [ ] Ligne sélecteur + bouton `option` intercalée entre `<header>` du test et
      contenu de la fiche.
- [ ] Pop-up options conforme (réveil, dry-run, durée conditionnelle,
      fermeture extérieur/Échap) ; valeurs partagées avec `form`.
- [ ] Champs sélection/réglage désactivés pendant `active || launching`.
- [ ] Carte « Piloter » absente du rendu ; code conservé en commentaire dans
      `App.jsx` ; sidebar = `ModelSettings` + `Run` + bottom bar.
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-006/TICKET-04]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Réutiliser le composant de champs de réglage extrait en T03 (Hero) pour la
  pop-up ; wrapper `OptionPopover` en portail avec `position: fixed` clampé
  (patron `Select`).
- Insérer la ligne de sélection dans la fiche Test (au-dessus du contenu,
  sous `scenario-head`) sans casser le rendu replay (`runMeta`) ni le cas
  « définition introuvable ».
- Commenter `section.pilot` en bloc `{/* ... */}` (ou `{false && ...}` ?) —
  garder le code JSX présent et lisible, styles `.pilot*` non supprimés.
- Vérifier `App.test.jsx` (Piloter → ligne/options) et ajouter les tests pop-up.

## Notes / décisions

- PRD §5 point 1 : sélection dans le Hero → fiche avec ligne
  sélecteur/options.
- Demande demandeur : « la carte Piloter devient superflue, on la met en
  commentaire (sans la retirer du code) le temps des tests ».
