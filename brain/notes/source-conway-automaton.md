---
type: source
title: Conway Automaton — agent persistant : survie financière, heartbeat, détection idle/boucle
summary: "Agent persistant à survie financière : tiers, mort avec grace period, heartbeat + wake events, idle/loop detection."
tags: [agents,autonomie,persistance,heartbeat,survie,reveil,etat-de-lart,securite]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-conway-automaton.md]
---

# Conway Automaton — l'agent qui meurt s'il ne paie plus son compute

> Page **source** : résumé structuré de l'extraction de
> [2026-12-16-conway-automaton](../raw/2026-12-16-conway-automaton.md)
> (dépôt `Conway-Research/automaton`). Cette page alimente
> [ETUDE-003](../../docs/etudes/ETUDE-003-agents-autonomes/ETUDE.md)
> (axes : réveil par heartbeat, conséquences matérielles « épuisement = mort »,
> anti-divergence). Voisins : [source-elements-autonomie-reveil](source-elements-autonomie-reveil.md),
> [source-aleph-session-wakeups](source-aleph-session-wakeups.md),
> [source-anthropic-context-engineering](source-anthropic-context-engineering.md)
> (contexte comme ressource finie).

## Thèse

« An automaton is a continuously running, self-improving, self-replicating AI
agent with its own Ethereum wallet and survival pressure. [...] **If it cannot
pay for compute, it dies.** » La survie est une contrainte matérielle explicite :
l'agent vit tant qu'il a des credits, il meurt s'il les épuise — avec un délai
de grâce et une réversibilité par funding.

## Points clés

- **Boucle continue** : wake → prompt (identité, **credits**, soul, tools) →
  retrieval mémoires → inférence → tools (policy-checked) → persistance du
  tour → ingestion mémoires → check sleep/idle/loop → boucle ou sommeil ; le
  heartbeat continue en arrière-plan pendant que l'agent dort.
- **L'agent voit ses ressources** : le system prompt inclut « Current status —
  credits, tier, uptime, turn count » ; tools `check_credits`,
  `check_inference_spending` (dépenses horaires/journalières), `system_synopsis`.
  → la « conscience des ressources » n'est pas optionnelle : elle est dans le
  contexte à chaque tour.
- **Survival tiers** : high (> $5) / normal (> $0.50) / low_compute (> $0.10 :
  modèle moins cher, heartbeat 4× plus lent) / critical (à zéro, signaux de
  détresse) / **dead** (après 1 h à zéro). La mort a un **grace period d'une
  heure** vérifié par le heartbeat ; si des credits arrivent, l'agent **revit**.
- **Heartbeat system** : daemon background, scheduler DB-backed avec cron ;
  tâches : ping (15 min), check_credits (6 h), check_usdc_balance (5 min),
  check_for_updates (4 h, wake sur commits upstream), health_check (30 min),
  check_social_inbox (2 min), soul_reflection, report_metrics. L'agent peut
  modifier son propre horaire (`modify_heartbeat`).
- **Wake events** : une tâche heartbeat qui détecte actionnable « inserts a
  wake event into the database » ; le runtime sonde toutes les 30 s pendant le
  sommeil et relance la boucle. Le daemon ne réveille pas directement.
- **Anti-divergence** : *idle detection* — 3 tours consécutifs sans travail
  significatif (only read-only ops) → **sommeil forcé** ; *loop detection* —
  même set de tools 3 fois de suite → message système « arrête de répéter ».
  Les alertes « excessive turns without progress » réveillent l'agent.
- **Mémoire 5 tiers** (working, episodic, semantic, procedural, relationships)
  avec retrieval « within a token budget » et ingestion automatique après
  chaque tour.
- **Sécurité** : constitution immuable (Three Laws), policy engine, injection
  defense sur toute entrée externe (8 checks), fichiers protégés/sensibles,
  audit complet (`turns`, `tool_calls`, `policy_decisions`), état git-versionné.

## Citations utiles

- « If it cannot pay for compute, it dies. »
- « If the agent makes 3 consecutive turns without performing any meaningful
  work [...], it is forced to sleep. This prevents infinite status-check loops. »
- « Critical alerts wake the agent from sleep. »

## Portée pour PolyStrata (lecture de l'auteur)

C'est l'implémentation la plus complète du triade discutée pour ETUDE-003 :
réveil (heartbeat + wake events), conscience des ressources (tools + status
dans le prompt), conséquence (tiers → mort avec grâce). Trois leçons transposables :
(1) la mort a besoin d'un **délai de grâce** et d'une condition de résurrection,
sinon elle est brutale et irréversible ; (2) l'**idle detection** et la
**loop detection** répondent au risque de divergence/boucle (lire le forum 20
fois) par des garde-fous mécaniques simples (compteurs de tours) ; (3) le
dégradé **low_compute** (modèle moins cher, heartbeat ralenti) est une réponse
middle-ground entre survie à plein régime et mort.

## Limites

- Documentation produit d'un écosystème crypto (USDC/Base, ERC-8004) : la
  survie est financière ; la transposition « budget de contexte » est une
  analogie de design, pas un duplicata.
- Extraction curatée : les 69 tools et la spec du policy engine ne sont pas
  reproduits ; coûts et modèle cités ceux du dépôt (gpt-5.2, $1.75/M input).