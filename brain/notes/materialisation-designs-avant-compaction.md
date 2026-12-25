---
type: experience
title: Matérialiser les designs de session avant compaction — réflexe « staging »
summary: Compaction : le détail de session s'évapore — matérialiser et commiter tout design avant le reset (réflexe staging).
tags: [process, outillage, session, compaction, conventions]
created: 2026-12-15
updated: 2026-12-15
sources: []
---

# Matérialiser les designs de session avant compaction — réflexe « staging »

## La leçon

La compaction de contexte (ou le reset) efface le détail conversationnel :
tout design né en session — spec, arbitrages, fil de réflexion — doit être
**matérialisé en fichier et commité avant le reset**, sinon il disparaît
sans trace. Ce savoir vaut au-delà de toute structure nommée ; le dossier
`_pending/` n'en est qu'une instance, vouée à disparaître.

## Le réflexe (quatre temps)

1. **Détecter le risque** — contexte proche de la compaction, ou soupçon
   que le détail n'existe qu'en conversation.
2. **Fichérer** — un brouillon par fil ouvert, dans une zone de transit
   dédiée : ni décision (elle vit dans les PRD, C-007), ni connaissance
   stabilisée (elle vit dans `brain/`).
3. **Tracer** — liaison **bidirectionnelle** avec le point d'entrée
   permanent (ici le vivier `BACKLOG.md`) ; règle : « ne pas laisser la
   zone devenir un dossier mystère ».
4. **Purger** — dès transcription au PRD/brain, le brouillon est supprimé.
   Le staging est **auto-liquidable par design** : s'il persiste, c'est un
   signal (transcription jamais faite, fil orphelin).

## Instance vécue (2026-12-15, `_pending/`)

- Naissance : commit `27d17b7` « sauvegarde d'urgence _pending/ avant
  compact » — contexte de conversation à ~91 %, compaction imminente.
  Trois designs purement conversationnels sauvés in extremis : spec tools
  filesystem + HITL, concept skill « relecteur », fil « capture des
  marqueurs ».
- Traçabilité : `5d0e99b` (refs croisées brouillon ↔ vivier) ; mécanique
  et cycle de vie dans `_pending/README.md` (canonique pour le dossier,
  pas pour la leçon).
- `_pending/` disparaîtra quand plus rien ne le justifie — c'est voulu,
  et la leçon ci-dessus en survit.

## Anti-patterns

- Répondre « de mémoire » d'un design quand ni la base ni le repo ne le
  contiennent (régression vers le one-shoot).
- Fichérer le détail **sans** traçabilité → dossier mystère, que personne
  n'ose purger ni transcrire.
- Logger beaucoup « au cas où » : la valeur est dans la curation, pas dans
  le volume (cf. initiative « capture/pérénisation des marqueurs », au
  vivier).

## Historique

- 2026-12-15 — création sous type `entity` (`pending-drafts-staging.md`),
  axée mécanique sur le dossier `_pending/`.
- 2026-12-15 — reconvertion en `experience` et renommage
  (`materialisation-designs-avant-compaction.md`) sur demande utilisateur :
  la fiche doit **enseigner** (le réflexe) plutôt que **décrire** une
  structure vouée à la purge ; `_pending/` relégué en instance.