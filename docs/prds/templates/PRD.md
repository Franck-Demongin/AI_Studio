# PRD-NNN — <titre de l'initiative>

> Exigences d'une initiative. Dossier : `PRD.md` + `tickets/TICKET-NN-*.md`.
> Emplacement : `docs/prds/<périmètre>/PRD-NNN-<slug>/` avec `périmètre` ∈
> `core` | `katia` | `thering` | `process` (règles : `docs/prds/README.md`,
> C-008). La nature (`feat`/`tech`/`docs`/`process`) est une métadonnée.
> État : brouillon | validé | en cours | terminé.
> Cycle de vie : un PRD reste `brouillon`, **sans dossier `tickets/`**, jusqu'à
> validation par le demandeur (C-013).
> Point de reprise global : `STATUS.md` (racine du dépôt).

## 1. Contexte et objectif

<Pourquoi cette initiative ; besoins identifiés lors du cadrage ; objectif unique
et vérifiable.>

## 2. Périmètre

### Inclus

- <axes fonctionnels numérotés, avec critères observables>

### Exclus (hors périmètre)

- <ce qui est explicitement refusé, et pourquoi>

## 3. Contraintes techniques

<stack, qualité (ruff/format/mypy/pytest), dépendances autorisées, architecture
existante à préserver — ex. règles `docs/ARCHITECTURE.md` et
`tests/test_architecture.py`.>

## 4. Backlog

<propositions non retenues pour l'instant, à réévaluer après usage ;
tableau proposition | statut | note.>

## 5. Points ouverts

<Questions à trancher avant implémentation (produit ou archi), numérotées,
avec propositions de l'agent et triées bloquant / non bloquant / arbitrage
(en-tête de `CONVENTIONS.md`). Rien ne doit rester flou à l'ouverture d'un
ticket. La validation du demandeur (points tranchés) fait passer le PRD à
`validé` et autorise la création des tickets (C-013).>
