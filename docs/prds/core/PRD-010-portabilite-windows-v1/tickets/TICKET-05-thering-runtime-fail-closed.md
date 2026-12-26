# TICKET-05 — TheRing runtime : tools workspace et runs fail-closed hors Linux

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : TheRing (runtime)
- Statut : validé
- Dépend de : TICKET-04
- Dernière maj : 2026-12-26

## Objectif (atomique)

Hors Linux, les tools workspace d'un agent TheRing ne sont pas enregistrés et
le lancement d'un run d'agents échoue explicitement au démarrage (message
clair renvoyant à WSL2), au lieu d'un run qui échoue en cours faute de
`write_file`.

## Périmètre

- `src/ai_studio/thering/runtime/poc_tools.py` :
  - `build_registry` / `workspace_specs` : hors Linux
    (`core.filesystem.sandbox_supported()` faux), **aucun** tool workspace
    enregistré (les tools forum restent définis) ;
- `src/ai_studio/thering/runtime/orchestrator.py` : garde au point d'entrée
  d'exécution `run(...)` (couvre `run_stage1`/`run_stage2`, dry-run inclus,
  car le dry-run exécute aussi des tool calls via le registre) → hors Linux,
  lève une erreur explicite avant toute création de dossier de run/effet de
  bord (« sandbox fichiers non supportée sur cette plateforme — utiliser
  WSL2 ») ;
- `src/ai_studio/thering/cli.py` : propage l'erreur proprement (message
  lisible sur stderr, code de retour non nul — pas de traceback brut) ;
- tests : `tests/thering/test_runtime.py` (registre sans workspace hors Linux,
  `run` refusé avant création de dossier) et `tests/thering/test_harness_cli.py`
  (message CLI/erreur) via monkeypatch `sandbox_supported` ; cas Linux inchangé.

Hors périmètre : TICKET-04 (garde + KatIA), TICKET-06 (serveur préexistant),
portage de la sandbox Windows, adaptation de `safe_resolve` aux chemins Windows
(la sandbox reste Linux-only), suppression des étapes TheRing qui n'exécutent
pas d'agents (replay, rapport, calibration restent disponibles).

## Critères d'acceptation

- [ ] Hors Linux simulé : `build_registry` n'enregistre aucun tool workspace
      (`write_file`/`read_file` absents du registre) ; les tools forum restent
      inchangés.
- [ ] Hors Linux simulé : `orchestrator.run("stage1"/"T1"/…, config)` lève une
      erreur explicite (message contenant « sandbox » et « WSL2 ») **avant** la
      création du dossier de run ; le CLI la rend en message lisible avec code
      de retour non nul.
- [ ] Sous Linux : comportement et tests existants inchangés (registre complet
      forum + workspace, runs/dry-runs fonctionnent).
- [ ] `./check.sh` au vert ; commit référencé `[PRD-010/TICKET-05]`.

## Plan d'attaque

1. Conditionner `workspace_specs`/`build_registry` à `sandbox_supported()`.
2. Ajouter le garde dans `orchestrator.run` (exception dédiée ou `RuntimeError`
   formaté) et la prise en charge CLI (stderr lisible + code retour).
3. Tests via monkeypatch de `sandbox_supported` (registre vide + refus précoce
   + CLI).
4. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-010 §5 pt 1 validé : hors Linux, **refus explicite au lancement** du run
(pas d'échec en cours) ; les commandes TheRing hors exécution d'agents (replay,
rapport, calibration) restent disponibles. Dépendance TICKET-04 : utilise
`sandbox_supported()` de `core/filesystem.py`.

- Implémenté le 2026-12-26 : `build_registry` (`poc_tools.py`) n'enregistre les
  workspace specs que si `core.filesystem.sandbox_supported()` est vrai (forum
  conservé) ; `orchestrator.py` ajoute `require_sandbox_supported()` et
  `SANDBOX_UNSUPPORTED_MESSAGE` (refus au point d'entrée `run`, dry-run inclus) ;
  `thering/cli.py` appelle le garde en tête de `run_test_file` et au démarrage
  de `main` (message stderr lisible + code 1, sans traceback). Tests ajoutés
  (`tests/thering/test_runtime.py` : registre sans workspace hors Linux, refus
  avant création ; `tests/thering/test_harness_cli.py` : refus API + message
  CLI). `./check.sh` vert (935 passed, 2 skipped).
