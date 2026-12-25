# TICKET-04 — KatIA : app chatbot (CLI, REPL, commandes, affichage)

- PRD : PRD-001-portage-legacy
- App / périmètre : KatIA
- Statut : à faire
- Dépend de : TICKET-01, TICKET-02, TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter l'app KatIA (ex-`polystrata/{chat,cli}.py`) dans `ai_studio.katia`, câbler
l'entrée `ai-studio katia` et valider par les tests oracles + un smoke CLI borné.

## Périmètre

- `katia/chat.py` (REPL, commandes `/help`, `/model`, `/reset`, `/save`, `/load`,
  `/set`, `/stats`, `/verbose`, `/extra`, `/tavily`, `/quit`, streaming,
  multiligne, images), `katia/cli.py` (`ai-studio katia chat`, `models`,
  `providers` selon la surface legacy — sous-commandes câblées sur `core`).
- Remplacement du squelette `katia/cli.py` de P1 ; suppression des constantes
  provider devenues core.
- Tests oracles portés : `test_chat.py`, `test_cli.py` (mêmes assertions, cibles
  `ai_studio.katia.*`/`ai_studio.core.*`), `test_chat_base.py` déjà en T01.
- Smoke borné : `ai-studio katia chat "…"` one-shot (max-tokens borné) sur un
  provider de la config nouvelle ; config absente → erreur explicite ; aucun accès
  `~/.polystrata`.

Hors périmètre : webapp `katia/web/` (étage 2, backlog), TheRing (T05–T06).

## Critères d'acceptation

- [ ] App KatIA portée dans `katia/`, entrée `ai-studio katia` fonctionnelle
      (help, chat one-shot, models).
- [ ] Tests oracles KatIA verts ; `./check.sh` vert ; aucun import `thering`.
- [ ] Smoke borné annoncé dans la note + preuve qu'aucun accès `~/.polystrata`
      n'a lieu (config absente → erreur explicite).
- [ ] Commit référencé `[PRD-001/TICKET-04]`.

## Notes / décisions

- Journal de reprise à remplir.
