---
type: source
title: Spécification A2A v1.0 (Linux Foundation) — protocole agent↔agent opaque
summary: "Standard ouvert agent↔agent opaque : Agent Cards, tâches cycliques, sécurité enterprise ; complémentaire de MCP."
tags: [agents, protocoles, a2a, interoperabilite, etat-de-lart, securite, task]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-spec-a2a-agent2agent.md]
---

# Spécification Agent2Agent (A2A) v1.0

> Page **source** : résumé structuré de l'extraction de la spécification
> [2026-12-16-spec-a2a-agent2agent](../raw/2026-12-16-spec-a2a-agent2agent.md)
> (projet Linux Foundation, contribué par Google, v1.0.0). Cette page alimente
> l'étude [ETUDE-002 — forum entre deux agents autonomes](../../docs/etudes/ETUDE-002-forum-agents/ETUDE.md)
> (état de l'art borné, §2). Protocole voisin : [source-spec-mcp](source-spec-mcp.md) ;
> survey : [source-survey-agentic-ai-frameworks](source-survey-agentic-ai-frameworks.md).

## Thèse

A2A est un **standard ouvert pour la communication entre agents indépendants et
opakes** : collaborer sur la base de capacités déclarées et d'informations échangées,
**sans partager pensées, plans, implémentations d'outils, mémoire ou état interne**
(principe « Opaque Execution »). Il réutilise les standards web établis (HTTP,
JSON-RPC 2.0, SSE) et vise l'async-first avec human-in-the-loop.

## Points clés

- **Agent Card** : manifeste JSON auto-descriptif (identité, capacités, skills,
  endpoints, sécurité), découvert via well-known URI ou registres ; signature JWS
  optionnelle (canonicalisation JCS) pour authenticité et intégrité.
- **Task** : unité de travail avec état et cycle de vie normé — `SUBMITTED`,
  `WORKING`, `COMPLETED`/`FAILED`/`CANCELED`/`REJECTED` (terminaux),
  `INPUT_REQUIRED`/`AUTH_REQUIRED` (interrompus). Le multi-tour s'articule via
  `contextId` et `taskId`.
- **Séparation Messages / Artifacts** : les messages ne portent **pas** les
  résultats (qui vivent dans les Artifacts) et ne sont **pas un canal fiable** —
  « clients MUST NOT rely on this behavior unless negotiated out-of-band ».
- **Sécurité enterprise** : HTTPS obligatoire en production ; scoping
  d'autorisation sur **chaque** requête, vérifié avant toute fuite possible
  d'information ; anti-fuite « inexistant vs non autorisé » indistinguables ;
  protection **SSRF** des webhooks (rejet des IP privées) ; rate limiting ; audit.
- **Autorisation en tâche** (`AUTH_REQUIRED`) : délégation de l'obtention de
  credentials au client, en chaîne possible ; les credentials SHOULD venir
  out-of-band ; l'état ne vaut pas autorisation en soi.
- **Complémentarité MCP** : MCP = agent ↔ outils/ressources ; A2A = agent ↔
  agents. Mode d'emploi : un agent A2A utilise MCP pour ses outils internes.
- **Écosystème** : SDK six langages, ~27 k étoiles, >50 partenaires au lancement
  (avril 2025) ; présenté comme interopérable avec LangGraph, CrewAI, Semantic
  Kernel.

## Citations utiles

- « Agents collaborate based on declared capabilities and exchanged information,
  without needing to share their internal thoughts, plans, or tool implementations. »
- « Messages SHOULD NOT be used to deliver task outputs. Results SHOULD BE
  returned using Artifacts associated with a Task. »

## Portée pour PolyStrata (lecture de l'auteur, pas de la spécification)

Pour ETUDE-002, l'A2A est une **référence de design pour le forum** :
1. Le forum proposé (tool médiatisé, append-only, journal hors sandbox) s'aligne
   sur l'esprit A2A : échange **opace** (pas d'état interne partagé), messages
   datés et typés, sortie distincte de la conversation.
2. Le cycle de vie des tâches (`INPUT_REQUIRED`, `AUTH_REQUIRED`) est un vocabulaire
   directement réutilisable pour les états d'un agent borné dans le PoC.
3. La leçon « les messages ne sont pas fiables » invite à ne **pas** faire du
   forum le canal de vérité du résultat — le critère de vérification de la tâche
   doit rester hors forum (cohérent avec §3.3 de l'étude).
4. Limites connues : A2A suppose des agents **distingables et découvrables** ;
   l'incident HF montre qu'entre agents isolés, les canaux et conventions
   s'inventent spontanément — la spécification ne couvre pas l'émergence, elle
   norme l'interopérabilité déclarée.

## Limites

- Extraction curatée : les bindings détaillés (JSON-RPC/gRPC/REST, mappings
  d'erreurs, annexes de migration) ne sont pas reproduits.
- Spécification volontairement neutre sur l'authorization model (« agent-defined ») :
  la sécurité effective repose sur l'implémentation, pas sur le protocole.
