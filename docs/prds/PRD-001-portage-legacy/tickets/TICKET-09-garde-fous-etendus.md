# TICKET-09 — Garde-fous étendus (architecture, chemins, doc providers, ressources)

- PRD : PRD-001-portage-legacy
- App / périmètre : transverse
- Statut : fait
- Dépend de : TICKET-04, TICKET-06, TICKET-08
- Dernière maj : 2026-12-25

## Objectif (atomique)

Étendre les tests de garde-fous pour verrouiller la cible : imports et chemins
legacy interdits, config sans fallback, doc providers complète, ressources
empaquetées.

## Périmètre

- `tests/test_architecture.py` durci :
  - interdiction des imports `polystrata.*`/`harness.*`/`forum_poc.*` ;
  - interdiction `sys.path.insert`/`append` ;
  - interdiction des motifs legacy (`~/.polystrata`, `POLYSTRATA_*`,
    `scripts/harness`, `apps/console`, `polystrata-forum-runs`, `sandbox_polystrata`)
    hors liste blanche (moteur PolyStrata, `kind = "polystrata"`,
    `PolystrataAdapter`, doc de migration/`docs/LEGACY.md`) ;
  - règles de dépendance core ← apps / isolation KatIA/TheRing/Console.
- Test « aucun fallback `~/.polystrata` » : config absente → erreur explicite avec
  exemple minimal (toutes les apps).
- Test doc providers : le README documente toutes les clés providers (repris du
  legacy, redirigé).
- Test paquet : ressources `scenarios/` et `console/web/` présentes dans le wheel
  (`uv build` ou inspection) ; chemins résolus depuis `__file__`.
- Vérifier que les tests legacy non portés (PoC gelé) restent dans le legacy et
  que les compteurs skipped sont explicites (pas de perte silencieuse).

Hors périmètre : cutover documentaire et tag (T10).

## Critères d'acceptation

- [ ] Garde-fous en place et verts sur le code porté ; chaque garde-fou a un test
      qui échouerait sur une régression.
- [ ] `./check.sh` vert.
- [ ] Commit référencé `[PRD-001/TICKET-09]`.

## Notes / décisions

- Journal de reprise :
  - `tests/test_architecture.py` durci : motifs legacy étendus
    (`polystrata-forum-runs`, `sandbox_polystrata`, `polystrata-console`) ;
    `test_aucun_import_legacy` (polystrata/harness/forum_poc) ; `sys.path` ;
    règles de dépendance ; `test_aucune_branche_provider_polystrata_dans_appelants`
    (ex-test `test_providers.py` différé de T02, chemins redirigés).
  - `tests/test_garde_fous.py` (nouveau) : config absente → erreur explicite
    avec exemple minimal pour KatIA, TheRing et la Console API (subprocess,
    HOME/XDG isolés, aucun `~/.polystrata` créé) ; chemins ressources résolus
    depuis `__file__` ; wheel (`uv build --wheel`) contient les 16 scénarios +
    le frontend (sources + `dist/`) et **aucun** `node_modules`.
  - `pyproject.toml` : `source-exclude` `**/node_modules/**` et `**/__pycache__/**`
    (avant : wheel 35 Mo / 10 805 entrées avec node_modules ; après : ~0,5 Mo /
    133 entrées, 16 scénarios, 6 fichiers dist).
  - `README.md` : section « Providers et modèle — référence complète » (toutes
    les clés surface + avancées, kinds, défauts par kind, migration) reprise du
    legacy et adaptée (`ai-studio katia providers`, XDG) ;
    `test_readme_documente_toutes_les_cles_providers` remis dans
    `tests/core/test_providers.py` (différé de T02).
  - `docs/LEGACY.md` : liste explicite des tests legacy non portés
    (`test_autonomous.py`, `test_live_server.py` opt-in) + skip conservé
    (`test_server_lifecycle`, 1 skipped) ; `presentation.py` porté en T05.
