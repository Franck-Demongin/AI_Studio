---
type: entity
title: Chat template Qwen4-35B-A3B — structure et sémantique
summary: Template Jinja embarqué dans le GGUF : im_start/im_end, think/reasoning, tools XML, efforts de raisonnement.
tags: [qwen4, chat-template, jinja, serveur, thinking]
created: 2026-12-14
updated: 2026-12-14
sources: [raw/2026-12-14-qwen4-chat-template-gguf.md]
---

# Chat template Qwen4-35B-A3B

Source intégrale : [raw/2026-12-14-qwen4-chat-template-gguf.md](../raw/2026-12-14-qwen4-chat-template-gguf.md)
(extraction des métadonnées GGUF `tokenizer.chat_template`, 11 373 caractères,
shard 1 de `qwen4-UD-IQ4_XS` ; le template est identique quelle que soit la
quantization).

## Structure générale

- Délimiteurs style ChatML/Qwen : `<|im_start|>{role}\n…<|im_end|>\n`, rôles
  `system` (absorbe `developer`), `user`, `assistant`, `tool`.
- Contenu multimodal : parties `text`/`image`/`video`/`audio` rendues avec les
  placeholders `<|vision_start|><|image_pad|><|vision_end|>`, etc.
- Assistant : `<think>{reasoning}</think>{content}` puis éventuellement des
  `tool_calls` au format XML `<tool_call><function=name><parameter=k>v</parameter></function></tool_call>`.
- Outils : bloc `# Tools` injecté dans le message système, signatures en JSON
  dans `<tools>`, format d'appel décrit en XML (pas de JSON Schema natif).

## Pensée / thinking

- Variables de rendu : `enable_thinking` (bool), `reasoning_effort` ∈
  {`xhigh`, `high`, `low`, `off`}, `preserve_thinking` (bool, défaut `true`).
- Défaut : effort `high`. Le system prompt commence par
  `Reasoning effort is set to {effort}.`.
- `preserve_thinking=false` : le reasoning des tours assistant antérieurs au
  dernier message user est effacé au rendu.
- Prompt de génération : `<|im_start|>assistant\n<think>`, suivi de
  `</think>` immédiatement si effort `off`.

## Limites déclarées (commentaire d'en-tête du template)

- Réordonnancement des tool-results limité aux runs text-only avec
  `tool_call_id` explicite ; les runs média gardent l'ordre d'entrée.
- `tool_calls[].function.arguments` lu uniquement comme dict.
- Pas d'anti-injection : le template ne peut pas produire de tokens de
  contrôle ; pour les ids exacts utiliser le tokenizer Qwen4 avec
  `apply_chat_template(tokenize=True)`.

## Liens

- Personnalisation du template côté llama-server : [llama-server-chat-template](llama-server-chat-template.md).
- [serveur-polystrata](serveur-polystrata.md) — API et comportement d'inférence.
- [integration-tools-moe](integration-tools-moe.md) — questions d'intégration
  des tools (le template supporte nativement les tool calls).
