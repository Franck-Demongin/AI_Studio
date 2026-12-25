---
type: synthesis
title: Personnaliser un chat template dans llama.cpp / llama-server
summary: Override du template GGUF via --chat-template(-file), kwargs par requête, presets par modèle, endpoints d'inspection.
tags: [llama-cpp, llama-server, chat-template, jinja, serveur]
created: 2026-12-14
updated: 2026-12-14
sources: [raw/2026-12-14-llama-server-chat-template.md]
---

# Personnaliser un chat template dans llama-server

Source : [raw/2026-12-14-llama-server-chat-template.md](../raw/2026-12-14-llama-server-chat-template.md)
(README llama.cpp master + discussions #19438/#5582 + code `strata-llama` pin
3cf03257).

## Principe

Par défaut llama-server prend le template dans les métadonnées du GGUF
(`tokenizer.chat_template`) et l'évalue avec le moteur Jinja (`--jinja`, activé
par défaut). Trois niveaux d'override, du plus global au plus fin :

## 1. Override au lancement (tous les modèles)

- `--chat-template NOM` — template **built-in** (`chatml`, `llama3`, `gemma`,
  `deepseek3`, `gpt-oss`, … liste complète dans la source). Utile quand
  l'auto-détection se trompe. Env : `LLAMA_ARG_CHAT_TEMPLATE`.
- `--chat-template-file fichier.jinja` — template Jinja **custom** complet ;
  c'est la voie pour un template réellement modifié. Env :
  `LLAMA_ARG_CHAT_TEMPLATE_FILE`.
- Attention : sans `--jinja` passé **avant**, seuls les built-ins sont acceptés
  ; et ces options s'appliquent à **tous** les modèles du serveur.

## 2. Presets par modèle (router mode)

`--models-preset models.ini` : chaque section peut porter ses propres clés
`jinja`, `chat-template-file`, etc. — c'est le seul moyen d'avoir un template
différent **par modèle** (discussion #19438) :

```ini
version=1
[mon-modele]
model=/chemin/vers.gguf
jinja=true
chat-template-file=/chemin/vers/mon-template.jinja
```

## 3. Paramètres par requête (sans changer le template)

- `chat_template_kwargs` dans le body `/v1/chat/completions` (ex.
  `{"enable_thinking": false}`) — passe des variables au parseur Jinja ; côté
  serveur, `--chat-template-kwargs '{"enable_thinking": false}'` fixe le défaut.
- `reasoning_effort` par requête (exposé au template), `--reasoning-format`
  (`none`/`deepseek`/`deepseek-legacy`) pour le parsing des tags de pensée,
  `--skip-chat-parsing` pour tout renvoyer dans `content`.
- `--override-kv` peut aussi écraser des métadonnées GGUF (types int/float/bool/str).

## Inspection et test

- `GET /props` → `chat_template` (template Jinja en vigueur) et
  `chat_template_caps`.
- `POST /apply-template` → formate une conversation **sans inférence** : le
  moyen le plus rapide de valider un template modifié avant de le passer à
  `--chat-template-file`.

## Niveau bibliothèque (llama.cpp)

`llama_chat_apply_template` n'utilise **pas** de parseur Jinja : uniquement la
liste de templates pré-définis (`src/llama-chat.cpp`, table
`LLM_CHAT_TEMPLATES`). Le moteur Jinja complet vit dans llama-server /
`common/` (et `llama_model_chat_template` pour lire la métadonnée). Vérifié
dans `engine/third_party/strata-llama` (copique du pin amont).

## Liens

- Template du modèle PolyStrata : [qwen4-chat-template](qwen4-chat-template.md).
- Serveur : [serveur-polystrata](serveur-polystrata.md).
