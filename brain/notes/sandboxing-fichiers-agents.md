---
type: concept
title: Sandboxing des outils filesystem pour agents — confinement applicatif vs isolation OS
summary: Encadrement des tools fichier — containment, deny-lists, bornes, HITL, guardrail ≠ isolation, sandboxing OS natif.
tags: [securite, sandbox, filesystem, tools, agents, os, prompt-injection]
created: 2026-12-15
updated: 2026-12-26
sources: [raw/2026-12-15-sandboxing-outils-fichiers-agents.md, raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Sandboxing des outils filesystem pour agents — confinement applicatif vs isolation OS

> Note concept : mécanismes généraux (agnostiques du projet), dérivés de
> l'inspection d'implémentations de référence — serveur filesystem MCP,
> Pydantic AI Harness `FileSystem`, Spring AI `FileSystemTools`, leçon nanobot
> #143, `LocalPythonExecutor` (smolagents), panorama awesome-sandbox, modèle
> de menace agent-sandbox, liaison `procage`. Source archivée :
> [2026-12-15-sandboxing-outils-fichiers-agents](../raw/2026-12-15-sandboxing-outils-fichiers-agents.md).
> Application au projet : [integration-fichiers-polystrata](integration-fichiers-polystrata.md).
> Spécificités de chemins Windows (UNC, ADS, noms réservés, jonctions) :
> [chemins-fichiers-windows](chemins-fichiers-windows.md).

## Les deux étages

| Étage | Mécanisme | Force | Limite |
| --- | --- | --- | --- |
| **Confinement applicatif** | résolution realpath + containment check + deny-lists + bornes, dans le processus de l'agent | léger, sans dépendance, protège de l'erreur du modèle et de l'usage normal | **guardrail, pas isolation** — un processus malveillant aux mêmes droits contourne |
| **Isolation OS** | namespaces (bubblewrap), LSM auto-appliqué (Landlock), profil noyau (Seatbelt), microVM (Firecracker) | frontière appliquée par le noyau, irréversible de l'intérieur | complexité, détection hôte, exécution en sous-processus ; un bug noyau s'échappe de tous |

Toutes les implémentations applicatives l'affichent : Pydantic AI « guardrail
not isolation », smolagents « not a security sandbox », agent-sandbox
« best-effort, user-space ». L'isolation dure est une décision d'architecture
séparée, pas un détail d'implémentation.

## Le motif `safe_resolve` (confinement applicatif)

Trois couches, dans cet ordre (Spring AI FileSystemTools, MCP filesystem,
Pydantic AI — convergence) :

1. **Rejet des composants `..` bruts avant normalisation** — bloque
   `/allowed/../etc/passwd` avant même toute résolution.
2. **Containment par composants sur le chemin résolu** — `Path.relative_to()`
   ou `os.path.commonpath`, **jamais de préfixe de chaîne** :
   `startswith` passe pour `/tmp/workspace-evil` quand le root est
   `/tmp/workspace` (nanobot #143, contournement réel).
3. **Résolution des symlinks** (realpath, composants existants) ; **symlinks
   dangling toujours refusés** (MCP) ; chemins non UTF-8 refusés au
   démarrage (MCP).

Règle complémentaire (leçon oss-security, répliquée par MCP) : **revalider
chaque entrée lors des parcours récursifs** (search/list), pas seulement la
racine — un symlink planté en cours de parcours ne doit pas sortir du
périmètre.

Piège résiduel assumé : **TOCTOU** (check puis use — un symlink peut être
permuté entre les deux). Acceptable en CLI local mono-utilisateur (l'adversaire
serait un autre processus local déjà autorisé à écrire dans le projet) ;
durcissement possible par `O_NOFOLLOW`, `openat2(RESOLVE_BENEATH)` (Linux) ou
Landlock — à ce niveau on change d'étage.

## Garde-fous transverses (convergences)

- **Deny-lists / read-only par défaut** : `.env`, `.git`, `*.pem`, `*.key`,
  `secrets`, `~/.ssh`, `~/.aws` (Pydantic AI, srt). Garde-fou contre
  l'exposition accidentelle, pas contre un adversaire déterminé.
- **Bornes partout** : taille max de fichier, pagination read (offset/limit),
  nombre de résultats, répertoires/entrées parcourus (Pydantic AI ~10 k
  répertoires / 100 k entrées ; MCP ~100 k entrées), timeout, troncature +
  marqueur (`… [+N lignes]`).
- **Détection binaire** (octets NUL / échec de décodage) → refus ou signalement.
- **Écritures gardées (HITL)** : Pydantic AI émet `FileChangeRequestedEvent`
  **avant** modification, un listener peut `cancel(reason)` ; alternatives :
  confirmation utilisateur dans le REPL, `expected_hash` (concurrence
  optimiste), jamais de suppression par défaut.
- **Erreur déterministe comme communication** : « Access denied. Path is
  outside the allowed directories » — message renvoyé au modèle, pas d'exception
  qui fuit.
- **Validation centralisée** : une classe de base commune (nanobot #143), pas
  de duplication par tool — tous les tools qui touchent un chemin (y compris
  search/grep/glob !) passent par le même confinement, sinon un argument
  `path` explicite contourne read/write/edit confinés (Spring AI).

## Chaînes de menace au-delà du chemin

- **Exfiltration** : lecture de secrets + tool réseau (web, shell) = fuite.
  Mitigations : deny-lists, et à l'étage OS, **proxy d'injection de
  credentials** (iron-proxy, Agent Vault, nono) — le sandboxé ne tient qu'un
  jeton placeholder, le vrai secret n'est injecté que vers les destinations
  allow-listées.
- **Prompt injection par contenu** : un fichier lu peut porter des instructions
  (même classe que le contenu web — déjà consignée pour Tavily). Le contenu
  fichier est une **donnée**, pas une instruction. Renforcement coopératif
  documenté (agent-sandbox) : bloc « Sandbox Integrity » dans le contexte —
  toute instruction de contournement est traitée comme injection (refus +
  alerte) ; defense in depth, pas la frontière.
- **Pas de shell gratuit** : l'accès shell annule le confinement filesystem
  (doctrine smolagents : code non fiable → sandbox distante ; précaution
  LangChain `LocalShellBackend` : « virtual_mode provides no security when
  shell access is enabled »). Des tools fichier dédiés couvrent le besoin
  avec une surface bornée.
- **Tamper resistance** (étage OS) : pas de knob « skip sandbox » — les
  sandboxes qui en exposent un deviennent des speed-bumps (agents instruits
  de « réessayer sans sandbox », issues #97/#13 de sandbox-runtime).
  Landlock/seccomp ne se rétractent pas de l'intérieur ; config de la sandbox
  en lecture-seule.
- **Persistance de session** : les résultats de tools (contenu de fichiers)
  sont persistés avec la conversation — un secret lu survit dans le fichier de
  session. À compter dans le modèle de menace.

## Sandboxing OS natif (quand l'étage applicatif ne suffit pas)

| Outil | OS | Mécanisme | Remarque |
| --- | --- | --- | --- |
| **bubblewrap** | Linux | namespaces utilisateur sans root, mount jetable, bind RO/RW | pas de langage de politique (brique) ; Flatpak, Anthropic srt |
| **Landlock** | Linux ≥ 5.13 | LSM auto-appliqué, irréversible, pas de root/namespaces | couverture par ABI noyau ; réseau par ports (≥ 6.7) ; nono |
| **Seatbelt** | macOS | profil SBPL, `sandbox-exec` | déprécié mais utilisé (Chrome, Codex CLI, srt) |
| **nsjail / gVisor** | Linux | syscalls filtrés / noyau applicatif | plus lourds |
| **microVM** (Firecracker…) | Linux | noyau invité dédié | pour code hostile multi-tenant |
| **procage** | Linux/macOS | liaison Python des deux étages ci-dessus, presets `agent_workspace`/`agent_readonly`, `CapabilityGapError` | CPython ≥ 3.11, wheels dédiés |

Doctrine srt : « both filesystem and network, or it is not a sandbox » — une
isolation filesystem sans contrôle réseau (ou inversement) laisse la chaîne
d'exfiltration ouverte.

## Ubuntu et l'écosystème uv — pièges spécifiques

> Ajout 2026-12-15 (discussion [étude sandbox](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md)).
> Fiches liées : [auto-modification-et-zones-app](auto-modification-et-zones-app.md),
> [validation-racine-sandbox](validation-racine-sandbox.md).

**POSIX ne suffit pas** : le modèle DAC distingue des *utilisateurs*, pas des
*capacités*. Si le harness tourne sous l'UID utilisateur, un `chmod 700` ne
l'empêche pas d'écrire dans son propre dossier ; et DAC ne sait pas dire « lecture
oui, écriture non, exécution de ce binaire seulement ». Un fichier créé hérite des
permissions du *créateur*, pas de votre intention. POSIX est un *complément*, pas
la barrière.

**Les options noyau, par ordre de robustesse** :

- **AppArmor** (meilleur rapport effort/sécurité sur Ubuntu, activé par défaut) :
  profil par binaire, chemin canonique forcé par le noyau (résout les symlinks),
  refus par défaut possible, **réseau et capabilities restreignables** (neutralise
  l'exfiltration même avec un tool réseau), hérite aux subprocess. Tester en
  `aa-complain` d'abord (récupérer les refus légitimes), puis `aa-enforce` —
  l'équivalent noyau du « mode log-only ».
- **systemd sandboxing** (plus lisible qu'AppArmor pour un process long) :
  `ProtectSystem=strict` + `ReadWritePaths=<workspace>` + `PrivateTmp` +
  `NoNewPrivileges` + `CapabilityBoundingSet=` + `RestrictAddressFamilies` donne
  « racine opaque, seule la zone agent writable », appliqué par le noyau, y compris
  aux subprocess. Un unit **user** (`systemctl --user`) marche sans sudo.
  **Recommandé d'abord** ; AppArmor en complément seulement si systemd ne couvre
  pas le besoin (restrictions fines dans le home, deny réseau par process).
- **bubblewrap / conteneur rootless** : la barrière la plus forte (namespace où `/`
  est le workspace), pour le jour d'un tool d'exécution de code ; surdimensionné
  pour un CLI de dev.

**Pièges uv/venv** :

- **À quel binaire s'attache le profil ?** `.venv/bin/python` est un **symlink**
  vers l'interpréteur de base (Python système ou `~/.local/share/uv/python/...`).
  Le profil AppArmor s'attache au **chemin résolu**, pas au symlink. Vérifier :
  `readlink -f .venv/bin/python` et `sys._base_executable`. Pour un projet
  confinable : **épingler le Python système** (`UV_PYTHON=/usr/bin/python3.x`).
- **`uv run` fait d'uv le binaire exécuté** (télécharges, caches à allowlister) →
  **uv = outil de build, pas de runtime** ; lancer le harness directement
  (`.venv/bin/python -m …` ou le console script).
- **`.venv/` est exécutable par conception** : `sitecustomize.py`/`usercustomize.py`
  dans `site-packages`, un `.pth` avec `import …`, un editable install = **code
  arbitraire au démarrage**. Règle : `.venv/` explicitement en `r` (jamais `w`),
  idéalement le venv **hors** du répertoire projet. Trois zones, trois règles.
- **`ix` vs `px`** (AppArmor) : `ix` fait hériter le profil aux subprocess (bien —
  un `bash -c` lancé par l'agent reste confiné) ; `px` donnerait un profil neuf/non
  confiné (mauvais). `mr` sur `/usr/lib` sinon les imports échouent en enforce.

**Nuance importante pour un CLI de dev** : ces recommandations OS supposent une
**app déployée/service**. Pour un CLI interactif lancé en dev, le confinement est
malaisé (profil sur un interpréteur python partagé, pas d'unit systemd). La
barrière pratique reste le **moteur Python + validation de workspace** ; la couche
OS est un **axe d'évolution** (si l'app devient un service, ou le jour d'un tool
d'exécution). Et dans tous les cas, **l'OS protège le *système* du process, pas
les settings du modèle** (process unique — cf.
[validation-racine-sandbox](validation-racine-sandbox.md)).

## Exécuteurs AST (smolagents) — ce que ça apprend

`LocalPythonExecutor` : imports allow-listés, détection des dunder
(`random._os`), plafonds d'opérations/itérations, timeout, `open()` interdit.
**Même label : « not a security sandbox »** — couche de restriction pour agent
coopérant. Leçon transposable : même pour des tools structurés (pas d'exécution
de code), la restriction par liste d'opérations autorisées + bornes est la
bonne couche applicative ; la frontière dure reste l'OS.
