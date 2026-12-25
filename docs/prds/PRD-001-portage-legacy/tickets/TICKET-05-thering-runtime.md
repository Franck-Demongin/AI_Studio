# TICKET-05 — TheRing : runtime (ex-forum_poc vivant)

- PRD : PRD-001-portage-legacy
- App / périmètre : TheRing
- Statut : fait
- Dépend de : TICKET-01, TICKET-02, TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Absorber la partie **vivante** de `scripts/forum_poc/` dans `ai_studio.thering.runtime`
avec ses tests oracles, et laisser le PoC historique gelé au legacy.

## Périmètre

- Cartographier les imports du CLI/runtime vivant (`scripts/harness/*`, tests) pour
  déterminer exactement les modules vivants : `agent_loop`, `budget`, `journal`,
  `audit`, `poc_tools`, `autonomous_tools`, `persistence`, `orchestrator`
  (au moins `setup_run_dir`), `tasks` si requis.
- Les porter dans `thering/runtime/` (imports `ai_studio.*`, aucun `sys.path`,
  aucune dépendance à KatIA) ; les modules historiques gelés (`run.py`,
  `presentation.py`, `autonomous.py`, `autonomous_tasks.py`) restent dans le legacy.
- Chemins de runs : `~/thering-runs/<test>/<run>/` par défaut, surcharge
  `AI_STUDIO_RUNS_DIR` (dérivés au runtime).
- Tests oracles portés : `test_forum_poc.py`, `test_persistence.py`,
  `test_autonomous_tools.py` (+ tests vivants associés), cibles redirigées.

Hors périmètre : CLI/testfile/factory/supervisor/etc. (T06), Console (T07–T08),
PoC gelé et `test_autonomous.py` associé.

## Critères d'acceptation

- [ ] Runtime vivant dans `thering/runtime/`, cartographie documentée dans les
      notes (liste portée / laissée legacy avec justification).
- [ ] Tests oracles portés verts ; `./check.sh` vert ; `thering` n'importe pas
      `katia`.
- [ ] Commit référencé `[PRD-001/TICKET-05]`.

## Notes / décisions

- Journal de reprise — cartographie `forum_poc` :
  - **Portés** dans `thering/runtime/` : `agent_loop`, `audit`,
    `autonomous_tools`, `budget`, `journal`, `orchestrator`, `persistence`,
    `poc_tools`, `presentation`, `tasks`. Raisons : `orchestrator` importe
    `tasks`/`presentation` et `test_forum_poc` (oracle) couvre
    `default_config`, `run_stage1/2`, `render_run_dir` ; `presentation` est un
    rendu pur (sans dépendance lourde).
  - **Laissés legacy (gelés)** : `run.py` (CLI PoC), `autonomous.py`,
    `autonomous_tasks.py` (PoC autonome ETUDE-003), `__init__.py` legacy,
    `test_autonomous.py` associé.
  - Renommages mécaniques : `AI_STUDIO_URL` (ex-`POLYSTRATA_URL` dans
    `default_config`), préfixe temp `ai-studio-run-`, docstrings redirigées.
  - Typage strict rattrapé (annotations locales, `Any` ciblé) sans changement
    de comportement.
  - Tests portés : `tests/thering/test_runtime.py` (ex-`test_forum_poc.py`),
    `test_persistence.py`, `test_autonomous_tools.py` — 519 passed,
    1 skipped.
