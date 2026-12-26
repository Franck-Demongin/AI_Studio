# Source : Module `os` sous Windows — disponibilités et constantes d'environnement

> Dépôt : 2026-12-26 (agent, ETUDE-001 AI Studio « portabilité Windows/Linux »).
> **Immuable.** Extraction curatée fidèle de https://docs.python.org/3/library/os.html
> (consultée via recherche web) ; seuls les faits Windows/large utiles sont archivés.

## Sources d'origine

- https://docs.python.org/3/library/os.html

---

## Disponibilités (Unix vs Windows)

- `os.getpgid`, `os.getpgrp`, `os.getsid`, `os.setsid`, `os.setpgid`,
  `os.killpg` : **Unix uniquement** (`killpg` : Unix, not WASI, not iOS).
- `os.getpid` : toutes plateformes ; `os.getppid` : Unix et Windows (sous
  Windows l'ID du parent peut déjà être réutilisé après sa sortie).
- `os.kill` : Unix, Windows (voir `os.kill` Windows : `CTRL_C_EVENT` et
  `CTRL_BREAK_EVENT` seulement pour processus console ; toute autre valeur =
  `TerminateProcess` avec `sig` comme code de sortie).
- `os.wait` / `os.waitid` / `os.wait3` / `os.wait4` : Unix uniquement ;
  `os.waitpid` : Unix et Windows (sous Windows `pid` est un handle de processus).
- `os.exec*` : Unix et Windows ; `os.fork` / `os.posix_spawn` : POSIX.
- `os.getuid`/`geteuid`, `os.uname`, `os.statvfs`, `os.fwalk`, `dir_fd` : Unix
  uniquement (`dir_fd` ne fonctionne pas sur Windows).
- `os.get_terminal_size`, `os.pipe`, `os.waitpid`, `os.fsync`, `os.truncate`,
  `os.symlink`, `os.link`, `os.remove`, `os.rename`, `os.replace`,
  `os.listdir`, `os.scandir`, `os.mkdir`, `os.rmdir` : disponibles Windows
  (avec sémantiques propres, cf. `raw/2026-12-26-windows-chemins-fichiers-securite.md`).
- `os.getcwdb` : depuis Python 3.8 utilise UTF-8 sous Windows (PEP 529), plus
  la page de code ANSI.

## Environnement et constantes

- `os.environ` : **sous Windows, les clés sont converties en majuscules** (à la
  lecture, l'écriture et la suppression : `environ['monty']` → `MONTY`).
  `os.environb` n'existe que si `supports_bytes_environ` est vrai (faux Windows).
- `os.pathsep` : `;` sous Windows, `:` sous POSIX (séparateur de `PATH`).
- `os.linesep` : `\r\n` sous Windows, `\n` sous POSIX ; la doc recommande de ne
  pas utiliser `os.linesep` comme terminaison en mode texte (écrire `\n`).
- `os.devnull` : `nul` sous Windows, `/dev/null` sous POSIX.
- `os.sep` : `\` sous Windows, `/` sous POSIX ; `os.altsep` = `/` sous Windows,
  `None` sous POSIX.
- `os.name` : `'nt'` sous Windows, `'posix'` sous POSIX.
