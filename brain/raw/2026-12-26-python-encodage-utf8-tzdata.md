# Source : Encodage texte par défaut et données de fuseau (`zoneinfo`) sous Windows/Python

> Dépôt : 2026-12-26 (agent, ETUDE-001 AI Studio « portabilité Windows/Linux »).
> **Immuable.** Extraction curatée fidèle de pages officielles Python (PEP 686,
> docs `zoneinfo`, docs `tzdata`, What's New 3.15) ; exemples omis.

## Sources d'origine

- https://docs.python.org/3/library/subprocess.html (mode texte `Popen`)
- https://docs.python.org/3/library/zoneinfo.html
- https://tzdata.python.org/
- https://peps.python.org/pep-0686/
- https://docs.python.org/3/whatsnew/3.15.html
- https://docs.python.org/3/library/os.html (UTF-8 Mode)

---

## 1. Encodage texte par défaut (avant 3.15)

- En mode texte (`open(..., encoding omis)`, `Path.read_text()`,
  `subprocess(..., text=True)`, `gzip.open`, `logging.FileHandler`, etc.),
  Python utilisait l'encodage de locale (`locale.getpreferredencoding(False)`).
- Sous Windows : page de code ANSI du système (souvent `cp1252` Europe de
  l'Ouest, `cp1251` cyrillique, `cp932` japonais), **pas UTF-8**.
- Sous Linux/macOS : UTF-8 en locale moderne ; `ascii` sous `C`/`POSIX`.
- `subprocess` mode texte : documents Python confirment que sans `encoding`,
  l'encodage par défaut est celui de la locale (ou UTF-8 si UTF-8 mode actif).
- Conséquence : même code → mojibake / `UnicodeDecodeError` / `UnicodeEncodeError`
  entre Windows et Linux quand le texte contient des accents ou emojis.
- `subprocess.run(..., text=True)` sans `encoding=` → décodage selon la locale
  de l'enfant/parents (donc cp1252 sur Windows).

## 2. PEP 686 — UTF-8 mode par défaut (Python 3.15)

- Python 3.15 active le **UTF-8 mode par défaut** : `open`, `io.open`,
  `sys.stdin/stdout/stderr`, fichiers, `os.fsdecode/fsencode`, arguments/env,
  et donc `subprocess(text=True)` utilisent UTF-8 sans argument `encoding`.
- Désactivation possible : variable `PYTHONUTF8=0` ou option `-X utf8=0`
  (uniquement au démarrage).
- `locale.getencoding()` (3.11+) donne l'encodage réel de la locale,
  indépendamment du UTF-8 mode ; `locale.getpreferredencoding()` renvoie `utf-8`
  en UTF-8 mode.
- Pour un code compatible 3.13–3.15+ : **toujours passer `encoding=` explicitement**
  (`"utf-8"`, ou `"locale"` si l'encodage de locale est intentionnel).
- Le PEP cite que « la plupart des systèmes Unix utilisent UTF-8 ; ce changement
  affecte surtout Windows ».
- `-X warn_default_encoding` / `EncodingWarning` (PEP 597) disponible pour
  repérer les appels omettant `encoding=`.

## 3. `zoneinfo` et `tzdata` sous Windows

- `zoneinfo.ZoneInfo(key)` cherche la base IANA dans `TZPATH` (fichiers
  système) puis, à défaut, dans le paquet first-party **`tzdata`** (PyPI).
- **Windows n'a pas de base de fuseaux IANA** (et « aucune localisation bien
  connue » pour `TZPATH` sous Windows) : la doc recommande explicitement de
  **déclarer la dépendance `tzdata`** pour les projets cross-platform qui
  utilisent `zoneinfo`.
- Sans données système ni `tzdata` : `ZoneInfo(key)` lève
  `ZoneInfoNotFoundError` (sous-classe de `KeyError`).
- Le paquet `tzdata` est purement données (fichiers TZif compilés) ;
  organisation `tzdata.zoneinfo.<Region>/<City>`.
- `zoneinfo.available_timezones()`, `TZPATH`, `PYTHONTZPATH` (peut être vide
  pour forcer `tzdata`).

## Contradictions / limites

- Aucune contradiction avec le brain existant (le brain ne documentait ni
  encodage Windows ni `tzdata`).
