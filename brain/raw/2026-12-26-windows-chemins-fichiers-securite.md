# Source : Chemins de fichiers, streams NTFS et liens sous Windows (Microsoft Learn + docs Python)

> Dépôt : 2026-12-26 (agent, ETUDE-001 AI Studio « portabilité Windows/Linux »).
> **Immuable.** Extraction curatée fidèle des pages officielles Microsoft Learn
> et docs.python.org ; exemples de code omis.

## Sources d'origine

- https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file
- https://learn.microsoft.com/en-us/windows/win32/fileio/file-streams
- https://learn.microsoft.com/en-us/dotnet/standard/io/file-path-formats
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createsymboliclinkw
- https://learn.microsoft.com/en-us/windows/win32/fileio/creating-symbolic-links
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/mklink
- https://docs.python.org/3/library/os.html (`symlink`, `stat`/`lstat`, `chmod`, `mkdir`, `chdir`)

---

## 1. Noms de fichiers et répertoires

- Séparateur de composants : `\` (le `/` est un séparateur alternatif
  `altsep` côté Python ; la normalisation Win32 convertit `/` en `\`).
- Insensible à la casse par défaut (NTFS peut activer la sensibilité par dossier
  depuis Windows 10, hors défaut).
- Caractères interdits : `< > : " / \ | ? *`, NUL, codes 1–31.
- **Noms réservés** (dans tout répertoire, y compris avec extension) : `CON`,
  `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9` (+ `COM¹`/`LPT²` etc. selon
  Microsoft). Ex. `NUL.txt` = `NUL`, `CON.pdf` = device `CON`.
- **Pas de point ni d'espace final** dans un nom de fichier/répertoire (bien que
  le FS le supporte parfois ; le shell/UI les retire). Un point en tête est
  valide (`.temp`).
- Longueur : `MAX_PATH` = 260 caractères par défaut ; suppression possible via
  registre/Group Policy (Windows 10 1607+), ou préfixe `\\?\` (jusqu'à 32 767).

## 2. Formes de chemins et normalisation

- Chemins absolus : lecteur `C:\...`, UNC `\\serveur\partage\...`, device
  `\\?\...` (littéral, saute la normalisation) ou `\\.\...` (device normalisé).
- Chemins relatifs : `.\x`, `..\x`, relatifs racine du lecteur courant `\x`,
  **relatifs au lecteur** `D:fichier` (relatif au répertoire courant propre au
  lecteur D, source classique de bug).
- Normalisation Win32 (implicite pour toute API) : convertit `/` en `\`,
  résout `.` et `..`, retire les espaces et points de fin de composant/chemin
  (sauf préfixe `\\?\`), applique le répertoire courant aux chemins relatifs.
- Types identifiés avant normalisation : device (`\\?`, `\\.`), UNC (`\\`),
  DOS absolu (`C:\`), device legacy (`CON`, `LPT1`), etc.
- `\\?\` : normalisation et vérification `MAX_PATH` désactivées ; ne permet pas
  `..` normalisé ; à ne jamais laisser fournir par une entrée non fiable.

## 3. Streams NTFS (Alternate Data Streams)

- Un fichier NTFS est une collection d'attributs/streams ; le contenu par défaut
  est le stream `$DATA` **sans nom**.
- Un stream nommé s'écrit `fichier:nom_du_stream:$DATA` (ex.
  `myfile.dat:stream1:$DATA`, `report.pdf:payload.exe`).
- Les caractères valides pour un nom de fichier le sont aussi pour un stream.
- Un nom de fichier d'un seul caractère est ambigu avec une lettre de lecteur
  (préfixer `.\` ou un chemin absolu).
- Les colons dans un chemin relatif permettent donc : ADS (`fichier:stream`) ou
  chemin relatif au lecteur (`C:fichier`).

## 4. Liens symboliques, jonctions et privilèges

- NTFS supporte les liens symboliques depuis Vista ; `CreateSymbolicLinkW`
  (flag `SYMBOLIC_LINK_FLAG_DIRECTORY` pour un dossier).
- **Créer un symlink** : nécessite le privilège `SeCreateSymbolicLinkPrivilege`
  (ou processus élevé administrateur) ; depuis Windows 10 Creators Update,
  **Developer Mode** + flag `SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE`
  permet à un utilisateur non élevé de créer des symlinks.
- Python `os.symlink` : même contrainte (`OSError` si non privilégié et Dev Mode
  absent).
- `mklink [[/d] | [/h] | [/j]] <lien> <cible>` : `/j` crée une **jonction de
  répertoire** (reparse point), distincte d'un symlink.
- Les liens relatifs sont limités à un même volume.
- Python : `os.stat(..., follow_symlinks=False)` / `os.lstat` ne suivent plus
  les reparse points « name surrogate » (symlinks et **jonctions**) ; Python
  3.12 ajoute `os.path.isjunction()` et `os.DirEntry.is_junction()` ;
  `stat_result.st_reparse_tag` (3.8+) identifie le type de reparse point.
- Suppression : supprimer le lien lui-même (`DeleteFile`/`RemoveDirectory`),
  pas la cible.

## 5. Permissions Windows et API Python concernées

- `os.chmod` sous Windows : **seul le flag lecture-seule** est réglable
  (`stat.S_IWRITE` / `stat.S_IREAD`) ; les autres bits sont ignorés. Défaut
  `follow_symlinks=False` sous Windows.
- `os.mkdir(path, mode=0o700)` : depuis Python 3.13, sous Windows, un mode
  `0o700` applique une ACL restreinte à l'utilisateur courant et aux
  administrateurs ; les autres valeurs de `mode` sont ignorées.
- `os.rename` : sous Windows, si `dst` existe, `FileExistsError` est toujours
  levée (pas d'écrasement silencieux comme sur POSIX) ; `os.replace` écrase.
- `os.remove` d'un fichier en cours d'utilisation peut lever `PermissionError`
  sous Windows.
- `dir_fd` et `os.fwalk` ne fonctionnent pas sous Windows.

## Contradictions / limites

- Aucune contradiction avec le brain existant ; à croiser avec
  `sandboxing-fichiers-agents.md` (hypothèses POSIX pour `safe_resolve`).
