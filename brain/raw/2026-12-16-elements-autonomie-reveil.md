# Extraction curatée — « Elements of Agentic System Design », chap. 7 « Autonomy »

> **Extraction curatée fidèle** (pas le texte intégral) — source :
> https://github.com/idyllic-labs/elements-of-agentic-system-design/blob/main/elements/7-autonomy.md
> (dépôt `idyllic-labs/elements-of-agentic-system-design`, fichier
> `elements/7-autonomy.md`). Déposée le 2026-12-16 dans le cadre de ETUDE-003
> (réveil et persistance des agents autonomes). Les citations entre guillemets
> sont verbatim ; la structure suit la page d'origine.

## Thèse de la page

« An autonomous agent can keep working without a person sending every prompt.
Something still has to start the next model call. A timer, an incoming message,
or a changed file can do that. The agent also needs a record of what it was
doing, so the next call can pick up the same work. »

L'autonomie hors-sollicitation = (1) un **déclencheur** externe qui lance le
prochain appel modèle + (2) un **enregistrement de l'état** (tâche, progrès,
attentes) pour que l'appel suivant reprenne le même travail.

## The execution cycle

« An agent can stop running while its task remains unfinished. It might be
waiting for a reply, a new document, or tomorrow's data. A program can start
the agent again when that information arrives, using the saved task and recent
work as context. The agent loop handles the work within each run; this extra
code connects one run to the next. »

L'agent doit sauver assez d'information pour que le run suivant continue :
ce qui est fini, ce qui reste, ce qui est attendu. Helper `wake` illustratif :

```typescript
async function wake({ taskId, event }) {
  const task = await tasks.load(taskId)
  if (task.status === "complete") return
  const context = await reconstructContext({ task, event })
  const result = await runAgent(context)
  await tasks.recordRun({ taskId, event, result })
}
```

« The saved result says whether to run again, wait for a time or event, or
finish the task. » — le résultat sauvegardé oriente : relancer, attendre,
terminer.

## Triggers

Trois voies communes pour recevoir un changement : **webhooks** (un service
pousse un message), **file watchers** (notification sur fichiers/dossiers
surveillés), **polling** (vérification périodique, utile si le service ne sait
pas pousser). Si l'agent ne peut pas traiter immédiatement, une **queue**
retient le message (`{ taskId, kind: "draft_ready", draftId }`) ; le programme
charge l'assignment sauvegardé via `taskId` et donne `draftId` à l'agent pour
lire l'état **courant** (pas celui au moment où le message a été émis).

Choisir le trigger détermine quels changements reçoivent l'attention de
l'agent (démarrer un reviewer à chaque édition de fichier le réveillerait
aussi pour des changements sans rapport).

## The Heartbeat Pattern

« A heartbeat can be as simple as a timer that sends the agent a message every
15 minutes: "Check whether any new sources change the briefing." That automated
message starts an agent run, just as a user message would. »

Variante : le message peut laisser le **choix du travail à l'agent** —
« Check your task list and continue anything that is ready. » Un fichier comme
`HEARTBEAT.md` porte les instructions permanentes de quoi vérifier. L'agent lit
ces instructions + ses tâches sauvegardées, décide ; « If nothing needs doing,
it can finish quietly. »

« The timer keeps time; the model does not have to keep thinking between
checks. Shorter intervals catch changes sooner but cost more if they keep
finding nothing new. Events can wake the agent for known changes, while a
heartbeat gives it a regular chance to notice unfinished work. The agent does
not need to send the user a message every time it checks. »

Exemple de scheduler : `scheduler.every("15 minutes", { handler: "wake",
payload: { taskId, event: { kind: "heartbeat", message: "…" } } })`.

## Context reconstruction

« "Check your tasks" is only useful if the agent can find those tasks. » Le
prochain appel modèle a besoin du but, des notes pertinentes, de l'accès au
travail courant. « The last conversation may no longer describe the current
work. Another agent may have edited the draft, or the user may have changed
the assignment in a different thread. Replaying the old conversation alone can
leave the agent working from outdated information. Saved history explains
earlier decisions; current files and task records show where the work stands
now. »

Les **engagements** (commitments) ont besoin d'enregistrements : si l'agent
promet de revérifier vendredi, le système doit sauver le rappel **et** un wake
planifié.

## Continuity across threads

Deux conversations avec le même agent peuvent avoir des historiques différents ;
les background jobs ont les leurs. « If a decision stays inside one
conversation, other runs will not know about it. » Notes partagées et enregistrements
de tâches connectent les runs. Chaque appel n'a besoin que de l'information
pertinente à son travail ; des identifiants partagés (tâches, projets) aident
chaque run à trouver les bons enregistrements.

## Follow-ups

Un check peut se terminer pendant que la tâche plus large continue. L'agent
peut choisir un moment utile pour revenir (après une sortie prévue). « A
scheduling tool can save that request and arrange the wake-up. Writing "I will
check tomorrow" in a response does not set a timer. »

« New to the agent does not always mean new to the task. » Noter quand une
source a été publiée et quand elle a été vérifiée aide à distinguer une vraie
novation d'une répétition. Un check sans événement peut simplement enregistrer
que le travail est toujours à jour. Sauver le travail et notifier l'utilisateur
sont des choix séparés : mettre à jour une note au calme, n'envoyer un message
que si la conclusion change ou qu'une décision est requise.

## Formule de synthèse de la page

« A trigger starts a finite run. Saved progress and continuation connect that
run to future execution. » Et pour le heartbeat : le timer démarre un run
borné ; dans ce run, l'agent lit ses instructions et tâches, continue le
travail prêt ou se termine au calme — les deux chemins terminent le run.