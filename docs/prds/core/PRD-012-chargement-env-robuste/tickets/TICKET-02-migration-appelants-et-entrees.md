# TICKET-02 — Migration des 5 appelants `load_dotenv()` et branchement aux entrées

- PRD : `PRD-012-chargement-env-robuste`
- App / périmètre : Core + KatIA/TheRing/Console (transverse)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-26

## Objectif (atomique)

Plus aucun `load_dotenv()` direct dans le code : les 5 appelants passent par
`core/env.py`, et les points d'entrée CLI/Console chargent l'environnement
(et le `.env.example` best-effort) de façon idempotente — la clé Tavily et les
tokens providers stockés dans `.env` sont trouvés en wheel installée comme en
dev.

## Périmètre

- Remplacer les 5 `load_dotenv()` par le helper `core/env.py` :
  - `src/ai_studio/core/tavily.py` (`load_api_key`) ;
  - `src/ai_studio/core/providers.py` (chargement env, ~ligne 693) ;
  - `src/ai_studio/thering/console/api/config.py` (`_provider_token`) ;
  - `src/ai_studio/thering/console/api/providers_api.py` (`_env()`/chargement) ;
  - `src/ai_studio/thering/console/api/inference.py` (~ligne 303).
- Branchement aux points d'entrée :
  - dispatcher `src/ai_studio/cli.py::main` (couvre `ai-studio katia` et
    `ai-studio thering`) : `charger_env()` + création `.env.example`
    best-effort ;
  - Console API (`src/ai_studio/thering/console/api/main.py`, au démarrage /
    lifespan) : idem, idempotent.
- Tests :
  - `tests/core/test_tavily.py` / `tests/core/test_providers*.py` : clé/token
    chargés depuis un `.env` du `cwd` ou du dossier de config (variables isolées
    via `monkeypatch.delenv`, `XDG_CONFIG_HOME`/`HOME`/`USERPROFILE` temporaires) ;
  - test de non-régression **script non interactif** : sous-processus (fichier
    script, pas `python -c`) avec `cwd` temporaire contenant `.env` et config
    isolée → la clé est chargée (ne dépend pas du `.env` du dépôt/paquet) ;
  - tests Console (`config._provider_token`, `providers_api`) avec `.env`
    temporaire ;
  - garde-fou : plus de `load_dotenv(` hors `core/env.py` (test/grep simple dans
    `tests/` ou revue).

Hors périmètre : `core/env.py` et `.env.example` (TICKET-01), documentation
(TICKET-03), refonte des providers/settings, ajout de dépendances.

## Critères d'acceptation

- [ ] Les 5 modules n'appellent plus `load_dotenv()` directement ; seul
      `core/env.py` le fait.
- [ ] Dispatcher CLI et démarrage Console chargent l'environnement (et le
      `.env.example` best-effort), idempotent, sans écraser l'env processus.
- [ ] Test de non-régression non interactif vert (script avec `cwd` contenant
      `.env`, config isolée) ; tokens providers et clé Tavily chargés.
- [ ] Aucune régression des tests existants (isolation des variables) ;
      `./check.sh` au vert ; commit référencé `[PRD-012/TICKET-02]`.

## Plan d'attaque

1. Remplacer les 5 appels par `charger_env()` (import `ai_studio.core.env`).
2. Appeler `charger_env()` + `assurer_env_example()` aux entrées CLI/Console
   (nom exact selon TICKET-01).
3. Ajouter les tests d'intégration/régression et l'isolation des variables.
4. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-012 §5 pt 6 validé : helper appelé aux entrées (CLI/Console) et dans les
chargeurs (idempotent) ; priorité absolue des variables du processus ; le test
de non-régression doit utiliser un vrai script (le mode `python -c` simule
l'interactif et masquait le bug).

- Implémenté le 2026-12-26 : 5 appels `load_dotenv()` remplacés par
  `core.env.charger_env()` (`core/tavily.py`, `core/providers.py`,
  `console/api/config.py`, `console/api/providers_api.py`,
  `console/api/inference.py` — plus aucun `load_dotenv` dans `src/`) ;
  `charger_env()` + `assurer_env_example()` appelés au démarrage du dispatcher
  `ai-studio` (`cli.py::main`) et du lifespan de la Console API
  (`console/api/main.py`). Tests ajoutés
  (`tests/core/test_env_integration.py`) : `load_api_key` depuis `.env` du cwd,
  token provider via `.env` du cwd, **régression script non interactif**
  (sous-processus avec script, cwd `.env`, config isolée → clé du cwd),
  chargement aux entrées CLI/Console, garde-fou aucun `load_dotenv` dans `src/`.
  Tests existants adaptés (`test_tavily`, `test_console_providers_ui` :
  neutralisation de `charger_env`). `./check.sh` vert (957 passed, 2 skipped).
