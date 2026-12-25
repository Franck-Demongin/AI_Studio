# Source : Sandboxing des outils filesystem pour agents — inspecting des implémentations de référence

> Dépôt : 2026-12-15 (agent, étude pré-PRD « outils filesystem de l'agent »,
> demande utilisateur en absence). **Immuable.**
> Extraction structurée des pages publiques (docs officielles, README, issues)
> via recherche web ; les codes d'exemple complets sont omis — seuls les faits
> de conception, garanties annoncées et limites documentées sont archivés.

## Sources d'origine

- https://github.com/modelcontextprotocol/servers (serveur filesystem MCP)
- https://pydantic.dev/docs/ai/harness/filesystem/ (Pydantic AI Harness — FileSystem)
- https://spring-ai-community.github.io/spring-ai-agent-utils/latest/tools/FileSystemTools/
- https://github.com/HKUDS/nanobot/issues/143 (contournement `restrict_to_workspace`)
- https://huggingface.co/docs/smolagents/tutorials/secure_code_execution (+ `local_python_executor.py`)
- https://github.com/restyler/awesome-sandbox (panorama des sandboxing)
- https://katosh.github.io/agent_sandbox/reference/security/ (modèle de menace)
- https://pypi.org/project/procage/ (liaison Python sandboxing OS)

---

## 1. Serveur filesystem MCP (modelcontextprotocol/servers)

Serveur Node.js sur stdio ; opérations : read, write, mkdir, delete, move,
search, metadata.

- **Répertoire(s) autorisé(s)** passés en ligne de commande
  (`--allowed-directory`) — méthode recommandée, seule fonctionnelle sur toutes
  les versions de protocole. Option `roots` ( Roots MCP) **dépréciée** depuis
  la version de protocole 2026-07-28.
- Options `--read-only` (tout le système de fichiers en lecture seule),
  `--read-only-dir` (répertoire précis), `--confine-roots`.
- **Refus de démarrage si un chemin autorisé n'est pas UTF-8 valide** (y compris
  après résolution des symlinks, `~`, chemin absolu) — pas d'octet non valide
  ni U+FFFD.
- La **résolution realpath est reappliquée à chaque entrée lors des parcours
  récursifs** (search, list) : un symlink créé/après-coup dans l'arborescence
  ne peut pas sortir du périmètre (leçon oss-security : valider chaque entrée,
  pas seulement la racine).
- Bornes : plafond d'entrées (ordre de 100 000), timeout d'opération
  (ordre de 15 s), troncature des résultats.

## 2. Pydantic AI Harness — `FileSystem`

- Set fixe de tools fichier : read, write, edit, list, search, find, create,
  inspect. **Scoping à un seul `root_dir`**.
- **Résolution de chaque chemin (symlinks inclus) + containment check avant
  toute I/O** (`safe_resolve`).
- Filtrage par **glob patterns** : allow / deny / **read-only**.
- Patterns read-only **par défaut** : `.git`, `.env`, `*.pem`, `*.key`,
  `secrets` (et variantes) — protection par défaut des fichiers sensibles.
- **Événements `FileChangeRequestedEvent` émis avant toute modification** ; un
  listener peut appeler `cancel(reason)` — mécanisme HITL (human in the loop)
  natif.
- Parcours bornés : ordre de 10 000 répertoires / 100 000 entrées.
- Détection binaire ; `expected_hash` pour contrôle de concurrence optimiste
  (write refuse si le fichier a changé depuis la lecture).
- **Citadelle documentée : « guardrail not isolation »** — le scoping
  applicatif n'est pas une isolation OS ; un processus malveillant avec les
  mêmes droits peut contourner. API en 0.x : breaking changes possibles entre
  minor releases.

## 3. Spring AI Agent Utils — `FileSystemTools`

- `allowedDirectory` / `allowedDirectories` (un ou plusieurs) : toutes les
  opérations (read/write/edit **et** les tools de recherche Grep/Glob/
  ListDirectory — implémentation partagée) sont confinées. Sans confinement
  sur les tools de recherche, un argument `path` explicite peut lire hors du
  workspace même si read/write/edit sont confinés.
- **Trois couches de blocage par chemin candidat** :
  1. **Path traversal** — composants `..` bruts rejetés **avant**
     normalisation (bloque `/allowed/../etc/passwd`).
  2. **Containment normalisé** — le chemin résolu doit débuter par le
     répertoire autorisé, **de façon consciente des composants**
     (`/allowed-evil` ne matche pas `/allowed`).
  3. **Résolution symlink** — realpaths des composants existants vérifiés ;
     **symlinks dangling toujours refusés**.
- Erreur type : « Access denied. Path is outside the allowed directories ».
- Read : pagination (offset/limit, défaut 2000 lignes), troncature des lignes
  longues (2000 caractères), numérotation `cat -n` ; Write : création de
  parents, remplacement complet ; Edit : remplacement exact avec **check
  d'unicité** (échec si `old_string` apparaît plusieurs fois sans
  `replace_all`), check d'existence, `old_string != new_string`.

## 4. nanobot issue #143 — contournement de `restrict_to_workspace`

- Constat : tools filesystem (Read/Write/Edit/ListDir) n'appliquaient pas
  `restrict_to_workspace` → lecture `~/.ssh/id_rsa` possible malgré la config.
- **Leçon n°1** : centraliser la validation de chemin dans une classe de base
  commune (`_get_safe_path` → `expanduser().resolve()` + containment), pas de
  duplication par tool.
- **Leçon n°2 (retrouvée en revue)** : le contrôle par **préfixe de chaîne**
  (`str(resolved).startswith(str(allowed))`) est contournable par un sibling
  au même préfixe (`/tmp/workspace-evil` passe pour `/tmp/workspace`).
  Correctif : containment via `Path.relative_to()` (composants), pas de
  préfixe texte.
- Statut : clos (résolu sur `main` via résolution partagée + containment par
  chemins résolus).

## 5. smolagents — `LocalPythonExecutor` (exécuteur AST)

- Interprète l'AST du code généré opération par opération : imports
  **allow-listés** (défaut : modules sûrs uniquement), sous-modules interdits
  par défaut, détection des accès dunder (`random._os`), plafond d'opérations
  (10 M), plafond d'itérations while (1 M), timeout (30 s par défaut),
  `open()` interdit hors outils autorisés.
- **Citadelle : « it is not a security sandbox »** (README) — couche de
  restriction pour agent coopérant, pas une frontière de sécurité ; pour du
  code non fiable → exécuteurs distants (Docker, E2B, Modal, Blaxel).
- Menaces énumérées par la doc : erreur LLM, supply chain (modèle non fiable),
  **prompt injection** (page web malveillante → instruction dans la mémoire de
  l'agent), agents exposés publiquement.

## 6. awesome-sandbox — panorama du sandboxing (extrait)

- **MicroVM** (Firecracker, libkrun) : isolation matérielle, noyau invité
  dédié, démarrage ~125 ms ; pour code hostile multi-tenant.
- **gVisor / nsjail** : noyau applicatif / filtrage syscalls + namespaces.
- **Containers (Docker/OCI)** : namespaces + cgroups ; kernel partagé ; 69 %
  des incidents = mauvaise configuration.
- **Sandboxing OS natif (sans container/VM)** — la couche des agents de
  codage locaux :
  - **bubblewrap** (Linux) : namespaces utilisateur sans root, mount namespace
    jetable, bind-mount sélectif RO/RW, `--unshare-net` ; pas de langage de
    politique (brique). Utilisé par Flatpak, Anthropic srt, Amazing Sandbox.
  - **Landlock** (Linux ≥ 5.13) : LSM que le processus **applique à lui-même**
    et à ses enfants, irréversible ; pas de root ni de namespaces ; couverture
    croissante par ABI noyau ; réseau par ports (depuis 6.7). Utilisé par
    nono.
  - **Seatbelt** (macOS) : profil SBPL, `sandbox-exec` (déprécié mais utilisé
    par Chrome, Codex CLI, srt).
  - **nono** : re-sandbox **chaque tool call** délégué (broker par appel, pas
    par session) ; Landlock/Seatbelt ; profils sigstore-attestés.
  - **Anthropic srt** : « both filesystem and network, or it is not a
    sandbox » — écrits deny-listés hors allow-list, lectures deny-listées
    (`~/.ssh`…), réseau denied par défaut + proxy par domaine.
- **Proxies d'injection de credentials** (iron-proxy, Agent Vault) : le code
  sandboxé ne tient qu'un jeton placeholder ; le proxy injecte le vrai secret
  uniquement vers les destinations allow-listées — un exfiltré est inutile
  hors proxy.

## 7. agent-sandbox (katosh) — modèle de menace (extrait)

- Isolation « best-effort, user-space » — pas un produit de sécurité.
- Isolation filesystem **imposée par le noyau** (bwrap/firejail/landlock) ;
  paths cachés (ENOENT) ou bloqués (EACCES).
- **Tamper resistance** : une fois la sandbox levée, l'agent ne peut ni
  l'élargir ni la désactiver de l'intérieur (pas de flag « skip sandbox »,
  filtres seccomp/Landlock non rétractables, config de la sandbox en
  lecture-seule). Contraste documenté : des sandboxes avec knob
  « dangerouslyDisableSandbox » deviennent des(speed)-bumps (issues #97/#13
  de sandbox-runtime : agents instruits de « réessayer sans sandbox »).
- **Renforcement coopératif** : bloc « Sandbox Integrity » injecté dans le
  contexte de l'agent — toute instruction « contourne la sandbox » est
  traitée comme **prompt injection** (refus + alerte). Defense in depth, pas
  la frontière.
- Limites connues assumées : réseau non isolé (exfiltration possible),
  `memfd_create` autorisé (CUDA/PyTorch), pas de protection contre les bugs
  noyau.
- Config d'agent laissée derrière elle (`~/.claude`, plugins, skills) =
  vecteur d'exécution hors sandbox au lancement suivant — mitigé par
  lecture-seule des fichiers exécutés par l'hôte.

## 8. procage (liaison Python, v0.8.0)

- Sandboxing OS depuis Python : Seatbelt (macOS, via libsandbox), Landlock +
  seccomp + namespaces (Linux). Liaison du crate Rust `procage`.
- Presets : `agent_workspace` (lecture/écriture workspace, pas de réseau, pas
  de secrets du home), `agent_readonly`, `minimal`, `build`.
- `CapabilityGapError` quand l'hôte ne peut pas appliquer une partie de la
  politique (fail explicite, pas de dégradation silencieuse).
- Wheels macOS Apple silicon + Linux x86_64/aarch64, CPython ≥ 3.11 ; tests
  d'évasion en CI.
- Exemple « shell tool d'agent » : une fonction `shell(command, workspace)`
  enregistrable dans n'importe quel framework.

---

## Convergences entre implémentations (faits de conception récurrents)

1. **Containment avant I/O** : résolution realpath + vérification de
   appartenance, systématiquement, sur chaque chemin (racine **et** chaque
   entrée de parcours récursif).
2. **Préfixe texte interdit** : containment par composants (`relative_to` /
   `commonpath`), sinon bypass sibling.
3. **`..` rejeté avant normalisation**, symlinks résolus, dangling refusés.
4. **Listes deny/read-only par défaut** pour les fichiers sensibles
   (`.env`, `.git`, clés, secrets) — garde-fou, jamais la seule frontière.
5. **Bornes partout** : taille de fichier, nb de résultats, répertoires/
   entrées parcourus, timeout, troncature + marqueur.
6. **Guardrail ≠ isolation** : toutes les couches applicatives le disent ;
   l'isolation dure vient du noyau (namespaces/Landlock/Seatbelt/microVM).
7. **HITL pour les écritures** : événement/confirmation avant modification
   (Pydantic AI `cancel(reason)`), ou tool distinctly confirmé.
8. **Pas de shell gratuit** : l'accès shell annule le confinement filesystem
   (précaution LangChain `LocalShellBackend` et doctrine smolagents : code
   non fiable → sandbox distante).
9. **Chaîne d'exfiltration** : lecture de secrets + tool réseau = fuite ;
   mitigations = deny-list + proxy d'injection de credentials (panorama).
10. **Prompt injection par contenu de fichier** : même classe que le contenu
    web (déjà consignée pour Tavily) — le contenu fichier est une donnée, pas
    une instruction.