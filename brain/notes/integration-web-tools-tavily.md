---
type: synthesis
title: Accès web de l'agent PolyStrata via Tavily — analyse d'intégration (web_search + web_fetch)
summary: Intégration web_search/web_fetch via Tavily — 8 arbitrages tranchés (timeout 30 s, .env, troncature…), PRD au lancement.
tags: [tavily, tools, web-search, integration, analyse, backlog]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-tavily-api-docs.md]
---

# Accès web de l'agent PolyStrata via Tavily — analyse d'intégration

> Analyse pré-PRD (2026-12-15, demande utilisateur : « donner à notre agent
> l'accès au web », API_KEY Tavily disponible). **L'initiative est lancée :
> PRD-011-tavily-web-tools** (2026-12-15) — les décisions d'arbitrage vivent
> dans le PRD (cf. CONVENTIONS C-007 : le brain ne conserve que la
> connaissance). Fournisseur et endpoints : [tavily-api](tavily-api.md).
> Cycle tools existant : [integration-tools-moe](integration-tools-moe.md).

## Question

Donner à l'agent du CLI `polystrata` l'accès au web via **deux tools** :

- `web_search` : requête → N résultats (title, snippet, url) ;
- `web_fetch` : url → contenu de la page (si accessible).

Fournisseur envisagé : **Tavily** (clé API personnelle de l'utilisateur).

## Verdict de faisabilité

**Entière.** L'API couvre exactement les deux tools visés (mapping direct
`/search` → `web_search`, `/extract` → `web_fetch`), et l'architecture
PRD-008/009/010 les absorbe sans modification structurelle : deux `ToolSpec`
de plus dans le registre, exécution déjà gardée (timeout, erreurs traduites
en résultat), boucle agent multi-tours déjà validée (search → fetch →
search), rendu REPL déjà borné par `/extra` + `/verbose`.

## Fit avec l'architecture existante (`core/tools.py`)

| Aspect | Évaluation |
| --- | --- |
| Enregistrement | `default_registry()` (cli.py) += 2 `ToolSpec` ; schémas JSON-Schema validés par le validateur stdlib maison |
| Erreurs API | 401/429/432 → exceptions traduites en message `tool` par `ToolRegistry.execute` — jamais de crash |
| Boucle agent | chaînage search+fetch supporté (plafond 8 itérations, PRD-008) |
| Cache préfixe | règle « même tableau `tools` à chaque requête » préservée ; préfixe plus lourd (~455–465 tokens mesurés avec 2 tools de démo → ~600–700 estimé avec 4) ; le cache KV continue de fonctionner |
| Rendering | matrice `/extra` × `/verbose` (PRD-009/010) applicable tel quel ; troncature visuelle des résultats longs déjà gérée |
| Stats | compteur `tools X` rendra la consommation web visible (bonus PRD-009) |

## Décisions — voir le PRD

Les 8 arbitrages (tranchés en séance le 2026-12-15) vivent dans
`docs/prds/PRD-011-tavily-web-tools/PRD.md` §3 (contraintes techniques),
conformément à C-007. Seule la connaissance reste ici : l'analyse d'espace
ci-dessous (fit architecture, points de friction, options).

## Points d'arbitrage (analyse initiale — conserve la valeur d'analyse)

1. **Timeout** — `DEFAULT_TOOL_TIMEOUT_S = 10.0` est global au registre.
   Search `basic` (~1–3 s) passe ; extract `basic` a un timeout serveur
   défaut de 10 s (à la limite), `advanced` 30 s (dépassé). Options : (a)
   relevée globale, (b) timeout **par tool** (petite évolution de
   `ToolRegistry`), (c) `timeout` explicite passé à l'API (ex. 8 s).
   *Proposition agent : (b) ou (c).*
2. **Clé API** — variable d'environnement `TAVILY_API_KEY` (jamais commitée,
   cohérent avec `POLYSTRATA_TOOL_DELAY_S`) vs TOML settings. Absence de
   clé : tools non enregistrés (préfixe allégé) vs enregistrés renvoyant une
   erreur explicite (préfixe stable, tokens gaspillés). *Proposition : env
   var ; non-enregistrement au démarrage (mention dans le REPL).*
3. **Troncature `web_fetch`** — une page markdown peut faire 50–200 k
   caractères (coût tokens + fenêtre de contexte). Options : (a) troncature
   client à N caractères + marqueur (pattern PRD-009), (b) `query` +
   `chunks_per_source` Tavily (chunks ~800 car., rerankés), (c) les deux.
   *Proposition : (c), plafond généreux (12–16 k caractères), paramètre
   `query` optionnel exposé au modèle.*
4. **Client HTTP** — stdlib `urllib` (convention `core/client.py`, zéro
   dépendance, deux `POST` JSON) vs SDK `tavily-python`. *Proposition :
   stdlib ; le SDK n'apporte rien de décisif pour deux endpoints.*
5. **Format des résultats au modèle** — JSON brut vs texte structuré.
   *Proposition : texte structuré pour `web_search` (`[i] title — url` +
   snippet) ; markdown tronqué pour `web_fetch`.*
6. **Surface des paramètres exposés** — minimale : `web_search(query,
   max_results?)`, `web_fetch(url, query?)` ; défauts figés côté code
   (`search_depth: basic`, `topic: general`). Exposer `time_range`/`topic:
   news` ? *Proposition : v1 sans.*
7. **Sécurité** — le fetch passe par l'infra Tavily (pas de requête directe
   depuis la machine → pas de SSRF local) ; valider `url` (http/https
   uniquement) côté tool. Risque inhérent à consigner : **prompt injection**
   via contenu web non fiable dans le contexte du modèle — acceptable pour un
   PoC local.
8. **Coûts en session** — search 1 crédit/appel, extract 1 crédit/5 URLs ;
   1 000 crédits/mois gratuits ≈ des centaines d'appels — suffisant pour le
   dev. Le plafond 8 itérations borne la consommation par tour.

## Périmètre probable du futur PRD (brouillon d'idée)

- Inclus : 2 tools (`web_search`, `web_fetch`) dans le registre, clé par env
  var, troncature, erreurs traduites, tests (fixtures HTTP mockés), smoke
  borné serveur de dev.
- Exclus (v1) : `topic: news`/`time_range`, crawl/map, clé keyless, MCP,
  persistance des contenus fetchés dans `brain/` ( piste « effet composé »
  ultérieure).

## Ouvertures

- Réutilisation possible pour le **skill `documentaliste`** (recherche web
  du wiki) — même clé, même API ; chantier distinct.
- Le MCP serveur Tavily existe mais serait redondant : PolyStrata porte déjà
  son cycle tools natif (cf. [integration-tools-moe](integration-tools-moe.md)).

## Historique

- 2026-12-15 — création (analyse pré-PRD, recherche docs Tavily ingestée
  dans [raw/2026-12-15-tavily-api-docs](../raw/2026-12-15-tavily-api-docs.md)).
- 2026-12-15 — **les 8 points d'arbitrage tranchés en séance** ; initiative
  versée au vivier puis **lancée : PRD-011-tavily-web-tools** (3 tickets).
  Conformément à C-007 (même journée) : décisions transcrites dans le PRD,
  section « Décisions » de cette note amincie en renvoi — le brain ne
  conserve que la connaissance.