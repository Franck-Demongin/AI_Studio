# TICKET-02 — core : client, providers/adaptateurs et cycle de vie serveur

- PRD : PRD-001-portage-legacy
- App / périmètre : Core
- Statut : à faire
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

- Journal de reprise à remplir (cartographie des modules providers, cibles de
  monkeypatch redirigées, tests skipped).
