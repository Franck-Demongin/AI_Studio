# Source : Tavily API — Search, Extract, Credits, Rate limits

> Dépôt : 2026-12-15 (agent, recherche web pour l'initiative « accès web de
> l'agent », analyse pré-PRD). **Immuable.**
> Extraction du texte des pages officielles (docs.tavily.com) via recherche
> web ; les codes d'exemple complets (curl/PHP/Go/Java/Ruby…) sont omis —
> seule la documentation paramétrique et les formats de réponse sont archivés.

## Sources d'origine

- https://docs.tavily.com/documentation/api-reference/endpoint/search
- https://docs.tavily.com/documentation/api-reference/endpoint/extract
- https://docs.tavily.com/documentation/api-credits
- https://docs.tavily.com/documentation/rate-limits
- https://docs.tavily.com/sdk/python/reference (SDK Python `tavily-python`)

---

## 1. Tavily Search — `POST https://api.tavily.com/search`

« Execute a search query using Tavily Search. »

### Authorizations

Header `Authorization` requis : `Bearer tvly-YOUR_API_KEY`.

### Body (paramètres)

- `query` (string, **requis**) — la requête de recherche.
- `search_depth` (enum, défaut `basic`) — tradeoff latence/pertinence et
  génération de `results[].content` :
  - `advanced` : pertinence maximale, latence accrue ; plusieurs chunks
    sémantiquement pertinents par URL (configurable via `chunks_per_source`).
  - `basic` : équilibré ; plusieurs chunks par URL.
  - `fast` : latence réduite, plusieurs chunks par URL.
  - `ultra-fast` : latence minimale, un résumé NLP par URL.
  - Coût : `basic`/`fast`/`ultra-fast` = 1 crédit API ; `advanced` = 2.
- `chunks_per_source` (integer, défaut 3, 1–3) — nombre max de chunks
  (~500 caractères en `basic`/`fast`, ~800 en `advanced`) par source ;
  apparaissent dans `content` séparés par `[...]`. Disponible pour
  `advanced`/`basic`/`fast`.
- `max_results` (integer, défaut 10, 0–20) — nombre max de résultats.
- `topic` (enum, défaut `general`) — `general` (large), `news` (actualités
  temps réel), `finance`.
- `time_range` (enum) — filtre par date de publication : `day`, `week`,
  `month`, `year` ou `d`, `w`, `m`, `y`.
- `start_date` / `end_date` (string, `YYYY-MM-DD`) — bornes de publication.
- `max_age_hours` (integer, -1–720) — fraîcheur du cache : unset = cache +
  fetch live au besoin ; `0` = toujours live ; `-1` = jamais live.
- `include_published_date` (boolean, défaut false) — champ `published_date`
  par résultat (bêta).
- `filter_by_published_date` (boolean, défaut false).
- `include_answer` (boolean ou `basic`/`advanced`, défaut false) — réponse
  courte générée par un LLM dans `answer`.
- `include_raw_content` (boolean ou `markdown`/`text`, défaut false) —
  contenu HTML nettoyé de chaque résultat (`raw_content`).
- `include_images` / `include_image_descriptions` (boolean, défaut false).
- `include_favicon` (boolean, défaut false).
- `include_domains` (string[], max 300) / `exclude_domains` (string[],
  max 150) / `include_domains_mode` (`restrict` défaut / `prefer`).
- `country` (enum ~200 pays, seulement si `topic: general`) — boost.
- `language` (string, ISO 639-1 ou nom anglais, ex. `fr`) — boost ;
  `filter_by_language` (boolean) pour filtrer strictement.
- `auto_parameters` (boolean, défaut false) — configuration automatique
  (peut passer `search_depth` à `advanced` = 2 crédits).
- `exact_match` (boolean, défaut false) — correspondance exacte des phrases
  entre guillemets.
- `include_usage` (boolean, défaut false) — champs `usage` (crédits).
- `safe_search` (boolean, défaut false) — filtrage contenu adulte (non
  supporté en `fast`/`ultra-fast`).

### Réponse 200 (champs)

```json
{
  "query": "…",
  "answer": "… (si include_answer)",
  "images": [],
  "results": [
    {
      "title": "…",
      "url": "…",
      "content": "… (chunk(s) les plus pertinents, ~500 car./chunk)",
      "score": 0.81,
      "raw_content": null,
      "published_date": "…",
      "favicon": "…",
      "images": [],
      "id": "…"
    }
  ],
  "response_time": 1.67,
  "auto_parameters": { "…": "…" },
  "usage": { "credits": 1 },
  "request_id": "…"
}
```

- `results` triés par pertinence ; `content` = extraction IA du contenu le
  plus lié à la requête ; `score` = pertinence.

### Erreurs

- 400 : requête invalide (ex. topic invalide) — `{"detail": {"error": …}}`.
- 401 : `Unauthorized: missing or invalid API key.`
- 422 : validation de body (ex. `query` non-string).
- 429 : rate limit — `{"detail": {"error": "Your request has been blocked
  due to excessive requests…"}}` (+ header `Retry-After`).
- 432 : limite du plan dépassée — `Custom Forbidden Error`.
- 433 : limite pay-as-you-go dépassée.
- 434 : `Flex tier capacity exceeded` (fetch live refusé sous charge, plans
  non payants, quand `max_age_hours` est set).
- 500 : erreur interne.

---

## 2. Tavily Extract — `POST https://api.tavily.com/extract`

Extraction de contenu depuis une URL ou un lot (≤ 20 URLs). Les URLs
réussies sont dans `results`, les échecs par URL dans `failed_results` ;
**HTTP 200 même si toutes les URLs échouent** (`results` vide) ; l'ordre de
sortie n'est pas garanti.

### Body (paramètres)

- `urls` (string ou string[], **requis**, max 20) — URL(s) à extraire.
- `query` (string) — intention de l'utilisateur pour le reranking des chunks
  extraits ; activé, fournie les chunks les plus pertinents.
- `chunks_per_source` (integer, défaut 3, 1–5) — chunks ~800 caractères
  dans `raw_content`, séparés par `[...]` ; seulement avec `query`. Si la
  page tient en moins de chunks, contenu complet.
- `extract_depth` (enum, défaut `basic`) — `advanced` récupère plus (tables,
  contenu embarqué), meilleur taux de succès, latence accrue. Coût : `basic`
  = 1 crédit / 5 extractions réussies ; `advanced` = 2 / 5.
- `format` (enum, défaut `markdown`) — `markdown` ou `text` (ce dernier plus
  lent).
- `timeout` (number, 1–60 s) — délai max d'attente par URL ; défauts :
  10 s (basic), 30 s (advanced).
- `include_images` / `include_favicon` / `include_published_date` /
  `include_usage` (boolean, défaut false).

### Réponse 200

```json
{
  "results": [
    { "url": "…", "raw_content": "…", "images": [], "favicon": "…" }
  ],
  "failed_results": [
    { "url": "…", "error": "Failed to retrieve content" }
  ],
  "response_time": 0.5,
  "usage": { "credits": 1 },
  "request_id": "…"
}
```

Même erreur d'authentification/rate limit que Search (401/429/432…).

---

## 3. Credits & Pricing

Modèle à crédits :

- **Free (Researcher)** : 1 000 crédits/mois, sans carte bancaire.
- Pay-as-you-go : 0,008 $/crédit.
- Plans mensuels : Project 4 000 (30 $), Bootstrap 15 000 (100 $),
  Startup 38 000 (220 $), Growth 100 000 (500 $) ; Enterprise sur mesure.

Coûts :

- Search : `basic` = 1 crédit/requête ; `advanced` = 2 crédits/requête.
- Extract : `basic` = 1 crédit / 5 extractions réussies ; `advanced` =
  2 / 5. **Jamais facturé si l'extraction échoue.**
- Map : 1 crédit / 10 pages (2 avec `instructions`).
- Crawl = Map + Extract.
- Research : 4–250 crédits/requête selon modèle (mini/pro).

Les crédits mensuels se réinitialisent le 1er de chaque mois. À épuisement,
les requêtes cessent jusqu'à réinitialisation ou upgrade.

---

## 4. Rate Limits

Par organisation (ou par utilisateur pour les comptes personnels) ; toutes
les clés d'une même organisation partagent la limite. Chaque requête compte
une fois, quels que soient les paramètres.

| Plan | Requêtes/min |
| --- | --- |
| Researcher (free) | 100 |
| PAYGO / Project / Bootstrap / Startup | 1 000 |
| Growth / Scale | 1 500 |
| Enterprise | sur mesure |

Limites par endpoint (tous plans) : `/crawl` 100 RPM, `/map` 100 RPM,
`/research` 20 RPM. Endpoint `/usage` : 10 requêtes / 10 min.

Dépassement : `429 Too Many Requests` + header `Retry-After` (secondes) —
utiliser le statut et le header, pas le texte du message.

---

## 5. SDK Python (`tavily-python`) — notes

- `pip install tavily-python` ; `TavilyClient("tvly-…")` (sync) ou
  `AsyncTavilyClient` (async) ; méthodes `search`, `extract`, `crawl`,
  `mapping`, `get_usage`.
- Options client : `project_id` (suivi d'usage), `session_id`/`human_id`
  (headers `X-Session-Id`/`X-Human-Id`, hashés côté Tavily), proxies
  (`TAVILY_HTTP_PROXY`/`TAVILY_HTTPS_PROXY`).
- Accès sans clé (« keyless ») : header `X-Tavily-Access-Mode: keyless` —
  `/search` et `/extract` disponibles, schémas identiques, limites
  séparées ; `/crawl`, `/map`, `/research` exigent une clé.
- MCP serveur hébergé : `https://mcp.tavily.com/mcp/` (tools
  `tavily-search`/`tavily-extract`).

## Limites de cette extraction

- Pages de documentation (Mintlify) : la documentation évolue ; certains champs
  (search_depth `fast`/`ultra-fast`, `finance`, beta `published_date`) sont
  récents et peuvent changer.
- Exemple de réponse Search avec `include_answer` non demandé : le champ
  `answer` peut apparaître selon les versions de l'API.
- Les exemples de code multi-langages sont volontairement omis (verbeux) ;
  la spécification paramétrique ci-dessus est la partie utile.