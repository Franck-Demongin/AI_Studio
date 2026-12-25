---
type: entity
title: API Tavily — recherche et extraction web pour agents
summary: Endpoints /search et /extract (Bearer tvly-…), formats de réponse, crédits (1 000/mois gratuits) et rate limits.
tags: [tavily, web-search, api, tools, externe]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-tavily-api-docs.md]
---

# API Tavily — recherche et extraction web pour agents

Service externe de recherche/scraping optimisé pour la consommation par des
LLM (résultats nettoyés, rankés, scorés). Évalué le 2026-12-15 comme
fournisseur des tools `web_search`/`web_fetch` de l'agent PolyStrata —
analyse d'intégration : [integration-web-tools-tavily](integration-web-tools-tavily.md).
Source archivée : [Tavily API docs](../raw/2026-12-15-tavily-api-docs.md).

## Endpoints

### `POST https://api.tavily.com/search`

Recherche web. Auth : `Authorization: Bearer tvly-…`.

- Entrée : `query` (requis) + paramètres optionnels — `max_results` (0–20,
  défaut 5–10 selon versions), `search_depth` (`basic` 1 crédit /
  `advanced` 2 / `fast` / `ultra-fast`), `topic` (`general`/`news`/`finance`),
  filtres temporels (`time_range`, `start_date`, `end_date`,
  `max_age_hours`), `language` (boost ISO 639-1), `include_domains`/
  `exclude_domains`, enrichissements (`include_answer`, `include_raw_content`,
  `include_images`).
- Sortie : `results[]` triés par pertinence — `title`, `url`, `content`
  (chunk(s) IA ~500 car./chunk), `score` — + `response_time`,
  `usage.credits`, `request_id`.
- C'est le mapping direct du tool `web_search` visé (title, snippet, url).

### `POST https://api.tavily.com/extract`

Extraction de contenu de page(s) (≤ 20 URLs par requête).

- Entrée : `urls` (requis), `extract_depth` (`basic` 1 crédit/5 réussites,
  `advanced` 2/5), `format` (`markdown` défaut / `text`), `timeout` (1–60 s,
  défauts 10 s basic / 30 s advanced), `query` + `chunks_per_source` (1–5,
  chunks ~800 car.) pour **reranker** et ne recevoir que les passages
  pertinents.
- Sortie : `results[]` (`url`, `raw_content` markdown) + `failed_results[]`
  (`url`, `error`). **Piège** : HTTP 200 même si toutes les URLs échouent —
  inspecter les deux tableaux ; ordre de sortie non garanti.
- Mapping direct du tool `web_fetch` visé.

Autres endpoints (hors périmètre eval) : `/crawl`, `/map`, `/research`
(exigent une clé). Accès « keyless » possible (`X-Tavily-Access-Mode:
keyless`) sur `/search` et `/extract` uniquement, limites séparées.

### `GET https://api.tavily.com/usage`

Usage du compte (crédits consommés / plan). Auth Bearer ; limité à 10
requêtes / 10 min (429 + `Retry-After` au-delà).

- Sortie **mesurée** le 2026-12-15 (plan Researcher, clé réelle) :

  ```json
  {
    "key": {
      "usage": 29, "limit": null,
      "search_usage": 29, "crawl_usage": 0, "extract_usage": 0,
      "map_usage": 0, "research_usage": 0
    },
    "account": {
      "current_plan": "Researcher", "plan_usage": 29, "plan_limit": 1000,
      "search_usage": 29, "crawl_usage": 0, "extract_usage": 0,
      "map_usage": 0, "research_usage": 0, "paygo_usage": 0,
      "paygo_limit": null
    }
  }
  ```

- **Piège** : `key.limit` peut valoir `null` (plans sans limite propre par
  clé) ; la référence utilisés/limite est alors portée par le compte
  (`account.plan_usage` / `account.plan_limit`). Tout consommateur qui exige
  un entier sur `key.limit` casse silencieusement (observé : `/tavily`
  PolyStrata, 2026-12-15 — « réponse inattendue » sur une réponse valide).
- `key.usage` et `account.plan_usage` coïncident quand un seul clé existe ;
  le plan declare `plan_limit` (1 000 sur Researcher), `paygo_limit` reste
  `null` hors PAYGO.

## Erreurs (format `{"detail": {"error": …}}`)

| Statut | Sens |
| --- | --- |
| 400 | paramètres invalides |
| 401 | clé manquante/invalide |
| 429 | rate limit — header `Retry-After` (secondes) |
| 432 | quota du plan dépassé |
| 433 | limite pay-as-you-go dépassée |
| 434 | fetch live refusé sous charge (plans non payants, `max_age_hours` set) |
| 500 | erreur interne |

## Crédits et limites

- Plan gratuit **Researcher** : 1 000 crédits/mois (reset le 1er du mois),
  sans carte ; **100 requêtes/min**. PAYGO 0,008 $/crédit ; plans débridés
  de 4 000 (30 $) à 100 000 (500 $).
- Search `basic` = 1 crédit/requête ; Extract `basic` = 1 crédit/5 extractions
  réussies (échecs jamais facturés).
- À épuisement des crédits : requêtes stoppées (432) jusqu'au reset/upgrade.

## SDK et intégration

- SDK Python `tavily-python` : `TavilyClient` (sync) / `AsyncTavilyClient` ;
  options `project_id`, `session_id`, proxies.
- REST pur utilisable sans SDK : deux `POST` JSON + header Bearer —
  suffisant pour un client stdlib (`urllib`), cf. analyse d'intégration.
- Serveur MCP hébergé (`https://mcp.tavily.com/mcp/`) : tools
  `tavily-search`/`tavily-extract` — sans objet ici (PolyStrata porte son
  propre cycle tools, cf. [integration-tools-moe](integration-tools-moe.md)).

## Relations

- Fournisseur envisagé pour : [integration-web-tools-tavily](integration-web-tools-tavily.md).
- Cycle tools PolyStrata (réception/exécution) : [integration-tools-moe](integration-tools-moe.md),
  brique `core/tools.py` (PRD-008).
- Source archivée : [raw/2026-12-15-tavily-api-docs](../raw/2026-12-15-tavily-api-docs.md).

## Historique

- 2026-12-15 — création (ingest des docs officielles, recherche pré-initiative
  « accès web de l'agent »).
- 2026-12-15 — section `/usage` ajoutée : forme de réponse **mesurée** sur API
  réelle (piège `key.limit: null`, repli compte `plan_usage`/`plan_limit`).