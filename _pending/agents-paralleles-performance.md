# Brouillon — Optimisation des runs multi-agents parallèles (performance locale)

> **Statut : brouillon de préparation d'étude (2026-12-24), rien n'est acté.**
> Référencé par l'entrée `BACKLOG.md` « Optimisation des runs multi-agents
> parallèles (performance locale) ». Issu des runs IRL TEST-014 du 2026-12-24
> (10 agents, `scenario_m_blacksheep.toml`) et de l'analyse de leurs logs.
> Destinataire : une **ETUDE** (mesure → hypothèses → leviers), puis PRD.

## 1. Constat (logs des runs TEST-014 du 2026-12-24)

| Run | Provider par défaut / agents | Plafonds client (`meta`) | `ready_s` | Durée | Tokens | Fin | Débit total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `1046_8dfcdd` | polystrata ×9 + ollama ×1 | polystrata 3, ollama 3 | 10.6 s (froid) | 582 s | 583 833 | `all_dead` (9 `time`, 1 `max_wakes`) | ~1 003 tok/s |
| `1030_878d61` | polystrata ×9 + ollama ×1 | polystrata 4, ollama 1 | 19.0 s (froid) | 545 s | 393 819 | `all_dead` (9 `time`, 1 `max_wakes`) | ~723 tok/s |
| `1021_3cabc4` | polystrata ×9 + ollama ×1 | polystrata 8, ollama 1 | 0.003 s (préexistant) | 434 s | 253 571 | `kill_switch` | ~584 tok/s |
| `1040_0289fb` | ollama ×10 (cloud) | ollama 3 | 0.001 s | 113 s | 609 549 | `global_tokens` | ~5 394 tok/s |
| `1042_a6a9b9` | opencode-go ×9 + ollama ×1 | opencode 2, ollama 3 | 0.001 s | 204 s | 608 484 | `global_tokens` | ~2 983 tok/s |

Comparaison à modèle égal non faite (qwen4 local vs deepseek/cloud) : elle sert
de repère d'ordre de grandeur, pas de conclusion.

### Ce que montrent les logs

- **Ce n'est pas un deadlock** : les runs progressent et s'arrêtent sur
  `kill_switch` (STOP manuel), `global_tokens` (plafond 600 k atteint) ou
  `all_dead` (9 agents meurent par `time` — `time_limit_s = 420` —, le mouton
  noir par `max_wakes = 5`). La durée ~10 min du run local est cohérente avec
  `time_limit_s = 420` + files d'attente + sommeils 15–20 s.
- **Le coût est massivement du prefill** : run `1046` = 545 947 tokens de
  *prompt* pour 37 886 tokens de *complétion* (93,5 % de prompt) ; `1030` =
  353 575 / 40 244. Les prompts croissent : médiane ~4 000 tokens/requête,
  max ~15 000 ; par agent, cumul de prompt 20 k–85 k (le scénario est en
  `memory.max_history = 0`, historique intégral + lectures forum réinjectées à
  chaque round).
- **Latences perçues** (mesurées entre `model_request` et `model_response`,
  **file d'attente du sémaphore incluse** car `model_request` est émis avant
  l'attente de slot) : polystrata médiane 18–31 s, p90 129–175 s, max 226–358 s ;
  ollama cloud médiane 1–3 s, p90 3–15 s ; opencode-go médiane 11 s, p90 31 s.
- **Concurrence réelle côté serveur non tracée** : le log ne sépare pas
  l'attente de slot du temps d'inférence, et il n'y a pas de log serveur
  conservé. Impossible de dire aujourd'hui si `parallel = 4` sature le GPU, si
  le serveur met en file, ou si le client sous-utilise les slots.
- **`parallel` ≠ `max_concurrent`** : `parallel` n'est pris en compte qu'au
  **lancement à froid** du serveur `polystrata` (`strata.py serve --parallel N`) ;
  un serveur préexistant l'ignore (`ready_s` ≈ 0,003 s dans `1021`). Le plafond
  client est `max_concurrent` (déclaré) sinon sonde `/props` sinon 1. Les runs
  comparés ne sont pas un plan d'expérience contrôlé (providers, modèles,
  niveaux de thinking et arrêts manuels varient).
- **Thinking** : les métadonnées des runs 1030/1046 indiquent `medium` pour les
  agents polystrata (et `high` pour le mouton noir ollama) ; `1040/1042`
  `high`. Le thinking ajoute de la complétion (et du temps) mais son poids
  respectif n'est pas isolé.
- **Garde-fous de scénario** : `time_limit_s = 420`, `max_wakes = 4/5`,
  `max_rounds = 4/6`, `death_threshold = 16 000`, `max_total_tokens = 600 000` ;
  le run `1040` cloud atteint `global_tokens` en 113 s, le run local consomme
  son temps limite (9 morts `time`).

## 2. Hypothèses à instruire dans l'étude

1. **Explosion du contexte/prefill** : `max_history = 0` + forum relu + tâches
   réinjectées → chaque round renvoie un prompt de plusieurs milliers de tokens
   (jusqu'à ~15 k) ; sur un modèle local, le prefill répété domine le temps.
   Leviers possibles : bornage/compaction d'historique, fenêtrage des lectures
   forum, préfixe stable pour cache serveur, taille de contexte du serveur.
2. **Parallélisme serveur local** : effet réel de `parallel` (slots KV, VRAM,
   bande passante GPU, contexte 262 144) et de `max_concurrent` client ; le gain
   agrégé est peut-être faible ou négatif (chaque réponse ralentit). À mesurer
   sur un serveur **lancé à froid** et isolé (port dédié), avec logs serveur
   conservés (`/props`, métriques de requêtes).
3. **Observabilité insuffisante** : le harness ne trace pas (a) le temps
   d'attente de slot, (b) le temps de service par requête, (c) l'occupation
   réelle des slots, (d) les tokens/s prompt vs complétion par requête. Sans ces
   mesures, l'étude ne peut pas trancher.
4. **Paramètres de run / scénario** : le coût est aussi porté par le scénario
   (10 agents × 4–6 rounds × historique intégral × sommeils). Distinguer
   l'optimisation moteur/orchestrateur de celle du scénario ; mesurer les deux
   sans changer la sémantique du scénario de référence.
5. **Comparaisons équitables** : local vs cloud (modèle différent), thinking
   (`off`/`medium`/`high`), `parallel` 1/2/4/8, `max_concurrent` 1/2/3/4,
   contexte réduit, cold start obligatoire. Définir un plan minimal borné
   (machine partagée) avec métriques cibles (wall time, tokens/s prompt et
   complétion, latence p50/p90, attente en file, deaths `time`/tokens, usage
   VRAM).

## 3. Questions pour l'étude

1. Instrumentation : quelles mesures ajouter au log d'audit/rapport (attente de
   slot, durée d'inférence, occupation des slots, tokens/s par phase) et
   comment récupérer les métriques serveur (option `--quiet` actuelle) ?
2. Périmètre : optimisation **harness** (orchestrateur, sémaphores, contexte,
   compaction) uniquement, ou aussi configuration/lancement du serveur amont
   (`directory`/`parallel`/contexte/KV) ? Le serveur amont reste en lecture
   seule (dépôt distinct) — quelles options de lancement sont négociables ?
3. Plan de mesure : quels runs bornés (durée, tokens, scénario réduit ou
   M_blacksheep modifié pour l'étude) et quels critères de succès ?
4. Priorité : ce chantier entre-t-il avant/après la **refonte structurelle
   chat/console** et les **finitions UI console** (cf. autres entrées du
   vivier) ?
