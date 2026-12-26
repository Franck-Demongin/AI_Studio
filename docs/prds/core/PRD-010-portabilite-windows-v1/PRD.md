# PRD-010 — Portabilité Windows v1 : quick wins et garde-fous fail-closed

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/core/PRD-010-portabilite-windows-v1/` (périmètre
> `core`, nature `tech`). Point de reprise global : `STATUS.md`.
> État : **terminé** (2026-12-26 — 6/6 tickets validés, gate `./check.sh` vert ;
> branche `feat/portabilite-windows-v1`, **pas encore mergée** sur `main` ;
> validation IRL Windows restant à faire sur une machine Windows/WSL non
> disponible ici).
> Source : [ETUDE-001 — Portabilité Windows/Linux](../../../etudes/ETUDE-001-portabilite-windows-linux/ETUDE.md)
> (validée 2026-12-26, décisions §5 1–8).

## 1. Contexte et objectif

L'étude **ETUDE-001** (validée le 2026-12-26) a cartographié la portabilité
Windows/Linux du dépôt et retenu l'**option A — remote-first** : sous Windows
natif, AI Studio doit fonctionner pour les providers distants, la CLI KatIA, la
Console web + API (sans le contrôle des serveurs locaux) et la CLI TheRing,
tandis que le moteur local PolyStrata, le contrôle des serveurs préexistants et
la sandbox fichiers sont **hors support** et doivent échouer **explicitement**
(fail-closed) plutôt que se dégrader silencieusement.

L'inventaire statique de l'étude (code vérifié le 2026-12-26) a isolé quelques
points de friction concrets, corrigeables sans refonte :

- **encodage** : `subprocess(..., text=True)` **sans `encoding=`** à quatre
  endroits (`core/providers_upstream.py`, `core/runtime/audit.py`,
  `thering/console/api/run_manager.py`, `thering/console/api/inference.py`) →
  sous Windows (Python 3.13/3.14), décodage dans la page de code locale
  (`cp1252` etc.) au lieu d'UTF-8 ;
- **fuseaux** : `core/tools.py` utilise `zoneinfo.ZoneInfo` mais `pyproject.toml`
  ne déclare pas **`tzdata`** ; Windows n'a pas de base IANA → `ZoneInfo` lève
  `ZoneInfoNotFoundError` ;
- **chemins d'image** : `core/images.py` ne reconnaît comme « pathish » que `/`
  et `~` (`_is_pathish`) ; un chemin Windows `C:\…` ou UNC `\\serveur\…` (et
  la règle 1 « commence par `/ ~ . ») n'est pas reconnu ;
- **sandbox fichiers** : hors Linux, le confinement actuel (`safe_resolve`,
  `_SYSTEM_DIRS` POSIX, règle du composant caché) n'est pas audité pour les
  chemins Windows (lecteurs, UNC, device, noms réservés, ADS, jonctions) → les
  tools fichiers/workspace ne doivent **pas être exposés** hors Linux ;
- **contrôle de serveur préexistant** : `stop_preexisting_server` /
  `_listening_pids` reposent sur `ss`, `/proc/<pid>` et `SIGTERM` (Linux) →
  hors Linux, échouer avec un message clair plutôt qu'un `ss` absent avalé puis
  un timeout trompeur.

**Objectif unique et vérifiable** : sous Windows natif, les surfaces Tier 1
(`core` + providers distants, CLI KatIA, Console web/API sans contrôle de
serveur local, CLI TheRing hors exécution d'agents) fonctionnent sans erreur
d'encodage, de fuseau ni de détection de chemin ; toute capacité non supportée
(sandbox fichiers, contrôle serveur préexistant, runs TheRing exigeant la
sandbox) échoue **explicitement** avec un message actionnable renvoyant à
WSL2 ; **aucune régression** sur Linux (comportement et tests inchangés).

## 2. Périmètre

### Inclus

1. **Encodage explicite des sous-processus**
   - Les quatre appels `subprocess.run(..., text=True)` passent un
     `encoding="utf-8"` explicite (politique d'erreur tranchée §5 pt 2 :
     `errors="replace"` sauf contre-indication) :
     `core/providers_upstream.py` (inventaire `strata models list`),
     `thering/runtime/audit.py` (`git rev-parse`), `thering/console/api/run_manager.py`
     (stderr du run CLI), `thering/console/api/inference.py` (`ss`).
   - Comportement Linux inchangé (UTF-8) ; plus de dépendance à la locale sous
     Windows.

2. **Dépendance `tzdata`**
   - `tzdata` déclaré en dépendance **inconditionnelle** dans `pyproject.toml`
     (ajout via `uv add tzdata`, `uv.lock` mis à jour) — décision ETUDE-001
     §5 n°7.
   - `ZoneInfo(...)` (`core/tools.py`, outil `heure_locale`) fonctionne sous
     Windows sans donnée système.

3. **Détection des chemins d'image Windows (`core/images.py`)**
   - `_is_pathish` reconnaît aussi `\`, une lettre de lecteur (`C:`) et un
     préfixe UNC (`\\`).
   - La règle 1 (question entière commençant par un chemin) reconnaît un chemin
     absolu Windows (lecteur `C:\…`, UNC `\\…)` en plus de `/`, `~`, `.` —
     y compris avec espaces.
   - Tests unitaires : détection pure (plateforme-indépendante) + test avec
     fichier réel sous `tmp_path` (conditionné `sys.platform` si nécessaire) ;
     aucune régression sur `/`, `~`, `.`, les chemins à espaces POSIX.

4. **Sandbox fichiers désactivée fail-closed hors Linux** (décision ETUDE-001
   §5 n°4)
   - Un garde plateforme unique et testable décide si la sandbox est supportée
     (`sys.platform == "linux"` ; proposition §5 pt 3 : fonction publique dans
     `core/filesystem.py`, monkeypatchable en test).
   - **KatIA** : hors Linux, `enregistrer_fs` n'enregistre **aucun** tool
     filesystem (retour `False`), et la CLI affiche un message distinct de
     « non configurée ou invalide » : sandbox non supportée sur cette
     plateforme, renvoi WSL2 (§5 pt 4 pour le libellé exact).
   - **TheRing runtime** : hors Linux, les tools workspace
     (`thering/runtime/poc_tools.py::build_registry` / `workspace_specs`)
     ne sont **pas enregistrés** ; le lancement d'un run d'agents hors Linux
     échoue explicitement au démarrage avec un message clair (WSL2 requis),
     plutôt qu'un run qui échoue en cours faute de `write_file` (§5 pt 1).
   - Aucun autre chemin d'exposition des tools fichiers (les points
     d'enregistrement existants sont inventoriés : `katia/cli.py::_fs_actifs`,
     `thering/runtime/orchestrator.py` via `build_registry`).

5. **Contrôle des serveurs préexistants fail-closed hors Linux**
   - `stop_preexisting_server` (`thering/console/api/inference.py`) lève une
     `ProviderUnavailableError` explicite (« non supporté sur cette plateforme
     — WSL2 requis ») **avant** toute tentative `ss`/`/proc` hors Linux.
   - `_listening_pids` reste Linux-only (comportement documenté) ; plus de
     `ss` absent avalé en `set()` suivi d'un message « introuvable » ou d'un
     timeout trompeur.
   - Tests unitaires via plateforme simulée (`monkeypatch`) — pas de skip.

6. **Tests et non-régression**
   - Nouveaux tests ciblés par module (`tests/core/`, `tests/thering/`,
     `tests/console/`), exécutables sur Linux (simulation plateforme ou
     logique pure) ; tests Windows réels ajoutés si pertinents, conditionnés.
   - Gate `./check.sh` vert (ruff, format, mypy `--strict`, Biome/build/Vitest,
     pytest) ; aucun changement de comportement Linux.

### Exclus (hors périmètre)

- **CI GitHub Actions, workflow de release, GitHub Releases/PyPI** : reportés
  au `BACKLOG.md` (« CI GitHub Actions et diffusion des releases (wheel/sdist) »,
  2026-12-26), après ce PRD.
- **Documentation Windows** (installation de PolyStrata sous Windows,
  conséquences pour AI Studio, WSL2/Git Bash) : suite séparée ETUDE-001 §7 n°2
  (hors de ce PRD).
- **Portage complet de la sandbox Windows** (chemins UNC/ADS/noms réservés/
  jonctions/lecteurs + isolation OS ACL/AppContainer) : hors v1, éventuel PRD
  dédié si le besoin apparaît.
- **Adaptateur processus Windows** (inventaire ports WMI/PowerShell/psutil,
  Job Objects, `CTRL_BREAK_EVENT`) : hors v1 (contrôle serveur local hors
  support).
- **Support du moteur local PolyStrata sous Windows** : hors support (ETUDE-001
  §5 n°2).
- **Migration `platformdirs` / Known Folders** : refusée (ETUDE-001 §5 n°3,
  `USERPROFILE` conservé).
- **Politique `.env`** : sémantique inchangée, documentation seulement (hors
  PRD).
- **Changement de comportement sous Linux** (y compris `check.sh`/hook).

## 3. Contraintes techniques

- **Stack** : Python ≥ 3.13, `uv` ; dépendances ajoutées via `uv add`
  uniquement — seule nouvelle dépendance autorisée : `tzdata` (paquet purement
  données). Aucune dépendance tierce supplémentaire.
- **Architecture** (`docs/ARCHITECTURE.md`, `tests/test_architecture.py`) :
  `core` n'importe ni `katia` ni `thering` ; `katia` n'importe pas `thering` ;
  `thering` n'importe pas `katia` ; pas de `sys.path`, pas de nom/chemin legacy.
  Le garde plateforme vit dans `core` (utilisable par `core`, `katia` et
  `thering`).
- **Qualité** : ruff + format (88), `mypy --strict`, docstrings Google,
  annotations complètes, tests un fichier par module, pas de code mort ni de
  TODO non daté ; gate unique `./check.sh` (l'ordre frontend → pytest est
  imposé par le test wheel).
- **Références** : C-012 — dans le code, toute référence à ce PRD ou à
  l'étude est qualifiée (« PRD-010 AI Studio », « ETUDE-001 AI Studio ») ou par
  chemin `docs/prds/…`.
- **Versionning** : version `0.1.0` inchangée (aucun tag sans décision de
  release).
- **Portabilité du code** : passer `encoding="utf-8"` explicitement partout où
  un flux texte est décodé (compatible 3.13–3.15, PEP 686) ; ne pas dépendre de
  la locale ; écrire les nouveaux tests de logique plateforme de façon à ce
  qu'ils s'exécutent sous Linux (simulation `monkeypatch`, pas de skip inutile).

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Portage complet de la sandbox Windows (chemins UNC/ADS/noms réservés/jonctions + isolation OS ACL/AppContainer) | hors PRD — à verser au `BACKLOG.md` | v1 = fail-closed ; PRD dédié si besoin IRL |
| Adaptateur processus Windows (WMI/PowerShell/psutil, Job Objects, `CTRL_BREAK_EVENT`) | hors PRD — à verser au `BACKLOG.md` | requis seulement si contrôle serveur local Windows |
| CI GitHub Actions + release wheel/sdist (GitHub Releases/PyPI) | déjà au `BACKLOG.md` (2026-12-26) | après ce PRD |
| Documentation Windows (PolyStrata hors support, WSL2/Git Bash, `.env`) | suite séparée ETUDE-001 §7 n°2 | hors PRD-010 |
| `platformdirs` / Known Folders | rejeté | décision ETUDE-001 §5 n°3 : `USERPROFILE` conservé |
| Détection Windows des chemins hors images (ex. `~`/`HOME`) | non retenu | pas de besoin identifié en v1 |

## 5. Points ouverts

**Décisions de cadrage héritées d'ETUDE-001 (validée 2026-12-26, non
rediscutées)** : option A remote-first ; moteur local PolyStrata hors support
(+ documentation séparée) ; chemins settings via `USERPROFILE` ; sandbox
désactivée fail-closed hors Linux ; `.env` inchangé ; CI Windows minimale
reportée au `BACKLOG.md` ; `tzdata` inconditionnel ; quick wins groupés dans ce
PRD `core`.

Points restant à confirmer à la validation (aucun n'empêche la rédaction des
tickets ; propositions de l'agent) :

1. **Comportement TheRing hors Linux** — *arbitrage* : hors Linux, les tools
   workspace étant désactivés fail-closed, un run d'agents ne peut pas produire
   d'artefact. **Proposition** : refus explicite au **lancement** du run
   (erreur claire « sandbox fichiers non supportée sur cette plateforme —
   utiliser WSL2 »), pas d'échec en cours de run ; les commandes TheRing hors
   exécution d'agents (replay, rapport, calibration) restent disponibles.
2. **Politique d'erreur des sous-processus texte** — *non bloquant* :
   **Proposition** : `encoding="utf-8", errors="replace"` sur les quatre
   appels (logs/stderr/`ss`/JSON ; les JSON restent validés et une erreur de
   décodage donne le message d'erreur explicite déjà prévu).
3. **API du garde plateforme** — *non bloquant* : **Proposition** : fonction
   publique `sandbox_supported() -> bool` dans `core/filesystem.py`
   (`sys.platform == "linux"`), monkeypatchable en test, utilisée aux points
   d'enregistrement (`enregistrer_fs`, `poc_tools`) et par le garde CLI/Console.
4. **Libellé du message KatIA CLI** — *non bloquant* : **Proposition** : ligne
   discrète (style `dim`) : « filesystem : sandbox non supportée sur cette
   plateforme (Windows) — utiliser WSL2 — tools filesystem indisponibles »,
   distincte du message « sandbox non configurée ou invalide ».
5. **Périmètre du gate plateforme** — *non bloquant* : **Proposition** :
   `sys.platform == "linux"` strict (macOS également fail-closed, seule
   plateforme validée en Linux).

**Validation (2026-12-26, demandeur)** : PRD **validé** ; points 1–5 confirmés
tels que proposés (refus explicite au lancement d'un run TheRing hors Linux ;
`encoding="utf-8", errors="replace"` ; `sandbox_supported()` dans
`core/filesystem.py` ; message KatIA dédié + WSL2 ; gate strict
`sys.platform == "linux"`). Tickets créés : TICKET-01 à TICKET-06 (C-013).
