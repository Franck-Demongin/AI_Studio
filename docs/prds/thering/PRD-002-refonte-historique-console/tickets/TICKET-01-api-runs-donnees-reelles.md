# TICKET-01 — API `/api/runs` : données réelles du run et tri chronologique

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (API)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Exposer dans `GET /api/runs` les données réelles de chaque run (`provider`,
`model`, `inference`) lues depuis `meta.json` et trier la liste globalement par
`started_at` décroissant.

## Périmètre

- `thering/console/api/main.py` (`_runs()`) : ajouter `provider`
  (`meta.provider`), `model` (`meta.model`), `inference` (`meta.inference` :
  `default_provider` + `agents` par handle avec `provider`, `model`,
  `requested_model`, `thinking`), valeurs absentes → `None` (jamais les défauts
  courants).
- Tri global : `started_at` décroissant ; fallback nom de run décroissant si
  `started_at` absent/invalide (ne plus grouper par `test_id`).
- Conserver tous les champs existants consommés par le frontend.
- Tests pytest (`tests/console/test_console_api.py`) : run avec `inference`
  multi-agents ≠ défaut courant ; run ancien sans `inference` → `None` ; ordre
  global inter-tests ; fallback sans `started_at`.

Hors périmètre : frontend (T02–T04), format des artefacts, endpoints
supplémentaires.

## Critères d'acceptation

- [ ] `GET /api/runs` expose `provider`, `model`, `inference` réels ; absent →
      `null`.
- [ ] Ordre global chronologique descendant (fallback nom de run), test
      inter-tests dédié.
- [ ] Tests pytest verts ; `./check.sh` au vert ; commit référencé
      `[PRD-002/TICKET-01]`.
- [ ] `STATUS.md` mis à jour (C-009).

## Plan d'attaque

- Partir de `_runs()` dans `main.py` (lit `meta.json`/`report.json`, filtre
  `meta.test_id`, trie par dossiers).
- Trier les items après collecte par clé `(started_at ou "", run)` descendante ;
  vérifier l'impact éventuel sur les tests API existants (ordre attendu).
- Exposer `inference` tel quel (dict JSON) ; `null` si absent/mal typé.
- Tests dans `tests/console/test_console_api.py`.

## Notes / décisions

- Décisions PRD §5 : D1a (provider/modèle réel), D5 (tri global par
  `started_at`), D6 (fallback).
- `_runs()` actuel ne renvoie pas `provider`/`model`/`inference` ; constat
  vérifié 2026-12-25.
- **Journal (2026-12-25)** : `_runs()` expose `provider`/`model`/`inference`
  (dict ou `null`) et trie globalement via `_run_sort_key` (`started_at` puis nom
  de run décroissants, fallback chaîne vide). Tests ajoutés dans
  `tests/console/test_console_api.py` (données réelles + ancien run sans
  inference ; tri global inter-tests + fallback sans date). Gate :
  `./check.sh` vert (913 pytest / 1 skipped, Vitest 84, ruff/format/mypy ✓).
