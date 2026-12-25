# Agent2Agent (A2A) Protocol — spécification v1.0 (extrait curaté)

> **Source archivée le 2026-12-16** (dépôt immuable).
> **Provenance** : « Agent2Agent (A2A) Protocol Specification », version 1.0.0,
> projet Linux Foundation (contribué par Google), `https://a2a-protocol.org/latest/specification/`
> et `https://github.com/a2aproject/A2A`. Récupéré via web_fetch le 2026-12-16 pour
> l'étude ETUDE-002 (état de l'art borné — protocoles d'interopérabilité).
>
> **Forme** : extraction curatée et fidèle de la spécification (introduction,
> principes, concepts clés, cycle de vie des tâches, sécurité, relation à MCP).
> La spécification complète (~14 sections, bindings JSON-RPC/gRPC/REST) n'est pas
> reproduite. Aucune analyse y figure — elle vit dans la page source dérivée
> `notes/source-spec-a2a.md`.
>
> **Statut** : source immuable — ne plus modifier (sauf correction factuelle, journalisée).

---

## Introduction et objectifs (§1)

L'A2A est un **standard ouvert conçu pour faciliter la communication et
l'interopérabilité entre systèmes d'agents IA indépendants, potentiellement
opakes** (« agents might be built using different frameworks, languages, or by
different vendors »). Objectifs : découverte des capacités, négociation des
modalités d'interaction (texte, fichiers, données structurées), gestion de tâches
collaboratives, échange sécurisé d'informations **sans accès à l'état interne, la
mémoire ou les outils de l'autre agent**.

Principes directeurs (§1.2) :
- **Simple** : réutilise des standards existants (HTTP, JSON-RPC 2.0, SSE).
- **Enterprise Ready** : authentification, autorisation, sécurité, traçage,
  surveillance — aligné sur les pratiques enterprise établies.
- **Async First** : conçu pour des tâches potentiellement très longues et les
  interactions avec intervention humaine (human-in-the-loop).
- **Modality Agnostic** : texte, audio/vidéo (références de fichiers), données
  structurées/formulaires, UI embarquées (iframes).
- **Opaque Execution** : « Agents collaborate based on declared capabilities and
  exchanged information, without needing to share their internal thoughts, plans,
  or tool implementations. »

## Concepts clés (§2.2)

- **A2A Client** : application ou agent qui initie les requêtes auprès d'un A2A
  Server au nom d'un utilisateur ou d'un autre système.
- **A2A Server (Remote Agent)** : agent qui expose un endpoint conforme A2A,
  traite les tâches et fournit les réponses.
- **Agent Card** : document de métadonnées JSON publié par un A2A Server —
  identité, capacités, skills, endpoint de service, exigences d'authentification.
- **Message** : un tour de communication entre client et agent distant, avec un
  `role` (« user » ou « agent ») et un ou plusieurs `Parts`.
- **Task** : l'unité fondamentale de travail gérée par A2A, identifiée par un ID
  unique ; avec état (stateful), progresse dans un cycle de vie défini.
- **Part** : la plus petite unité de contenu d'un Message ou d'un Artifact —
  texte, référence de fichier, ou données structurées.
- **Artifact** : une sortie (document, image, données structurées) générée par
  l'agent à la suite d'une tâche, composée de `Parts`.
- **Streaming** : mises à jour incrémentales en temps réel (changements de statut,
  fragments d'artefacts).
- **Push Notifications** : mises à jour asynchrones par HTTP POST vers un webhook
  fourni par le client (tâches longues ou clients déconnectés).
- **Context** : identifiant optionnel pour regrouver logiquement tâches et
  messages liés.
- **Extension** : mécanisme pour des fonctionnalités au-delà du cœur de la
  spécification.

## Opérations principales (§3)

- `SendMessage` : opération primaire d'initiation d'interaction — le client envoie
  un message et reçoit soit une `Task` (suivi de traitement), soit un `Message`
  de réponse directe.
- `SendStreamingMessage` : idem avec streaming en temps réel (SSE).
- `GetTask` / `ListTasks` : récupération de l'état d'une tâche / listing avec
  filtres (contextId, status) et pagination par curseur.
- `CancelTask` : demande d'annulation (succès non garanti).
- `SubscribeToTask` : flux de mises à jour d'une tâche existante non terminale.
- Configurations de **push notifications** (create/get/list/delete) par tâche.
- `GetExtendedAgentCard` : carte étendue après authentification (si déclaré).

## Cycle de vie des tâches (§4.1.3, TaskState)

États : `SUBMITTED` (soumise et accusée), `WORKING` (en traitement),
`COMPLETED` / `FAILED` / `CANCELED` / `REJECTED` (terminaux),
`INPUT_REQUIRED` (l'agent requiert une entrée supplémentaire — état interrompu),
`AUTH_REQUIRED` (authentification requise — état interrompu).

Interactions multi-tours (§3.4) : un `contextId` regroupe logiquement plusieurs
`Task` et `Message` (continuité de conversation) ; les clients MAY envoyer des
messages supplémentaires sur une tâche non terminale ; l'état `INPUT_REQUIRED`
permet à l'agent de demander une précision en cours de traitement.

## Messages et Artifacts — distinction normative (§3.7)

« Messages SHOULD NOT be used to deliver task outputs. Results SHOULD BE returned
using Artifacts associated with a Task. » Cette séparation distingue la
communication (Messages) de la sortie de données (Artifacts). Les Messages ne
sont **pas un mécanisme de livraison fiable** pour les informations critiques :
certains messages informationnels transitants peuvent ne pas être persistés dans
l'historique de la tâche ; « clients MUST NOT rely on this behavior unless
negotiated out-of-band ».

## Sécurité (§7, §13)

- Les déploiements en production **doivent** utiliser du chiffrement (HTTPS/TLS,
  TLS 1.3+ recommandé).
- Authentification via les schémas déclarés dans l'Agent Card
  (`securitySchemes`/`securityRequirements`) : API key, HTTP auth, OAuth 2.0,
  OpenID Connect, mTLS.
- **Scoping d'autorisation** (§13.1) : chaque requête est soumise à une vérification
  d'autorisation ; les résultats (ListTasks, GetTask…) sont limités aux frontières
  d'accès du caller authentifié ; les vérifications ont lieu **avant** toute requête
  susceptible de fuiter l'existence de ressources hors périmètre ; les erreurs ne
  distinguent pas « inexistant » et « non autorisé » (anti-fuite d'information).
- **Sécurité des push notifications** (§13.2) : validation des URLs de webhook
  contre le **SSRF** (rejet des plages IP privées, localhost, link-local ;
  allowlists le cas échéant) ; authentification des webhooks ; idempotence côté
  client ; rate limiting anti-flooding.
- **Autorisation en cours de tâche** (§7.6) : un agent MAY déléguer
  l'accomplissement d'une autorisation au client via l'état `TASK_STATE_AUTH_REQUIRED`
  (chaîne de tâches en `AUTH_REQUIRED` possible) ; les credentials SHOULD être
  reçus out-of-band via un canal sécurisé ; une transition vers `AUTH_REQUIRED`
  ne vaut **pas** en soi autorisation d'une opération.
- Bonnes pratiques générales (§13.4) : rate limiting sur toutes les opérations,
  audit et surveillance (création rapide de tâches, annulations excessives),
  logs sans informations sensibles, validation des entrées, gestion des credentials
  (rotation, révocation).

## Agent Card et découverte (§8)

- L'Agent Card **doit** être disponible ; découverte via well-known URI
  (`https://{domain}/.well-known/agent-card.json`), registres/annuaires, ou
  configuration directe.
- Signature **JWS** (RFC 7515) optionnelle avec canonicalisation JCS (RFC 8785) —
  authenticité et intégrité de la carte ; les clients SHOULD vérifier au moins une
  signature avant de faire confiance à une carte ; clés récupérées via canal sûr.
- Recommandations de cache (Cache-Control, ETag dérivé de `version`).

## Relation à MCP (Appendix B)

A2A et MCP sont **complémentaires**, conçus pour des aspects différents :
- **MCP** standardise la connexion des modèles/agents aux **outils**, API, sources
  de données (« how-to for an agent to use a specific capability or access a
  resource »).
- **A2A** standardise la communication entre **agents indépendants, souvent
  opakes, comme pairs** : découverte, négociation des modalités, gestion de tâches
  partagées, échange de contexte ou de résultats complexes (« how agents partner
  or delegate work »).
- Mode d'emploi combiné : un agent client A2A demande une tâche complexe à un
  agent serveur A2A ; ce dernier utilise MCP pour interagir avec les outils, API
  ou sources de données sous-jacents nécessaires à la tâche.

## Écosystème (source GitHub `a2aproject/A2A`, 2026-12-16)

~27 k étoiles, Apache 2.0, sous Linux Foundation, contribué par Google. SDK
officiels : Python, Go, Java, JavaScript, C#/.NET, Rust. Lancement annoncé le
9 avril 2025 avec le soutien de plus de 50 partenaires technology (Atlassian,
Box, Cohere, Intuit, LangChain, MongoDB, PayPal, Salesforce, SAP, ServiceNow,
UKG, Workday…) et des grands cabinets de services. Le site présente A2A comme
« connect[ant] agents built on different platforms (LangGraph, CrewAI, Semantic
Kernel, custom solutions) ».