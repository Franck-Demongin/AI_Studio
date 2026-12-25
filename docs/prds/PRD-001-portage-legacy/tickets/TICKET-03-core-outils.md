# TICKET-03 — core : tools, filesystem, images, tavily, confirmation

- PRD : PRD-001-portage-legacy
- App / périmètre : Core
- Statut : à faire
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

- Journal de reprise à remplir.
