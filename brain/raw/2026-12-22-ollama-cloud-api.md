# Source : Ollama Cloud — API OpenAI-compatible, offre cloud et tarifs

> Dépôt : 2026-12-22 (agent, recherche web pour ETUDE-008 — fournisseurs
> d'inférence). **Immuable.**
> Extraction curatée fidèle des pages officielles (docs.ollama.com et
> ollama.com/pricing) ; les exemples de code complets (Python/JS/curl, images
> base64) sont omis — seuls endpoints, champs, limites, plans et tarifs sont
> archivés.

## Sources d'origine

- https://docs.ollama.com/api/openai-compatibility
- https://docs.ollama.com/cloud
- https://ollama.com/pricing

---

## 1. Accès cloud direct (OpenAI compatibility)

- Client OpenAI pointé sur ``base_url = "https://ollama.com/v1"``, clé API dans
  ``OLLAMA_API_KEY`` ; aucune installation d'Ollama requise.
- « Direct cloud requests use the identifiers from `https://ollama.com/api/tags`
  and do not require a pull. »
- Le même client supporte les requêtes **Responses** sans état
  (``/v1/responses``) ; « The cloud API does not support stateful Responses or
  custom/freeform tool-call replay. »
- Usage d'un serveur local (``http://localhost:11434/v1/``, clé ignorée) : pour
  utiliser les modèles cloud via le serveur local, se connecter à Ollama
  (« Through a signed-in local server, select a cloud model such as
  `gemma4:cloud` »).

## 2. ``/v1/chat/completions`` — fonctionnalités et champs supportés

### Fonctionnalités supportées

Chat completions, streaming, JSON mode, « reproducible outputs », vision,
**tools**, « Reasoning/thinking control (for thinking models) », logprobs.

### Champs de requête supportés

- ``model``, ``messages`` (texte, image via URL ou base64, contenu multi-parts)
- ``frequency_penalty``, ``presence_penalty``, ``response_format``, ``stop``,
  ``temperature``, ``top_p``, ``logit_bias``, ``user``, ``n``
- **``seed``** (« reproducible outputs »)
- **``stream``** et ``stream_options`` (``include_usage``)
- ``max_tokens`` et ``max_completion_tokens`` (« a positive value takes
  precedence over `max_tokens` and both limit total generated tokens,
  including reasoning tokens »)
- **``tools``**, ``tool_choice``
- **``reasoning_effort``** (noms définis par le modèle + alias de compatibilité)
  et ``reasoning.effort`` : « Use `/api/show` to discover each model's supported
  values and default. » Sans métadonnées : ``minimal`` → ``low``,
  ``xhigh``/``ultra`` → ``max``. Cas particulier GPT-OSS : ``minimal`` → ``low``,
  ``xhigh``/``ultra`` → ``high``, ``none`` → ``low`` (GPT-OSS ne peut pas
  désactiver le raisonnement).

### Autres endpoints

- ``/v1/completions`` (prompt texte uniquement), ``/v1/embeddings``,
  ``/v1/audio/speech``, ``/v1/audio/transcriptions``, ``/v1/audio/translations``.
- ``/v1/models`` et ``/v1/models/{model}`` : ``created`` = dernière
  modification ; ``owned_by`` = nom d'utilisateur Ollama (défaut ``library``).
- **Responses** ``POST /v1/responses`` (saveur sans état uniquement : pas de
  ``previous_response_id`` ni ``conversation``) : streaming, tools (function
  calling), reasoning summaries ; champs ``model``, ``input``, ``instructions``,
  ``tools``, ``stream``, ``temperature``, ``top_p``, ``max_output_tokens``,
  ``reasoning`` (``effort``, ``think`` booléen/chaîne en extension Ollama),
  ``truncation`` (``auto``/``disabled``, défaut ``disabled``).

## 3. Offre cloud (docs.ollama.com/cloud)

- Exécuter de plus grands modèles dans le cloud d'Ollama sans GPU puissant.
- « Supported capabilities vary by model. Cloud models currently do not support
  structured outputs. »
- Deux voies d'accès : se connecter (app/CLI/API locale) **sans** créer de clé
  API, ou appeler l'API hébergée directement (``https://ollama.com/api``) avec
  une clé API. Les deux exigent un compte Ollama.
- Les modèles cloud peuvent être dépréciés (cycle de vie des modèles cloud).
- Traitement des données : les prompts/réponses sont traités pour répondre aux
  requêtes ; « We do not use them to train models. »

## 4. Tarifs et concurrence (ollama.com/pricing)

- **Pay as you go** : paiement au token pour chaque modèle cloud ; pas
  d'engagement ; modèles locaux illimités ; **3 requêtes concurrentes** ; pas de
  frais de service.
- **Pro** : 16,67 $/mois en annuel (20 $/mois), 60 $ de crédits d'usage/mois,
  accès aux modèles pro plus grands ; **3 requêtes concurrentes**.
- **Max** : 100 $/mois, 300 $ de crédits/mois, accès anticipé aux nouveaux
  modèles ; **10 requêtes concurrentes**.
- **Team** : 500 $/mois, usage partagé, 1 000 $ de crédits/mois ; Enterprise :
  custom.
- Au-delà de la limite de concurrence du plan : « Requests beyond your plan
  concurrency limit are queued and processed as soon as a slot is available.
  Queued requests are held up to a fixed limit - if the queue is full, the
  request will be rejected. »
- Tarification par million de tokens (input / cached input / output), extraits :
  beam 0.125 / 0.015 / 0.40 ; deepseek-v4.1-flash 0.30 / 0.006 / 1.20 (off-peak
  0.15 / 0.003 / 0.60) ; deepseek-v4-pro 1.32 / 0.044 / 3.96 ; gemma4 0.14 / 0.05
  / 0.40 ; glm-5.3-flash 0.15 / 0.03 / 0.50 ; gpt-oss:120b 0.15 / 0.014 / 0.60 ;
  gpt-oss:20b 0.07 / 0.035 / 0.30 ; kimi-k3.1-pro 2.00 / 0.20 / 10.00 ;
  kimi-k3 3.00 / 0.30 / 15.00 ; mistral-large-4 0.70 / 0.07 / 2.10 ;
  nemotron-3-super 0.015 / 0.015 / 0.60.
- « Off-peak pricing apply outside 12:00 and 18:00 UTC on weekdays and all day on
  weekends. »
- L'usage est mesuré en tokens aux tarifs de chaque modèle ; les crédits des
  plans sont consommés en premier, puis le solde acheté.
- Hébergement principalement aux États-Unis, routage possible vers l'Europe ;
  « Prompt or response data is never logged or trained on. » Partenaires NCP
  (NVIDIA Cloud Providers) soumis à no-logging / no-training / zéro rétention.
