# TICKET-02 — Dépendance tzdata

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : Core
- Statut : à faire
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

`tzdata` est déclaré en dépendance inconditionnelle du projet et
`ZoneInfo("Europe/Paris")` (outil `heure_locale`) fonctionne sans base de
fuseaux système (Windows).

## Périmètre

- `pyproject.toml` + `uv.lock` : ajout de la dépendance via `uv add tzdata`
  (jamais à la main) ;
- test ciblé : `zoneinfo` / outil `heure_locale` avec un fuseau IANA explicite
  (`Europe/Paris`) dans `tests/core/test_tools.py`.

Hors périmètre : autres fuseaux ou fonctionnalités `tools`, ajout d'autres
dépendances, changement du comportement `ZoneInfo` (dégradation contrôlée
existante conservée).

## Critères d'acceptation

- [ ] `tzdata` figure dans les dépendances de `pyproject.toml` et dans
      `uv.lock` (via `uv add tzdata`).
- [ ] Un test vérifie que l'outil `heure_locale` avec un fuseau IANA
      (`Europe/Paris`) retourne une heure valide (et non une erreur de fuseau).
- [ ] Aucune autre dépendance ajoutée ; `./check.sh` au vert ; commit référencé
      `[PRD-010/TICKET-02]`.

## Plan d'attaque

1. `uv add tzdata` puis `uv sync`.
2. Compléter `tests/core/test_tools.py` sur un fuseau IANA explicite.
3. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

Décision ETUDE-001 §5 n°7 (reprise PRD-010 §5) : dépendance **inconditionnelle**
(paquet purement données), pas de marqueur `platform_system == "Windows"`.
