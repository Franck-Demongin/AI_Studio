# TICKET-02 — core : client, providers/adaptateurs et cycle de vie serveur

- PRD : PRD-001-portage-legacy
- App / périmètre : Core
- Statut : fait
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter dans `ai_studio.core` le client HTTP, les providers/adaptateurs (PRD-032/033
legacy : `kind`, défauts par kind, capacités `thinking`, `parallel`/
`max_concurrent`, `PolystrataAdapter`) et `server_lifecycle`, avec leurs tests
oracles.

## Périmètre

- `core/client.py`, `core/providers.py` + `providers_config.py`,
  `providers_adapters.py`, `providers_http.py`, `providers_thinking.py`,
  `providers_upstream.py`, `core/ollama_native.py`.
- `core/server_lifecycle.py` (ex-`polystrata/server_lifecycle.py`).
- Chemins de config lus via `core/settings.py` (XDG, `AI_STUDIO_*`) ; `kind =
  "polystrata"` et `directory = "~/Dev/PolyStrata"` inchangés.
- Tests oracles portés : `test_client.py`, `test_providers.py`,
  `test_ollama_native.py`, `test_server_lifecycle.py` (+ tests providers associés),
  politique de skip des tests live reprise à l'identique (serveur isolé, bornage).
- Aucun `sys.path` ; imports de contrats depuis `ai_studio.core.contracts`.

Hors périmètre : tools/fs/tavily/confirm/images (T03), CLI/provider de KatIA (T04),
commande `providers` de la CLI (T04/T06 selon app — la logique de résolution/affichage
vit dans `core`, l'entrée CLI est câblée dans la/les app(s) au ticket concerné).

## Critères d'acceptation

- [ ] Providers, client et cycle de vie dans `core/` ; `mypy --strict` et
      `./check.sh` verts ; aucun import interdit.
- [ ] Tests oracles portés verts (mêmes assertions) ; tests live skippés selon la
      politique legacy (pas de perte silencieuse : compter les skipped).
- [ ] `uv run ai-studio providers` (ou équivalent câblé) résout la config au
      nouveau chemin, sans réseau, une fois l'entrée câblée (sinon test unitaire
      de résolution).
- [ ] Commit référencé `[PRD-001/TICKET-02]`.

## Notes / décisions

- Journal de reprise :
  - Portés dans `core/` : `client.py`, `images.py` (nécessaire au client
    multimodal ; ses tests restent en T03), `providers.py`, `providers_config.py`,
    `providers_adapters.py`, `providers_http.py`, `providers_thinking.py`,
    `providers_upstream.py`, `ollama_native.py`, `server_lifecycle.py`.
  - `core/settings.py` : `get_settings_defaults` réintégré (dépend de
    `core.client`) ; `THINKING_VALUES` reste dans `settings` (ré-exporté par
    `providers`), `PROVIDERS_SETTINGS_PATH = settings_path()` ;
    `load_providers_config` passe par `require_settings_file` (erreur explicite
    `[providers]` + exemple, sans fallback legacy).
  - Cibles de monkeypatch redirigées `polystrata.*` → `ai_studio.core.*`.
  - Tests portés : `tests/core/test_client.py`, `test_providers.py`,
    `test_ollama_native.py`, `test_server_lifecycle.py` — 162 passed,
    1 skipped (test live existant, politique legacy conservée).
  - 5 tests de `test_providers.py` différés (dépendances hors périmètre T02) :
    2 × `test_inference_entry_meta_*` (import `harness.cli` → `thering.cli`, T06) ;
    `test_describe_model_et_inventaire_console_sans_duplication` (console, T07) ;
    `test_readme_documente_toutes_les_cles_providers` et
    `test_absence_branches_id_polystrata_dans_appelants` (garde-fous, T09).
