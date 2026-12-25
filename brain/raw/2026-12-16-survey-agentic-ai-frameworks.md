# Agentic AI Frameworks: Architectures, Protocols, and Design Challenges (arXiv 2508.10146)

> **Source archivée le 2026-12-16** (dépôt immuable).
> **Provenance** : « Agentic AI Frameworks: Architectures, Protocols, and Design
> Challenges », Hana Derouiche, Zaki Brahmi, Haithem Mazeni (2025), arXiv:2508.10146,
> `https://arxiv.org/html/2508.10146`. Récupéré via web_fetch le 2026-12-16 pour
> l'étude ETUDE-002 (état de l'art borné).
>
> **Forme** : extraction curatée et fidèle — les sections pertinentes pour l'étude
> (comparatif frameworks, comparatif protocoles, guardrails, limitations). Aucune
> analyse y figure — elle vit dans la page source dérivée
> `notes/source-survey-agentic-ai-frameworks.md`.
>
> **Statut** : source immuable — ne plus modifier (sauf correction factuelle, journalisée).

---

## Portée de l'article

Revue systématique et comparative de frameworks Agentic AI (CrewAI, LangGraph,
AutoGen, Semantic Kernel, Agno, Google ADK, MetaGPT, OpenAI Agents SDK, LlamaIndex,
SmolAgents, PydanticAI) sur : principes d'architecture, mécanismes de communication,
mémoire, guardrails ; plus analyse approfondie des protocoles de communication
inter-agents (MCP, A2A, ANP, ACP, Agora). Quatre questions de recherche : évolution
des agents classiques → agents LLM ; quels frameworks et quels paradigmes MAS
(négociation, collaboration, organisation) ; comparaison communication/mémoire/
orchestration/modularité/guardrails ; maturité pour l'intégration en service computing.

## Taxonomie des frameworks (extrait §IV-A)

- **AutoGen** (Microsoft) : conversations multi-agents riches, outils partagés,
  backends LLM modulaires ; « conversation-centric orchestration where roles and
  chat history drive emergent behavior » ; flexible pour la recherche.
- **CrewAI** : collaboration **par rôles** (role, goal, backstory), coordination et
  délégation pour la résolution de problèmes en équipe ; API intuitive, peu de
  boilerplate.
- **LangGraph** : orchestration **par graphes** (nœuds = étapes, arêtes =
  transitions) ; flux compositionnels, opérations avec état, traçable et scalable ;
  contrôle fin, observabilité (LangSmith), checkpointing.
- **MetaGPT** : simule des équipes d'ingénierie logicielles réelles — chaque agent
  prend un rôle spécialisé (project manager, developer…) dans un pipeline de cycle
  de vie produit (SOP) ; « generates orchestrators and workflows in code ».
- **Semantic Kernel** : orchestration enterprise avec contrôle fin sur planning,
  mémoire, exécution de skills.
- **OpenAI Agents SDK** : interface high-level encapsulant tool use, mémoire,
  suivi d'instructions ; handoffs = tool calls de première classe.
- **Agno** : approche déclarative et transparente (goals, tools, logique de
  raisonnement) ; couche de confiance en cours de développement.
- **Google ADK** : expérimental, conçu pour la scalabilité, orchestration
  multi-agents ; mémoire partagée pour collaborations dynamiques et passations.
- **SmolAgents / PydanticAI** : composition légère et transparente ; SmolAgents
  privilégie la simplicité (pas de guardrails intégrés) ; PydanticAI définit des
  schémas d'agents via Pydantic (reproductibilité, safety).
- **LlamaIndex** : agents orientés données — requêtage de données structurées et
  non structurées pour applications à forte composante connaissance.

## Comparatif des protocoles (extrait §III, tableau II)

Principe unificateur cité : « eliminate the need for manual integration, custom
middleware, or deep protocol-specific expertise by providing standardized,
intelligent frameworks for seamless interaction between agents ».

| Protocole | Format message | Découverte | Couche / usage |
| --- | --- | --- | --- |
| **MCP** | JSON-RPC | manuel | agent ↔ outils/ressources (client–server) ; appel d'outils structuré, validation de schéma |
| **ACP** (Agent Communication Protocol, ex-IBM) | JSON-LD | metadata agent (`agent.yml`) + registry | RESTful, agnostique au transport, Web3 ; collaboration inter-agents |
| **A2A** (Google) | JSON-RPC/HTTP/SSE | **Agent Card** | orchestration enterprise ; Agent Cards, Task Objects, Artifacts ; coordination d'objectifs |
| **ANP** (Agent Network Protocol) | JSON-LD + NL | description JSON-LD (DIDs) | marchés décentralisés d'agents ; identifiants décentralisés, négociation NL |
| **Agora** | Protocol Documents + NL | échange de PDs en NL | méta-coordination : intègre MCP, ANP, ACP via des « Protocol Documents » interprétables machine |

L'article note que MCP suit un modèle client–server mais peut supporter la
délégation inter-agents quand des rôles hiérarchiques stricts sont requis ; A2A
introduit une architecture plus « agent-oriented » (gestion mémoire, coordination
d'objectifs, invocation de tâches, découverte de capacités).

## Mémoire (extrait §IV-B, tableau III)

Catégories : mémoire court terme vs long terme ; formes spécialisées (sémantique,
procédurale, épisodique). Implementations : LangGraph conserve l'état dans le graphe
(court terme) ; CrewAI a la mémoire la plus riche (court + long terme, sémantique,
épisodique, au niveau agent) ; AutoGen contexte partagé persistant/modifiable à
travers les dialogues (court + long terme, épisodique) ; Semantic Kernel modules
étendables (court + long terme, sémantique, procédurale) ; Google ADK mémoire
partagée ; Agno déclarative (court terme) ; MetaGPT implicite par rôle ;
PydanticAI : mémoire externe attachable.

## Guardrails (extrait §IV-C)

Support natif le plus fort : **AutoGen** (validateurs + retry logic), **LangGraph**
(vérifications au niveau du flux via validation de nœuds), **Agno** (couche de
confiance en début de développement), **OpenAI SDK** (validation de schéma + safeguards
développeur). Support partiel : CrewAI, MetaGPT, Google ADK. Validation ponctuelle
seule : LlamaIndex, Semantic Kernel. **SmolAgents : aucun guardrail** (priorité au
contrôle développeur). Constat général : « most frameworks require external logic
or manual setup for robust enforcement » — besoin de couches de sécurité
standardisées et modulaires.

## Limitations et défis (extrait §V)

1. **Architectures rigides** : rôles d'agents statiques (planner, executor, coder)
   — une fois le rôle assigné (MetaGPT, CrewAI), le comportement ne change guère
   pendant l'exécution.
2. **Pas de découverte runtime** : les interactions doivent être définies
   statiquement ; limitation de la scalabilité et de la coopération émergente.
   Solution suggérée : un registry d'agents/skills (annuaire central).
3. **Sécurité du code** : l'exécution de code généré (MetaGPT, AutoGen) pose des
   risques sévères (accès filesystem, commandes shell, imports non sûrs) ;
   mitigation suggérée : sandbox (Docker à capabilities strictes) ou fonctions
   pré-approuvées sans effets de bord.
4. **Gaps d'interopérabilité** : les frameworks opèrent en silos (le modèle de
   tâche CrewAI n'est pas interprétable par un agent AutoGen) ; fragmentation
   nuisant au réemploi et à la portabilité des outils. Direction : envelopper les
   agents comme services (REST) + protocoles de messagerie type FIPA-ACL/A2A.

## Conclusion de l'article (extrait §VI)

Le choix du framework dépend des priorités de design (modularité/mémoire :
Semantic Kernel ; collaboration : AutoGen, ADK ; coordination par rôles : CrewAI).
Les protocoles de communication évoluent encore (ACP, Agora suggèrent le besoin de
modèles plus robustes de dialogue agent↔agent et agent↔humain). Directions clés :
benchmarks standardisés, protocoles universels, intégration des paradigmes MAS
(négociation, coordination, auto-organisation).
