# TICKET-02 — Hero écran d'accueil hors onglets

- PRD : `PRD-008-hero-ecran-accueil`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Le Hero devient un écran d'accueil hors onglets, affiché au chargement sans
toolbar (sauf run actif → Console) et re-affiché par un clic sur Test sans test
sélectionné.

## Périmètre

- `App.jsx` :
  - état initial `heroVisible` (accueil) + suivi du premier chargement
    (`booted` ou équivalent) pour éviter un flash d'accueil quand un run actif
    existe ;
  - au chargement : si `/api/active` non nul, pas de Hero → sélection
    automatique du run actif + onglet `Console` + rattachement live ;
  - toolbar masquée tant que l'écran d'accueil est affiché (onglets, Reload,
    Arrêter/Lancer redondant masqués) ; header + sidebar conservés ;
  - sortie de l'accueil : `Lancer` (masque l'accueil, flux `LaunchingPanel`
    inchangé), Historique (bottom bar), sélection/ouverture d'un run ;
  - clic sur l'onglet `Test` avec `!form.test_id` → retour au Hero (toolbar
    masquée) ; avec un test sélectionné → fiche Test normale ;
  - après sortie, les onglets ne réaffichent pas le Hero (hors cas Test sans
    test sélectionné) ; un rechargement le réaffiche.
- `App.test.jsx` : adapter les tests existants au démarrage sans toolbar (Hero
  seul), au run actif auto-redirigé vers Console/live, aux transitions Hero →
  Test/Console/Historique, au retour Hero via Test sans test.
- Styles minimaux éventuels (aucun style Hero modifié dans ce ticket).

Hors périmètre : lien « Afficher le test » (TICKET-03), refonte visuelle du Hero,
navigation par URL.

## Critères d'acceptation

- [ ] Au premier rendu sans run actif : `.hero` visible, `.toolbar` absente,
      header + sidebar présentes.
- [ ] Run actif au chargement/rechargement : pas de Hero, onglet Console actif,
      run sélectionné et flux live rattaché.
- [ ] `Lancer` depuis le Hero masque l'accueil et déroule le flux existant
      (`LaunchingPanel`, puis run/Console).
- [ ] Historique depuis l'accueil quitte l'accueil et affiche la toolbar.
- [ ] Clic sur Test sans `form.test_id` → Hero sans toolbar ; avec un test
      sélectionné → fiche Test.
- [ ] Un rechargement réaffiche l'accueil (hors run actif).
- [ ] Tests `App.test.jsx` verts ; `./check.sh` au vert ; commit
      `[PRD-008/TICKET-02]`.

## Plan d'attaque

1. Introduire l'état d'accueil + `booted` (premier `refresh` terminé) et
   `heroMode = booted && heroVisible && !selected && !launching && !active`.
2. Effet de redirection active → `selectRun({test_id, run}, true)` (Console +
   live), `heroVisible=false`.
3. Masquer `.toolbar` quand `!booted || heroMode` ; remplacer le contenu pendant
   `!booted` par un état de chargement neutre.
4. Faire `setHeroVisible(false)` dans `launch`, `selectRun`, et le clic
   Historique ; dans l'onglet Test, `setHeroVisible(true)` si `!form.test_id`.
5. Adapter les tests App existants (démarrage, lancement, run actif).

## Notes / décisions

Points §5.1, §5.3 et §5.5 du PRD-008. Conserver les sélecteurs `.hero`,
`.toolbar`, `.tab-content` pour les tests et `console-ui-check`.

- Implémenté le 2026-12-25 : `heroVisible` + `booted` (premier `refresh`),
  `heroMode` hors onglets, toolbar masquée (`showToolbar`), redirection
  automatique du run actif vers Console + live (`useLayoutEffect`),
  `setHeroVisible(false)` sur `launch`/`selectRun`/Historique, retour au Hero
  sur clic Test sans `form.test_id`. Tests App adaptés (15 tests) + test dédié
  « Accueil hors onglets… » ; `./check.sh` vert (118 Vitest, 914 pytest /
  1 skipped).
