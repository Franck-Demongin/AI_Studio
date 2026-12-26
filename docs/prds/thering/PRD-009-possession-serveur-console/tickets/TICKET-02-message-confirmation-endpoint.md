# TICKET-02 — Message de confirmation par endpoint et recette Console

- PRD : `PRD-009-possession-serveur-console`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-26

## Objectif (atomique)

Le message de la modale de confirmation d'un vrai serveur externe désigne
l'endpoint/le port local préexistant et le couple cible `provider / model`,
sans présenter un `provider_id` arbitraire comme identité du serveur.

## Périmètre

- `src/ai_studio/thering/console/api/inference.py` :
  - construction du message de `default_change_plan()` à partir de l'endpoint
    du serveur externe détecté (`http://127.0.0.1:8080` ou équivalent) et du
    couple cible `provider_id / model_id` ;
  - conservation du titre actuel de la modale (« Confirmation fermeture du
    serveur ») et du flux `requires_confirmation` / `confirm_close_preexisting`.
- `tests/console/test_console_defaults_lifecycle_ui.py` : assertions sur le
  message (présence de l'endpoint/port, du couple cible, absence d'attribution
  du serveur à un provider ambigu) pour un ou plusieurs providers partageant
  l'endpoint.
- Vérification des tests frontend `ProviderMenu.test.jsx` et
  `ModelSettings.test.jsx` (la modale est générique et affiche
  `updated.message`) ; recette Console ciblée de la modale de confirmation avec
  un serveur externe (ou vérification visuelle via `console-ui-check` si un
  fixture permet de la déclencher).

Hors périmètre : logique de possession par endpoint et `apply_default_change`
(TICKET-01), refonte de la modale ou de son style, ajout d'une modale pour un
serveur possédé, changement de l'API `/api/defaults`.

## Critères d'acceptation

- [ ] Le message de confirmation pour un serveur externe cite explicitement son
      endpoint/port local (ex. `http://127.0.0.1:8080`) et le couple cible
      `provider / model`.
- [ ] Avec deux providers `polystrata` partageant le même endpoint, le message
      reste non ambigu et ne mélange pas un id de provider « running » avec la
      cible.
- [ ] Le clic « Fermer et utiliser » transmet toujours
      `confirm_close_preexisting=true` et déclenche un seul arrêt du serveur
      externe ; « Annuler » ne persiste rien.
- [ ] Tests backend/API et Vitest existants verts ; `./check.sh` au vert ;
      commit référencé `[PRD-009/TICKET-02]`.

## Plan d'attaque

1. Définir un helper de libellé d'endpoint (origine probe/chat normalisée) et
   l'utiliser dans le message de `default_change_plan()`.
2. Adapter/ajouter les assertions backend sur le message et la non-régression
   du flux de confirmation (`ProviderMenu`/`ModelSettings` restent génériques).
3. Faire la recette Console ciblée (serveur externe ou fixture) et consigner le
   résultat + `./check.sh`.

## Notes / décisions

Décision PRD-009 §5.2 : message par endpoint/port, sans `provider_id` comme
identité du serveur ; titre de modale conservé. Dépend de TICKET-01 pour la
sémantique de possession par endpoint.

- Implémenté le 2026-12-26 : `_endpoint_label` + message
  « Un serveur local préexistant (`http://127.0.0.1:8080`) n'a pas été démarré
  par l'application. Confirmer sa fermeture pour utiliser
  `provider / model` » ; plus de `running_id` dans le message. Tests ajoutés :
  message par endpoint + couple cible pour un serveur externe avec deux
  providers `polystrata` partageant l'endpoint (sans attribution ambiguë),
  non-régression confirmation/arrêt unique, rollback et thinking seul.
  `./check.sh` vert (920 pytest / 1 skipped, 127 Vitest, ruff/format/mypy
  `--strict`, Biome + build) ; recette visuelle `console-ui-check
  --recipe provider-menu --widths 1440 --no-build` : PASS 7 checks, captures
  `/tmp/console-ui-probe/20261226-093206/provider-menu-1440-*.png` (la modale
  elle-même reste couverte par les tests API + Vitest ProviderMenu/ModelSettings,
  aucun fixture ne déclenchant un serveur externe).
