# TICKET-03 — Modal de chargement du modèle pendant la bascule

- PRD : `PRD-009-possession-serveur-console`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : TICKET-01, TICKET-02
- Dernière maj : 2026-12-26

## Objectif (atomique)

Lors d'un changement de modèle par le sélecteur de la Console, une modale
dédiée avec un petit spinner indique le chargement du modèle cible jusqu'à la
fin de la requête, sans bloquer ni masquer les erreurs.

## Périmètre

- `src/ai_studio/thering/console/web/src/components/ProviderMenu.jsx` :
  - état `loadingModel` positionné pendant `POST /api/defaults` d'un changement
    de modèle et réinitialisé en `finally` (succès, erreur ou demande de
    confirmation) ;
  - modale dédiée `.modal.loading-modal` (`role="dialog"`, `aria-modal`,
    `aria-busy="true"`, `aria-label="Chargement du modèle"`) avec
    `.spinner.large` et le couple cible `provider · model` ;
  - la modale de confirmation d'un serveur externe reste prioritaire (pas de
    superposition) ; `setConfirm(null)` en cas d'erreur pour ne pas laisser une
    confirmation orpheline.
- `src/ai_studio/thering/console/web/src/styles.css` : styles de la modale de
  chargement (flex, largeur bornée, cible tronquée proprement), réutilisant
  `.modal-overlay`, `.modal` et `.spinner`.
- `src/ai_studio/thering/console/web/src/components/ProviderMenu.test.jsx` :
  test avec POST différé vérifiant l'apparition de la modale + spinner + cible,
  puis sa disparition après succès.

Hors périmètre : changement du comportement backend `/api/defaults`, modale de
chargement pour un changement de thinking seul (`ModelSettings`), nouvelle
modale de redémarrage/confirmation, refonte du menu providers/modèles.

## Critères d'acceptation

- [ ] Pendant un changement de modèle, la modale « Chargement du modèle »
      apparaît avec un spinner animé (`.spinner`) et le couple
      `provider · model` cible.
- [ ] La modale disparaît à la fin de la requête (succès ou erreur) ; la
      pop-up du menu affiche l'erreur éventuelle.
- [ ] Une demande de confirmation de fermeture d'un serveur externe reste
      seule affichée (pas de superposition avec la modale de chargement).
- [ ] Test `ProviderMenu.test.jsx` ajouté et vert ; `./check.sh` vert
      (ruff, format, mypy `--strict`, Biome, build Vite, Vitest, pytest) ;
      commit référencé `[PRD-009/TICKET-03]`.

## Plan d'attaque

1. Ajouter l'état `loadingModel` et la modale dédiée dans `ProviderMenu.jsx`
   (rendu hors condition `open` pour rester visible pendant la requête).
2. Ajouter les styles `.loading-modal` dans `styles.css` en réutilisant les
   primitives existantes.
3. Écrire le test Vitest avec réponse `POST` différée (spinner visible pendant
   l'attente, disparu après résolution) ; lancer `./check.sh`.
4. Consigner le résultat et mettre à jour `STATUS.md` / index PRD.

## Notes / décisions

Retour IRL du 2026-12-26 sur PRD-009 : avec la suppression de la modale de
« redémarrage » pour un serveur possédé, la latence de bascule à chaud n'était
plus signalée. Décision : ajouter un retour visuel de **chargement** dédié
(non bloquant, sans bouton), distinct de la confirmation de fermeture d'un
serveur externe ; le comportement du provider et son `parallel` restent
inchangés.

- Implémenté le 2026-12-26 : `loadingModel` dans `ProviderMenu.jsx`, modale
  `.modal.loading-modal` + `.spinner.large`, styles associés ; test
  « affiche une modal de chargement avec spinner pendant le changement de
  modèle » avec POST différé. `./check.sh` vert (128 Vitest, 920 pytest /
  1 skipped, ruff/format/mypy `--strict`, Biome + build) ; recette
  `console-ui-check --recipe provider-menu --widths 1440 --no-build` : PASS
  (7 checks, aucune régression du menu ; captures
  `/tmp/console-ui-probe/20261226-094035/provider-menu-1440-*.png`).
- **Validation IRL (2026-12-26)** : tests IRL au vert confirmés par le
  demandeur (« Tests IRL au vert ») — clôture du PRD-009 sur la branche ;
  **merge vers `main` effectué le 2026-12-26 après accord explicite** (C-003)
  — merge commit `1912d83`.
