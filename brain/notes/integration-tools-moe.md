---
type: synthesis
title: Intégration des tools dans PolyStrata — espace de conception (pré-PRD)
summary: Espace de conception des tool calls — capacités serveur vérifiées, tout released (PRD-008 à PRD-010).
tags: [tools, function-calling, moe, architecture, backlog]
created: 2026-12-14
updated: 2026-12-15
sources: []
---

# Intégration des tools dans PolyStrata — espace de conception

> État : **PRD-008-tools-support mergé dans `main` (`75d852e`) et released
> `v0.3.0`** ; suite : **PRD-009-tools-polish** (compteur `tools X`, rendu
> couplé à `/verbose`, matrice 4 niveaux) mergé et released `v0.4.0`, puis
> **PRD-010-rename-extra** (renommage sec `/think` → `/extra`, variable interne
> `show_extra`) mergé et released `v0.5.0` (2026-12-15). Initiative sortie du
> vivier `BACKLOG.md`. Cette page cartographie l'espace de conception qui a
> servi de base au PRD ; tout est désormais implémenté côté client.
> **Mise à jour 2026-12-14 : capacités serveur vérifiées
> en réel (test borné port 8080 + lecture du dépôt serveur) — cf. section
> « Faits vérifiés ».**

## Question

Comment le modèle `qwen4-35B-A3B` (MoE, serving llama.cpp-like) peut-il émettre
des **tool calls**, et comment le client `polystrata` doit-il boucler
(exécution → renvoi des résultats → nouvelle inférence) ?

## Faits vérifiés (2026-12-14, C-001 : forme réelle mesurée)

Test borné sur le serveur de dev (port 8080, `max_tokens` 250/120) + lecture
en lecture seule du dépôt serveur (`terminal/serve/`) :

1. **Le serveur accepte `tools` + `tool_choice` sur `/v1/chat/completions`** et
   émet des tool calls **structurés au format OpenAI** dans le SSE :
   `delta.tool_calls` avec `index`/`id`/`type: "function"`/`function.name`,
   `function.arguments` streamés en deltas texte, puis
   `finish_reason: "tool_calls"` (+ usage). Aucun markup XML visible côté
   client : `frontend.py` parse le format XML du template de façon incrémentale
   (« never emitting a partial tag to the client »).
2. **Multi-tour vérifié** : requête avec `assistant.tool_calls` + message
   `role: "tool"` (`tool_call_id`) → réponse finale correcte. Le serveur
   rejoue l'historique tools via le template (`test_chat_tool_results.py`,
   `test_history_tools.py` côté serveur).
3. **Le template Qwen4 documente le format XML** (`<tool_call>…`, cf.
   [qwen4-chat-template](qwen4-chat-template.md)) ; le serveur détecte le
   format via `toolformat.py` (xml/json/dsml/hy4) et le parser suit le template
   — pas de parser à écrire côté client.
4. Capacités serveur annexes repérées : tool calls parallèles
   (`supports_parallel_tool_calls`), support MCP côté serveur (`serve/mcp.py`),
   tests parsers riches (~20 fichiers `test_tool_*`, golden
   `tool_parser_golden.json`).

**Conclusion d'espace** : l'option « prompt protocol (texte balisé) » est
**écartée** — le serving fait déjà le parsing. Le travail client se réduit à :
envoyer `tools` dans le payload, consommer `delta.tool_calls` dans le stream,
exécuter localement, renvoyer `assistant(tool_calls)` + `tool(result)`, boucler.

### En session réelle : mesures des logs moteur (2026-12-14)

Lecture des logs du moteur (`terminal/strata-qwen4-ud-iq4_xs.log`, run du
2026-12-14 06:45, `--max-context 262144 --kv q8_0`) après la session de tests
REPL de validation du PRD-008 (316 requêtes au total, **zéro erreur/warn**) :

1. **Préfixe tools stable et mesuré** : les requêtes avec tools démarrent à
   ~455–465 tokens (schéma `heure_locale`+`calcul` + template), contre
   ~190–240 sans tools. Chaque tour de continuation (résultats d'outils
   renvoyés) réutilise **67–99 %** du préfixe précédent ; dans une session
   REPL, la chaîne monte sans rupture jusqu'à ~1 858 tokens (10 requêtes,
   réutilisation 74–97 %). La règle opérationnelle « même tableau `tools` à
   chaque requête » est validée en mesure, pas seulement en théorie.
2. **Trois sessions REPL** (~25 requêtes) pendant la validation : cycles
   simples, appels multiples, chaînages multi-tours, chemins d'erreur — tous
   servis sans erreur moteur.
3. **Contention VRAM agent ↔ REPL** (seule « incohérence » observée, attendue
   sur serveur partagé) : quand le moteur reçoit de petites requêtes, il rend
   de la VRAM de cache d'attention au cache d'experts (`the attention caches
   gave back 0.75–0.86 GiB that this request and the one before do not
   reach`). Les tours agent à long contexte qui suivent une session REPL
   retrouvent alors **0 % de réutilisation** (3 fois : 64K, 68K, 70K tokens →
   relecture complète de 17–32 s au lieu de ~1–4 s). Entre tours agent
   consécutifs, la réutilisation reste à 91–100 %. Ce n'est pas un bug client :
   le serveur arbitre la VRAM entre cache d'experts (MoE) et cache d'attention
   (préfixes).
4. **Artefact `max_tokens` bas** : un tour dont le budget est épuisé **pendant
   le raisonnement** (raisonnement seul, aucun contenu) se solde côté client
   par « Le serveur n'a renvoyé aucun token » — le log moteur montre une
   requête normale (tokens générés). Recommandation : `max_tokens` ≥ 400–500
   pour les requêtes multi-tours. Piste d'amélioration du message (hors PRD).

## Sous-problèmes identifiés

1. **Capacités du modèle/serving** : ✅ **vérifié** (cf. Faits vérifiés) —
   tool calling natif de bout en bout, format OpenAI structuré côté client.
2. **Schéma d'envoi** : ✅ **tranché et implémenté** (PRD-008) — tools dans le
   champ `tools` de **chaque** requête (payload OpenAI via
   `chat_base.ChatSession.tools`, jamais injectés dans le prompt système par
   le client — c'est le template serveur qui les rend dans le tour system,
   d'où le cache de préfixe mesuré ci-dessous).
3. **Schéma de retour** : ✅ **vérifié et implémenté** — SSE porte
   `delta.tool_calls` structurés (OpenAI), `finish_reason: "tool_calls"` ;
   consommés par `core/client.py` (`ToolCallAccumulator`, événements
   `StreamEvent("tool_call")`, attributs additifs `last_finish_reason` /
   `last_tool_calls`).
4. **Boucle côté client** : ✅ **implémentée** (PRD-008) — exécution locale
   dans `core/tools.py` (`ToolRegistry`, timeout thread daemon, validateur
   JSON stdlib, erreurs traduites en résultat), boucle bornée (plafond 8
   itérations, timeout 10 s), historique reconstruit avec `ChatMessage` étendu
   de façon additive (`tool_calls`/`tool_call_id`, fenêtrage gardé contre les
   messages `tool` orphelins), persistance des tours tools (`core/sessions`).
5. **Interface REPL** : ✅ **implémentée puis polish** (PRD-008 TICKET-05,
   PRD-009) — compteur `tools X` dans les stats, rendu couplé à `/verbose`,
   matrice 4 niveaux bornée par le toggle d'affichage ; persistance dans les
   sessions (`core.sessions`). Depuis PRD-010 (`v0.5.0`, 2026-12-15) le
   toggle s'appelle **`/extra`** (ex `/think`, renommage sec sans alias ;
   variable interne `show_extra`) — il pilote raisonnement **et** tools ; le
   niveau de raisonnement du modèle reste réglé séparément par
   `/set thinking`.

## Options grossières (à affiner en PRD)

| Option | Avantage | Risque | Statut |
| --- | --- | --- | --- |
| Prompt protocol (texte balisé) | zéro changement serving | fragile, tokens, parsing | **écartée** (parsing déjà fait serveur) |
| Function calling natif OpenAI | standard, robuste | dépend du serving/modèle | **vérifié fonctionnel** |
| Hybride (natif si dispo, sinon protocol) | robuste + repli | complexité de deux chemins | écartée (pas de repli nécessaire) |

## Ouvertures

- ~~Vérifier le dépôt serveur~~ : ✅ fait (Faits vérifiés ci-dessus).
- ~~Décider si les tools sont un PRD produit~~ : ✅ tranché — PRD-008 produit
  (client d'abord), lancé le 2026-12-14 (`docs/prds/PRD-008-tools-support/`).
- ~~La façade `chat.py` (ré-export pur) sera touchée~~ : ✅ arbitrage rendu
  superflu — PRD-007 a déjà extrait les briques dans `core/` ; PRD-008 a
  étendu `chat_base.py` de façon additive sans toucher la façade.
- Nouveau (repéré le 2026-12-14) : le serveur expose aussi MCP
  (`serve/mcp.py`) — hors périmètre client probable, à noter.
- Nouveau (2026-12-15) : accès web de l'agent via Tavily (`web_search` +
  `web_fetch`) — analyse : [integration-web-tools-tavily](integration-web-tools-tavily.md)
  (fournisseur : [tavily-api](tavily-api.md)).
- Nouveau (2026-12-15) : outils filesystem de l'agent — étude d'espace
  objectifs/moyens/risques : [integration-fichiers-polystrata](integration-fichiers-polystrata.md)
  (mécanismes : [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md)).

## Historique

- 2026-12-14 — création (ETUDE-001, requête de test du second cerveau).
- 2026-12-14 — mise à jour : capacités serveur vérifiées en réel (test borné +
  lecture dépôt serveur) ; sous-problèmes 1 et 3 tranchés ; options d'espace
  actualisées (prompt protocol écarté).
- 2026-12-14 — lancement : **PRD-008-tools-support** rédigé (brouillon, 5
  tickets séquentiels, 5 points ouverts) ; entrée du vivier retirée.
- 2026-12-14 — PRD-008 **validé puis complété** (5/5 tickets, session de tests
  REPL utilisateur) ; mesures des logs moteur en session réelle (sous-section
  « En session réelle ») ; état de la page actualisé.
- 2026-12-15 — mise à jour « collée à la réalité » post-releases : PRD-008
  mergé (`75d852e`) + released `v0.3.0` ; PRD-009-tools-polish mergé +
  released `v0.4.0` ; PRD-010-rename-extra mergé + released `v0.5.0`
  (`/think` → `/extra`, `show_extra`). Sous-problèmes 2, 4, 5 marqués
  implémentés ; ouverture façade résolue.
- 2026-12-15 — ouverture ajoutée : accès web Tavily (analyse
  [integration-web-tools-tavily](integration-web-tools-tavily.md)).
- 2026-12-15 — ouverture ajoutée : outils filesystem (étude
  [integration-fichiers-polystrata](integration-fichiers-polystrata.md),
  étude en absence, pré-PRD).
