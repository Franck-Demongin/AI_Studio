---
type: source
title: Aleph « Session Wakeups » — réveil de session typé (8 triggers) et borné (caps)
summary: "Réveil de session typé et borné : 8 triggers (dont adaptive), caps itérations/timeout/token_budget ; état persistant."
tags: [agents,reveil,wakeup,scheduling,triggers,bornage,etat-de-lart]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-aleph-session-wakeups.md]
---

# Aleph Session Wakeups — le réveil comme capability bornée

> Page **source** : résumé structuré de l'extraction de
> [2026-12-16-aleph-session-wakeups](../raw/2026-12-16-aleph-session-wakeups.md)
> (docs Aleph, état 2026-12-03+). Cette page alimente
> [ETUDE-003](../../docs/etudes/ETUDE-003-agents-autonomes/ETUDE.md)
> (axe réveil + bornage du réveil). Voisins :
> [source-elements-autonomie-reveil](source-elements-autonomie-reveil.md),
> [source-openworker-selfwake](source-openworker-selfwake.md),
> [source-conway-automaton](source-conway-automaton.md).

## Thèse

« A session wakeup is a persistent instruction to continue one objective inside
one conversation: wake this session later, re-run this prompt, and let the
model decide when it is done. » C'est « a first-class capability, not a cron
job » : il réveille **la conversation qui l'a créé** (contexte, tool results,
permissions hérités), est scopé au créateur, et son état survit aux restarts
(SQLite, pas la mémoire du process).

## Points clés

- **8 triggers typés** (`LoopTrigger`) : `fixed` (intervalle), **`adaptive`**
  (« the model chooses the pace: the wakeup turn sets the next delay with
  `next_wake` » — fallback 10 min), `calendar` (cron), `event` (source
  souscrite), `clock_and_task`, `process` (inactivité/terminaison d'un process
  géré), `workflow`, `batch` (1–32 items, 8 en vol).
- **Caps de sécurité** — « part of the operation, not a suggestion » :
  `max_iterations`, `timeout_minutes`, et `token_budget` (« a soft budget; a
  wakeup whose usage cannot be verified stays paused until its creator confirms
  the budget »). Cap d'itérations par défaut : 500.
- **Actions** : `start/stop/status/update/list/pause/resume/stop_all` ;
  intervalles en forme humaine (`30s`, `5m`, `2h`), < 1 s rejeté.
- **Coalescence** : « A busy session coalesces matching signals into a single
  pending wake, while a queued human message still enters through the ordinary
  queue. » — les signaux correspondants fusionnent en un seul wake en attente.
- **Scan proportionnel** : une ligne n'est scannée que si elle peut encore
  compter (index partiel) — le coût du tick dépend des wakeups **vivants**, pas
  de l'historique.
- **Comptabilité** : chaque wake admissible est facturé une fois (tokens
  vérifiés) ; un wake non prouvable est marqué `interrupted` ; les
  notifications de tâche revalident le bail de la source (`source_withdrawn`).

## Citations utiles

- « Wake this session later, re-run this prompt, and let the model decide when
  it is done. »
- « If you want "keep doing X in this conversation", use a wakeup. If you want
  "run this prompt on a schedule, conversation irrelevant", use Cron. »

## Portée pour PolyStrata (lecture de l'auteur)

Apporte au débat timer-vs-événement de ETUDE-003 deux pièces :
(1) le trigger **`adaptive`** — le modèle fixe lui-même son prochain délai —
qui transcende l'opposition timer/event : ni sonde externe ni périodicité
aveugle, mais l'agent qui dose son propre réveil (proche du `sleep_for`
d'[openworker](source-openworker-selfwake.md)) ; (2) le **token_budget comme
cap** avec suspension tant que l'usage n'est pas vérifiable — un modèle de
bornage où la ressource (tokens) borne le réveil lui-même, cohérent avec
l'idée « épuisement = mort » mais en version douce (pause + confirmation du
créateur plutôt que mort). La coalescence des signaux répond au risque de
réveil redondant en multi-agents.

## Limites

- Spécifique à l'architecture Aleph (Gateway, capability dans le Core) : la
  notion de « session » y est centrale — un réveil « needs an existing session
  that the caller owns [...] creation does not create the conversation ».
- Les caps sont des *soft* budgets (pause + confirmation), pas des mécanismes
  d'arrêt dur.