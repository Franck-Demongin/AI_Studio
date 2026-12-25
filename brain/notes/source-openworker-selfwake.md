---
type: source
title: openworker `selfwake.py` — l'agent programme son propre réveil (sleep_for / wake_on)
summary: "Tools de suspend/resume : l'agent appelle sleep_for/sleep_until/wake_on ; le runtime honore l'échéance ; idle cost ~nul."
tags: [agents,reveil,self-scheduling,timer,evenement,etat-de-lart]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-openworker-selfwake.md]
---

# openworker selfwake — quand c'est l'agent qui choisit son réveil

> Page **source** : résumé structuré de l'extraction de
> [2026-12-16-openworker-selfwake](../raw/2026-12-16-openworker-selfwake.md)
> (dépôt `andrewyng/openworker`, module `coworker/selfwake.py`). Cette page
> alimente [ETUDE-003](../../docs/etudes/ETUDE-003-agents-autonomes/ETUDE.md)
> (axe réveil : self-scheduling). Voisins :
> [source-aleph-session-wakeups](source-aleph-session-wakeups.md) (trigger
  `adaptive`), [source-conway-automaton](source-conway-automaton.md) (tool
  `sleep`), [source-elements-autonomie-reveil](source-elements-autonomie-reveil.md).

## Thèse

« Self-wake — tools that let a long-running agent suspend and be re-invoked on
a trigger. Converts an always-on agent into suspend/resume (event-driven,
**~zero idle cost**): the session sleeps and the runtime re-invokes it when a
wake is due. » Le module « owns the wake records + the due/complete logic; the
scheduler tick consumes `due()` / `complete_job()` and resumes the session ».

## Points clés

- **Quatre tools offerts au modèle** : `sleep_for(seconds)` (« Use for
  polling/waiting **without burning context while idle** »),
  `sleep_until(iso)`, `wake_on(job_id)` (réveil à la complétion d'un job
  backgroundé), `wake_on_event(event_key)` (réveil sur un signal
  connecteur/webhook — « Phase 3 »).
- **Le runtime ne décide rien** : il honore les échéances. Le modèle appelle
  `sleep_for` dans sa boucle ; le scheduler partagé relance la session quand
  `due()` renvoie le wake. Inverse du heartbeat externe : **l'agent dose sa
  propre périodicité**.
- **Machine d'états minimale** : `Wake(id, session_id, kind, state, fire_at,
  job_id, event_key, note)` ; états `pending → due → fired` ; trois kinds
  (`timer`, `completion`, `event`) couvrant tempo, dépendance de travail et
  signal externe.
- **Persistance** : JSON optionnel + verrou threading — pas de DB, pas de cap
  de budget par wake, mono-processus.

## Citations utiles

- « Suspend and wake this session after `seconds`. Use for polling/waiting
  without burning context while idle. »
- « Converts an always-on agent into suspend/resume (event-driven, ~zero idle
  cost). »

## Portée pour PolyStrata (lecture de l'auteur)

C'est la materialisation la plus directe du « timer avec consigne lambda
continue » envisagé pour ETUDE-003, en renversant le rôle : au lieu d'un timer
externe qui réinjecte « continue », **l'agent appelle lui-même `sleep_for`**
quand il n'a rien à faire, et le runtime le réveille. Avantage : coût d'idle
~nul (pas d'appel modèle pendant l'attente) et priorité choisie par l'agent
plutôt qu'imposée. Le trio timer/completion/event couvre exactement les trois
déclencheurs discutés (timer, event-driven, et un troisième — la dépendance à
un travail async — que la discussion avait sous-estimé). Limites assumées du
module : aucun cap (`token_budget`, `max_iterations` — cf. Aleph), pas de
politique anti-boucle (cf. Conway : idle/loop detection) — un agent qui
s'appelle `sleep_for(1)` en boucle ne serait pas borné.

## Limites

- Module de démonstration (dépôt `andrewyng/openworker`) : persistance JSON,
  pas de vérification de budget, pas de coalescence ; la docstring annonce des
  extensions (« Phase 3 » pour les events).