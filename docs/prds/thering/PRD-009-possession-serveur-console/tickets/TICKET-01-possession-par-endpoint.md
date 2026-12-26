# TICKET-01 — Possession serveur par endpoint et plan/apply cohérents

- PRD : `PRD-009-possession-serveur-console`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

`InferenceManager` identifie les serveurs possédés par endpoint local et
n'émet plus de demande de confirmation pour un changement concernant un serveur
possédé par l'application (changement de modèle ou de provider partageant son
endpoint), tout en conservant la détection et l'arrêt d'un vrai serveur externe.

## Périmètre

- `src/ai_studio/thering/console/api/inference.py` :
  - normalisation d'identité d'endpoint local à partir de `chat_url`/`probe_url`
    (schéma, hôte, port ; variantes `localhost`/`127.0.0.1`, slash final, chemin
    `/v1`) ;
  - calcul des endpoints couverts par les serveurs possédés (`_owned` reste
    indexé par `provider_id`, les specs des providers possédés sont relues dans
    le catalogue) ;
  - `preexisting_managed_running()` ignore tout provider `managed` dont
    l'endpoint est déjà couvert par un serveur possédé ;
  - `default_change_plan()` ne demande pas de confirmation quand le serveur est
    possédé directement ou via un endpoint partagé ;
  - `apply_default_change()` conserve les comportements validés : bascule à
    chaud `/api/models/load` pour un modèle changé dans le provider possédé
    (flags `parallel` du provider conservés), arrêt du serveur possédé pour un
    changement de provider, aucune action pour un thinking seul.
- `tests/console/test_console_defaults_lifecycle_ui.py` : ajouter les cas deux
  providers `polystrata` partageant `base_url`/`probe_url`, sans serveur possédé
  (serveur externe), et conserver les tests existants.

Hors périmètre : texte final du message de confirmation (TICKET-02), frontend,
modification de `parallel`/`max_concurrent`, restriction Mistral ×
`polystrata-4`, changement du schéma de `settings.toml`.

## Critères d'acceptation

- [ ] Avec un serveur possédé sur `127.0.0.1:8080`, aucun provider `managed`
      partageant cet endpoint n'est retourné comme préexistant et
      `default_change_plan()` retourne `requires_confirmation=False`.
- [ ] Changement de modèle dans le provider possédé : pas de confirmation,
      bascule à chaud appelée une fois, serveur non arrêté.
- [ ] Changement vers le provider frère partageant le même endpoint : pas de
      confirmation, serveur possédé arrêté, `stop_preexisting_server` non appelé.
- [ ] Sans serveur possédé et avec un serveur externe `ready` : confirmation
      requise, puis un seul arrêt du serveur externe sur confirmation.
- [ ] Cas existants non régressés (provider externe non local, rollback,
      thinking seul) ; `./check.sh` au vert ; commit référencé
      `[PRD-009/TICKET-01]`.

## Plan d'attaque

1. Introduire un helper de normalisation d'endpoint et de calcul des endpoints
   possédés ; le couvrir par des tests unitaires ciblés (`localhost` vs
   `127.0.0.1`, slash final, `/v1`).
2. Filtrer `preexisting_managed_running()` sur les endpoints possédés, sans
   changer le contrat public de `InferenceManager`.
3. Vérifier `default_change_plan()` et `apply_default_change()` sur les trois
   chemins (même provider possédé, provider frère possédé, serveur externe) et
   compléter les tests API.
4. Lancer `./check.sh` et consigner le résultat dans les notes.

## Notes / décisions

Décisions PRD-009 §5.1 et §5.3 : aucune modale pour un serveur possédé, choix A
tranché au cadrage ; détection externe limitée au comportement actuel, mais
raisonnée par endpoint quand plusieurs providers partagent le même. La
combinaison Mistral × `polystrata-4` reste légitime avec le `parallel` du
provider (`--batch 4`).

- Implémenté le 2026-12-26 : helpers `_endpoint_key`/`_spec_endpoint`
  (normalisation `localhost`/`127.0.0.1`, slash final, chemin ignoré) et
  `_owned_state` (ids possédés + endpoints couverts) ; `preexisting_managed_running`
  ignore les providers partageant l'endpoint possédé ; `default_change_plan`
  court-circuite la confirmation pour un provider possédé ou son endpoint
  partagé. Tests ajoutés : provider frère ignoré, externe détecté sans
  possession, changement de modèle possédé sans modale + bascule chaude,
  provider frère possédé sans modale + arrêt. `./check.sh` vert (919 pytest /
  1 skipped, 127 Vitest, ruff/format/mypy `--strict`, Biome + build).
