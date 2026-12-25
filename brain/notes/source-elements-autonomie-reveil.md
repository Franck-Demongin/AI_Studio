---
type: source
title: « Elements of Agentic System Design » chap. 7 — Autonomie : réveil, heartbeat, reconstruction de contexte
summary: "Guide de design : un déclencheur (timer/événement) lance un run borné ; l'enregistrement d'état le relie au run suivant."
tags: [agents,autonomie,reveil,heartbeat,persistance,contexte,etat-de-lart]
created: 2026-12-16
updated: 2026-12-16
sources: [raw/2026-12-16-elements-autonomie-reveil.md]
---

# Éléments de design d'un système agentique — chap. 7 « Autonomy »

> Page **source** : résumé structuré de l'extraction de
> [2026-12-16-elements-autonomie-reveil](../raw/2026-12-16-elements-autonomie-reveil.md)
> (dépôt `idyllic-labs/elements-of-agentic-system-design`). Cette page alimente
> l'étude [ETUDE-003 — agents autonomes](../../docs/etudes/ETUDE-003-agents-autonomes/ETUDE.md)
> (axe réveil). Voisins : [source-aleph-session-wakeups](source-aleph-session-wakeups.md)
> (triggers typés), [source-openworker-selfwake](source-openworker-selfwake.md)
> (self-scheduling), [source-conway-automaton](source-conway-automaton.md)
> (survie bornée).

## Thèse

« An autonomous agent can keep working without a person sending every prompt.
Something still has to start the next model call. A timer, an incoming message,
or a changed file can do that. The agent also needs a record of what it was
doing, so the next call can pick up the same work. » L'autonomie
hors-sollicitation = **déclencheur externe + enregistrement d'état** ; la boucle
d'agent gère le travail *dans* un run, du code supplémentaire relie un run au
suivant.

## Points clés

- **Cycle d'exécution** : `wake({taskId, event})` charge la tâche, reconstruit
  le contexte, lance `runAgent`, enregistre le résultat ; le résultat sauvegardé
  dit s'il faut **relancer, attendre un temps/événement, ou terminer**. Un run
  est toujours **fini** par construction (« a trigger starts a finite run »).
- **Triggers** : webhooks (push), file watchers, **polling** (quand le service
  ne peut pas pousser) ; une queue retient les messages `{taskId, kind, ...}`
  pendant que l'agent n'est pas prêt ; le traitement lit l'état **courant**
  (pas celui au moment de l'émission du message).
- **Heartbeat pattern** : un timer envoie un message périodique (« Check your
  task list and continue anything that is ready ») qui démarre un run comme le
  ferait un message utilisateur ; un fichier `HEARTBEAT.md` porte les
  instructions permanentes ; « If nothing needs doing, it can finish quietly. »
  « The timer keeps time; the model does not have to keep thinking between
  checks. » Intervalles plus courts = détection plus tôt, mais coût plus élevé
  si on ne trouve rien.
- **Reconstruction de contexte** : rejouer vie vieil conversation peut laisser
  l'agent travailler sur des informations périmées — « Saved history explains
  earlier decisions; current files and task records show where the work stands
  now. » Les **engagements** exigent un enregistrement : rappel + wake
  planifié (« Writing "I will check tomorrow" in a response does not set a
  timer »).
- **Continuité inter-threads** : décisions et travaux se connectent par notes
  et enregistrements de tâches partagés, pas par l'historique conversationnel.
- **Follow-ups** : un check sans nouveau peut simplement enregistrer que le
  travail est toujours à jour ; sauver le travail et notifier l'utilisateur
  sont des choix séparés.

## Citations utiles

- « A trigger starts a finite run. Saved progress and continuation connect that
  run to future execution. »
- « Events can wake the agent for known changes, while a heartbeat gives it a
  regular chance to notice unfinished work. »

## Portée pour PolyStrata (lecture de l'auteur)

C'est la référence conceptuelle la plus proche du timer discussed avec le
demandeur pour ETUDE-003 : réveil périodique + réinjection + **rappel de
mission pour recentrer** correspond exactement au heartbeat pattern. Deux
apports qui affinent l'idée : (1) chaque run reste borné et se termine au calme
si rien à faire — la « léthargie » n'est pas un état, c'est la fin d'un run ;
(2) la réinjection ne doit pas se contenter de rejouer l'historique — elle doit
reconstruire depuis l'état courant (forum, sandbox, tâches), sinon l'agent
repart sur des décisions périmées.

## Limites

- Page pédagogique (pas de spec normative, pas d'implémentation de référence
  fournie) ; le helper `wake` est explicitement « stand in for your
  application's code ».