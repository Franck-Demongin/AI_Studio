---
type: concept
title: Environnement Python sous Windows — dossiers utilisateur, encodage texte, fuseaux
summary: Windows : AppData/Known Folders (pas XDG), encodage locale avant 3.15, tzdata requis pour zoneinfo.
tags: [windows, python, platformdirs, appdata, encodage, utf-8, tzdata, portabilite]
created: 2026-12-26
updated: 2026-12-26
sources: [raw/2026-12-26-platformdirs-windows-appdata.md, raw/2026-12-26-python-encodage-utf8-tzdata.md, raw/2026-12-26-python-os-windows-disponibilites.md]
---

# Environnement Python sous Windows

> Faits dérivés de la doc `platformdirs` et des pages officielles Python :
> [dossiers utilisateur](../raw/2026-12-26-platformdirs-windows-appdata.md),
> [encodage et fuseaux](../raw/2026-12-26-python-encodage-utf8-tzdata.md).
> Sandbox et racine : [validation-racine-sandbox](validation-racine-sandbox.md).

## Dossiers utilisateur : XDG vs Windows

- Linux suit XDG : `~/.config`, `~/.local/share`, `~/.cache`, `~/.local/state`.
- **Windows n'a pas de convention XDG** : les répertoires usuels sont les
  Known Folders (`AppData\Local`, `AppData\Roaming`, `ProgramData`, Documents…),
  résolus via Shell/registre/variables `LOCALAPPDATA`, `APPDATA`, `USERPROFILE`.
- `platformdirs` (bibliothèque tierce) encapsule les deux :
  - Linux : `~/.local/share/<App>`, `~/.config/<App>`, `~/.cache/<App>` ;
  - Windows : `%LOCALAPPDATA%\<author>\<App>` (data et config confondus par
    défaut ; `roaming=True` → `%APPDATA%`), `...\<App>\Cache`, `...\<App>\Logs`,
    `...\AppData\Local\Temp\<author>\<App>` pour le runtime.
  - `appauthor=False` supprime le niveau éditeur (`App\App` sinon).
  - Home Windows : `USERPROFILE` (puis `HOMEDRIVE`+`HOMEPATH`) ; **`HOME` ignoré**.
  - Surcharge : `WIN_PD_OVERRIDE_*` (Windows n'a pas de convention par app).
- **MSIX / Python Microsoft Store** : les fichiers écrits sous `AppData` sont
  redirigés vers
  `AppData\Local\Packages\PythonSoftwareFoundation.Python.3.X_<hash>\LocalCache\...`.
  Le chemin logique `AppData` n'est pas visible des autres programmes ; pour le
  chemin réel, créer puis `os.path.realpath()`.
- Conséquence : un code qui code en dur `Path.home()/".config"` ou
  `XDG_CONFIG_HOME` stocke ses données dans un emplacement non conventionnel
  (souvent caché) sous Windows, et le dossier de config ne joue pas le rôle
  protégé attendu.

## Encodage texte

- Avant Python 3.15 : `open()` sans `encoding=` (et `Path.read_text`,
  `subprocess(..., text=True)` sans `encoding=`) utilise l'encodage de locale ;
  sous Windows, la **page de code ANSI** (`cp1252` Europe de l'Ouest, `cp1251`
  cyrillique, `cp932` japonais) — pas UTF-8.
- Linux moderne : UTF-8 (mais `ascii` en locale `C`/`POSIX`).
- **Python 3.15 (PEP 686)** : UTF-8 mode par défaut — I/O texte, stdio, pipes et
  `subprocess(text=True)` deviennent UTF-8 partout, sauf `PYTHONUTF8=0` /
  `-X utf8=0`.
- Projet AI Studio (requires-python >= 3.13) : pour être portable 3.13–3.15+,
  passer `encoding=` explicitement partout (recommandation PEP 686) ; sinon
  risque de mojibake/décodage sur Windows en 3.13/3.14.
- `locale.getencoding()` (3.11+) donne l'encodage réel de la locale hors
  UTF-8 mode.
- `-X warn_default_encoding` / `PYTHONWARNDEFAULTENCODING` émet `EncodingWarning`
  sur les appels sans `encoding`.

## Fuseaux horaires (`zoneinfo`)

- `ZoneInfo(key)` lit la base IANA système (`TZPATH`) puis, à défaut, le paquet
  **`tzdata`** de PyPI.
- **Windows n'a pas de base IANA** : sans `tzdata`, `ZoneInfo(...)` lève
  `ZoneInfoNotFoundError`.
- La doc Python recommande de déclarer `tzdata` comme dépendance pour toute
  application cross-platform qui utilise `zoneinfo`.
- Le paquet est purement données (fichiers TZif), aucune extension compilée.

## Autres points d'environnement

- Variables d'environnement : sous Windows, `os.environ` normalise les clés en
  **majuscules** (`os.environ['monty']` → `MONTY`).
- Arguments séparés `PATH` par `;` (`os.pathsep`) sous Windows, `:` sous POSIX.
- `os.path.devnull` = `nul` sous Windows, `/dev/null` sous POSIX (ne pas coder
  `/dev/null` en dur).
- Ligne de commande : `os.linesep` = `\r\n` sous Windows (ne pas l'écrire en
  mode texte, utiliser `\n`).
