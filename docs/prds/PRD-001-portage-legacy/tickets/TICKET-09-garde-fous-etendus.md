# TICKET-09 — Garde-fous étendus (architecture, chemins, doc providers, ressources)

- PRD : PRD-001-portage-legacy
- App / périmètre : transverse
- Statut : à faire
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

- Journal de reprise à remplir.
