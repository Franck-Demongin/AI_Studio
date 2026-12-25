# ARCHITECTURE — cible AI Studio

> Cible du reboot (ETUDE-009, legacy `legacy-final`). Les tickets du PRD-001
> remplissent progressivement cette structure ; au démarrage (P1), seuls le
> squelette et les tests d'architecture existent.

## Règles de dépendance

```text
core        ← katia             (KatIA dépend de core)
core        ← thering           (TheRing dépend de core)
thering     ← thering.console   (Console = UI de TheRing)
```

Interdits (vérifiés par `tests/test_architecture.py`) :

- `core` n'importe ni `katia`, ni `thering`, ni `thering.console` ;
- `katia` n'importe ni `thering`, ni `thering.console` ;
- `thering` n'importe pas `katia` (les constantes provider/modèle par défaut et
  contrats utiles remontent dans `core`) ;
- `thering.console` n'importe jamais `katia` ;
- aucun `sys.path.insert`/`append` ;
- aucun import top-level legacy (`harness.*`, `forum_poc.*`, `polystrata.*`), aucun
  chemin/nom legacy (`~/.polystrata`, `POLYSTRATA_*`, `scripts/harness`,
  `apps/console`) dans le code — le moteur PolyStrata et le `kind = "polystrata"`
  restent légitimes (liste blanche).

## Arborescence cible

```text
src/ai_studio/
  __init__.py        # __version__ (pyproject.toml)
  cli.py             # dispatcher `ai-studio` (katia | thering)
  core/              # contrats (ex-chat_base), client, providers*,
                     # ollama_native, tools, filesystem, images, sessions,
                     # settings, tavily, confirm, server_lifecycle
  katia/             # cli.py, chat.py (REPL, commandes, affichage), web/ (étage 2)
  thering/           # cli.py, testfile.py, factory.py, lifecycle.py,
                     # supervisor.py, verification.py, report.py,
                     # observability.py, dashboard.py, calibration.py
    runtime/         # agent_loop, budget, journal, audit, poc_tools,
                     # autonomous_tools, persistence, orchestrator, tasks
    scenarios/       # 16 TOML + README (ressources du paquet)
    console/         # api/ (main, config, providers_api, inference, run_manager,
                     # scenarios, defaults_service), replay.py
      web/           # React/Vite : package.json, package-lock.json,
                     # vite.config.js, index.html, src/, public/ ; dist/ ignoré
```

## Carte du cluster `core/providers*`

Six modules, un rôle chacun. `core/providers.py` est la **façade publique**
(runtime + ré-exports) ; les cinq autres sont des extraits dédiés :

| Module | Rôle |
| --- | --- |
| `providers.py` | Façade + runtime : `ProviderRuntime` / `ProviderFactory` (sessions, disponibilité, concurrence, dégradations) ; ré-exporte config, thinking et helpers upstream. |
| `providers_adapters.py` | Contrat d'adaptateur, registre en allowlist et adaptateurs par famille d'API (transport/streaming, inventaire des modèles, sondes, disponibilité). |
| `providers_config.py` | Configuration : constantes, modèles de données, validation TOML, persistance atomique, résolution. |
| `providers_http.py` | Requêtes JSON best-effort (sondes, inventaires, déchargement) et dérivation d'URL/endpoints. |
| `providers_thinking.py` | Descripteur thinking : résolution canonique, décision d'application, cache borné, dialectes de payload. |
| `providers_upstream.py` | Cycle de vie upstream PolyStrata : inventaire/run-config, bascule à chaud, libération VRAM Ollama. |

`core/ollama_native.py` (frère, hors cluster) porte le transport natif Ollama
`/api/chat`. Ne pas créer de sous-paquet `core/providers/` sans PRD dédié :
façade + cette carte suffisent tant que le cluster tient en six modules.

## Points d'entrée

- `ai-studio` — dispatcher unique (`ai-studio.cli:main`).
- `ai-studio katia …` — app KatIA (`ai_studio.katia.cli:main`).
- `ai-studio thering …` — app TheRing (`ai_studio.thering.cli:main`).
- `ai-studio thering console [--port 8000]` — Console : uvicorn sur
  `ai_studio.thering.console.api.main:app` (alternative documentée :
  `uv run --extra console uvicorn ai_studio.thering.console.api.main:app --port 8000`).

## Ressources et packaging

- Distribution unique `ai-studio` (`uv_build`), paquet `ai_studio`, extra
  `console` (`fastapi`, `uvicorn[standard]`).
- Frontend dans `src/ai_studio/thering/console/web/` (Vite root = ce dossier,
  `dist/` ignoré et servi par FastAPI via un chemin résolu depuis `__file__`,
  jamais le CWD) ; `package-lock.json` commité ; `node_modules/`/`dist/` exclus.
- Ressources non-Python (`scenarios/`, `web/`) : `[tool.uv.build-backend]
  source-include` (spike P1 ✓ — un wheel contient bien les ressources déclarées).
- Config dérivée au runtime (pas de constante en dur) : settings XDG
  `~/.config/ai-studio/settings.toml`, chats XDG data, runs `~/thering-runs`
  (`AI_STUDIO_RUNS_DIR`), scénarios (`AI_STUDIO_SCENARIOS_DIR`).
