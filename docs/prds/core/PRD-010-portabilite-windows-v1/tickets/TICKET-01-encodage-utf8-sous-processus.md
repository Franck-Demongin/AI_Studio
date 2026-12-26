# TICKET-01 — Encodage UTF-8 explicite des sous-processus

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : Core (transverse)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

Les quatre appels `subprocess.run(..., text=True)` décodent explicitement en
UTF-8 (`encoding="utf-8", errors="replace"`), indépendamment de la locale
(plus de dépendance à `cp1252` sous Windows 3.13/3.14).

## Périmètre

- `src/ai_studio/core/providers_upstream.py` (inventaire `strata models list`) ;
- `src/ai_studio/thering/runtime/audit.py` (`git rev-parse`) ;
- `src/ai_studio/thering/console/api/run_manager.py` (stderr du run CLI) ;
- `src/ai_studio/thering/console/api/inference.py` (`ss`, `_listening_pids`) ;
- tests ciblés : vérifier les kwargs passés à `subprocess.run`
  (`encoding="utf-8"`, `errors="replace"`) par monkeypatch/fake, dans les
  fichiers de tests existants ou nouveaux (un par module).

Hors périmètre : autres I/O texte (déjà `encoding="utf-8"` explicite), refactor
des commandes invoquées, gestion des `subprocess` sans `text=True` (binaires
inchangés), modification du comportement Linux (déjà UTF-8).

## Critères d'acceptation

- [ ] Les quatre appels portent `encoding="utf-8"` et `errors="replace"`.
- [ ] Un test vérifie explicitement ces kwargs pour chaque site (ou chaque
      famille de site).
- [ ] Aucune régression du comportement Linux ; `./check.sh` au vert
      (ruff + format + mypy `--strict` + Biome/build/Vitest + pytest) ; commit
      référencé `[PRD-010/TICKET-01]`.

## Plan d'attaque

1. Modifier les 4 appels (aucun autre changement de comportement).
2. Ajouter/mettre à jour les tests de kwargs par module.
3. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-010 §5 pt 2 validé : `errors="replace"` retenu pour les 4 sites (logs,
stderr, `ss`, JSON — les JSON restent validés et une erreur de décodage donne
le message d'erreur explicite déjà prévu).

- Implémenté le 2026-12-26 : `encoding="utf-8", errors="replace"` ajouté aux
  quatre appels (`providers_upstream.list_upstream_models`, `audit.git_commit`,
  `run_manager` Popen stderr, `inference._listening_pids`). Tests ajoutés :
  `test_inventaire_upstream_subprocess_encoding_utf8` (`tests/core/test_providers.py`),
  `tests/thering/test_harness_audit.py::test_git_commit_subprocess_encoding_utf8`,
  assertions kwargs dans `tests/console/test_console_inference.py`
  (`test_run_manager...` + `test_listening_pids_subprocess_encoding_utf8`).
  `./check.sh` vert (923 passed, 1 skipped, ruff/format/mypy, Biome/Vitest/build).
