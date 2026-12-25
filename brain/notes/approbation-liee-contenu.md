---
type: concept
title: Approbation humaine liée au contenu (HITL) — approuver le diff, pas l'intention
summary: Approuver le diff (hash + chemin canonique), pas l'intention ; recalculé et comparé à l'exécution.
tags: [securite, hitl, approbation, agents, injection, filesystem]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Approbation humaine liée au contenu (HITL)

> Concept général, dérivé de la discussion
> [étude sandbox](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md).
> Preuve/audit : [paradoxe-log-audit](paradoxe-log-audit.md). Confinement :
> [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md).

Une approbation « Oui/Non » sur une *intention* (« écrire le fichier X ») est
faible : elle ne dit pas **ce qui sera réellement écrit**. Liée au **contenu
exact**, elle devient significative.

## Lier l'approbation au contenu, pas à l'intention

À la **proposition**, calculer une empreinte de ce qui sera fait et l'afficher :

- **chemin canonique** (résolu, mais affiché *relatif* à la racine) ;
- **`content_sha256`** du nouveau contenu ;
- **diff** unifié (borné, ex. 400 lignes) ;
- origine du symlink si différent du chemin résolu ;
- classification de risque du chemin/contenu.

À l'**`execute()`**, **recalculer et comparer** :

```python
if sha256(actual_content) != proposal["content_sha256"]:
    return Denied("payload changed after approval")   # ne pas exécuter
```

Ainsi un payload modifié entre proposition et approbation — par injection, bug,
ou chemin non revalidé — **ne s'exécute pas**. L'utilisateur approuve *ce diff
précis*, pas *cette idée*. Si l'agent a changé d'avis, il obtient un refus
explicite et doit re-proposer.

Même logique pour un `write` avec vérification de l'ancien contenu
(`expected_hash`, concurrence optimiste) : si le fichier a changé depuis que
l'utilisateur a lu le diff, le diff affiché est mensonge — un hash de l'ancien
contenu le résout.

## Pourquoi : le workspace comme canal d'injection

Scénario d'attaque subtil : ce n'est pas « l'agent contourne la porte », c'est
« **un fichier malveillant dans un dépôt obtenu par l'agent amène l'utilisateur à
approuver quelque chose qu'il n'aurait pas lu** ». Un fichier lu par `search`/
`read` peut contenir des instructions ciblant le modèle (même classe que la
prompt injection par contenu web — déjà consignée pour Tavily).

D'où : afficher le **diff et le chemin canonique** à l'approbation, pas seulement
l'intention — **l'utilisateur doit pouvoir juger le contenu, pas la demande.**

## Invalidations qui cassent silencieusement

Trois cas où une approbation devient invalide mais où les systèmes exécutent
quand même :

1. **les settings changent en cours de session** — une approbation accordée sous
   l'ancienne policy ne doit plus valoir (d'où pas de hot-reload, ou un hash de
   policy dans l'`approval_id`) ;
2. **le root est déplacé/supprimé** — re-résoudre le root à l'exécution ;
3. **le fichier a été modifié entre le diff affiché et l'approve** — hash de
   l'ancien contenu (cf. ci-dessus).

## Contrainte d'implémentation : le thread

Le prompt de confirmation doit tourner sur le **thread principal** (celui du REPL) :
les tools s'exécutent en **thread worker** (démarré et bloqué en `join` par le
registre), et l'entrée interactive est liée au thread principal. La porte
d'approbation se place donc au **niveau dispatch**, *avant* l'exécution du tool —
pas dans la fonction du tool. C'est ce qui la rend extractible et réutilisable
(futur tool shell : même gate, prédicat de sensibilité par tool).

## Ce que l'agent renvoie si « Non »

Message **déterministe et explicite** (« Action refusée par l'utilisateur : … »),
jamais une exception qui fuit — pour que le modèle puisse s'adapter (relancer,
demander, changer d'approche). Gabarit déjà en place pour les erreurs de tools.
