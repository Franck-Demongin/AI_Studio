# Extraction curatée — Anthropic « Effective context engineering for AI agents »

> **Extraction curatée fidèle** — source :
> https://www.anthropic.com/research/effective-context-engineering-for-ai-agents
> (publié le 29 sept. 2025, Applied AI team). Déposée le 2026-12-16 dans le
> cadre de ETUDE-003 (contexte comme ressource finie, fondement de la
> « conscience des ressources » et de l'épuisement). Citations verbatim.

## Thèse

« Context engineering refers to the set of strategies for curating and
maintaining the optimal set of tokens (information) during LLM inference. »
Et la définition d'agent retenue : « LLMs autonomously using tools in a loop. »
« An agent running in a loop generates more and more data that could be
relevant for the next turn of inference, and this information must be cyclically
refined. Context engineering is the art and science of curating what will go
into the limited context window from that constantly evolving universe of
possible information. »

## Pourquoi le contexte est une ressource finie

- **Context rot** : « as the number of tokens in the context window increases,
  the model's ability to accurately recall information from that context
  decreases [...] this characteristic emerges across all models. »
- « Context, therefore, must be treated as a **finite resource with diminishing
  marginal returns**. Like humans, who have limited working memory capacity,
  LLMs have an **"attention budget"** that they draw on when parsing large
  volumes of context. Every new token introduced depletes this budget. »
- Cause architecturale : attentions n² paires pour n tokens ; les fenêtres
  longues étirent cette capacité ; « a performance gradient rather than a hard
  cliff ».
- Principe directeur : « finding the **smallest possible set of high-signal
  tokens** that maximize the likelihood of some desired outcome. »

## Composants (extrait)

System prompts : « right altitude » (ni logique if-else brittle, ni guidance
 vague) ; minimal mais suffisant. Tools : auto-contenus, robustes, sans chevauchement
ambigu — « bloated tool sets » = mode d'échec courant. Few-shot : exemples
canoniques diversifiés, pas une liste d'edge cases.

## Retrieval « just in time » et divulgation progressive

Plutôt que tout charger d'avance : « agents [...] maintain **lightweight
identifiers** (file paths, stored queries, web links, etc.) and use these
references to dynamically load data into context at runtime using tools » ;
« Agents can assemble understanding layer by layer, maintaining only what's
necessary in working memory and leveraging **note-taking strategies** for
additional persistence. This **self-managed context window** keeps the agent
focused. » Trade-off : l'exploration runtime est plus lente ; sans guide,
« an agent can waste context by misusing tools, chasing dead-ends ».

## Long-horizon : trois techniques

1. **Compaction** — « taking a conversation nearing the context window limit,
   summarizing its contents, and reinitiating a new context window with the
   summary » ; Claude Code : résumer l'historique en préservant « architectural
   decisions, unresolved bugs, and implementation details while discarding
   redundant tool outputs », puis continuer avec le résumé + les 5 fichiers
   récemment accédés. « The art of compaction lies in the selection of what to
   keep versus what to discard » ; la forme la plus légère : **tool result
   clearing**.
2. **Structured note-taking (agentic memory)** — l'agent écrit des notes hors
   contexte (NOTES.md, to-do lists) et les relit ; exemple Claude Pokémon
   (tallis sur des milliers d'étapes, maps, notes stratégiques) ; « After
   context resets, the agent reads its own notes and continues multi-hour
   training sequences. »
3. **Sub-agent architectures** — des sous-agents spécialisés avec fenêtres
   propres explorent (dizaines de milliers de tokens) et « return[ent] only a
   condensed, distilled summary of its work (often 1,000-2,000 tokens) ».

Choix selon la tâche : compaction = flux conversationnel ; note-taking =
développement itératif à jalons ; multi-agents = recherche/analyse parallèle.

## Conclusion

« [T]he challenge isn't just crafting the perfect prompt—it's thoughtfully
curating what information enters the model's limited attention budget at each
step. [...] treating context as a precious, finite resource will remain central
to building reliable, effective agents. »