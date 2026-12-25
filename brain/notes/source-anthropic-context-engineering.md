---
type: source
title: Anthropic — « Effective context engineering for AI agents » : contexte = ressource finie
summary: "Contexte = ressource finie : context rot, attention budget, compaction, note-taking, sub-agents pour l'horizon long."
tags: [contexte,context-engineering,compaction,memoire,budget-tokens,etat-de-lart]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-anthropic-context-engineering.md]
---

# Anthropic — le contexte comme ressource finie (attention budget)

> Page **source** : résumé structuré de l'extraction de
> [2026-12-16-anthropic-context-engineering](../raw/2026-12-16-anthropic-context-engineering.md)
> (Anthropic, 29 sept. 2025). Cette page alimente
> [ETUDE-003](../../docs/etudes/ETUDE-003-agents-autonomes/ETUDE.md)
> (fondement de la « conscience des ressources » et de l'épuisement). Voisins :
> [source-elements-autonomie-reveil](source-elements-autonomie-reveil.md)
> (reconstruction de contexte), [source-conway-automaton](source-conway-automaton.md)
> (mémoire 5 tiers, budget de retrieval),
> [source-survey-agentic-ai-frameworks](source-survey-agentic-ai-frameworks.md)
> (gradient mémoire court/long terme).

## Thèse

Le context engineering = « curating and maintaining the optimal set of tokens
(information) during LLM inference » ; un agent = « LLMs autonomously using
tools in a loop ». « An agent running in a loop generates more and more data
[...] this information must be cyclically refined. »

## Points clés

- **Context rot** : « as the number of tokens in the context window increases,
  the model's ability to accurately recall information from that context
  decreases [...] this characteristic emerges across all models. » Le contexte
  est « a finite resource with diminishing marginal returns » ; les LLM ont un
  **« attention budget »** que chaque token épuise. Cause architecturale :
  n² relations paires pour n tokens — « a performance gradient rather than a
  hard cliff ».
- **Principe directeur** : « the smallest possible set of high-signal tokens
  that maximize the likelihood of some desired outcome. » System prompts à la
  « right altitude », tools minimaux et non ambigus, exemples canoniques
  (pas de listes d'edge cases).
- **Retrieval just-in-time** : maintenir des **identifiants légers** (paths,
  requêtes, liens) et charger dynamiquement via tools ; **divulgation
  progressive** — « Agents can assemble understanding layer by layer,
  maintaining only what's necessary in working memory and leveraging
  note-taking strategies. » Self-managed context window. Trade-off :
  exploration plus lente, gaspillage possible sans guide.
- **Long-horizon, trois techniques** :
  1. **Compaction** — summariser et réinitialiser la fenêtre en préservant
     « architectural decisions, unresolved bugs, and implementation details »
     et en écartant les tool outputs redondants (Claude Code : résumé + 5
     fichiers récemment accédés) ; la compaction la plus légère : **tool
     result clearing**. « The art of compaction lies in the selection of what
     to keep versus what to discard. »
  2. **Structured note-taking (agentic memory)** — notes hors contexte
     (NOTES.md) relues après reset ; exemple Claude Pokémon (tallis sur des
     milliers d'étapes).
  3. **Sub-agents** — fenêtres propres, exploration lourde, « return[ent] only
     a condensed, distilled summary [...] (often 1,000-2,000 tokens) ».
- « [T]he challenge isn't just crafting the perfect prompt—it's thoughtfully
  curating what information enters the model's limited attention budget at
  each step. »

## Portée pour PolyStrata (lecture de l'auteur)

Fournit la **fondation physique** de la brique « épuisement = mort » de
ETUDE-003 : si le contexte est une ressource à rendement décroissant
(context rot), alors un agent borné par son stock de contexte n'est pas puni
arbitrairement — il est limité par la dégradation démontrée de ses capacités.
Deux conséquences de design : (1) la « conscience des ressources » d'un agent
doit inclure non seulement les tokens restants mais la **qualité** attendue du
contexte (au-delà d'un certain seuil, plus de contexte dégrade) ; (2) la mort
par épuisement peut être adoucie par les mêmes techniques que l'article
recense — compaction (avec tool result clearing d'abord), note-taking hors
contexte — avant que la mort ne devienne l'unique sortie. Rapprochement avec
le rapport METR (agents à budget épuisé, « please honor commit ») : là,
l'épuisement était social ; ici, il est physique.

## Limites

- Article d'engineering (pas de peer-review) ; exemples produits (Claude Code,
  mémoire beta) liés à l'écosystème Anthropic du moment.
- Extraction curatée : les sections détaillées sur les composants (tools,
  few-shot) sont résumées, pas reproduites.