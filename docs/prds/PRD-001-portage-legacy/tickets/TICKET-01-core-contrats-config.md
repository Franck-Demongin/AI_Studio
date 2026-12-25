# TICKET-01 — core : contrats, settings, sessions et constantes provider

- PRD : PRD-001-portage-legacy
- App / périmètre : Core
- Statut : à faire
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter dans `ai_studio.core` les contrats de transport (ex-`chat_base`), les
settings, les sessions et les constantes provider partagées, avec leurs tests
legacy comme oracle.

## Périmètre

- `core/contracts.py` : `ChatMessage`, `ChatSession` (si contrat), `StreamEvent`,
  erreurs (`StreamError`, …), helpers SSE (`sse_chunks`, `extract_delta`,
  `extract_message`, `extract_usage`, `extract_reasoning`), type de params —
  depuis `src/polystrata/chat_base.py` (et tout type de transport importé par
  `core/client.py`, `core/providers*.py`, `core/sessions.py`, `core/settings.py`).
- `core/settings.py`, `core/sessions.py` : chemins **dérivés au runtime** (settings
  XDG `~/.config/ai-studio/settings.toml`, chats XDG data
  `~/.local/share/ai-studio/chats/`), `AI_STUDIO_*`, **aucun fallback**
  `~/.polystrata/` (config absente → erreur explicite avec exemple minimal).
- Constantes provider/modèle par défaut partagées (ex-`DEFAULT_URL`/`DEFAULT_MODEL`
  de `polystrata.chat`) remontées dans `core` — KatIA ne les possède plus.
- Tests portés : `test_chat_base.py`, `test_settings*` (si présent), `test_sessions.py`
  (mêmes assertions, cibles redirigées), sans `sys.path`.
- Première extension de `tests/test_architecture.py` : interdiction d'import
  `polystrata.*`/`harness.*`/`forum_poc.*` dans `src/ai_studio/`.

Hors périmètre : client HTTP et providers (T02), tools (T03), KatIA (T04), le
contenu de `chat.py` (REPL) qui reste pour T04.

## Critères d'acceptation

- [ ] Contrats, settings, sessions et constantes provider dans `core/` ; aucun
      import de `katia`/`thering` depuis `core`.
- [ ] Tests oracles portés et verts ; `uv run mypy --strict src/ai_studio` vert ;
      `./check.sh` vert.
- [ ] Config absente (`XDG_CONFIG_HOME` vide) → erreur explicite, aucun accès
      `~/.polystrata/` (test dédié).
- [ ] Commit référencé `[PRD-001/TICKET-01]`.

## Notes / décisions

- Nom du module de contrats : `core/contracts.py` (retenu, cf. PRD §5.1) ;
  l'oracle `test_chat_base.py` est redirigé vers `ai_studio.core.contracts`.
- Les constantes par défaut de provider ne doivent plus appartenir à KatIA
  (corrige la dépendance inversée du legacy, ETUDE-009 §2.2.2).
- Journal de reprise à remplir au fil du ticket.
