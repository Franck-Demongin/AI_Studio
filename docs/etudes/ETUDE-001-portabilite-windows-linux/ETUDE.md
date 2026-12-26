# ETUDE-001 — Portabilité Windows/Linux d'AI Studio

> Mécanisme « Étude » : demandes exploratoires, plus légères qu'un PRD
> (`docs/prds/{core,katia,thering,process}/`). Un ticket n'existe pas ; le
> livrable est le document ci-dessous + l'implémentation si validée.
> Numérotation au lancement (cf. BACKLOG pour le vivier projet). Conduite du
> mécanisme (lancement, cycle de vie, frontière étude-vs-PRD) :
> `docs/etudes/README.md`.

- Référence : ETUDE-001
- État : **validée** (v1 arbitrée — décisions 1–8 actées, aucune implémentation)
- Date : 2026-12-26 (recherches brain/web/code et §2–§4 rédigés le même jour ;
  §5 : décisions 1–8 tranchées par le demandeur)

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

**Séance du 2026-12-26 (soir)** : lancement en brouillon, recherches reportées au
lendemain.

**Séance du 2026-12-26 (reprise)** : recherches brain, web (4 sources + 1
complément, ingérées dans `brain/raw/` et 3 notes créées) et analyse statique du
code effectuées ; §2–§4 rédigés ; §5 laissé ouvert (questions à trancher).

**Séance du 2026-12-26 (arbitrage)** : décisions 1–3 tranchées par le demandeur
(option A remote-first ; moteur local hors support avec documentation Windows
dédiée ; chemins settings conservés via `USERPROFILE`). Question 5 (sandbox)
expliquée.

**Séance du 2026-12-26 (validation v1)** : décisions 4–8 actées
(« Ok, je te suis pour cette v1 ») — sandbox désactivée **fail-closed** hors
Linux ; défauts proposés retenus (`.env`, CI/tests, `tzdata`, découpage).
Étude **validée** ; suites §7 à ouvrir en PRD.

## 2. Recherches

### 2.1 Brain (priorité 1 — requêtes et notes consultées)

Ordre du `SCHEMA.md` respecté (`INDEX.md` → `notes/` → `raw/` → web).

- Brain initial : **aucune connaissance Windows** (les 34 notes sont
  POSIX/Unix ou portables). Notes consultées et pertinentes :
  - [`subprocess-python.md`](../../../brain/notes/subprocess-python.md) —
    signaux POSIX, `SIG_IGN` hérité, groupes de processus (aucun équivalent
    Windows direct) ;
  - [`sandboxing-fichiers-agents.md`](../../../brain/notes/sandboxing-fichiers-agents.md)
    et [`validation-racine-sandbox.md`](../../../brain/notes/validation-racine-sandbox.md) —
    confinement applicatif (`safe_resolve`, containment par composants,
    allowlist, fail-closed, OS : Landlock/bubblewrap/AppArmor/Seatbelt, tous
    POSIX/macOS) ;
  - [`serveur-polystrata.md`](../../../brain/notes/serveur-polystrata.md) —
    cycle de vie du serveur local (`/health`, lancement, arrêt) ;
  - [`integration-fichiers-polystrata.md`](../../../brain/notes/integration-fichiers-polystrata.md) —
    conception des tools fichiers.
- Notes créées par cette étude (ingérées avec les sources web) :
  - [`sous-processus-signaux-windows.md`](../../../brain/notes/sous-processus-signaux-windows.md) ;
  - [`chemins-fichiers-windows.md`](../../../brain/notes/chemins-fichiers-windows.md) ;
  - [`environnement-windows-python.md`](../../../brain/notes/environnement-windows-python.md).
- Sources brutes (`brain/raw/`, immuables) :
  - `2026-12-26-windows-processus-signaux-python.md` (docs Python `subprocess`,
    `signal`, `os.kill`/`os.symlink` ; Microsoft Learn `GenerateConsoleCtrlEvent`,
    groupes console, Job Objects, `TerminateProcess` ; issue CPython #70538) ;
  - `2026-12-26-windows-chemins-fichiers-securite.md` (Microsoft Learn naming
    files/paths/namespaces, file streams ADS, .NET path formats,
    `CreateSymbolicLinkW`, `mklink` ; doc Python `os`) ;
  - `2026-12-26-python-encodage-utf8-tzdata.md` (PEP 686, docs `zoneinfo`/`tzdata`,
    What's New 3.15) ;
  - `2026-12-26-platformdirs-windows-appdata.md` (docs `platformdirs`
    Known Folders/AppData/XDG) ;
  - `2026-12-26-python-os-windows-disponibilites.md` (doc `os` : disponibilités
    Unix/Windows, constantes d'environnement).

### 2.2 Web — faits saillants (détaillés dans les notes brain)

- **Processus/signaux** : Windows n'a pas de signaux POSIX ; `terminate()` et
  `kill()` = `TerminateProcess` (brutal, enfants non tués) ; seul
  `CTRL_BREAK_EVENT` (+ `CREATE_NEW_PROCESS_GROUP`) permet un arrêt coopératif
  console ; Job Objects pour gérer/terminer un arbre (`TerminateJobObject`,
  `KILL_ON_JOB_CLOSE`) ; `start_new_session`, `process_group`, `preexec_fn`,
  `pass_fds` sont POSIX-only ; pas de `/proc` ni `ss`.
- **Chemins** : noms réservés (`CON`, `NUL`, `COM1`…), pas de point/espace final,
  insensibilité à la casse, `MAX_PATH` 260 (ou `\\?\`), UNC, device (`\\?\`,
  `\\.\`), chemins relatifs au lecteur (`D:x`), ADS NTFS (`fichier:stream`),
  symlinks soumis au privilège `SeCreateSymbolicLinkPrivilege` ou Developer Mode,
  jonctions (`mklink /j`), `os.chmod` limité au flag lecture-seule, `os.rename`
  échoue si la cible existe.
- **Environnement Python** : pas de XDG sous Windows → Known Folders/AppData
  (`platformdirs` : `%LOCALAPPDATA%\<author>\<App>`, `roaming` → `%APPDATA%`,
  home = `USERPROFILE`, `HOME` ignoré, redirection MSIX) ; encodage texte par
  défaut = page de code locale jusqu'à Python 3.15 (PEP 686 = UTF-8 par
  défaut) ; `zoneinfo` exige le paquet **`tzdata`** sous Windows
  (`ZoneInfoNotFoundError` sinon).

### 2.3 Code — inventaire statique (vérifié dans le dépôt)

**Chemins / config / état**

- `src/ai_studio/core/settings.py` : chemins XDG codés à la main
  (`XDG_CONFIG_HOME` → `~/.config/ai-studio/settings.toml`,
  `XDG_DATA_HOME` → `~/.local/share/ai-studio/chats`, `AI_STUDIO_RUNS_DIR` ou
  `~/thering-runs`). Sous Windows, `Path.home()` vaut `USERPROFILE` : ces
  chemins « fonctionnent » mais atterrissent dans
  `C:\Users\<user>\.config\...` / `.local\share\...`, hors convention.
- `src/ai_studio/core/filesystem.py` : `_SYSTEM_DIRS` = `/etc`, `/usr`, `/bin`,
  `/sbin`, `/boot`, `/root`, `/proc`, `/sys`, `/dev`, `/var`, `/lib`, `/lib64`
  (chemins POSIX uniquement) ; `_chemins_proteges()` = home `/.ssh`, `/.aws`,
  `/.gnupg`, `/.config`, `/.kube`, `/.local/share/uv`, `settings_path()`,
  `chats_dir()`, `runs_dir()`, `_app_dir()` ; règle du **composant caché**
  (point initial) ; refus de `/` ; recouvrement bidirectionnel ;
  `safe_resolve` (refus absolus/`~`/`..`, symlinks sortants et dangling,
  containment par composants, deny-list `.env`/`.git`/…, revalidation des
  symlinks dans les parcours). Symlinks/jonctions Windows, UNC, ADS, noms
  réservés, lecteurs ne sont pas couverts.
- `src/ai_studio/core/providers_config.py` : écriture atomique
  (`NamedTemporaryFile` dans le dossier cible, `fsync`, `os.chmod(temp,
  st_mode)` dans un `try/except OSError`, `os.replace`) — compatible Windows
  (le `chmod` y est un no-op partiel, avalé).
- `src/ai_studio/thering/runtime/orchestrator.py` :
  `tempfile.mkdtemp(prefix="ai-studio-run-")` (→ `%TEMP%` sous Windows),
  `runs_dir`.
- `src/ai_studio/thering/console/api/config.py` : `web_dist()` (chemin paquet),
  `_settings_stamp` (`stat`), `_provider_token` (`load_dotenv`).
- `src/ai_studio/core/images.py` : **aucune détection spécifique des chemins
  Windows** : règle 1 = la question commence par `/`, `~` ou `.` ; règle 2 =
  token balayé pour une extension image (`_is_pathish` = `"/" in token or
  token.startswith("~")`). Un chemin `C:\...` avec espaces ou un chemin
  absent relatif (« `D:absolument\pas\rien.png` ») n'est pas reconnu comme
  pathish ; `os.access(..., R_OK)` ne reflète pas les ACL Windows.

**Processus / signaux**

- `src/ai_studio/core/server_lifecycle.py` : `Popen(command, cwd, DEVNULL,
  env={..., "STRATA_EXECV": "1"})` ; `stop()` = `terminate()` puis
  `wait(timeout=10)` puis `kill()` (sous Windows les deux = `TerminateProcess` :
  pas de graceful, pas d'arbre). `STRATA_EXECV=1` est un mécanisme propre au
  moteur PolyStrata (`execve` depuis `setup.py`) — comportement Windows non
  documenté ici (moteur hors dépôt).
- `src/ai_studio/thering/console/api/inference.py` :
  `_listening_pids(port)` lance **`ss -ltnpH "sport = :<port>"`** (absent sous
  Windows → `OSError` avalée → `set()` → `stop_preexisting_server` échoue
  « introuvable ») ; lit **`/proc/<pid>/cmdline`** (absent Windows) ;
  `os.kill(pid, SIGTERM)` (= `TerminateProcess`) ; attend la disparition via
  **`Path(f"/proc/{pid}").exists()`** (jamais vrai sous Windows → timeout).
- `src/ai_studio/thering/console/api/run_manager.py` : `Popen(sys.executable,
  "-m", "ai_studio.thering.cli", ..., text=True, stderr=PIPE)` **sans
  `encoding=`** (décodage locale → cp1252 sous Windows en 3.13/3.14) ; arrêt
  coopératif par fichier `STOP` (portable) puis `terminate()/kill()`.
- `src/ai_studio/thering/cli.py` : `signal.signal(signal.SIGTERM,
  _on_sigterm)` sous `if __name__ == "__main__"` → posé sous Windows (attribut
  présent) mais jamais déclenché par un autre processus ; `sys.executable -m`
  portable.
- `src/ai_studio/core/providers_upstream.py` et
  `src/ai_studio/thering/runtime/audit.py` : `subprocess.run(..., text=True)`
  **sans `encoding=`** → même risque d'encodage.

**Encodage / fuseaux**

- `src/ai_studio/core/tools.py` : `ZoneInfo(...)` (`zoneinfo`) —
  `pyproject.toml` ne déclare **pas `tzdata`** ; sous Windows,
  `ZoneInfo("Europe/Paris")` lèverait `ZoneInfoNotFoundError` (le code attrape
  `ZoneInfoNotFoundError` et `ValueError`, donc dégradation contrôlée mais
  fonctionnalité de fuseau indisponible).
- Fichiers texte : quasi tous avec `encoding="utf-8"` explicite (bonne
  pratique, portable 3.13–3.15) ; exceptions = les 4 `text=True` ci-dessus et
  `open("rb")` (binaire, OK).

**Outillage / tests / build**

- `check.sh` (bash), `.githooks/pre-commit` (bash + `.venv/bin/python` ou
  `python3` + `uv run`) → non exécutables tels quels sous Windows (`cmd`/Git
  Bash/WSL requis).
- Tests POSIX : faux exécutables `#!/bin/sh` + `chmod(0o755)`
  (`tests/console/test_console_inference.py`, `tests/core/test_providers.py`),
  `chmod(0o000)` (test illisible, `tests/katia/test_chat.py`), `HOME`/`XDG_*`
  (`tests/core/test_settings.py`), `/tmp` en dur, `SIGTERM`
  (`tests/thering/test_harness_cli.py`), test live `server_lifecycle`.
- Skills : `console-ui-check/scripts/run_check.py` (signaux `SIGINT`/`SIGTERM`,
  défaut `/tmp/console-ui-probe`, `probe.cjs` `/tmp`).
- Frontend Console : Node/npm/Vite/Vitest/Biome — multiplateforme par nature
  (script `lint` avec chemin relatif `cd ../../../../..` + binaire
  `node_modules/.bin/biome` : à vérifier sous Windows/PowerShell où
  `.bin/biome` est un `biome.cmd`).
- Packaging : wheel `uv_build`, dépendances `rich`, `prompt-toolkit`,
  `python-dotenv`, extras `fastapi`, `uvicorn[standard]` (`uvloop` n'est pas
  installé sur Windows par l'extra `standard`, wheels Windows disponibles pour
  le reste — à confirmer par un build réel).

### 2.4 Limites et points non vérifiés (à lever si un PRD suit)

- Aucune exécution réelle sur Windows : tout est statique + documentation.
- Comportement du moteur PolyStrata sous Windows (`STRATA_EXECV`, `setup.sh`,
  chemins `python/bin/python3`, arrêt) **non investigué** (dépôt moteur hors
  périmètre de l'étude).
- Privilège exact requis pour créer une jonction NTFS (non documenté dans la
  source ingérée).
- Wheels Windows réelles (`uv build`, `uvicorn[standard]`, build Vite/Biome),
  Playwright/Firefox pour `console-ui-check`.
- Politique Windows sandbox (ACL, AppContainer, Job Objects) : non ingérée à ce
  stade.

## 3. Analyse de faisabilité

### 3.1 Matrice par surface

| Surface | État pour Windows | Points de friction | Coût estimé |
| --- | --- | --- | --- |
| `core` (HTTP providers, sessions, tools, images) | **Portable avec réserves** | Chemins XDG non conventionnels (`settings.py`), `tzdata` manquant, 4 `subprocess(text=True)` sans `encoding`, détection d'images (`images.py`) non pathish pour `C:\…`/espaces | Faible à moyen |
| CLI KatIA (`katia/cli.py`) | **Portable avec réserves** | `prompt-toolkit`/`rich` OK Windows ; dépend de `core` (images, encoding) | Faible |
| CLI/harness TheRing (`thering/`, `runtime/`) | **Portable avec réserves** | `subprocess(text=True)` (audit), `SIGTERM` coopératif non fonctionnel, sandbox cf. ligne dédiée | Faible à moyen |
| Console API (FastAPI/uvicorn) | **Partiellement portable** | HTTP/UI portable ; contrôle serveur préexistant (`ss`, `/proc`, `SIGTERM`) **cassé** ; `run_manager` encoding | Moyen |
| Console web (React/Vite/Vitest/Biome) | **Portable** | Script npm `lint` à vérifier (`.bin/biome` vs `.cmd`) | Faible |
| Moteur local PolyStrata | **Non portable en l'état** | Dépend d'un moteur externe POSIX (`setup.sh`, `python/bin/python3`, `STRATA_EXECV`/`execve`, signaux) ; hors dépôt → décision de support | Élevé (ou hors support) |
| Sandbox filesystem (`core/filesystem.py`) | **Non portable en l'état** | Hypothèses POSIX partout : `_SYSTEM_DIRS`, composant caché, `/`, pas d'UNC/ADS/noms réservés/jonctions/lecteurs ; pas d'isolation OS Windows (pas de Landlock/AppArmor/bubblewrap) | Élevé (refonte ciblée) |
| Outillage dev/CI/tests | **Non portable en l'état** | `check.sh`/hook bash, ~10 fichiers de tests POSIX (`#!/bin/sh`, `chmod`, `/tmp`, `HOME`/XDG, `/tmp`, `SIGTERM`) | Moyen |
| Packaging wheel | **Probablement portable** | Backend `uv_build`, pure Python + `dist/` ; à confirmer par build Windows | Faible à moyen |

### 3.2 Risques

- **Sécurité de la sandbox** : porter le confinement applicatif sous Windows
  demande une refonte des chemins (UNC, ADS, noms réservés, lecteurs, jonctions)
  et une décision sur l'isolation OS (AppContainer/ACL/Job Object) — un portage
  partiel donnerait une fausse sensation de sécurité.
- **Double plateforme** : maintenir deux sémantiques de process (signaux POSIX
  vs `TerminateProcess`/Job Objects) et deux politiques de chemins augmente la
  surface de test (CI Windows nécessaire pour éviter la dérive).
- **Dépendances** : `tzdata` absent aujourd'hui (correctif trivial) ;
  `uvicorn[standard]` et `uv_build` à vérifier en réel ; MSIX/Store Python
  redirige `AppData` (piège de chemins).
- **Moteur local** : si Windows natif est requis avec moteur local, l'effort se
  déplace hors AI Studio (adaptation moteur PolyStrata) — hors mandat de cette
  étude.
- **Encodage** : en Python 3.13/3.14 sur Windows, les `text=True` sans
  `encoding=` décodent en cp1252 (mojibake/erreur JSON possible sur contenu
  accentué).

## 4. Proposition

Trois options à instruire (aucune tranchée — §5) :

### Option A — Windows **remote-first** (recommandée par l'agent, à valider)

- Support Windows de **Tier 1** pour : `core` (providers distants), CLI KatIA,
  Console web + API (sans le contrôle de serveur local), TheRing CLI.
- **Hors support** sous Windows : moteur local PolyStrata et l'arrêt de serveur
  préexistant (`ss`/`/proc`/SIGTERM) → désactivés explicitement (erreur claire
  « non supporté sous Windows ») ou basculés sur des adaptateurs Windows.
- **WSL2 / Git Bash** documenté pour le dev, les tests et le moteur local
  (équivalent fonctionnel au Linux, coût quasi nul).
- **Quick wins** préalables (portables, bénéfiques aux deux OS) :
  `encoding="utf-8"` sur les 4 `text=True`, dépendance `tzdata`, détection des
  chemins Windows dans `images.py`, garde-fou explicite sur la sandbox
  (`sys.platform != "linux"` → tools fichiers désactivés fail-closed tant que
  non audités, ou politique à trancher).
- Coût : faible à moyen (essentiellement quick wins + garde-fous + doc +
  éventuelle CI Windows minimale).

### Option B — Windows **natif complet**

- Moteur local PolyStrata, contrôle des serveurs préexistants (WMI/PowerShell/
  Job Objects), sandbox Windows (chemins + ACL/AppContainer), tests et `check.sh`
  portés, CI Windows.
- Coût élevé, dépend d'une adaptation du moteur hors dépôt ; ne se justifie que
  si le demandeur veut distribuer l'app complète (moteur local inclus) sur
  Windows natif.

### Option C — Dev Windows via **WSL2 / Git Bash** uniquement

- Windows natif = providers distants + Console web seulement (ou rien de
  garanti), développement et moteur local sous WSL2/Git Bash.
- Coût très faible ; à combiner avec A (A inclut cette documentation).

**Recommandation de l'agent (proposition, veto-able)** : **A** (remote-first +
WSL2 documenté) avec les quick wins listés, puis réévaluation de B par un PRD
dédié si un besoin IRL de moteur local Windows émerge.

## 5. Décisions

Toutes les décisions sont actées (demandeur, 2026-12-26) — **v1 arbitrée**,
aucune question ouverte.

### Décisions actées

1. **Niveau de support Windows = option A (remote-first)** :
   - **Tier 1** : `core` + providers distants, CLI KatIA, Console web + API
     (sans le contrôle de serveur local), CLI/harness TheRing ;
   - **hors support natif** : moteur local PolyStrata, contrôle des serveurs
     préexistants (`ss`/`/proc`/`SIGTERM`) ;
   - **WSL2 / Git Bash** documenté pour le développement, les tests et le moteur
     local (équivalent fonctionnel au Linux) ;
   - quick wins portables inclus dans le périmètre (cf. §7).
2. **Moteur local PolyStrata sous Windows** : **hors support**, mais avec une
   **documentation spécifique à constituer** — installation de PolyStrata sous
   Windows et conséquences pour AI Studio (cf. §7).
3. **Chemins settings/config/état sous Windows** : conserver les chemins
   actuels basés sur `USERPROFILE` (`~/.config/ai-studio/settings.toml`,
   `~/.local/share/ai-studio/chats/`, `~/thering-runs`) — **pas de migration
   vers `platformdirs`/Known Folders**.
4. **Sandbox fichiers sous Windows = désactivation fail-closed** : hors Linux,
   les tools fichiers/sandbox ne sont **pas enregistrés** (aucune exposition),
   avec un message explicite renvoyant à WSL2 ; pas de portage Windows en v1
   (le portage éventuel — chemins Windows + isolation OS — fera l'objet d'un
   PRD dédié si le besoin apparaît).
5. **Politique `.env`** : conserver la sémantique actuelle (recherche
   remontante `python-dotenv`), la documenter pour Windows.
6. **CI / tests / outillage** : CI Windows minimale (lint + pytest unitaires
   conditionnés par `sys.platform`) ; `check.sh` et hook pré-commit documentés
   WSL2 / Git Bash ; WSL2 pour le reste (tests complets, live serveur).
7. **`tzdata`** : dépendance **inconditionnelle** (paquet purement données).
8. **Découpage** : quick wins groupés dans un **PRD `core` court** ; la
   documentation Windows PolyStrata constitue une suite séparée (cf. §7).

## 6. Implémentation et tests

Aucune implémentation (étude en brouillon, aucune décision prise).

## 7. Suites possibles

Décisions v1 actées (§5) — suites à ouvrir en PRD (validation demandeur
requise avant tickets, C-003/C-013) :

1. **PRD `core` — portabilité Windows v1 (quick wins + fail-closed)** —
   [PRD-010](../../prds/core/PRD-010-portabilite-windows-v1/PRD.md) **terminé**
   (6/6 tickets validés, **mergé sur `main`** — merge `9013038`) :
   - `encoding="utf-8"` explicite sur les 4 `subprocess(..., text=True)`
     (`providers_upstream`, `console/api/inference`, `console/api/run_manager`,
     `runtime/audit`) ;
   - dépendance `tzdata` (décision §5 n°7) ;
   - détection des chemins d'image Windows (`images.py` : `C:\…`, lecteurs,
     espaces) ;
   - **désactivation fail-closed de la sandbox hors Linux** (décision §5 n°4 :
     tools non enregistrés + message clair WSL2) ;
   - garde-fou explicite sur le contrôle de serveur local hors POSIX
     (`stop_preexisting_server`/`_listening_pids` : erreur claire « non supporté
     sous Windows », jamais un timeout trompeur).
2. **Documentation Windows (décision §5 n°2)** — PRD `process`/`docs` ou
   implémentation légère : guide d'installation de PolyStrata sous Windows
   (moteur hors support) et conséquences pour AI Studio (ce qui fonctionne sans
   lui, WSL2, limites) ; documentation `check.sh`/hook WSL2-Git Bash et `.env`.
3. **CI GitHub Actions et diffusion des releases** — **PRD-011 terminé**
   (`docs/prds/process/PRD-011-ci-github-actions-releases/`, 3/3 tickets
   validés, branche `feat/ci-github-actions-releases`) : CI multi-OS (dont
   Windows minimale, décision §5 n°6), workflow release déclenché sur tag `v*`
   poussé sur `main` (aucune branche de dev sur le remote), GitHub Release,
   conditionnement des tests POSIX.
4. **Entrées `BACKLOG.md` possibles (hors v1)** : portage complet de la sandbox
   Windows (chemins + isolation OS) ; adaptateur processus Windows (WMI/PowerShell/
   Job Objects) ; `platformdirs`.
5. **Brain à compléter si le sujet avance** : moteur PolyStrata sous Windows,
   isolation OS Windows (ACL/AppContainer/Job Objects), CI Windows/`uv_build`.
