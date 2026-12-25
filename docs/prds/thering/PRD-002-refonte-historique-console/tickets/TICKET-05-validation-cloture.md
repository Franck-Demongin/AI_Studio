# TICKET-05 — Validation IRL et clôture du PRD-002

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (transverse)
- Statut : validé
- Dépend de : TICKET-04
- Dernière maj : 2026-12-25

## Objectif (atomique)

Clore le PRD-002 : validation IRL de l'Historique refondu, mesures Playwright
finales, documentation à jour et état final tracé.

## Périmètre

- Validation IRL utilisateur : bottom bar sticky + ouverture Historique ; données
  exactes (provider/modèle principal ellipsé, tri chronologique global, `Quand`) ;
  bandeau sur une ligne aux largeurs usuelles ; actions
  Ouvrir/Live/Arrêter/Rafraîchir ; replay des réglages archivés (`thinking`,
  modèle supprimé, config globale changée).
- Mesures Playwright finales aux largeurs 1600/1440/1280/1157/1024/900/800/700 px
  + bottom bar sticky au scroll.
- `PRD.md` : état `terminé`, journal de clôture.
- `STATUS.md` (C-009) et `CHANGELOG.md` (section adaptée) mis à jour.

Hors périmètre : nouveau code fonctionnel (correctifs → ticket dédié ou retour sur
T01–T04).

## Critères d'acceptation

- [x] Validation IRL utilisateur consignée (date, points vérifiés, retours).
- [x] Mesures Playwright finales consignées (une ligne ≥ 1024 px, bottom bar
      sticky).
- [x] `PRD.md` en état `terminé` ; tickets T01–T04 validés ; `STATUS.md`
      et `CHANGELOG.md` à jour.
- [x] `./check.sh` au vert ; commit référencé `[PRD-002/TICKET-05]`.
- [x] Aucun merge vers `main` sans accord explicite de l'utilisateur (C-003).

## Plan d'attaque

- Dérouler la validation IRL après T04 sur la branche
  `feat/refonte-historique-console`.
- Consigner le bilan dans les notes ; mettre à jour PRD/STATUS/CHANGELOG ;
  rapport final et attente accord merge.

## Notes / décisions

- PRD-002 sert aussi de test de la procédure et de l'organisation (cadrage → PRD
  validé → tickets → gates → clôture).
- **Journal (2026-12-25)** : validation IRL acquise au fil de la session
  (bottom bar sticky, bandeau/filtres, tableau trié/colonnes, actions, replay
  des réglages archivés, infobulles) — demandeur : « clore ce PRD, sa mission est
  remplie ». Mesures Playwright finales : bandeau 1 ligne de 1600 à 1024 px
  (34 px), wrap 900/800 ; bottom bar `bottom = hauteur viewport` (47 px) à
  1440×900, 1440×480 et 1024×600 ; scroll vertical limité au tableau (th sticky
  182 px, toolbar 135–169 px). Défaut de rendu de l'infobulle native `title`
  (bordure droite rognée selon la largeur, cas 3 agents en `défaut`) : rendu
  Firefox/GTK non corrigeable en CSS → reporté au vivier « Console — Infobulles
  unifiées » (2026-12-25). Gate final `./check.sh` vert (914 pytest /
  1 skipped, 93 Vitest, ruff/format/mypy ✓). Branche
  `feat/refonte-historique-console` prête, **merge sur `main` en attente
d'accord explicite (C-003)**.
