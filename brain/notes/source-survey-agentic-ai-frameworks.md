---
type: source
title: Survey « Agentic AI Frameworks » (arXiv 2508.10146) — taxonomie frameworks et protocoles
summary: "Revue de frameworks agents (AutoGen, CrewAI, LangGraph…) et de protocoles (MCP, A2A, ANP, ACP) ; guardrails, limites."
tags: [agents, multi-agents, frameworks, protocoles, orchestration, etat-de-lart, survey]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-survey-agentic-ai-frameworks.md]
---

# Survey « Agentic AI Frameworks: Architectures, Protocols, and Design Challenges »

> Page **source** : résumé structuré de l'extraction du survey
> [2026-12-16-survey-agentic-ai-frameworks](../raw/2026-12-16-survey-agentic-ai-frameworks.md)
> (arXiv:2508.10146, 2025). Cette page alimente l'étude
> [ETUDE-002 — forum entre deux agents autonomes](../../docs/etudes/ETUDE-002-forum-agents/ETUDE.md)
> (état de l'art borné, §2). Protocoles connexes :
> [source-spec-a2a](source-spec-a2a.md), [source-spec-mcp](source-spec-mcp.md).

## Thèse

Un survey systématique et comparatif : les frameworks Agentic AI divergent sur leur
**philosophie d'orchestration** (conversation, rôles, graphes, pipeline SOP), les
protocoles de communication inter-agents sont encore émergents et fragmentés, et
les guardrails restent majoritairement à construire — « most frameworks require
external logic or manual setup for robust enforcement ».

## Points clés

- **Trois philosophies d'orchestration dominantes** :
  - **conversation** (AutoGen) : rôles et historique de chat pilotent un
    comportement émergent — flexible, orienté recherche ;
  - **rôles** (CrewAI, MetaGPT) : role/goal/backstory déclarés, délégation en
    équipe, pipeline de cycle de vie (MetaGPT simule une équipe d'ingénierie
    logicielle) ;
  - **graphes** (LangGraph) : nœuds/arêtes, contrôle fin, checkpointing,
    observabilité — le plus « production-grade ».
- **Protocoles** : MCP (agent ↔ outils, client–server), A2A (agent ↔ agent,
  Agent Cards), ANP (marchés décentralisés, DIDs), ACP (RESTful), Agora
  (méta-coordination par « Protocol Documents »). Aucun standard universel ;
  fragmentation admise par les auteurs.
- **Mémoire** : gradient du court terme seul (LangGraph) à la mémoire riche
  court + long terme + épisodique (CrewAI) ; contexte partagé ou scoped selon les
  frameworks.
- **Guardrails** : les plus solides nativement — AutoGen (validateurs + retry),
  LangGraph (validation de nœuds), OpenAI SDK (schémas) ; **SmolAgents : aucun**.
- **Quatre limitations structurelles** (§V) : rôles statiques (rigidité), pas de
  découverte runtime, **sécurité de l'exécution de code généré** (sandbox
  requise), silos d'interopérabilité.

## Citations utiles

- « Conversation-centric orchestration where roles and chat history drive emergent
  behavior » (AutoGen).
- « Most frameworks require external logic or manual setup for robust enforcement »
  (guardrails).
- « Eliminate the need for manual integration, custom middleware, or deep
  protocol-specific expertise » (principe unificateur des protocoles).

## Portée pour PolyStrata (lecture de l'auteur, pas du survey)

Pour ETUDE-002, trois apports :
1. **Le forum proposé est un troisième patron** — ni conversation GroupChat
   (AutoGen), ni rôles (CrewAI), ni graphe (LangGraph) : un journal append-only
   médiatisé, lu par des agents autonomes. Les frameworks existants orchestrent
   des agents *conceptionnés par le développeur* ; l'étude observe ce qui émerge
   d'un canal entre agents à objectifs propres.
2. **La croissance quadratique du contexte** est le risque de coût n°1 de tout
   forum multi-agents (relire l'intégralité de l'historique à chaque tour) —
   cohérent avec les plafonds de messages proposés en §3.4 de l'étude.
3. **La limitation « code safety »** du survey recoupe la décision de l'étude
   d'exécuter le PoC sans shell ni exécution de code, et la sandbox par agent.

## Limites

- Extraction curatée : les sections service-computing (W3C, registres) et
  applications sectorielles (finance, transport) sont volontairement écartées —
  hors sujet pour l'étude.
- Survey de 2025 : l'écosystème bouge vite (ex. AutoGen passé en maintenance au
  profit de Microsoft Agent Framework — constaté séparément en recherche web, non
  ingéré) ; les taxonomies peuvent dater.
