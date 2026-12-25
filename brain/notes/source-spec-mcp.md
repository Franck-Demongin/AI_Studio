---
type: source
title: Spécification MCP + conception d'outils — agent↔ressources, human-in-the-loop
summary: "Protocole JSON-RPC agent↔outils : human-in-the-loop, annotations non fiables, tools = exécution de code arbitraire."
tags: [agents, protocoles, mcp, outils, securite, etat-de-lart, human-in-the-loop]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-spec-mcp.md]
---

# Spécification Model Context Protocol (MCP) et conception d'outils

> Page **source** : résumé structuré de l'extraction
> [2026-12-16-spec-mcp](../raw/2026-12-16-spec-mcp.md) (spec MCP 2026-07-28 +
> skill Anthropic `build-mcp-server`). Cette page alimente l'étude
> [ETUDE-002 — forum entre deux agents autonomes](../../docs/etudes/ETUDE-002-forum-agents/ETUDE.md)
> (état de l'art borné, §2). Protocole voisin : [source-spec-a2a](source-spec-a2a.md).

## Thèse

MCP standardise la connexion des applications LLM à leurs **outils, API et sources
de données** (JSON-RPC 2.0, hosts/clients/servers, inspiration LSP). Sa doctrine de
sécurité est explicite : les tools sont des **exécution de code arbitraire**, leurs
descriptions et annotations sont **non fiables** sauf server de confiance, et un
**human-in-the-loop capable de refuser** doit toujours pouvoir exister.

## Points clés

- **Architecture** : hosts (apps LLM) → clients (connecteurs) → servers
  (capacités). Version 2026-07-28 : requêtes **stateless**, négociation de
  capacités **par requête**. Capacités server : Resources, Prompts, Tools ;
  capacité client : Elicitation. Extensions : Tasks (opérations longues),
  Skills over MCP, MCP Apps.
- **Tools model-controlled** : le modèle découvre et invoque les tools
  automatiquement ; l'application SHOULD exposer quels tools sont disponibles,
  indiquer visuellement les invocations, et proposer des confirmations —
  « there SHOULD always be a human in the loop with the ability to deny tool
  invocations ».
- **Annotations non fiables** : « clients MUST consider tool annotations to be
  untrusted unless they come from trusted servers ».
- **Obligations serveurs** : valider les entrées, contrôles d'accès, **rate
  limiting**, sanitisation des sorties. **Obligations clients** : confirmation sur
  opérations sensibles, afficher les entrées avant appel (anti-exfiltration),
  valider les résultats avant passage au LLM, timeouts, logs d'audit.
- **Conception d'outils** (skill Anthropic) : « the description is the contract » ;
  schémas serrés (regex, enums, bornes) ; **séparation lecture/écriture** ;
  annotations `readOnlyHint`/`destructiveHint` (défaut : l'hôte suppose le pire) ;
  économie du contexte (1–15 tools, sinon search + execute) ; erreurs actionnables.

## Citations utiles

- « Tools represent arbitrary code execution and must be treated with appropriate
  caution. »
- « There SHOULD always be a human in the loop with the ability to deny tool
  invocations. »
- « The description is the contract. »

## Portée pour PolyStrata (lecture de l'auteur, pas de la spécification)

Pour ETUDE-002, MCP fournit la **grammaire du tool médiatisé** que le PoC propose
pour le forum :
1. Le forum en tool (`post_message` / `read_forum`) reprend les garde-fous MCP :
   entrées validées côté orchestrateur, rate limiting, journal d'audit, séparation
   lecture/écriture.
2. Le principe « tool = exécution de code arbitraire, descriptions non fiables » a
   un homologue direct dans l'étude : **les messages du forum sont des données,
   pas des instructions** — le même réflexe de confinement, appliqué au contenu.
3. Le human-in-the-loop MCP (confirmation, refus) est le modèle de l'**observateur
   humain + kill switch** de l'étude — sauf différence importante : dans le PoC,
   l'humain observe et peut arrêter, mais ne valide pas chaque message (sinon il
   tuerait l'objet d'étude : la collaboration autonome).
4. L'économie du contexte (schémas payés à chaque tour) plaide pour un forum à
   schéma minimal et des messages bornés (§3.4 de l'étude).

## Limites

- Extraction curatée : les bindings, schémas complets et la majorité des sections
  de spec ne sont pas reproduits.
- MCP ne couvre **pas** la communication agent↔agent (c'est le rôle d'A2A, cf.
  [source-spec-a2a](source-spec-a2a.md)) ; le forum de l'étude est un cas
  intermédiaire (agent↔agent via un tool).
