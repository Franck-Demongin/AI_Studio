# TICKET-04 — Vérification visuelle, gate et clôture

- PRD : `PRD-008-hero-ecran-accueil`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : TICKET-01, TICKET-02, TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Vérifier visuellement le parcours d'accueil (1440/1024/900), passer le gate et
clore le PRD après validation IRL.

## Périmètre

- Recettes `console-ui-check` : `smoke`, `history`, `provider-menu` + recette
  ponctuelle (supprimée après usage) : Hero sans `.toolbar`, lien sous `Lancer`,
  clic lien → fiche Test + toolbar, clic Test sans test → Hero, header `TheRing`
  + sous-titre, captures 1440/1024/900, zéro erreur console.
- `./check.sh` complet (ruff, format, mypy `--strict`, Biome, build Vite,
  Vitest, pytest).
- Mise à jour `STATUS.md`, `CHANGELOG.md`, `docs/prds/README.md`, T04 notes,
  clôture PRD (statut `terminé`) après validation IRL ; merge sur `main`
  uniquement après accord explicite (C-003).

Hors périmètre : toute modification fonctionnelle hors correctifs de layout
constatés en vérification.

## Critères d'acceptation

- [ ] Recettes visuelles PASS en 1440, 1024 et 900 px ; captures fournies ;
      aucune erreur console.
- [ ] `./check.sh` au vert.
- [ ] `STATUS.md`, `CHANGELOG.md`, `docs/prds/README.md` et PRD à jour.
- [ ] Validation IRL du demandeur consignée ; PRD `terminé`.
- [ ] Commit `[PRD-008/TICKET-04]`.

## Plan d'attaque

— (vérification/gouvernance).

## Notes / décisions

- Vérifications du 2026-12-25 : recette ponctuelle `accueil` (supprimée après
  usage) **27 checks PASS** en 1440/1024/900 (Hero sans toolbar, header
  `TheRing`/`Console`, lien sous Lancer transparent/0 bordure/désactivé puis
  actif après sélection, lien → fiche Test sans lancement, Historique, Hero au
  rechargement, retour Hero via Test sans test, 0 erreur console ; captures
  `/tmp/console-ui-prd008-accueil/accueil-{1440,1024,900}-*.png`) ; recettes
  `smoke` 21 checks, `history` 28 checks, `provider-menu` 49 checks PASS ;
  `./check.sh` vert (121 Vitest, 914 pytest / 1 skipped).
- **Correction IRL header (2026-12-25)** : badge provider/modèle aligné en
  haut à droite (`head-right` `align-self: flex-start`) et sélecteur de modèle
  intégré dans le badge (bouton-pilule unique `.provider-menu-toggle`
  contenant `.pill-default` + chevron, plus de bouton séparé) ; recette
  ponctuelle `header-badge` (supprimée) **9 checks PASS** en 1440/1024/900
  (haut=14 = padding header, droite=1422/1006/882, 1 seul bouton, pastille
  sans bordure interne, chevron dans la pilule ; captures
  `/tmp/console-ui-prd008-header/header-badge-*.png`) ; `provider-menu`
  re-PASS (49 checks) ; `./check.sh` vert.
- **Titre Hero (2026-12-25)** : `h2` = `TheRing`, sous-titre incisif
  « LÂCHEZ VOS AGENTS IA DANS L'ARÈNE » (couleur `--muted`, poids 300,
  `letter-spacing: 0.16em`), ligne d'accent sous le sous-titre (84×3 px,
  dégradé `--accent` → `#818cf8`, halo cyan) ; recette ponctuelle
  `hero-subtitle` (supprimée) **9 checks PASS** en 1440/1024/900 (texte exact,
  muted/light/spacing, une ligne ; captures
  `/tmp/console-ui-prd008-hero-subtitle/hero-subtitle-*.png`) ; test Hero
  complété ; `./check.sh` vert.
- **Marge haute Hero (2026-12-25)** : `margin-top` du `.hero` porté de 42 px à
  60 px (écart sous le header) ; vérifié par recette ponctuelle (supprimée)
  3 largeurs, capture `/tmp/console-ui-prd008-hero-margin/hero-margin-1440.png` ;
  `./check.sh` vert.
- **Tooltip résumé sélecteur de test (2026-12-25)** : chaque option du
  sélecteur de test porte `tooltip: scenario.question` (API existante) ;
  `Select` enveloppe l'option dans le `Tooltip` unifié (contenu `.tooltip-summary`
  multiligne, max 320 px, pas de `title` natif) ; tests `Select.test.jsx`
  (5) + `App.test.jsx` (17) ; recette ponctuelle `test-selector-tooltip`
  (supprimée) **6 checks PASS** en 1440/1024/900 (texte résumé, 2 lignes,
  largeur 320, `aria-describedby` ; captures
  `/tmp/console-ui-prd008-select-tooltip/select-tooltip-*.png`) ; `./check.sh`
  vert (122 Vitest, 914 pytest / 1 skipped).
- **Validation IRL (2026-12-25)** : « Très très bien, ça fait super pro. On a
  une UI fonctionnelle et belle. PRD clos puis merge. » — clôture effectuée
  sur la branche ; **merge vers `main` effectué le 2026-12-25 après accord
  explicite** (C-003) — merge commit `662669c`.
