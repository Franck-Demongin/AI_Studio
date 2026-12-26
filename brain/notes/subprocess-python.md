---
type: concept
title: Gestion des sous-processus en Python — signaux et groupes
summary: SIGINT hérité (SIG_IGN) dans les shells non interactifs, isolation par session/process group, leçons TICKET-09.
tags: [python, subprocess, signaux, unix, tests]
created: 2026-12-14
updated: 2026-12-26
sources: []
---

# Gestion des sous-processus en Python — signaux et groupes

## Le piège central : SIGINT = SIG_IGN hérité

Dans un **shell non interactif** (jobs d'arrière-plan, CI, scripts lancés par
un agent), les processus héritent de `SIGINT = SIG_IGN` — que CPython conserve
au démarrage. Conséquence : `kill -INT` sur un job d'arrière-plan ne l'arrête
pas ; toutes les tentatives de test de l'arrêt sont **invalides par
construction**. C'est le lesson du TICKET-09 (PRD-004) : l'agent a empilé
quatre méthodologies de test successives avant d'analyser cette sémantique
(d'où CONVENTIONS C-004 : analyse avant code sur sémantique système ardue).

## Règles pratiques dérivées

- Pour tester un signal, vérifier d'abord le masque hérité
  (`grep SigIgn /proc/<pid>/status`) avant tout kill.
- Isoler un sous-processus dans sa **propre session/process group**
  (`os.setsid` / `start_new_session=True`) pour pouvoir signaler le groupe
  entier proprement.
- Pour arrêter un arbre de processus : signaler le **groupe**, pas seulement
  le PID parent (les enfants survivent au parent tué).
- Le cycle de vie du serveur PolyStrata ([serveur-polystrata](serveur-polystrata.md))
  suit ce modèle : lancement borné, attente readiness `/health`, arrêt
  contrôlé.
- Un shell non interactif qui meurt ne nettoie pas ses enfants : prévoir
  `atexit`/gestion explicite dans le lanceur.

## Relations

- Applic à [serveur-polystrata](serveur-polystrata.md) (lancement/arrêt des
  instances de test, PRD-005).
- Contrepartie Windows (pas de SIGTERM système, TerminateProcess, Job Objects) :
  [sous-processus-signaux-windows](sous-processus-signaux-windows.md).
- Environnement Python Windows (encodage, chemins) :
  [environnement-windows-python](environnement-windows-python.md).
- Méthodologie associée : CONVENTIONS C-004 (analyse avant code).

## Historique

- 2026-12-14 — création depuis le lesson TICKET-09 (PRD-004) et PRD-005.
