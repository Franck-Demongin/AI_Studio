# ETUDE-001 — Portabilité Windows/Linux d'AI Studio

> Mécanisme « Étude » : demandes exploratoires, plus légères qu'un PRD
> (`docs/prds/{core,katia,thering,process}/`). Un ticket n'existe pas ; le
> livrable est le document ci-dessous + l'implémentation si validée.
> Numérotation au lancement (cf. BACKLOG pour le vivier projet). Conduite du
> mécanisme (lancement, cycle de vie, frontière étude-vs-PRD) :
> `docs/etudes/README.md`.

- Référence : ETUDE-001
- État : brouillon
- Date : 2026-12-26
- Demandeur : utilisateur

## 1. Demande

En vue de la diffusion de l'application, le demandeur souhaite un tour des
contraintes de compatibilité **Windows/Linux** : le code est-il portable en
l'état, et quels sont les points de friction ? Le sujet étant vaste et pas
encore totalement d'actualité, le demandeur privilégie une **étude
exploratoire** plutôt qu'un PRD : elle permettra d'étendre les connaissances
des limites connues et des « hacks » possibles, en documentant les acquis dans
le **brain**.

Périmètre envisagé (à confirmer et affiner) :

- surfaces produit : socle `core`, CLI KatIA, CLI/harness TheRing, Console web,
  providers distants, moteur local PolyStrata, sandbox filesystem ;
- outillage : packaging/wheel, `uv`, build frontend, tests, CI, hooks/skills ;
- objectif : cartographier les faits, les risques, les alternatives de support
  Windows (natif, remote-first, WSL2/Git Bash…), et préparer les décisions ;
- aucune implémentation ni décision n'est engagée par ce brouillon.

**Séance du 2026-12-26 (soir)** : étude lancée en brouillon, arrêt ici pour ce
soir. Les **recherches brain sont explicitement reportées à demain** (voir §2) ;
aucune recherche web/brain ni modification de code n'a été effectuée lors de ce
lancement.

## 2. Recherches

### Amorce — analyse statique du code (2026-12-26, à confirmer)

Premier tour rapide du dépôt, consigné comme pistes à vérifier demain :

- chemins utilisateur XDG/POSIX (`~/.config/ai-studio/settings.toml`,
  `~/.local/share/ai-studio/chats`, `~/thering-runs`) et découverte de `.env` ;
- moteur local PolyStrata : chemins d'interpréteur POSIX (`python/bin/python3`,
  `.venv/bin/python`), mécanisme `STRATA_EXECV`/`execve`, arrêt par signaux ;
- serveur préexistant Console : `ss`, `/proc/<pid>/cmdline`, `os.kill(SIGTERM)` ;
- sandbox filesystem : répertoires protégés POSIX, racine `/`, chemins Windows
  (lecteurs, UNC, flux ADS, jonctions/symlinks) non couverts ;
- sous-processus sans encodage explicite (`text=True`), absence de `tzdata` pour
  `ZoneInfo`, détection des chemins Windows dans `core/images.py` ;
- outillage/tests POSIX : `check.sh`/hook bash, faux exécutables `#!/bin/sh` +
  `chmod`, symlinks, `/tmp`, `HOME`/XDG, `console-ui-check`.

### Brain — à faire demain (priorité 1, skill `documentaliste`)

Recherche **reportée à demain** : interroger le brain dans l'ordre strict du
`SCHEMA.md` (`INDEX.md` → `notes/` → `raw/` → web). Notes candidates repérées
pour point de départ : `subprocess-python.md`, `sandboxing-fichiers-agents.md`,
`validation-racine-sandbox.md`, `serveur-polystrata.md`,
`guide-usage-serveur.md`. Toute source web complémentaire devra être ingérée
dans `brain/raw/` + note avant d'être citée.

### Web / code — à faire demain

Thèmes à creuser et à ingérer dans le brain :

- chemins/config Windows (`Known Folders`, `%APPDATA%`/`%LOCALAPPDATA%`,
  `pathlib`, `expanduser`, `platformdirs`) et emplacement `.env` ;
- processus Windows : Job Objects, `TerminateProcess`,
  `CREATE_NEW_PROCESS_GROUP`, `taskkill`, inventaire PIDs/ports (`psutil`, WMI,
  `Get-NetTCPConnection`) vs `/proc`/`ss` ;
- sandbox Windows : ACL, jonctions, ADS, UNC, chemins longs, AppContainer,
  WSL2 vs Landlock/namespaces ;
- packaging/CI : wheel `uv`, dépendances Windows (`uvicorn[standard]`, `tzdata`),
  encodages console, Node/Vite, Playwright, tests conditionnels ;
- inventaire des usages POSIX restants dans le code et les tests.

## 3. Analyse de faisabilité

À compléter demain à partir des recherches §2 : matrice de support par surface
(Tier 1 / Tier 2 / hors support), risques (sécurité sandbox, maintenance double,
dépendances), coût et alternatives (natif, remote-first, WSL2/Git Bash).

## 4. Proposition

À compléter demain. Options à instruire : Windows **remote-first** (providers
distants + Console, moteur local hors support), Windows **natif complet**
(moteur local + sandbox + contrôle serveurs), **WSL2/Git Bash** pour le dev et
le moteur local.

## 5. Décisions

Aucune décision prise ce soir. Points à trancher après recherches : chemins de
config/état Windows, politique `.env`, niveau de support Windows, sort du moteur
local PolyStrata, politique sandbox Windows, stratégie CI/tests/outillage.

## 6. Implémentation et tests

Aucune implémentation (étude en brouillon).

## 7. Suites possibles

À préciser demain : PRD `core` portabilité runtime, PRD `process` CI/tests/docs,
« quick wins » éventuels (`encoding="utf-8"` des sous-processus, `tzdata`,
détection des chemins Windows dans `images.py`), entrées `BACKLOG.md`.
