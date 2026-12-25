---
type: source
title: OpenCode Console / Go — inference API OpenAI-compatible
summary: "OpenCode Console/Go : Chat Completions OpenAI-compatible, usage+cost USD, autres familles responses/messages/gemini."
tags: [opencode, inference, fournisseur, cloud, api, openai-compatible, go]
created: 2026-12-22
updated: 2026-12-22
sources: [raw/2026-12-22-opencode-console-inference.md]
---

# OpenCode Console / Go — inference API OpenAI-compatible

> Page **source** : résumé structuré de l'extraction des pages officielles
> [2026-12-22-opencode-console-inference](../raw/2026-12-22-opencode-console-inference.md)
> (opencode.ai/docs/console/api/inference, /models, /docs/providers,
> models.opencode.ai/providers/opencode-go). Cette page alimente l'étude
> [ETUDE-008 — fournisseurs d'inférence](../../docs/etudes/ETUDE-008-fournisseurs-inference/ETUDE.md).
> Fournisseur voisin : [source-ollama-cloud](source-ollama-cloud.md) ; serveur
> local du projet : [serveur-polystrata](serveur-polystrata.md).

## Thèse

OpenCode Console expose une **inférence multi-familles** depuis
`https://opencode.ai/inference` : **OpenAI Chat Completions** (l'API utile ici),
mais aussi OpenAI Responses, **Anthropic Messages** et **Gemini** — chaque modèle
étant servi par **une seule** famille. L'offre **OpenCode Go** (abonnement) est
exposée sous `/inference/go/` et propose de nombreux modèles open weights en
Chat Completions avec `reasoning_field: reasoning_content`. Les réponses
incluent un **coût en USD** à côté de l'usage.

## Points clés

- **Endpoints** : Chat Completions
  `https://opencode.ai/inference/openai/v1/chat/completions` (Go :
  `https://opencode.ai/inference/go/openai/v1/chat/completions`) ;
  Responses `/inference/openai/v1/responses` (Go : `/inference/go/openai/v1/responses`,
  WebSocket `wss://…/responses`) ; Messages `/inference/anthropic/v1/messages`
  (Go : `/inference/go/anthropic/v1`, `max_tokens` requis) ; Gemini
  `/inference/google/v1beta/models/<model>:generateContent`.
- **Auth** : `Authorization: Bearer <token>` (clé personnelle ou de service).
  **Modèles gratuits** : accessibles uniquement depuis OpenCode ; les autres
  clients reçoivent **HTTP 403** même avec une clé — utiliser un modèle payant ou
  un abonnement Go.
- **Familles par modèle** : Chat Completions = modèles open weights (`kimi-k3`,
  `glm-5.3`, `minimax-m3.1-flash`, `deepseek-v4.1-flash`…) ; Responses = GPT ;
  Messages = Claude/Qwen ; Gemini = Gemini. Le catalogue expose
  `recommended_api` et `api.<protocole>.base_url`.
- **Compatibilité raisonnement** : pour les modèles Go en Chat Completions,
  `compatibility.reasoning_field = "reasoning_content"` (le même champ que
  `extract_reasoning` du client PolyStrata).
- **Usage et coût** : `usage` contient `prompt_tokens`, `completion_tokens`,
  `cost` (USD débités, 0 pour gratuit/Go dans les limites), `opencode.billing_source`
  (`free`/`balance`/`go`/`go-plus`/`byok`), `opencode.list_cost`,
  `opencode.tokens` (output inclut le raisonnement, input hors cache). Le coût
  arrive dans l'événement d'usage final (Chat Completions :
  `stream_options.include_usage`).
- **Catalogue** (`/inference/go/v1/models`, forme OpenAI + models.dev) :
  `capabilities` (`tools`, efforts de raisonnement, `temperature` vrai/faux selon
  le modèle), `limit` (contexte/sortie), `cost`, `api`, et champs Go
  (`go.monthly_usage` par plan, `go.training`, `go.zdr`, `go.limited_regions`).
  Exemples de prix input/output par million : `deepseek-v4.1-flash` 0.15/0.60,
  `glm-5.3-flash` 0.15/0.50, `kimi-k3` 3.00/15.00, `gpt-6-luna` 0.10/0.50.
- **Erreurs** : 400 (requête), 401 (clé), 402 (solde), 403 (accès/politique),
  410 (modèle déprécié), 429 (rate limit + `Retry-After`), 502/503/504
  (fournisseur).

## Citations utiles

- « Each text model is served by one API family. »
- « Free-tier chat models are only available from within OpenCode; other clients
  receive HTTP `403`, even with an API key. »
- « Every response reports what the request cost you, beside the usage its API
  already returns. »

## Portée pour PolyStrata (lecture de l'auteur, pas de la source)

1. Un seul sous-ensemble du catalogue est utilisable par un client OpenAI Chat
   Completions : les modèles dont la famille est `chat-completions` (les autres
   exigent Responses/Messages/Gemini, hors périmètre v1).
2. La surface requête/SSE coïncide avec `ChatSession`/`send_events` (outils,
   `stream_options.include_usage`, `reasoning_content`) ; le champ `cost` est un
   ajout exploitable en v2 (budget monétaire).
3. Les **capacités varient par modèle** (`temperature`, efforts nommés
   `low`/`high`/`max`…) : source d'information pour la fabrique (inventaire ou
   déclaration).
4. Pas de sonde de capacité de concurrence documentée dans les pages archivées
   (cf. ETUDE-008 pour le traitement retenu).

## Limites

- Extraction curatée : le catalogue Go complet et les exemples de code ne sont
  pas reproduits ; les modèles et prix évoluent (catalogue live).
- Les limites de concurrence de l'abonnement Go ne sont pas documentées dans
  les pages archivées.
