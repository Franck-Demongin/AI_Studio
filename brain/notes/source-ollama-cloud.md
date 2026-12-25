---
type: source
title: Ollama Cloud — API OpenAI-compatible, offre et tarifs
summary: "API OpenAI-compatible sur ollama.com/v1 : tools, seed, reasoning_effort ; concurrence 3/10 ; facturation au token."
tags: [ollama, inference, fournisseur, cloud, api, openai-compatible, tarifs]
created: 2026-12-22
updated: 2026-12-22
sources: [raw/2026-12-22-ollama-cloud-api.md]
---

# Ollama Cloud — API OpenAI-compatible, offre et tarifs

> Page **source** : résumé structuré de l'extraction des pages officielles
> [2026-12-22-ollama-cloud-api](../raw/2026-12-22-ollama-cloud-api.md)
> (docs.ollama.com, ollama.com/pricing). Cette page alimente l'étude
> [ETUDE-008 — fournisseurs d'inférence](../../docs/etudes/ETUDE-008-fournisseurs-inference/ETUDE.md).
> Fournisseur voisin : [source-opencode-inference](source-opencode-inference.md) ;
> serveur local du projet : [serveur-polystrata](serveur-polystrata.md).

## Thèse

Ollama expose une **API OpenAI-compatible** (Chat Completions et Responses sans
état) en local comme **dans le cloud** : accès direct à
`https://ollama.com/v1` avec une clé `OLLAMA_API_KEY`, ou via un serveur local
connecté qui peut aussi servir les modèles cloud (`gemma4:cloud`). L'offre
cloud se paie au token (pay-as-you-go ou abonnement) et **plafonne la
concurrence par plan** (3 ou 10 requêtes simultanées).

## Points clés

- **Endpoints** : `POST /v1/chat/completions` (SSE, `stream_options.include_usage`),
  `POST /v1/responses` (sans état uniquement), `/v1/models`,
  `/api/show` (métadonnées du modèle, valeurs d'effort supportées), `/v1/completions`,
  embeddings, audio.
- **Champs Chat Completions supportés** : `model`, `messages` (texte/image),
  `temperature`, `top_p`, `seed` (reproductible), `max_tokens` /
  `max_completion_tokens` (plafond total, raisonnement inclus), `stream`,
  `stream_options`, **`tools` + `tool_choice`**, **`reasoning_effort` /
  `reasoning.effort`**, `response_format`, `logprobs`, `stop`.
- **Raisonnement** : noms d'efforts définis par le modèle + alias de compatibilité
  (`minimal` → `low`, `xhigh`/`ultra` → `max`) ; à découvrir via `/api/show`.
- **Limites cloud** : « Cloud models currently do not support structured
  outputs. » Le Responses API cloud ne supporte ni l'état
  (`previous_response_id`, `conversation`) ni le rejeu d'appels d'outils
  custom/freeform.
- **Concurrence** : pay-as-you-go et Pro = **3 requêtes concurrentes** ;
  Max/Team = **10** ; au-delà, mise en file d'attente bornée puis rejet.
- **Tarifs** : par million de tokens (input/cache/output), ex. `gpt-oss:120b`
  0.15/0.014/0.60, `deepseek-v4.1-flash` 0.30/0.006/1.20 (off-peak 0.15/0.003/0.60),
  `gemma4` 0.14/0.05/0.40 ; off-peak hors 12:00–18:00 UTC en semaine et tout le
  week-end. Pro 20 $/mois (60 $ de crédits), Max 100 $/mois (300 $ de crédits).
- **Confidentialité** : hébergement principalement US (routage Europe possible) ;
  prompts/réponses ni journalisés ni utilisés pour l'entraînement.

## Citations utiles

- « Direct cloud requests use the identifiers from `https://ollama.com/api/tags`
  and do not require a pull. »
- « Through a signed-in local server, select a cloud model such as
  `gemma4:cloud`. »
- « Requests beyond your plan concurrency limit are queued and processed as soon
  as a slot is available. »
- « Cloud models currently do not support structured outputs. »

## Portée pour PolyStrata (lecture de l'auteur, pas de la source)

1. Le client `ChatSession` / `send_events` du projet (OpenAI Chat Completions,
   `tool_calls`, `usage`, `reasoning_content`) couvre l'essentiel de la surface
   Ollama Cloud sans adaptation majeure.
2. La **concurrence** n'est pas sondable (`/props` n'existe pas) : la fabrique
   devra la connaître par la déclaration du provider (cf. ETUDE-008).
3. La **localité** d'un modèle Ollama se lit dans le nom : les modèles cloud se
   terminent par le suffixe `cloud` — exemple de la source : `gemma4:cloud`.
   Vérification du demandeur (2026-12-22, hors source) : couvre aussi
   `deepseek-v4.1-flash:cloud` et `deepseek-v4.1-flash:1214-cloud` (suffixe
   `cloud` en fin de nom, avec ou sans tiret devant).
4. La facturation étant au token (avec tarifs et off-peak variables), un budget
   en tokens n'est pas un budget économique — à documenter.

## Limites

- Extraction curatée : les tableaux de tarifs complets et les exemples de code
  ne sont pas reproduits ; les tarifs évoluent (vérifier `ollama.com/pricing`).
- Les capacités varient par modèle (« Supported capabilities vary by model ») :
  la liste exacte des modèles cloud et de leurs efforts n'est pas archivée.
