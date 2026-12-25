# TICKET-06 — TheRing : app harness (CLI, testfile, superviseur, dashboard, scénarios)

- PRD : PRD-001-portage-legacy
- App / périmètre : TheRing
- Statut : fait
- Dépend de : TICKET-05
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter l'app TheRing (ex-`scripts/harness/`) dans `ai_studio.thering`, câbler
l'entrée `ai-studio thering`, embarquer les 16 scénarios TOML dans le paquet et
valider dry-run + run live borné.

## Périmètre

- `thering/{cli,testfile,factory,lifecycle,supervisor,verification,report,
  observability,dashboard,calibration}.py` ; remplacement du squelette
  `thering/cli.py` de P1.
- Scénarios : `scripts/harness/scenarios/*` → `thering/scenarios/` (+ README
  adapté) ; résolution depuis les ressources du paquet, surcharge
  `AI_STUDIO_SCENARIOS_DIR` ; plus de chemin `ROOT/scripts/harness/scenarios`.
- Plus aucun lancement en dur de `scripts/harness/cli.py` (les sous-processus
  Console viendront en T07/T08).
- Tests oracles portés : `test_harness_*.py` (calibration, cli, concurrence,
  contrat, dashboard, factory, lifecycle, observability, report, supervisor,
  testfile, verification), sans `sys.path`.
- Validations : dry-run scénario `smoke` ✓ ; run live **borné** sur instance
  isolée (port dédié, jamais le serveur de dev) ✓ ; artefacts/rapport comparables
  au legacy.

Hors périmètre : Console (T07–T08), perf agents parallèles (backlog).

## Critères d'acceptation

- [ ] App TheRing portée, entrée `ai-studio thering` fonctionnelle (help, run
      dry-run, scénarios listés/résolus depuis le paquet).
- [ ] Tests oracles TheRing verts ; `./check.sh` vert ; `thering` n'importe pas
      `katia`.
- [ ] Dry-run `smoke` ✓ et run live borné ✓ (preuves en notes).
- [ ] Commit référencé `[PRD-001/TICKET-06]`.

## Notes / décisions

- Journal de reprise :
  - Portés dans `thering/` : `cli`, `testfile`, `factory`, `lifecycle`,
    `supervisor`, `verification`, `report`, `observability`, `dashboard`,
    `calibration` (ex-`scripts/harness/`). Entrée `ai-studio thering` câblée
    (`prog="ai-studio thering"`), lancement en sous-processus supprimé.
  - Scénarios : 16 TOML copiés dans `thering/scenarios/` + `__init__.py`
    (`scenarios_dir()` : `AI_STUDIO_SCENARIOS_DIR` ou ressources du paquet via
    `__file__`) + `README.md`. Runs par défaut : `settings.runs_dir()`
    (`~/thering-runs`, surcharge `AI_STUDIO_RUNS_DIR`).
  - Typage strict rattrapé (`_require(cond: object)`, asserts de narrowing,
    `AuditSink` Protocol pour `FanoutAudit`, annotations locales) — zéro
    changement de comportement.
  - Renommages mécaniques : `AI_STUDIO_URL`, `ai-studio.thering.*`.
  - Tests oracles portés : `tests/thering/test_harness_*.py` (12 fichiers) +
    2 tests `_inference_entry` différés de T02 — 836 passed, 1 skipped.
  - Validations : dry-run `scenario_a.toml` borné (`--dry-run --timebox 0.5
    --wake-interval 0.05 --no-dashboard`) ✓ (verdict smoke) ; run live borné
    sur provider `ollama` (instance externe, hors serveur de dev ; timebox 15s,
    max-tokens 128, 1 agent, runs dans `/tmp/thering-live-runs`) ✓ (chaîne live
    complète : provider_ready → run → vérification, agent épuisé → all_dead).
