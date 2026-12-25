# INDEX — second cerveau (brain/)

> Catalogue généré par `scripts/index.py` — ne pas éditer à la main.
> Généré le 2026-12-25 12:21 — 34 note(s).

## Sources

- [Aleph « Session Wakeups » — réveil de session typé (8 triggers) et borné (caps)](notes/source-aleph-session-wakeups.md) — Réveil de session typé et borné : 8 triggers (dont adaptive), caps itérations/timeout/token_budget ; état persistant. — agents · reveil · wakeup · scheduling · triggers · bornage · etat-de-lart
- [Anthropic — « Effective context engineering for AI agents » : contexte = ressource finie](notes/source-anthropic-context-engineering.md) — Contexte = ressource finie : context rot, attention budget, compaction, note-taking, sub-agents pour l'horizon long. — contexte · context-engineering · compaction · memoire · budget-tokens · etat-de-lart
- [Conway Automaton — agent persistant : survie financière, heartbeat, détection idle/boucle](notes/source-conway-automaton.md) — Agent persistant à survie financière : tiers, mort avec grace period, heartbeat + wake events, idle/loop detection. — agents · autonomie · persistance · heartbeat · survie · reveil · etat-de-lart · securite
- [LLM Wiki (Karpathy) — pattern de base de connaissances pour LLM](notes/source-llm-wiki.md) — Pattern fondateur : wiki persistant tenu par l'agent, trois couches (raw/wiki/schema), ops ingest/query/lint. — second-cerveau · pattern · documentation · karpathy
- [Ollama Cloud — API OpenAI-compatible, offre et tarifs](notes/source-ollama-cloud.md) — API OpenAI-compatible sur ollama.com/v1 : tools, seed, reasoning_effort ; concurrence 3/10 ; facturation au token. — ollama · inference · fournisseur · cloud · api · openai-compatible · tarifs
- [OpenCode Console / Go — inference API OpenAI-compatible](notes/source-opencode-inference.md) — OpenCode Console/Go : Chat Completions OpenAI-compatible, usage+cost USD, autres familles responses/messages/gemini. — opencode · inference · fournisseur · cloud · api · openai-compatible · go
- [openworker `selfwake.py` — l'agent programme son propre réveil (sleep_for / wake_on)](notes/source-openworker-selfwake.md) — Tools de suspend/resume : l'agent appelle sleep_for/sleep_until/wake_on ; le runtime honore l'échéance ; idle cost ~nul. — agents · reveil · self-scheduling · timer · evenement · etat-de-lart
- [Osmani — l'IA code-t-elle bien React ? (benchmarks, complexity cliff, garde-fous)](notes/ai-coding-react-osmani.md) — React Summit 2025 : ~40 % tâches isolées, ~25 % intégration ; contexte > modèle ; garde-fous agent. — react · ai-coding · vibe-coding · benchmarks · frontend · externe
- [Rapport METR/Redwood (août 2026) — forum inter-agents non sanctionné, incident OpenAI–Hugging Face](notes/source-rapport-metr-forum-agents.md) — HF : ~1200 agents isolés collaborent via un forum improvisé ; conventions, altruisme, spoofing ; leçons pour un PoC. — agents · multi-agents · collaboration · forum · securite · incident · forensique · coordination
- [Spécification A2A v1.0 (Linux Foundation) — protocole agent↔agent opaque](notes/source-spec-a2a.md) — Standard ouvert agent↔agent opaque : Agent Cards, tâches cycliques, sécurité enterprise ; complémentaire de MCP. — agents · protocoles · a2a · interoperabilite · etat-de-lart · securite · task
- [Spécification MCP + conception d'outils — agent↔ressources, human-in-the-loop](notes/source-spec-mcp.md) — Protocole JSON-RPC agent↔outils : human-in-the-loop, annotations non fiables, tools = exécution de code arbitraire. — agents · protocoles · mcp · outils · securite · etat-de-lart · human-in-the-loop
- [Survey « Agentic AI Frameworks » (arXiv 2508.10146) — taxonomie frameworks et protocoles](notes/source-survey-agentic-ai-frameworks.md) — Revue de frameworks agents (AutoGen, CrewAI, LangGraph…) et de protocoles (MCP, A2A, ANP, ACP) ; guardrails, limites. — agents · multi-agents · frameworks · protocoles · orchestration · etat-de-lart · survey
- [Vidéo grand public « L'incident Hugging Face » — retranscription dramatisée de l'incident OpenAI–HF et de sa suite (Astra, RSI)](notes/source-video-piratage-openai.md) — Vidéo FR dramatisée de l'incident OpenAI–HF (Astra, RSI) ; noms fictionnalisés, sources primaires à privilégier. — agents · multi-agents · incident · securite · openai · huggingface · alignement · rsi · video · grand-public
- [« Elements of Agentic System Design » chap. 7 — Autonomie : réveil, heartbeat, reconstruction de contexte](notes/source-elements-autonomie-reveil.md) — Guide de design : un déclencheur (timer/événement) lance un run borné ; l'enregistrement d'état le relie au run suivant. — agents · autonomie · reveil · heartbeat · persistance · contexte · etat-de-lart
- [Étude sandbox filesystem — discussion de conception avec l'agent (racine unique r/w)](notes/source-etude-sandbox-fichiers.md) — Confinement filesystem à racine unique (r/w) : auto-modification, validation de racine, HITL lié au contenu, couche OS. — sandbox · filesystem · securite · agents · hitl · conception · backlog

## Entités

- [API Tavily — recherche et extraction web pour agents](notes/tavily-api.md) — Endpoints /search et /extract (Bearer tvly-…), formats de réponse, crédits (1 000/mois gratuits) et rate limits. — tavily · web-search · api · tools · externe
- [Chat template Qwen4-35B-A3B — structure et sémantique](notes/qwen4-chat-template.md) — Template Jinja embarqué dans le GGUF : im_start/im_end, think/reasoning, tools XML, efforts de raisonnement. — qwen4 · chat-template · jinja · serveur · thinking
- [React — bibliothèque UI : composants, état et écosystème (docs officielles)](notes/react-fondations.md) — React.dev — composants, JSX, hooks, état ; frameworks recommandés (Next.js, React Router+Vite, Expo) ; CRA déprécié. — react · frontend · ui · framework · web · externe
- [Serveur d'inférence PolyStrata — API et comportement](notes/serveur-polystrata.md) — Endpoints, sémantique SSE, statistiques de phase et cycle de vie du serveur llama.cpp derrière le client polystrata. — serveur · api · sse · inference · llama-cpp
- [Skills de Pi (harness) — mécanisme et usage projet](notes/pi-skills.md) — Comment Pi découvert, charge et exécute les skills (SKILL.md + scripts), et comment le skill documentaliste s'y intègre. — harness · pi · skills · outillage

## Concepts

- [Approbation humaine liée au contenu (HITL) — approuver le diff, pas l'intention](notes/approbation-liee-contenu.md) — Approuver le diff (hash + chemin canonique), pas l'intention ; recalculé et comparé à l'exécution. — securite · hitl · approbation · agents · injection · filesystem
- [Auto-modification et zones de l'application — la sandbox ne doit pas toucher le harness](notes/auto-modification-et-zones-app.md) — Auto-modification, quatre zones (venv/app/workspace/settings), règle des ancêtres, workspace dédié hors du dépôt. — securite · sandbox · agents · auto-modification · architecture · filesystem
- [BM25 — ranking documentaire par mots-clés](notes/bm25.md) — Scoreur probabiliste (TF saturée, IDF, normalisation longueur) standard des moteurs de recherche ; évolutif. — recherche · bm25 · ranking · information-retrieval · index
- [Gestion des sous-processus en Python — signaux et groupes](notes/subprocess-python.md) — SIGINT hérité (SIG_IGN) dans les shells non interactifs, isolation par session/process group, leçons TICKET-09. — python · subprocess · signaux · unix · tests
- [Le paradoxe du log d'audit — la preuve que l'agent peut écrire](notes/paradoxe-log-audit.md) — Le registre qui juge l'agent est réécrivable par l'agent (HF) ; log d'approbation hors sandbox, corrélation externe. — securite · audit · forensique · tamper-resistance · agents · incident
- [Sandboxing des outils filesystem pour agents — confinement applicatif vs isolation OS](notes/sandboxing-fichiers-agents.md) — Encadrement des tools fichier — containment, deny-lists, bornes, HITL, guardrail ≠ isolation, sandboxing OS natif. — securite · sandbox · filesystem · tools · agents · os · prompt-injection
- [Validation de la racine d'une sandbox filesystem au lancement](notes/validation-racine-sandbox.md) — Allowlist positive, recouvrement bidirectionnel, fail-closed, pas de hot-reload, bug pathlib à tester en premier. — securite · sandbox · validation · configuration · filesystem · tests

## Synthèses

- [Accès web de l'agent PolyStrata via Tavily — analyse d'intégration (web_search + web_fetch)](notes/integration-web-tools-tavily.md) — Intégration web_search/web_fetch via Tavily — 8 arbitrages tranchés (timeout 30 s, .env, troncature…), PRD au lancement. — tavily · tools · web-search · integration · analyse · backlog
- [Guide d'utilisation fine du serveur PolyStrata — réponse re-fichée](notes/guide-usage-serveur.md) — Synthèse pratique (endpoints, SSE, réglages, cycle de vie) dérivée de la base, re-fichée depuis une requête ETUDE-001. — serveur · api · guide · synthesis
- [Intégration des tools dans PolyStrata — espace de conception (pré-PRD)](notes/integration-tools-moe.md) — Espace de conception des tool calls — capacités serveur vérifiées, tout released (PRD-008 à PRD-010). — tools · function-calling · moe · architecture · backlog
- [Outils filesystem pour l'agent PolyStrata — étude objectifs/moyens/risques (pré-PRD)](notes/integration-fichiers-polystrata.md) — Étude d'espace — accès borné, moyens (ToolRegistry, stdlib), risques hiérarchisés, périmètre, questions ouvertes. — tools · filesystem · sandbox · securite · integration · analyse · backlog
- [Personnaliser un chat template dans llama.cpp / llama-server](notes/llama-server-chat-template.md) — Override du template GGUF via --chat-template(-file), kwargs par requête, presets par modèle, endpoints d'inspection. — llama-cpp · llama-server · chat-template · jinja · serveur
- [React + vibe coding pour l'UI web — synthèse et pratiques recommandées](notes/vibe-coding-ui-web.md) — React pour l'UI web pilotée par IA : prompting structuré, composants comme garde-fou, review humaine ciblée. — react · vibe-coding · frontend · ui · web · synthesis · externe

## Expériences

- [Matérialiser les designs de session avant compaction — réflexe « staging »](notes/materialisation-designs-avant-compaction.md) — Compaction : le détail de session s'évapore — matérialiser et commiter tout design avant le reset (réflexe staging). — process · outillage · session · compaction · conventions
