# TICKET-01 — Conditionnement des tests POSIX sous Windows

- PRD : `PRD-011-ci-github-actions-releases`
- App / périmètre : transverse (tests)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

La suite pytest peut tourner sous Windows sans faux échecs : les tests
intrinsèquement POSIX sont marqués/skippés `sys.platform != "linux"` et aucun
test multi-plateforme (dont ceux de PRD-010) n'est masqué.

## Périmètre

- Inventaire des tests POSIX-only (constat ETUDE-001 §2.3) :
  - faux exécutables `#!/bin/sh` + `chmod(0o755)`
    (`tests/core/test_providers.py`, `tests/console/test_console_inference.py`),
  - `chmod(0o000)` (`tests/katia/test_chat.py`),
  - `HOME`/`XDG_*` (`tests/core/test_settings.py`),
  - `/tmp` en dur, `SIGTERM` (`tests/thering/test_harness_cli.py`),
  - tests `ss`/`/proc`/`stop_preexisting_server` Linux (`tests/console/…`),
  - tests du skill `console-ui-check` si applicables.
- Conditionnement au niveau le plus local possible (`pytest.mark.skipif`
  `sys.platform != "linux"` sur le test ou le module, ou fixture) — **sans**
  skippper les tests multi-plateforme (PRD-010 : `sandbox_supported`,
  chemins Windows, fail-closed, encodage, etc.).
- Vérification : suite complète Linux inchangée (mêmes passes ; seuls des
  tests Windows-only de PRD-010 restent skippés sous Linux) ; exécution locale
  ou rapport de run Windows si disponible.

Hors périmètre : workflow GitHub Actions (TICKET-02), réécriture de tests POSIX
pour les porter sous Windows, `check.sh` (reste Linux), moteur local.

## Critères d'acceptation

- [ ] Chaque test POSIX-only recensé est marqué/skippé hors Linux (raison
      explicite), sans modifier son exécution sous Linux.
- [ ] Aucun test multi-plateforme (PRD-010 et autres) n'est skippé.
- [ ] `./check.sh` vert sous Linux (même nombre de passed/skipped qu'avant,
      hors nouveaux marqueurs) ; commit référencé `[PRD-011/TICKET-01]`.

## Plan d'attaque

1. Lister les échecs/tests POSIX-only (recherche `#!/bin/sh`, `chmod`, `/tmp`,
   `HOME`, `XDG_`, `SIGTERM`, `ss`, `/proc` dans `tests/`).
2. Appliquer `pytest.mark.skipif(sys.platform != "linux", reason=...)` au bon
   niveau (module/test) avec import `sys`.
3. Lancer `./check.sh`, consigner le décompte dans les notes.

## Notes / décisions

PRD-011 §5 pt 5 validé : conditionnement `sys.platform != "linux"` des tests
POSIX uniquement (aucun test multi-plateforme skippé). Nécessaire à la matrice
`windows-latest` de TICKET-02.

- Implémenté le 2026-12-26 : tests PRD-010 multi-plateformes déplacés dans
  `tests/core/test_sandbox_platform.py`, `tests/thering/test_portability_runtime.py`
  et `tests/thering/test_portability_cli.py` ; `import sys` + `pytestmark
  skipif(sys.platform != "linux")` ajoutés aux modules intrinsèquement Linux
  (`tests/core/test_filesystem*.py`, `tests/thering/test_runtime.py`,
  `test_harness_cli/concurrence/contrat/dashboard/factory/lifecycle/supervisor/verification.py`) ;
  `tests/katia/test_chat.py` : test `chmod 0o000` skippé hors Linux, test `~`
  adapté Windows (`USERPROFILE`). `./check.sh` vert (936 passed, 2 skipped —
  décompte Linux inchangé).
