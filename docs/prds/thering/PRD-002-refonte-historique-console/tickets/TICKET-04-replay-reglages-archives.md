# TICKET-04 — Replay : restitution en lecture seule des réglages archivés du run

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (API + frontend)
- Statut : validé
- Dépend de : TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

En replay d'un run archivé, restituer les réglages utilisés lors du test depuis
`meta.json` (dont `thinking` et les modèles disparus), sans dépendre de la config
globale ni la modifier.

## Périmètre

- Observabilité/API : exposer/restaurer dans la vue de replay les réglages
  archivés par agent (`provider`, `model`, `requested_model`, `thinking` depuis
  `meta.inference.agents`) et les réglages du run (`default_provider`/`provider`/
  `model`, `bounds`, `max_tokens_per_turn`, `request_timeout_s`,
  `execution_mode`) — `view_from_events` / `/api/runs/{test}/{run}` selon besoin.
- Frontend : les vues de replay (AgentPanel/Console, RunSummaryCard,
  ConsoleRecap, onglet Test/ScenarioDetail en replay) affichent les valeurs
  archivées du run, y compris `thinking`, et jamais la config globale courante ni
  les valeurs « défaut » du scénario courant comme réglages du run ; l'onglet Test
  en replay affiche les réglages résolus du run ou signale que la définition TOML
  a changé/disparu (fallback meta).
- Modèle/provider absent du catalogue ou config globale changée : le replay
  affiche les valeurs archivées telles quelles (aucune erreur, aucun écrasement) ;
  la config globale n'est jamais modifiée.
- Tests : pytest (vue/API avec meta `inference` ≠ config courante, modèle absent,
  `thinking`) ; Vitest (rendu replay avec provider/model/`thinking` archivés,
  fallback meta si scénario absent/modifié).

Hors périmètre : mutation de la config globale, relance/ré-exécution,
modification des artefacts.

## Critères d'acceptation

- [ ] En replay, provider/modèle/`thinking` par agent et réglages du run
      proviennent de `meta.json` ; test dédié avec changement de config
      globale/modèle.
- [ ] Modèle/provider supprimé du catalogue → replay affiche la valeur archivée
      sans erreur ; config globale inchangée.
- [ ] Aucune vue de replay ne présente la config globale courante ou « défaut »
      du scénario courant comme réglage du run ; scénario TOML changé/disparu →
      fallback meta signalé.
- [ ] Tests pytest + Vitest verts ; `./check.sh` au vert ; commit référencé
      `[PRD-002/TICKET-04]`.
- [ ] `STATUS.md` mis à jour (C-009).

## Plan d'attaque

- Vérifier d'abord la forme réelle (C-001) : `meta.inference.agents` contient
  `provider`/`model`/`requested_model`/`thinking` (vu sur
  `~/thering-runs/TEST-015`) ; `view_from_events` ne restitue que
  provider/model aujourd'hui.
- Étendre `RunViewModel`/snapshot agent avec `thinking` (et `requested_model` si
  utile) ; vérifier `RunViewModel.snapshot()` et les tests observabilité existants.
- Frontend : AgentPanel affiche `thinking` s'il existe ; RunSummaryCard/
  ConsoleRecap utilisent meta ; ScenarioDetail en replay doit privilégier les
  réglages du run (meta) sur la TOML courante (ou signaler l'écart/absence).
- Vérifier que le header/ModelSettings restent la config globale **courante**
  (contrôles de lancement) tout en indiquant clairement qu'en replay les réglages
  affichés sont ceux du run archivé — ne pas confondre les deux.

## Notes / décisions

- Validation demandeur 2026-12-25 (§5.1 PRD) : restitution **en lecture seule**,
  pas de ré-application à la config globale, pas de relance.
- Constat initial : `view_from_events` restaure provider/model mais pas
  `thinking` ; header/ModelSettings = config globale ; onglet Test = TOML
  courante.
- **Journal (2026-12-25)** :
  - Backend : `AgentView`/`view_from_events` restituent `requested_model` et
    `thinking` depuis `meta.inference.agents` (snapshot JSON) ;
    `/api/scenarios/{test_id}` expose `test_file_sha256` (comparaison avec
    `meta.test_file_sha256`).
  - Frontend : `inferenceLabel` (provider/modèle/demandé/thinking) dans `lib.js`,
    utilisée par `AgentPanel`, `RunSummaryCard`, `ConsoleRecap`, sidebar Run ;
    `ScenarioDetail` accepte `runMeta` (valeurs du run prioritaires, carte
    « Réglages du run archivé », tags « réglages du run archivé » /
    « définition TOML modifiée depuis le run ») ; fallback scénario absent enrichi
    (inférence/thinking, exécution, tokens/tour, timeout) ; `ModelSettings`
    marque « config globale courante (lancement) ».
  - Tests : pytest observabilité + API (detail replay, hash scénario) ; Vitest
    AgentPanel/RunSummaryCard/ConsoleRecap/ScenarioDetail/App.
  - Vérifié Playwright/Firefox : replay d'un run archivé → provider/modèle/
    thinking archivés visibles partout (sidebar, Console/agents, récap, résumé,
    onglet Test), sans erreur. Test avec config globale temporaire
    `ollama/modele-supprime` (modèle disparu) : replay intact, valeurs archivées
    `polystrata/qwen4-… · thinking high`, config fichier inchangée (sha256
    avant/après identique).
  - Gate : `./check.sh` vert (914 pytest / 1 skipped, 91 Vitest,
    ruff/format/mypy ✓).
