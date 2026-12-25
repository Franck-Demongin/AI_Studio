# Source : OpenCode Console — Inference API (OpenAI Chat Completions / Go)

> Dépôt : 2026-12-22 (agent, recherche web pour ETUDE-008 — fournisseurs
> d'inférence). **Immuable.**
> Extraction curatée fidèle des pages officielles
> (opencode.ai/docs/console/api/inference, /models, opencode.ai/docs/providers,
> models.opencode.ai/providers/opencode-go et l'extrait JSON
> ``/inference/go/v1/models``) ; les exemples de code complets et les catalogues
> exhaustifs sont omis.

## Sources d'origine

- https://opencode.ai/docs/console/api/inference/
- https://opencode.ai/docs/console/api/models
- https://opencode.ai/docs/providers/
- https://models.opencode.ai/providers/opencode-go/
- https://opencode.ai/inference/go/v1/models

---

## 1. Inference API — familles d'API et endpoints

« Console inference serves OpenAI, Anthropic, and Gemini-compatible APIs from
`https://opencode.ai/inference`. » Chaque modèle texte est servi par **une seule**
famille d'API (liste live : ``https://opencode.ai/inference/v1/models``).

| API | Endpoints |
| --- | --- |
| OpenAI Chat Completions | ``/inference/openai/v1/chat/completions`` |
| OpenAI Responses | ``/inference/openai/v1/responses`` (+ WebSocket ``wss://opencode.ai/inference/openai/v1/responses``) |
| Anthropic Messages | ``/inference/anthropic/v1/messages`` |
| Gemini | ``/inference/google/v1beta/models/<model>:generateContent`` |
| System One (decisions) | ``/inference/systemone/v1/systemone`` |
| OpenAI Decisions | ``/inference/openai/v1/decisions`` |
| OpenAI Embeddings | ``/inference/openai/v1/embeddings`` |
| Transcription / Speech | ``/inference/openai/v1/audio/transcriptions``, ``/audio/speech`` |

- **OpenCode Go** est servi sous ``/inference/go/`` : Chat Completions
  ``https://opencode.ai/inference/go/openai/v1`` (package
  ``@ai-sdk/openai-compatible``), Responses
  ``https://opencode.ai/inference/go/openai/v1/responses``, Messages
  ``https://opencode.ai/inference/go/anthropic/v1``.
- Exemples par famille : Chat Completions = modèles open weights
  (``kimi-k3``, ``glm-5.3``, ``minimax-m3``, modèles gratuits) ; Responses = GPT ;
  Messages = Claude et Qwen (``max_tokens`` requis) ; Gemini via
  ``:generateContent`` / ``:streamGenerateContent``.

## 2. Authentification et accès

- ``Authorization: Bearer <token>`` (clé personnelle ou clé de service créée
  dans la Console). Les modèles payants exigent l'en-tête.
- « Free-tier chat models are only available from within OpenCode; other clients
  receive HTTP `403`, even with an API key. Use paid models or a Go subscription
  from other clients. » (Côté catalogue Go, ``iceman-contributor-free`` et
  ``beam-contributor`` figurent en gratuit avec ``go.monthly_usage: null``,
  ``go.training: true``, ``go.zdr: false``.)

## 3. Coût et usage

- Chaque réponse rapporte ce que la requête a coûté, à côté de l'usage :
  dans ``usage`` (OpenAI/Anthropic) ou ``usageMetadata`` (Gemini) ; en streaming,
  dans l'événement d'usage final (Chat Completions : chunk final avec
  ``stream_options.include_usage`` ; Responses : ``response.completed`` ;
  Messages : ``message_delta`` ; Gemini : dernier chunk).
- Champs d'usage (exemple Chat Completions) : ``prompt_tokens``,
  ``completion_tokens``, ``cost`` (USD débités ; 0 pour les modèles gratuits et
  l'usage Go dans les limites ; avec une clé fournisseur propre = estimation),
  ``opencode.billing_source`` (``free``, ``balance``, ``go``, ``go-plus``,
  ``byok``), ``opencode.list_cost``, ``opencode.estimated``,
  ``opencode.allowance`` (Go uniquement : montant compté vers la limite mensuelle),
  ``opencode.tokens`` (``input`` hors cache, ``output`` raisonnement inclus).
- Erreurs : ``400`` option/format invalide ; ``401`` clé absente/expirée ;
  ``402`` solde insuffisant ; ``403`` accès modèle ou politique de contenu ;
  ``404`` ressource inconnue ; ``410`` modèle déprécié ; ``413`` upload ;
  ``429`` rate limit avec ``Retry-After`` ; ``502``/``503``/``504`` panne ou
  timeout fournisseur.
- Batch API disponible avec réduction.

## 4. Model list API

| Liste | Retour | Clé |
| --- | --- | --- |
| ``/console/api/v1/models`` | tous les fournisseurs/modèles de l'espace de travail (``opencode``, ``opencode-go``, ``console-<slug>``) | requise |
| ``/inference/v1/models`` | OpenCode Models (catalogue public sans clé) | optionnelle |
| ``/inference/go/v1/models`` | modèles Go, même forme | optionnelle |

- Chaque modèle porte la forme OpenAI (``id``, ``object``, ``created``,
  ``owned_by``) + les champs models.dev v2 : ``name``, ``type``
  (``chat``/``embedding``/``image``/``decision``…), ``capabilities``
  (``tools.supported``, ``reasoning`` avec efforts, ``temperature``,
  ``structured_output``), ``limit`` (``context``, ``input``, ``output``),
  ``cost`` (par million de tokens, cache, multiplicateurs), ``modalities``,
  ``api`` (``base_url`` + protocole : ``chat-completions``, ``responses``,
  ``messages``, ``generate-content``…), ``recommended_api``, ``canonical_id``.
- Champs spécifiques Go : ``go.monthly_usage`` (limite mensuelle par plan :
  ``go``, ``go-plus``, ``go-teams``), ``go.training``, ``go.zdr``,
  ``go.limited_regions``, ``go.featured``.

## 5. Catalogue Go — modèles ``chat-completions`` vs autres familles

- Base Chat Completions : ``https://opencode.ai/inference/go/openai/v1`` ;
  compatibilité déclarée pour de nombreux modèles :
  ``api.chat-completions.compatibility.reasoning_field = "reasoning_content"``
  (ex. ``deepseek-v4.1-flash``, ``deepseek-v4-pro``, ``glm-5.3``,
  ``glm-5.3-flash``, ``kimi-k3``, ``kimi-k3.1-pro``, ``mimo-v2.6-flash/pro``,
  ``minimax-m3.1-flash``, ``step-5``, ``longcat-2.5``, ``hy4``).
- D'autres modèles sont servis hors Chat Completions : ``gpt-6-luna`` /
  ``gpt-5.6-luna`` (``recommended_api: responses``), ``claude-haiku-5-5``,
  ``minimax-m3``, ``qwen4-max``, ``qwen3.7-plus`` (``recommended_api:
  messages``), ``gemini-4-argon`` (``generate-content``/``interactions``).
- Exemples de prix (par million de tokens, input/output) : deepseek-v4.1-flash
  0.15/0.60 ; deepseek-v4-pro 0.66/1.98 ; glm-5.3 1.40/4.40 ; glm-5.3-flash
  0.15/0.50 ; kimi-k3 3.00/15.00 ; kimi-k3.1-pro 2.00/10.00 ; gpt-6-luna
  0.10/0.50 ; claude-haiku-5-5 0.10/0.50 ; qwen4-max 1.50/4.50.
- Exemples de capacités : ``temperature`` vrai/faux selon le modèle (faux pour
  claude-haiku-5-5, kimi-k3, kimi-k3.1-pro, minimax-m4) ; efforts de raisonnement
  nommés par modèle (``low``/``medium``/``high``/``xhigh``/``max``, ou
  ``low``/``high``/``max`` pour deepseek-v4.1-flash, glm-5.3) ; ``tools`` supporté
  par tous les modèles chat listés.

## 6. Providers (opencode.ai/docs/providers)

- Catalogue alimenté par models.dev ; OpenCode Go = abonnement optionnel aux
  modèles de code testés par OpenCode.
- Providers personnalisés : package ``@opencode/ai/providers/openai-compatible``
  + ``settings.baseURL`` + modèle ; utilisé pour tout endpoint compatible OpenAI.
- Découverte Ollama (``/api/tags``, ``/api/show``), LM Studio, vLLM ; gateways
  (LiteLLM, Kong, Portkey, Bifrost…).
- Timeouts par défaut côté OpenCode : 5 min pour les en-têtes (10 min pour Gemini
  et DeepSeek), 15 min entre chunks streamés ; surchargeables.
