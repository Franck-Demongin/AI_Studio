---
type: concept
title: Chemins de fichiers Windows — pièges (UNC, ADS, noms réservés, symlinks/jonctions)
summary: Chemins Windows : UNC, ADS, noms réservés, symlinks/jonctions — le confinement POSIX ne se transpose pas.
tags: [windows, chemins, filesystem, securite, sandbox, portabilite]
created: 2026-12-26
updated: 2026-12-26
sources: [raw/2026-12-26-windows-chemins-fichiers-securite.md]
---

# Chemins de fichiers Windows

> Concept général dérivé des docs Microsoft Learn et de la doc Python :
> [source brute](../raw/2026-12-26-windows-chemins-fichiers-securite.md).
> Application au confinement : [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md),
> [validation-racine-sandbox](validation-racine-sandbox.md).

## Formes de chemins et normalisation

- Absolus : lecteur `C:\…`, **UNC** `\\serveur\partage\…`, **device**
  `\\?\…` (littéral, saute la normalisation) et `\\.\…` (device normalisé).
- Relatifs : `.\x`, `..\x`, racine du lecteur courant `\x`, et **relatif au
  lecteur** `D:fichier` (relatif au répertoire courant de D — piège classique).
- Normalisation Win32 (implicite) : `/` → `\`, résolution `.`/`..`, suppression
  des espaces et points finaux, application du répertoire courant.
- Le préfixe `\\?\` désactive la normalisation et la limite `MAX_PATH` (260) :
  **jamais à accepter d'une entrée non fiable**.
- Insensibilité à la casse par défaut (sauf activation par dossier sur NTFS).

## Pièges de noms

- **Noms réservés** dans tout répertoire, même avec extension : `CON`, `PRN`,
  `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9` → device, pas fichier.
- Pas de point ni d'espace final (conséquence de la normalisation : un nom
  suffixé de point/espace se normalise sans eux).
- Caractères interdits `< > : " / \ | ? *`, NUL, codes 1–31.
- Longueur `MAX_PATH` 260 par défaut ; nom de composant ≤ 255.

## Alternate Data Streams (ADS)

- NTFS : un fichier porte un stream par défaut `$DATA` sans nom et des streams
  nommés `fichier:nom:$DATA` (ex. `doc.pdf:payload.exe`).
- Un `:` dans un segment de chemin relatif est donc soit un ADS, soit un chemin
  relatif au lecteur (`C:x`) ; à refuser dans une sandbox Windows.

## Liens, jonctions et permissions

- **Symlink** : création nécessite `SeCreateSymbolicLinkPrivilege` (admin) ou
  **Developer Mode** (`SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE`, Windows 10
  Creators Update+). `os.symlink` lève `OSError` sinon.
- **Jonction** (`mklink /j`) : reparse point de répertoire distinct des
  symlinks (`isjunction()` / `st_reparse_tag`) ; à traiter comme un lien
  sortant possible (le privilège requis à la création n'est pas documenté dans
  la source ingérée — à vérifier).
- Python : `os.lstat` / `os.stat(follow_symlinks=False)` ne suivent plus les
  reparse points « name surrogate » (symlinks **et jonctions**) ; en 3.12
  `os.path.isjunction()` / `DirEntry.is_junction()` ; `st_reparse_tag` (3.8+)
  type du reparse point.
- `os.chmod` sous Windows : **seul le flag lecture-seule** est applicable ; les
  bits POSIX sont ignorés (impossible d'exprimer « lecture seule sauf moi » via
  `chmod`).
- `os.mkdir(mode=0o700)` : ACL restreinte appliquée depuis Python 3.13.
- `os.rename` lève `FileExistsError` si la cible existe ; `os.replace` écrase.
- Supprimer un fichier ouvert peut lever `PermissionError`.
- `dir_fd` et `os.fwalk` indisponibles sous Windows.

## Conséquences pour le confinement applicatif (`safe_resolve`)

- Les hypothèses POSIX (séparateur `/`, racine `/`, liste de répertoires
  système `/etc`, `/usr`, `/bin`…) ne couvrent pas Windows : il faudrait
  inventorier les protections Windows (dossiers système, `Program Files`,
  `Windows`, `ProgramData`, dossiers utilisateur sensibles `AppData`, etc.).
- Un contrôle de containment doit considérer : lecteurs, UNC, device `\\?\` /
  `\\.\`, ADS, noms réservés, points/espaces finaux, casse, jonctions et
  symlinks — et non seulement `..` et le préfixe de chaîne.
- La règle « composant caché » (point initial) est POSIX : sur Windows, un
  fichier/dossier caché porte un attribut (`FILE_ATTRIBUTE_HIDDEN` — *inférence*
  hors source brute), pas un point.
- Les tests négatifs existants (`/etc/x`, `~`, symlink sortant) ne suffisent pas
  sous Windows ; il faut des cas Windows dédiés (UNC, ADS, device, noms
  réservés, jonction sortante).
