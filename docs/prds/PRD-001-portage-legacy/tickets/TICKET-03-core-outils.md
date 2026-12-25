# TICKET-03 — core : tools, filesystem, images, tavily, confirmation

- PRD : PRD-001-portage-legacy
- App / périmètre : Core
- Statut : fait
- Dépend de : TICKET-01, TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter dans `ai_studio.core` les outils du produit (`tools`, `filesystem` avec
sandbox et `safe_resolve`, `images`, `tavily`, `confirm`) avec leurs tests
oracles, en dérivant les chemins protégés au runtime (plus de `.polystrata` en
dur).

## Périmètre

- `core/tools.py` (registre, `ToolSpec`, exécution gardée), `core/filesystem.py`
  (sandbox, `safe_resolve`, HITL écriture), `core/images.py` (détection PNG/JPG/
  WebP), `core/tavily.py` (web_search/web_fetch, `.env` `TAVILY_API_KEY`),
  `core/confirm.py`.
- Deny-list sandbox : dérivée au runtime des chemins de config/état
  (`core/settings.py`), plus de constante `.polystrata` en dur ; `AI_STUDIO_TOOL_DELAY_S`.
- Tests oracles portés : `test_tools.py`, `test_filesystem.py`,
  `test_filesystem_integration.py`, `test_tavily.py`, `test_confirm.py` (+ images),
  sans `sys.path`.

Hors périmètre : boucle REPL/CLI (T04), tools des agents de TheRing (T05).

## Critères d'acceptation

- [ ] Modules portés dans `core/`, tests oracles verts, `./check.sh` vert.
- [ ] Deny-list/chemins dérivés au runtime (test : nouveau chemin config protégé,
      pas `.polystrata` codé en dur).
- [ ] Commit référencé `[PRD-001/TICKET-03]`.

## Notes / décisions

- Journal de reprise :
  - Portés : `core/tools.py`, `core/filesystem.py`, `core/tavily.py`,
    `core/confirm.py` (`core/images.py` déjà porté en T02 pour le client).
  - Chemins dérivés : `filesystem.SANDBOX_SETTINGS_PATH = settings_path()` ;
    deny-list `_chemins_proteges` protège `settings_path()`, `chats_dir()`,
    `runs_dir()` (plus de `.polystrata` en dur) ; `_TOOL_DELAY_ENV =
    "AI_STUDIO_TOOL_DELAY_S"`.
  - Tests portés : `tests/core/test_tools.py`, `test_filesystem.py`,
    `test_tavily.py`, `test_confirm.py` (sous-processus vérifié sur
    `ai_studio.core.confirm` / `ai_studio.katia.cli`) — 312 passed, 1 skipped.
  - `test_filesystem_integration.py` différé à T04 (dépend de
    `katia.cli._run_tool_call`) ; tests images de `test_chat.py` portés en T04.
