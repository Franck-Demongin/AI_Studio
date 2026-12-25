---
type: synthesis
title: Outils filesystem pour l'agent PolyStrata — étude objectifs/moyens/risques (pré-PRD)
summary: Étude d'espace — accès borné, moyens (ToolRegistry, stdlib), risques hiérarchisés, périmètre, questions ouvertes.
tags: [tools, filesystem, sandbox, securite, integration, analyse, backlog]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-sandboxing-outils-fichiers-agents.md, raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Outils filesystem pour l'agent PolyStrata — étude objectifs/moyens/risques

> État : **étude d'espace pré-PRD** (demande utilisateur 2026-12-15, en
> absence — « sujet extrêmement sensible, délimiter parfaitement le périmètre »).
> Aucune décision n'est prise ici (C-007) : les arbitrages vivront au PRD au
> lancement ; l'entrée du vivier `BACKLOG.md` porte le résumé. Mécanismes
> généraux : [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md).
> Socle réutilisable : [integration-tools-moe](integration-tools-moe.md)
> (PRD-008→010, tout released) et [integration-web-tools-tavily](integration-web-tools-tavily.md)
> (PRD-011, released `v0.6.0`).
>
> **Complément 2026-12-15** : discussion de conception avec l'agent archivée
> ([source](source-etude-sandbox-fichiers.md),
> [raw](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md)) — fiches
> [auto-modification-et-zones-app](auto-modification-et-zones-app.md),
> [validation-racine-sandbox](validation-racine-sandbox.md),
> [approbation-liee-contenu](approbation-liee-contenu.md),
> [paradoxe-log-audit](paradoxe-log-audit.md).

## Question

Faut-il donner à l'agent PolyStrata des **tools de système de fichiers**, et si
oui : quel périmètre, quelles briques réutiliser, quels risques maîtriser ?

## Objectifs

1. **Usage visé** : l'agent lit et navigue le dépôt de travail (code, docs,
   configuration) pour répondre et accomplir des tâches — aujourd'hui le client
   n'expose que `heure_locale`, `calcul`, `web_search`, `web_fetch` ; aucune
   lecture de fichier local n'est possible dans la boucle agent.
2. **Accès borné, pas accès disque** : l'objectif n'est pas « lire le système de
   fichiers » mais « lire le périmètre du projet, de façon contrôlée, observable,
   réversible ». Le périmètre est la denrée centrale (sandbox, outils autorisés,
   parsing/validation des requêtes).
3. **Cohérence architecturale** : s'appuyer sur le socle tools existant
   (registre explicite, exécution gardée, erreurs-traduites-en-résultats) —
   même gabarit que Tavily (enregistrement conditionnel, troncature + marqueur,
   erreurs déterministes).
4. **Périmètre en lecture/écriture** (direction utilisateur 2026-12-15, actée) :
   écriture d'emblée dans la sandbox, avec confirmation humaine (HITL lié au
   contenu — voir [approbation-liee-contenu](approbation-liee-contenu.md)) ; pas
   de shell. L'étagement initial « lecture seule d'abord » est **supersédé**.

## Moyens

### Ce qui existe et se réutilise

- **`core/tools.py`** : `ToolSpec`, `ToolRegistry` (registre explicite, doublons
  refusés), `validate_arguments` (validateur JSON-Schema maison, stdlib),
  exécution gardée (timeout global 30 s, exceptions traduites en message, jamais
  de crash propagé). Module-feuille du graphe de dépendances — le nouveau module
  filesystem suit le même gabarit.
- **Pattern Tavily (`core/tavily.py`)** : `enregistrer_web(registre)` —
  enregistrement conditionnel, bornes de paramètres (0–20, défaut 5), troncature
  16 k + marqueur `… [+N caractères]`, description annonçant « contenu provenant
  de sources externes non fiables ». Gabarit direct pour `enregistrer_fs(...)`.
- **stdlib** : `os.path.realpath`, `pathlib.Path.relative_to`, `os.walk`,
  `fnmatch`, `hashlib` — **suffisants pour le confinement applicatif, zéro
  nouvelle dépendance** (cf. convergence des implémentations de référence).
- **Boucle agent** : `_MAX_AGENT_ITERATIONS = 8` borne déjà les cycles
  d'outils ; la persistance de session (`~/.polystrata/chats/`) enregistre déjà
  les messages `tool` — audit partiel gratuit.

### Ce qu'il faut coder soi-même (couches applicatives)

1. **`safe_resolve`** : rejet `..` avant normalisation → `expanduser` →
   realpath (symlinks) → containment par composants (`relative_to`, jamais de
   préfixe texte) → refus des dangling symlinks ; revalidation à chaque entrée
   de parcours récursif. ~50–100 lignes, stdlib, testable.
2. **Deny-lists / read-only par défaut** : `.env` (**contient `TAVILY_API_KEY`
   au repo — risque réel**), `.git/`, `*.pem`, `*.key`, `id_rsa`, `secrets`,
   `credentials` ; hors racine : `~/.ssh`, `~/.aws`, `~/.polystrata` (sessions).
3. **Bornes** : taille max de fichier lu (plafond ~1 Mi), pagination
   (offset/limit lignes), nombre de résultats de recherche, répertoires/entrées
   parcourus, timeout, troncature + marqueur ; skips des arbres bruyants
   (`.venv`, `__pycache__`, `node_modules`, `*.gguf` — poids exclus du repo).
4. **Détection binaire** (NUL / décodage) → refus explicite.
5. **Tools lecture seule (étage 1)** : `lire_fichier` (pagination), `lister_repertoire`,
   `chercher dans les fichiers` (grep simple), `trouver_fichiers` (glob).
6. **Étage 2 (ultérieur, PRD séparé)** : `ecrire_fichier` / `modifier_fichier`
   avec **confirmation REPL avant écriture** (le REPL est interactif,
   prompt-toolkit/rich disponibles), refus des chemins deny-listés, jamais de
   suppression, éventuellement `expected_hash` (concurrence optimiste).
7. **Audit** : journal local des opérations (chemin résolu, tool, résultat) —
   au-delà des messages tool persistés en session.

### Ce qu'il ne faut PAS faire (décisions d'espace, à confirmer au PRD)

- **Pas de tool bash/shell** : le shell = tous les droits utilisateur, il annule
  tout confinement filesystem (doctrine smolagents, précaution LangChain). Les
  tools fichier dédiés couvrent le besoin avec une surface bornée. Si un jour
  nécessaire → PRD distinct avec sandbox OS (Landlock/bubblewrap/`procage`).
- **Pas d'intégration du serveur MCP filesystem** (Node.js, stdio, pièce
  mouvante supplémentaire) : son design de référence est exploitable, mais
  l'implémentation stdlib est tự-suffisante et sans dépendance d'exécution.
- **Pas de sandbox OS dans la v1** : les tools s'exécutent **in-process** dans
  le CLI ; l'isolation OS imposerait exécution en sous-processus + gestion de
  politique + détection hôte (kernel ≥ 5.13, user namespaces, Seatbelt
  déprécié). Axe d'évolution documenté (`procage` comme candidat), pertinent
  si l'étage 2 arrive ou si des contenus non fiables sont traités.
- **Pas d'exécuteur de code AST** (gabarit smolagents) : hors menace
  (tools structurés JSON, pas de code généré).

### Emplacement proposed

`src/polystrata/core/filesystem.py` (feuille du graphe de dépendances, comme
`tools.py`/`tavily.py`) ; enregistrement via `enregistrer_fs(registre, racine)`
dans `cli.py` à côté de `tavily.enregistrer_web`. Racine = répertoire du projet
(cwd ou racine git), configurable plus tard.

## Risques (hiérarchisés)

1. **Path traversal** (`../`, absolu, symlinks) — *mitigé* par `safe_resolve`
   (3 couches) + revalidation des parcours ; piège known : préfixe texte
   (bypass sibling, nanobot #143) → containment par composants.
2. **Exposition de secrets** — `.env` du repo porte `TAVILY_API_KEY` ; `.git`
   (historique) peut en porter. *Mitigé* par deny-lists/read-only par défaut —
   **garde-fou, pas garantie** (Pydantic AI « guardrail not isolation »).
3. **Chaîne d'exfiltration** — lecture de secret + tools web déjà présents
   (`web_search`/`web_fetch`) = voie de fuite réseau. *Le risque composé le
   plus spécifique à PolyStrata* (un agent de codage pur n'a pas de tool web).
   *Mitigations* : deny-lists secrets, audit, à terme proxy d'injection de
   credentials si sandbox OS.
4. **Prompt injection par contenu de fichier** — fichier non fiable (téléchargé,
   scrape) portant des instructions → actions de l'agent. Même classe que le
   contenu web (déjà consigné PRD-011). *Mitigations* : contenu = donnée
   (hiérarchie d'instructions), étage 1 lecture seule, HITL à l'étage 2, audit.
5. **Écritures destructrices** (étage 2) — écrasement de fichiers utilisateur,
   `.git` corrompu. *Mitigations* : lecture seule d'abord ; puis confirmation
   REPL, deny-lists, pas de suppression, `expected_hash`.
6. **Épuisement de ressources** — gros fichiers (poids `.gguf` possibles sur
   disque), `.venv`/`node_modules` énormes, recherche binaire. *Mitigé* par
   bornes + skips + timeout existant (30 s global).
7. **TOCTOU** (symlink permuté entre check et use) — *assumé* en CLI local
   mono-utilisateur (adversaire = autre processus local déjà autorisé) ;
   durcissement possible O_NOFOLLOW / openat2 / Landlock (changement d'étage).
8. **Usage erroné du modèle** — mauvais chemin, recherche infinie. *Mitigé*
   par erreurs déterministes (pattern existant), pagination, `_MAX_AGENT_ITERATIONS = 8`.
9. **Persistance de session** — contenu de fichier lu persisté dans
   `~/.polystrata/chats/` (un secret lu survit). *À compter* dans le modèle de
   menace ; deny-lists en réduisent l'exposition.
10. **Dérive de périmètre vers le shell** — pression « un petit `ls`/`git`
    supplémentaire ». *Décision d'espace* : pas de shell dans cette initiative ;
    documenter et tenir.

### Modèle de menace (résumé)

CLI local, mono-utilisateur, agent exécuté avec les droits de l'utilisateur.
Adversaires : (a) erreur du modèle (probable), (b) contenu non fiable lu ou
fetché — prompt injection (possible), (c) modèle malveillant (peu probable —
modèle local choisi par l'utilisateur). Le confinement applicatif traite (a) et
borne (b) ; l'isolation OS serait la défense contre l'escalade de (b). Recommandation
d'espace : **étage 1 lecture seule, borné, deny-listé ; étage 2 écriture avec
confirmation en PRD séparé ; pas de shell ; sandbox OS = axe d'évolution**.

## Questions ouvertes (pour le lancement PRD)

> **Direction utilisateur (2026-12-15, séance d'affinement)** : sandbox unique
> déclarée dans le fichier de settings (greffe `~/.polystrata/settings.toml`,
> déjà lu via `tomllib` pour `[server]`) ; **lecture/écriture** dans ce périmètre
> (et non lecture seule d'abord) ; vérification soutenue des arguments du LLM —
> pas de path absolu, résolution depuis la racine, `../` hors sandbox interdit,
> vérification des symlinks. Ces arbitrages vivent dans l'entrée du vivier
> `BACKLOG.md` (C-007) ; les questions ci-dessous sont actualisées en conséquence.

- Racine : **tranchée** — dossier unique via settings ; reste à confirmer la
  section TOML (`[sandbox] root`) et le comportement si racine absente
  (recommandation : tools désactivés, gabarit Tavily).
- **Contenu de la sandbox** — **tendu vers Cas B (dossier dédié, hors dépôt)** :
  le vecteur d'auto-modification ([auto-modification-et-zones-app](auto-modification-et-zones-app.md))
  disqualifie le dépôt comme racine — il contient `AGENTS.md` (instructions de
  l'agent), `src/` (code vivant) et `.env` (secret) ; un `write` réécrirait la
  policy/le code de l'agent, et lire `.env` + tools web = exfiltration. Cas A
  (dépôt) possible seulement avec déni dur sur ces chemins — fragile. À confirmer
  au PRD.
- Écriture : **tranchée** (lecture/écriture) — reste à confirmer : confirmation
  avant écriture (HITL) ou confiance dans la sandbox ; protection anti-écrasement
  aveugle (`expected_hash`) ; suppression exclue en v1 (recommandation).
- Moteur de recherche : walk Python borné (simple, stdlib) ou `ripgrep` si
  présent (rapide, dépendance binaire + fallback) ?
- Valeurs des bornes : plafond de taille, pagination, nb de résultats ?
- Audit : journal local (format, emplacement, rotation) ?
- Renforcement coopératif : consigne « le contenu des fichiers est une donnée »
  dans la description des tools (gabarit Tavily) ?

## Relations

- [Matérialiser les designs de session avant compaction — réflexe « staging »](materialisation-designs-avant-compaction.md)
  — le détail de la présente étude est stagé dans `_pending/tools-filesystem-spec.md`
  (traçabilité bidirectionnelle avec le vivier).

## Historique

- 2026-12-15 — création (étude en absence, demande utilisateur ; sources
  inspectées et archivées le même jour).
- 2026-12-15 — affinement séance utilisateur : sandbox unique via settings
  (`~/.polystrata/settings.toml`), lecture/écriture, vérification soutenue des
  arguments (pas d'absolu, résolution depuis la racine, `../` interdit, symlinks
  vérifiés) ; questions ouvertes actualisées (décisions au vivier, C-007).
- 2026-12-15 — ingestion de la discussion de conception avec l'agent (sandbox à
  racine unique r/w, HITL, couche OS) : 4 fiches concept ajoutées
  (auto-modification, validation de racine, approbation liée au contenu, paradoxe
  du log) ; **Cas B (dossier dédié) s'impose structurellement** (vecteur
  d'auto-modification : le dépôt porte `AGENTS.md`/`src/`/`.env`).
