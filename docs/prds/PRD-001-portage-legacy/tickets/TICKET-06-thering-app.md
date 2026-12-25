# TICKET-06 — TheRing : app harness (CLI, testfile, superviseur, dashboard, scénarios)

- PRD : PRD-001-portage-legacy
- App / périmètre : TheRing
- Statut : à faire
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

- Journal de reprise à remplir.
