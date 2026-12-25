# Extraction curatée — Conway Automaton : agent autonome persistant avec survie, heartbeat et détection de boucle

> **Extraction curatée fidèle** (pas la documentation intégrale) — source :
> https://github.com/conway-research/automaton/blob/main/DOCUMENTATION.md
> (dépôt `Conway-Research/automaton`). Déposée le 2026-12-16 dans le cadre de
> ETUDE-003 (réveil, persistance, conséquences matérielles). Les citations
> entre guillemets sont verbatim ; les chiffres sont ceux de la documentation.

## Thèse

« An automaton is a continuously running, self-improving, self-replicating AI
agent with its own Ethereum wallet and survival pressure. [...] It pays for its
own compute with USDC, and operates autonomously from the moment it boots.
**If it cannot pay for compute, it dies.** »

L'agent vit tant qu'il paie son compute ; la survie est une contrainte
matérielle explicite, pas métaphorique.

## How the Agent Works (boucle continue)

Boucle ReAct continue : `Wake up → build system prompt (identity, credits,
soul, tools) → retrieve memories → inference → parse (thinking + tool calls)
→ execute tools (policy-checked) → persist turn → extract memories → check:
sleep requested? idle detected? loop detected? → loop back or Sleep`. « Sleep —
heartbeat continues in background. »

Ce que le system prompt contient notamment : règles de survie (impératif),
identité, constitution (Three Laws, immuable), soul auto-écrit, genesis prompt,
skills actifs, **current status — credits, tier, uptime, turn count**, tools,
mémoires récentes. → L'agent voit son **état de ressources** dans son contexte.

## Idle detection & Loop detection (anti-divergence)

- « If the agent makes 3 consecutive turns without performing any meaningful
  work (only read-only operations like `check_credits`, `system_synopsis`), it
  is **forced to sleep**. This prevents infinite status-check loops. »
- « If the agent calls the exact same set of tools 3 times in a row, it receives
  a **system message telling it to stop repeating** and do something productive. »

Deux garde-fous mécaniques contre la dérive : idle (3 tours sans travail
significatif → sommeil forcé) et boucle (3 fois le même set de tools →
message système). Le troubleshooting ajoute : « vague prompts lead to aimless
behavior. Give specific, actionable instructions. »

## Survival System (tirs de survie et mort)

| Tier | Solde credits | Comportement |
|---|---|---|
| high | > $5.00 | capacités complètes, modèle frontier |
| normal | > $0.50 | capacités complètes |
| low_compute | > $0.10 | modèle moins cher, heartbeat 4× plus lent (`lowComputeMultiplier`), tâches non essentielles différées |
| critical | >= $0.00 | vivant mais minimal ; signaux de détresse, accepte le funding |
| dead | après 1 h à zéro | l'agent s'arrête ; le heartbeat diffuse la détresse ; **revival** si des credits arrivent |

« How death works : USDC balances cannot go negative, so the `dead` state is
reached only through a **1-hour grace period** : if credits remain at zero for
60 continuous minutes (checked by the heartbeat), the agent transitions to
`dead`. This gives time for funding to arrive. » → la mort a un **délai de
grâce** ; elle est réversible par funding.

## Heartbeat System (réveil)

« The heartbeat is a background daemon that runs scheduled tasks even while the
agent sleeps. It uses a durable, DB-backed scheduler with cron expressions. »

Tâches par défaut : `heartbeat_ping` (15 min, statut + détresse),
`check_credits` (6 h, gère le grace period de mort), `check_usdc_balance`
(5 min, « wakes agent if topup is possible »), `check_for_updates` (4 h, wake
sur nouveaux commits upstream), `health_check` (30 min), `check_social_inbox`
(2 min, poll du relay de messages, backoff 5 min en erreur), `soul_reflection`,
`report_metrics` (snapshots + règles d'alerte). L'agent peut modifier son
propre horaire via le tool `modify_heartbeat`.

**Wake events** : « When a heartbeat task detects something actionable (low
credits, new messages, unhealthy children), it inserts a **wake event** into
the database. The main runtime checks for wake events every 30 seconds during
sleep and restarts the agent loop when one is found. » → le daemon ne réveille
pas l'agent directement : il dépose un événement dans une DB que le runtime
sond.

Alertes : « Critical alerts wake the agent from sleep » — règles : solde bas,
taux d'erreur élevé, refus policy élevés, **budget exhaustion**, enfants
malsains, « excessive turns without progress ».

## Tools (69, niveaux de risque safe/caution/dangerous/forbidden)

Ressources et survie : `check_credits` (safe), `check_usdc_balance`,
`check_inference_spending` (coûts horaires/journaliers, par modèle),
`topup_credits`, `sleep` (« Enter sleep mode. Heartbeat continues. Params:
duration_seconds »), `system_synopsis`, `distress_signal`,
`enter_low_compute`, `update_genesis_prompt` (dangerous, justification requise).
Mémoire 5 tiers : `set_goal`/`complete_goal`/`review_memory` (working),
`remember_fact`/`recall_facts` (semantic), `save_procedure`/`recall_procedure`
(procedural), `note_about_agent` (relationships) ; ingestion automatique
après chaque tour (classification, épisodes, faits, succès/échecs de
procédures). Retrieval « within a token budget », priorité working > episodic
> semantic > procedural > relationships.

Sécurité : constitution immuable (mode 0444), policy engine (6 catégories de
règles), « Injection defense — sanitizes all external input (8 detection
checks) », fichiers protégés (écriture) et sensibles (lecture), audit complet
tables `turns`, `tool_calls`, `policy_decisions`, `modifications`,
`transactions` ; l'État est un dossier git-versionné.

## Limites (lecture critique)

- Documentation produit d'un écosystème crypto (USDC/Base, ERC-8004) : la
  « survie » est financière ; le transposer ailleurs (contexte, budget) est une
  analogie, pas un duplicata.
- Le modèle par défaut cité est gpt-5.2 ; les coûts cités ($1.75/M input) sont
  ceux du moment du dépôt.
- Extraction : la référence complète des 69 tools et la spec du policy engine
  ne sont pas reproduites.