---
type: entity
title: Serveur d'inférence PolyStrata — API et comportement
summary: Endpoints, sémantique SSE, statistiques de phase et cycle de vie du serveur llama.cpp derrière le client polystrata.
tags: [serveur, api, sse, inference, llama-cpp]
created: 2026-12-14
updated: 2026-12-22
sources: []
---

# Serveur d'inférence PolyStrata

Serveur llama.cpp-based (dépôt amont `/home/franck/Dev/PolyStrata/`, en lecture
seule pour l'agent) exposant une API compatible OpenAI sur un port dédié (dev :
8080). Le client Python `polystrata` (ce dépôt) en est le consommateur principal.

## Endpoints vérifiés (code client, 2026-12-14)

| Endpoint | Sémantique |
| --- | --- |
| `GET /health` | readiness ; dérivé de l'URL chat par [server_lifecycle](../notes/serveur-polystrata.md) (`polystrata.server_lifecycle`) |
| `GET /v1/models` | OpenAI : **seulement le modèle chargé** (piège historique — CONVENTIONS C-001) |
| `GET /api/models` | endpoint natif : **inventaire complet** des modèles installés, avec statut |
| `POST /api/models/load` | switch à chaud vers un modèle installé ; la route OpenAI `/v1/load` exige `switch_on_request` côté serveur |
| `POST /v1/chat/completions` | inférence, réponse SSE |
| `GET /settings` | défauts partagés configurés côté serveur (lecture par `core.settings`) |

## Sémantique SSE (streaming)

- La réponse est un flux d'événements `data: {...}` parsé par
  `chat_base.sse_chunks` ; `extract_delta` / `extract_message` / `extract_usage`
  en tirent texte et tokens.
- Le serveur expose un réglage `sse_chunked` (frames SSE segmentées) — corrigé
  côté serveur dans PRD-005 ; le client tolère les deux formats.
- Pensée du modèle : `extract_reasoning` sépare la phase `reasoning` de la
  phase `content` (modèles à thinking).

## Statistiques de génération (v3)

`core.client.PhaseStats` décompose les métriques par phase
(prefill / thinking / décode) : débits par phase en plus des totaux ; affichées
par `/verbose` dans le REPL.

## Cycle de vie

`polystrata.server_lifecycle` : détecte si le serveur répond (`/health`), le
lance en **sous-processus** si besoin, attend la readiness de façon bornée.
Voir [subprocess-python](subprocess-python.md) pour les pièges associés.

## Relations

- Guide pratique dérivé de cette page : [guide-usage-serveur](guide-usage-serveur.md).
- Chat template du modèle servi : [qwen4-chat-template](qwen4-chat-template.md).
- Consommé par le CLI `polystrata.chat` (façade) et `core.client`.
- Tools / function calling : ✅ **implémentés côté client** (PRD-008, released
  `v0.3.0` ; polish PRD-009 `v0.4.0` ; toggle `/extra` depuis PRD-010
  `v0.5.0`) — cf. [integration-tools-moe](integration-tools-moe.md).
- Fournisseurs d'inférence externes (comparés au serveur local pour ETUDE-008) :
  [source-ollama-cloud](source-ollama-cloud.md),
  [source-opencode-inference](source-opencode-inference.md).

## Historique

- 2026-12-14 — création ; faits vérifiés dans le code client (pas de
  supposition — cf. CONVENTIONS C-001).
- 2026-12-15 — « évolution prévue » tools actualisée : implémentée et released
  (`v0.3.0` → `v0.5.0`, toggle `/extra`).
- 2026-12-22 — relations ajoutées vers les pages `source` Ollama Cloud et OpenCode
  Console/Go (ingest ETUDE-008).