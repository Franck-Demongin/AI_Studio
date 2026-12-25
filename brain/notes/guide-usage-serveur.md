---
type: synthesis
title: Guide d'utilisation fine du serveur PolyStrata — réponse re-fichée
summary: Synthèse pratique (endpoints, SSE, réglages, cycle de vie) dérivée de la base, re-fichée depuis une requête ETUDE-001.
tags: [serveur, api, guide, synthesis]
created: 2026-12-14
updated: 2026-12-15
sources: []
---

# Guide d'utilisation fine du serveur PolyStrata

> Re-fiché depuis une requête de test (ETUDE-001) : la réponse compose la base
> au lieu de disparaître dans l'historique de session. Sources :
> [serveur-polystrata](serveur-polystrata.md),
> [subprocess-python](subprocess-python.md).

## Inventaire des modèles : le bon endpoint

- **Toujours** `GET /api/models` (endpoint natif) pour inventorier les modèles
  installés avec leur statut ; `GET /v1/models` (OpenAI) ne renvoie que le
  modèle **chargé** — confusion historique documentée (CONVENTIONS C-001).
- Switch à chaud : `POST /api/models/load` (la route OpenAI `/v1/load` exige
  `switch_on_request` côté serveur).

## Streaming et phases

- Consommer le flux via `chat_base.sse_chunks` + `extract_delta`/`extract_message`/
  `extract_usage` ; le serveur expose deux formats de frames (`sse_chunked`,
  PRD-005) et le client tolère les deux.
- Modèles à thinking : `extract_reasoning` sépare `reasoning` et `content` ;
  les métriques par phase (prefill/thinking/décode) sont dans `PhaseStats`
  (`/verbose` dans le REPL).

## Réglages

- `GET /settings` expose les défauts partagés côté serveur (lus par
  `core.settings`) ; les valeurs de session se modifient via `apply_setting`.

## Cycle de vie (instances de test)

- `polystrata.server_lifecycle` : détection `/health`, lancement borné en
  sous-processus. Pièges de signaux : [subprocess-python](subprocess-python.md)
  (SIG_IGN hérité dans les shells non interactifs, isolation par process group).
- Protocole projet : instances de test isolées (port dédié), jamais le serveur
  de dev ni celui de l'inférence de l'agent (AGENTS.md).

## Ouvertures

- ~~Intégration des tools~~ : ✅ **faite** (PRD-008, released `v0.3.0` ;
  polish PRD-009 `v0.4.0` ; toggle `/extra` depuis PRD-010 `v0.5.0`) — cf.
  [integration-tools-moe](integration-tools-moe.md).