# TICKET-05 — Validation IRL et clôture du PRD-002

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (transverse)
- Statut : à faire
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

- [ ] Validation IRL utilisateur consignée (date, points vérifiés, retours).
- [ ] Mesures Playwright finales consignées (une ligne ≥ 1024 px, bottom bar
      sticky).
- [ ] `PRD.md` en état `terminé` ; tickets T01–T04 validés/mergés ; `STATUS.md`
      et `CHANGELOG.md` à jour.
- [ ] `./check.sh` au vert ; commit référencé `[PRD-002/TICKET-05]`.
- [ ] Aucun merge vers `main` sans accord explicite de l'utilisateur (C-003).

## Plan d'attaque

- Dérouler la validation IRL après T04 sur la branche
  `feat/refonte-historique-console`.
- Consigner le bilan dans les notes ; mettre à jour PRD/STATUS/CHANGELOG ;
  rapport final et attente accord merge.

## Notes / décisions

- PRD-002 sert aussi de test de la procédure et de l'organisation (cadrage → PRD
  validé → tickets → gates → clôture).
