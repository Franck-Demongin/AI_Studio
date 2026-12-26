# LOG — second cerveau (brain/)

Journal chronologique append-only. Format : `## [AAAA-MM-DD] <op> | <titre>`,
op ∈ {ingest, query, lint, revise, init}.

## [2026-12-25] init | Reboot AI Studio — brain transporté du legacy PolyStrata

Base recréée dans AI Studio (`/home/franck/Dev/python/AI_Studio`) à partir du
brain du legacy PolyStrata gelé (tag `legacy-final`, cf. `docs/LEGACY.md`,
ETUDE-009 §5.5) : `SCHEMA.md` adapté (AI Studio), skills `documentaliste` et
`relecteur` adaptés (chemins, `.githooks/pre-commit`), `raw/` copié tel quel
(22 sources immuables), `notes/` copié (34 notes — connaissance réutilisable
conservée). `INDEX.md` régénéré. Curation : les références historiques aux
`PRD-NNN` / `ETUDE-NNN` du legacy (citées dans certaines notes) restent
consultables dans le dépôt legacy ; le mapping des chemins de modules legacy vers
`ai_studio.*` sera précisé au fil du portage (PRD-001). Lint : voir `lint.py`.

## [2026-12-26] ingest | Windows — processus, signaux et sous-processus (Python + Win32)

Recherche ETUDE-001 (portabilité Windows/Linux) : ingestion de la source
`raw/2026-12-26-windows-processus-signaux-python.md` (docs Python
`subprocess`/`signal`/`os`, Microsoft Learn `GenerateConsoleCtrlEvent`, groupes
console, Job Objects, `TerminateProcess`, discussion CPython #70538). Note
créée : `notes/sous-processus-signaux-windows.md` ; lien ajouté depuis
`notes/subprocess-python.md`.

## [2026-12-26] ingest | Windows — chemins de fichiers, ADS et symlinks/jonctions

Recherche ETUDE-001 : ingestion de la source
`raw/2026-12-26-windows-chemins-fichiers-securite.md` (Microsoft Learn naming
files/paths/namespaces, file streams, .NET path formats, CreateSymbolicLinkW,
mklink ; docs Python `os`). Note créée : `notes/chemins-fichiers-windows.md` ;
liens ajoutés depuis `notes/sandboxing-fichiers-agents.md` et
`notes/validation-racine-sandbox.md`.

## [2026-12-26] ingest | Environnement Python sous Windows — AppData/platformdirs, encodage, tzdata

Recherche ETUDE-001 : ingestion de `raw/2026-12-26-platformdirs-windows-appdata.md`
et `raw/2026-12-26-python-encodage-utf8-tzdata.md` (docs `platformdirs`, PEP 686,
docs `zoneinfo`/`tzdata`, What's New 3.15). Note créée :
`notes/environnement-windows-python.md` ; liens ajoutés depuis
`notes/subprocess-python.md` et `notes/validation-racine-sandbox.md`.

## [2026-12-26] ingest | Module `os` sous Windows — disponibilités et constantes d'environnement

Complément de traçabilité (correction relecture ETUDE-001) : ingestion de
`raw/2026-12-26-python-os-windows-disponibilites.md` (docs `os` : disponibilités
Unix/Windows, `os.environ` en majuscules sous Windows, `pathsep`/`linesep`/
`devnull`/`sep`/`altsep`, `getcwdb` UTF-8 PEP 529). Citée par
`notes/sous-processus-signaux-windows.md` et `notes/environnement-windows-python.md`.


## [2026-12-26] revise | Corrections relecture — notes portabilité Windows

Corrections du message de relecture appliquées : source
`raw/2026-12-26-python-os-windows-disponibilites.md` ajoutée aux `sources` de
`sous-processus-signaux-windows.md` et `environnement-windows-python.md` ;
repères d'inventaire PIDs/ports marqués *inférence hors source brute* ;
affirmations non sourcées de `chemins-fichiers-windows.md` retirées ou marquées
(privilège jonction → à vérifier, attribut caché → inférence, normalisation des
points/espace → conséquence explicitée).
