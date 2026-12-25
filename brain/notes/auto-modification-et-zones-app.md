---
type: concept
title: Auto-modification et zones de l'application — la sandbox ne doit pas toucher le harness
summary: Auto-modification, quatre zones (venv/app/workspace/settings), règle des ancêtres, workspace dédié hors du dépôt.
tags: [securite, sandbox, agents, auto-modification, architecture, filesystem]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Auto-modification et zones de l'application

> Concept général (tout harness à accès fichier), dérivé de la discussion
> [étude sandbox](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md).
> Mécanismes de confinement : [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md).
> Validation de la racine : [validation-racine-sandbox](validation-racine-sandbox.md).

## Le vecteur d'auto-modification

Si le workspace de l'agent contient — ou touche — l'un de ces éléments, le
confinement est perméable **quelle que soit la qualité du reste** :

- le **fichier de settings** (l'agent réécrit sa propre policy) ;
- les **fichiers d'instructions** (`AGENTS.md`, `CLAUDE.md`, prompt système
  partiel) — l'agent réécrit ses propres règles ;
- les **hooks / plugins / définitions de tools** (surface d'exécution, pas de
  donnée) ;
- le **répertoire d'installation du harness** (code vivant : un `write` dedans =
  exécution au prochain run).

Un seul `write` dedans suffit : la porte d'approbation devient un texte que
l'agent peut éditer. **Ces chemins doivent être hors du périmètre writable, en
déni dur (pas en allowlist).**

**Conséquence pour PolyStrata** : la racine de la sandbox ne doit **pas** être le
dépôt du projet (il contient `AGENTS.md`, `src/`, `pyproject.toml`, `.env`) →
**workspace dédié, hors du dépôt**.

## Quatre zones nommées

Séparer en zones distinctes donne la granularité juste pour confinement et audit :

| Zone | Contenu | Droit agent |
| --- | --- | --- |
| **venv** | environnement d'exécution (`.venv`, uv) | lecture seule, **jamais écriture** (exécutable par conception) |
| **app** | code et instructions du harness (dépôt, `AGENTS.md`) | lecture seule, jamais écriture |
| **workspace** | dossier dédié à l'agent | **lecture/écriture** (seule zone writable) |
| **settings** | config de l'app (`~/.polystrata/`) | hors sandbox, jamais exposée au modèle |

`.venv` est **exécutable par conception** : un `sitecustomize.py`, un `.pth` avec
`import …`, ou un editable install redirigeant des imports = **code arbitraire au
démarrage**. D'où `.venv` explicitement en lecture seule, idéalement **hors** du
répertoire projet.

## La règle des ancêtres

**L'écriture est autorisée uniquement dans la racine et ses descendants ; tout
ancêtre de la racine est refusé en écriture.** Si l'agent pouvait écrire dans le
*parent* de la racine, il pourrait :

1. supprimer le dossier racine et le remplacer par un **symlink vers `/`** (la
   prochaine résolution sort du périmètre) ;
2. créer un symlink *à l'intérieur* pointant dehors ;
3. déposer un `.bashrc`, `.gitconfig`, une config lue par d'autres process.

Asymétrie possible : **lecture plus large, écriture strictement descendante.**

## Chemins protégés dérivés au runtime (pas en constante)

Écrire « /opt/MonApp » en dur casse au déménagement, en dev, en install
utilisateur. **Dériver** du chemin réel : répertoire du package (`__file__`),
`sys.prefix` (venv), `sys.executable`, vars XDG/APPDATA, `~/.appName`. Ce refus
s'applique **avant** le refus « hors sandbox » : un chemin peut être à la fois
dans la sandbox *et* protégé (cas du dev où le workspace est dans le repo).

## Ce qu'un audit de configuration n'attrape pas

La validation au lancement fige l'état *au moment du code*, pas à l'exécution :

- **symlinks créés après l'audit** (`git checkout` de branche avec symlinks,
  `npm`/`pip install`, watcher) → la résolution **runtime** reste nécessaire ;
- **points de montage** créés dans le workspace (bind mount, volume) ;
- **montages réseau** (SMB/NFS) : sémantique de droits/symlinks différente,
  latence élargissant la fenêtre TOCTOU.

L'audit valide la *policy* ; ces trois-là sont des propriétés du *runtime* — deux
listes différentes, la seconde ne se fige pas dans le binaire.

## Nuance : l'exécution de code déplace la frontière, elle ne la casse pas

« Si le LLM a un tool d'exécution de code, la protection ne suffira plus » — pas
exactement. Tout dépend d'**où** s'exécute le code :

- **subprocess sandboxé par le même moteur** (même containment, réseau coupé) :
  la protection tient ;
- **process natif aux droits utilisateur** : là c'est cassé (le wrapper ne voit
  plus que l'appel initial, le code enchaîne des `open()` que personne
  n'intercepte).

La bonne formulation : « **tout ce qui s'exécute hors du process du harness
échappe au moteur de policy** ». Le jour d'un tool d'exécution, la question n'est
pas « faut-il refuser » mais « le subprocess est-il sous le même moteur ou sous
l'OS (seccomp, conteneur, réseau default-deny) ».
