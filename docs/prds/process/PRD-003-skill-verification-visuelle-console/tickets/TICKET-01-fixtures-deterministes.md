# TICKET-01 — Fixtures déterministes pour la Console

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Fournir un générateur Python déterministe de fixtures Console (scénarios TOML,
runs, settings isolé) prêt à alimenter une Console lancée hors configuration
utilisateur.

## Périmètre

- Script `.agents/skills/console-ui-check/scripts/fixtures.py` (stdlib, aucun
  ajout de dépendance) : génère sous `--out <dir>` :
  - `runs/` : runs minimalistes du harness (`meta.json`, `report.json`,
    `log.jsonl`, `forum.jsonl`, `test-card.md`), couvrant les cas de
    l'Historique : provider/modèles multiples, run sans `inference`, 3 agents en
    `défaut` (scénario sans provider/modèle explicite + `test_file_sha256`
    correspondant au TOML généré), verdicts variés (`pass`, `fail`, `abort`),
    run interrompu/sans rapport ;
  - `scenarios/` : au moins deux scénarios TOML valides (`TEST-101` à 3 agents
    sans provider/modèle explicites, `TEST-102` avec provider/modèle explicites)
    chargeables par `load_test_file` ;
  - `config/ai-studio/settings.toml` : provider de fixture **non `managed`**
    (aucune sonde réseau/serveur moteur) valide pour `load_providers_config` ;
  - arborescence prête pour l'isolation : `AI_STUDIO_RUNS_DIR=<out>/runs`,
    `AI_STUDIO_SCENARIOS_DIR=<out>/scenarios`, `XDG_CONFIG_HOME=<out>/config`,
    `XDG_DATA_HOME=<out>/data`.
- Contenu déterministe (dates/noms fixes, deux générations identiques) ; aucune
  écriture hors de `--out` ; jamais de copie de `~/thering-runs` ni de
  `~/.config/ai-studio`.

Hors périmètre : orchestrateur, probe/recettes (T02/T03), modification de l'API
ou de l'UI, création de runs réels/inférences.

## Critères d'acceptation

- [x] `uv run python .agents/skills/console-ui-check/scripts/fixtures.py --out <tmp>`
      crée l'arborescence décrite et sort le chemin du dossier généré.
- [x] Les scénarios générés passent `load_test_file` et le settings passe
      `load_providers_config` ; les JSON de runs sont valides et exposent les
      champs attendus par `GET /api/runs` (dont `test_file_sha256`,
      `inference`, `provider`, `model`).
- [x] Les cas de l'Historique listés ci-dessus sont présents (dont 3 agents en
      `défaut` et un run sans `inference`) et reproductibles à l'identique.
- [x] Aucune écriture en dehors de `--out` (vérifiée par inspection/`mktemp`).
- [x] `./check.sh` au vert ; commit référencé `[PRD-003/TICKET-01]`.

## Plan d'attaque

1. Lire les formes réelles (`thering/testfile.py`, `thering/console/api/main.py`
   `_runs`, `thering/console/api/config.py`, `observability.py`, `lib.js`
   `runAgentsDetail`) pour les champs minimaux valides (C-001/C-006).
2. Écrire `fixtures.py` sans dépendance externe (JSON/TOML en texte, sha256 via
   stdlib) avec une fonction appelable et un CLI `--out`.
3. Vérifier la génération par commande, deux fois dans deux dossiers (diff), puis
   valider les scénarios/settings via les chargeurs du projet.

## Notes / décisions

- PRD-003 B1/N3 : skill `console-ui-check`, artefacts temporaires isolés.
- Sert de socle à T02/T03 : l'orchestrateur pourra appeler le script ou importer
  sa fonction (choix au T02).
- **Journal (2026-12-25)** : `fixtures.py` (stdlib seule) écrit 5 runs
  (`multi`, `trois_defauts`, `legacy` sans `inference`, `interrompu`,
  `sans_rapport`), 2 scénarios TOML et un `settings.toml` à deux providers
  `openai-chat` (`lifecycle=remote`, aucune sonde). Validé par deux générations
  `diff -r` identiques, `load_test_file`/`load_providers_config` et `_runs()`
  (5 runs attendus, tri par date, `inference` absente pour `legacy`).
