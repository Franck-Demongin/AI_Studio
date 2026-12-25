# Extraction curatée — Aleph « Session Wakeups » : réveil de session typé et borné

> **Extraction curatée fidèle** — source : https://docs.heyaleph.com/concepts/session-wakeups
> (docs du projet Aleph, état « 2026-12-03+ »). Déposée le 2026-12-16 dans le
> cadre de ETUDE-003 (mécanismes de réveil et bornage). Citations verbatim.

## Thèse

« A session wakeup is a persistent instruction to continue one objective inside
one conversation: wake this session later, re-run this prompt, and let the
model decide when it is done. » — « A session wakeup is a durable,
capability-scoped wakeup that continues one conversation on a schedule or on an
event [...] **It wakes the conversation that created it**, inherits that
creator's verified permissions, and keeps its own state in Core. [...] a
first-class capability, not a cron job. »

Trois distinctions qui comptent vs un background job :
1. « It reuses the conversation. The wake continues the session it was created
   in, so the model keeps the context, the tool results and the running
   permissions it already had. »
2. « It is scoped to the creator » (mutations exigent la propriété de session ;
   un opérateur peut lire/stopper dans son scope, pas réécrire silencieusement).
3. « Its state survives a restart. Instances, deadlines and pending wakes live
   in a SQLite database, not in the memory of the process that created them. »

## Trois points d'entrée de scheduling (non inter-changeables)

| Entry point | Contexte d'exécution |
|---|---|
| `/loop`, tool `loop`, Scheduled Jobs → Session wakeups | réveille la conversation d'origine avec permissions vérifiées + contexte |
| `/cron manage`, CLI `cron`, Gateway jobs | job indépendant (session stable ou session par run) |
| OS cron | lance la commande au niveau OS |

« If you want "keep doing X in this conversation", use a wakeup. If you want
"run this prompt on a schedule, conversation irrelevant", use Cron. »

## Triggers (8 types, `LoopTrigger`)

| Trigger | Quand |
|---|---|
| `fixed` | l'intervalle est écoulé (`interval_ms`) |
| `adaptive` | **le modèle choisit le rythme** : le tour de wakeup fixe le prochain délai avec `next_wake` ; fallback 10 minutes |
| `calendar` | expression cron dans le fuseau configuré |
| `event` | une source d'événements souscrite rapporte un settlement |
| `clock_and_task` | le trigger horloge ET les issues de tâche choisies sont satisfaites |
| `process` | un processus géré est inactif depuis `idle_ms`, ou rapporte un statut terminal |
| `workflow` | un run d'équipe / définition de workflow / liste ordonnée de stages se settle |
| `batch` | un ensemble de 1–32 items indépendants se settle (max 8 en vol) |

## Bornes de sécurité (caps — « part of the operation, not a suggestion »)

- `max_iterations` — arrêt après N ticks.
- `timeout_minutes` — arrêt après N minutes de wall-clock.
- `token_budget` — « a soft budget; a wakeup whose usage cannot be verified
  stays paused until its creator confirms the budget. »

« The default soft iteration cap is 500, and the model-paced fallback delay is
ten minutes. » Les intervalles s'écrivent en forme humaine (`30s`, `5m`, `2h`) ;
un intervalle fixe < 1 s est rejeté.

## État, admission, coalescence

- Admission ordonnée : le wakeup acquiert d'abord le run slot de la session +
  un concurrency permit, puis enregistre le wake. « A busy session coalesces
  matching signals into a single pending wake, while a queued human message
  still enters through the ordinary queue. »
- Runtime scan : une ligne n'est scannée que si elle peut encore compter
  (statut ≠ `stopped`, ou wake/watch en cours) — index partiel SQLite ; le
  scan reste proportionnel aux wakeups **vivants**, pas à l'historique.
- Settlement : lu depuis le session log par wake run ID (en live et après
  restart) ; chaque wake admissible est facturé une fois pour ses tokens
  vérifiés ; un wake dont le settlement ne peut être prouvé est marqué
  `interrupted`.
- Les notifications de tâche revalident le bail (lease) de la source
  d'événements ; si retiré, la souscription est persistée `source_withdrawn`.

## Limites connues (pages d'origine)

« A wakeup needs an existing session that the caller owns and may send turns
to; creation does not create the conversation. » — le réveil préserve une
conversation existante, il ne la crée pas. « Observation is not ownership. »
Remplacer un wakeup attend le settlement des wakes et du travail possédé. La
capability est dans le Core (pas dans les provider crates).

## Historique

Avant 2026-12-03, le « middle ground » manquait : « cron was persistent but
conversation-independent, and the heartbeat was a short-interval pulse. »