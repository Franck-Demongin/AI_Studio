---
date: 2026-12-14
origin: web (extrait)
sources:
  - https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
  - https://github.com/ggml-org/llama.cpp/discussions/19438
  - https://github.com/ggml-org/llama.cpp/discussions/5582
note: extraction ciblée des sections « chat template » du README llama-server
  (master, consulté 2026-12-14) + deux discussions GitHub ; code local vérifié
  dans engine/third_party/strata-llama (pin 3cf03257) include/llama.h.
---

# llama-server — personnalisation du chat template (extrait)

## Options llama-server (README master, 2026-12-14)

| Argument | Explication |
| --- | --- |
| `--jinja, --no-jinja` | whether to use jinja template engine for chat (default: enabled) (env: LLAMA_ARG_JINJA) |
| `--chat-template JINJA_TEMPLATE` | set custom jinja chat template (default: template taken from model's metadata); if suffix/prefix are specified, template will be disabled; only commonly used templates are accepted (unless --jinja is set before this flag): list of built-in templates: bailing, bailing-think, bailing2, chatglm3, chatglm4, chatml, command-r, deepseek, deepseek-ocr, deepseek2, deepseek3, exaone-moe, exaone3, exaone4, falcon3, gemma, gigachat, glmedge, gpt-oss, granite, granite-4.0, granite-4.1, grok-2, hunyuan-dense, hunyuan-moe, hunyuan-vl, kimi-k2, llama2, llama2-sys, llama2-sys-bos, llama2-sys-strip, llama3, llama4, megrez, minicpm, mistral-v1, mistral-v3, mistral-v3-tekken, mistral-v7, mistral-v7-tekken, monarch, openchat, orion, pangu-embedded, phi3, phi4, rwkv-world, seed_oss, smolvlm, solar-open, vicuna, vicuna-orca, yandex, zephyr (env: LLAMA_ARG_CHAT_TEMPLATE) |
| `--chat-template-file JINJA_TEMPLATE_FILE` | set custom jinja chat template file (default: template taken from model's metadata) ; même liste de built-ins (env: LLAMA_ARG_CHAT_TEMPLATE_FILE) |
| `--chat-template-kwargs STRING` | sets additional params for the json template parser, must be a valid json object string, e.g. '{"key1":"value1","key2":"value2"}' (env: LLAMA_ARG_CHAT_TEMPLATE_KWARGS) |
| `--reasoning-format FORMAT` | none: leaves thoughts unparsed in message.content; deepseek: puts thoughts in message.reasoning_content; deepseek-legacy: keeps tags in content while also populating reasoning_content (default: auto) (env: LLAMA_ARG_THINK) |
| `--reasoning-effort LEVEL` | 'default' to keep the template default, or a level such as 'minimal', 'low', 'medium', 'high', 'xhigh' or 'max' (env: LLAMA_ARG_REASONING_EFFORT) |
| `--skip-chat-parsing, --no-skip-chat-parsing` | force a pure content parser, even if a Jinja template is specified; model will output everything in the content section, including any reasoning and/or tool calls (default: disabled) |
| `--override-kv KEY=TYPE:VALUE,...` | advanced option to override model metadata by key; types: int, float, bool, str (env: LLAMA_ARG_OVERRIDE_KV) |

## /v1/chat/completions (extrait README)

- `chat_template_kwargs`: Allows sending additional parameters to the json
  templating system. For example: `{"enable_thinking": false}`
- `reasoning_effort`: If `none`, reasoning/thinking is disabled. Otherwise, the
  value is made available to the jinja template.
- Tool call support: OpenAI-style function calling is supported with the
  `--jinja` flag (and may require a `--chat-template-file` override to get the
  right tool-use compatible Jinja template; worst case, `--chat-template chatml`
  may also work).

## Endpoints d'inspection

- `GET /props` : renvoie `chat_template` (« the model's original Jinja2 prompt
  template ») et `chat_template_caps` (capabilities, dont
  `reasoning_effort_levels`).
- `POST /apply-template` : « Apply chat template to a conversation » — formate
  les messages sans inférence, renvoie `prompt`.

## Router mode — preset par modèle (README + discussion #19438)

`--models-preset` (INI) permet un template **par modèle** ; sinon
`--chat-template-file` s'applique à tous les modèles :

```ini
version=1

[*]
parallel=1

[glm-4.5-air]
model=/home/prawn/ggufs/GLM-4.5-Air.i1-Q5_K_M.gguf
jinja=true
chat-template-file=/home/prawn/ggufs/glm-4.5-air-disable-thinking.jinja
```

(citation : discussion ggml-org/llama.cpp #19438, réponse de
jerkstorecaller, 2026-02-08)

## Niveau bibliothèque (vérifié localement, strata-llama pin 3cf03257)

`include/llama.h` :

- `llama_model_chat_template(const struct llama_model * model, const char * name)`
  — récupère le template du modèle (ou un nommé).
- `llama_chat_apply_template` — « NOTE: This function does not use a jinja
  parser. It only support a pre-defined list of templates. See more:
  https://github.com/ggml-org/llama.cpp/wiki/Templates-supported-by-llama_chat_apply_template »

`src/llama-chat.cpp` : table `LLM_CHAT_TEMPLATES` (built-ins),
`llm_chat_detect_template` (auto-détection depuis la métadonnée, avec
heuristiques type Mistral cookbook).

## Discussion #5582 (extrait)

« By default, llama_chat_apply_template() uses the template from a models
metadata, `tokenizer.chat_template`. » — l'override `--chat-template <nom>`
sert notamment quand l'auto-détection se trompe (ex. cogito-v2 deepseek détecté
comme chatml → forcer `--chat-template deepseek3`).
