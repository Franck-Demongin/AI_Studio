# TICKET-04 — Vérification visuelle, gate et clôture

- PRD : `PRD-008-hero-ecran-accueil`
- App / périmètre : Console (TheRing)
- Statut : à faire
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

En attente des tickets T01–T03.
