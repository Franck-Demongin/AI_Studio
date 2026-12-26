# Source : Processus, signaux et sous-processus sous Windows (Python + Win32)

> Dépôt : 2026-12-26 (agent, ETUDE-001 AI Studio « portabilité Windows/Linux »).
> **Immuable.** Extraction curatée fidèle des pages officielles (docs.python.org,
> docs Microsoft Learn) consultées via recherche web ; les exemples complets
> sont omis, seuls les faits documentés sont archivés.

## Sources d'origine

- https://docs.python.org/3/library/subprocess.html
- https://docs.python.org/3/library/signal.html
- https://docs.python.org/3/library/os.html (`os.kill`, `os.symlink`, `os.chmod`, `os.mkdir`)
- https://learn.microsoft.com/en-us/windows/console/generateconsolectrlevent
- https://learn.microsoft.com/en-us/windows/console/console-process-groups
- https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects
- https://learn.microsoft.com/en-us/windows/win32/procthread/terminating-a-process
- https://github.com/python/cpython/issues/70538 (discussion/docs Windows `signal`/`os.kill`)

---

## 1. `subprocess` sous Windows (docs Python)

- Sur Windows, `Popen` passe par `CreateProcess()` (POSIX : `execvpe`).
- Paramètres **POSIX uniquement** : `preexec_fn`, `restore_signals`, `pass_fds`,
  `start_new_session` (`setsid()`), `process_group` (`setpgid()`), `group`,
  `extra_groups`, `user`, `umask`. Paramètres **Windows uniquement** :
  `startupinfo`, `creationflags` (passer `creationflags` sur POSIX lève
  `ValueError`, et `preexec_fn` sur Windows lève `ValueError`).
- `args` séquence → converti en chaîne selon les règles MS C runtime
  (`list2cmdline`) ; `shell=True` utilise `COMSPEC` (`cmd.exe /c`).
- Résolution de l'exécutable : avec `shell=False`, sous Windows `cwd` ne
  surcharge pas le répertoire courant et `env` ne surcharge pas `PATH` ; la doc
  recommande un chemin complet ou `shutil.which()`.
- `env` : sous Windows, fournir `SystemRoot` / `SystemDrive` (nécessaires à
  beaucoup de programmes).
- `Popen.terminate()` : envoie `SIGTERM` sur POSIX ; **sous Windows appelle
  `TerminateProcess()`**. `Popen.kill()` : `SIGKILL` sur POSIX ; sous Windows
  **alias de `terminate()`**.
- `Popen.send_signal()` : sous Windows, `SIGTERM` est un alias de `terminate()`;
  `CTRL_C_EVENT` / `CTRL_BREAK_EVENT` uniquement vers un processus lancé avec
  `CREATE_NEW_PROCESS_GROUP`. Un nouveau groupe ignore `CTRL_C_EVENT` sauf si
  le processus le réactive via `SetConsoleCtrlHandler()` ; `CTRL_BREAK_EVENT`
  est plus fiable.
- `Popen.wait(timeout=...)` : sous Windows utilise `WaitForSingleObject`.
- `returncode` : négatif = tué par signal, **POSIX uniquement** (Windows ne
  produit pas de code négatif).
- `creationflags` notables : `CREATE_NEW_PROCESS_GROUP`, `CREATE_NO_WINDOW`,
  `DETACHED_PROCESS`, `CREATE_BREAKAWAY_FROM_JOB`.
- Fenêtre console : un programme console sans parent console ouvre une fenêtre ;
  `CREATE_NO_WINDOW` l'empêche.
- Sécurité : sous Windows, les fichiers `.bat` / `.cmd` peuvent être lancés par
  le système via un shell quels que soient les arguments passés (gh-114539).

## 2. `TerminateProcess` / terminaison d'un processus (Microsoft Learn)

- `TerminateProcess` termine **immédiatement** tous les threads du processus,
  sans exécuter de code de terminaison, sans notifier les DLL détachées.
  L'ExitProcess est le chemin propre (DLL notifiées, handlers exécutés).
- **La terminaison d'un processus ne termine pas ses processus enfants** :
  l'arbre de processus survivrait. Il faut s'en charger (Job Object ou
  équivalent).
- Un processus peut se terminer via `ExitProcess`, dernier thread, ou
  `TerminateProcess` appelé par un autre processus.

## 3. Groupes de processus console et `GenerateConsoleCtrlEvent` (Microsoft Learn)

- `CREATE_NEW_PROCESS_GROUP` fait du nouveau processus la racine d'un groupe
  console ; le groupe inclut tous ses descendants.
- `GenerateConsoleCtrlEvent(dwCtrlEvent, dwProcessGroupId)` :
  - `CTRL_C_EVENT` : ne peut pas être limité à un groupe précis (ignoré par un
    groupe ciblé) ;
  - `CTRL_BREAK_EVENT` : délivré au groupe ciblé ;
  - `dwProcessGroupId` = PID du processus créé avec
    `CREATE_NEW_PROCESS_GROUP` ; `0` = tous les processus partageant la console
    de l'appelant ;
  - seuls les processus du groupe qui **partagent la même console** que
    l'appelant reçoivent le signal ;
  - un processus peut ignorer `CTRL_C` via l'attribut héritable
    `SetConsoleCtrlHandler` ; `CTRL_BREAK` appelle toujours les handlers.

## 4. `signal` sous Windows (docs Python + issue CPython #70538)

- `signal.signal()` sous Windows : seulement `SIGABRT`, `SIGFPE`, `SIGILL`,
  `SIGINT`, `SIGSEGV`, `SIGTERM`, `SIGBREAK` (sinon `ValueError`).
- `SIGKILL`, `SIGHUP`, `SIGCHLD`, etc. : `Availability: Unix` (absents).
- `SIGTERM` n'est pas un signal système : un handler `SIGTERM` posé sous
  Windows n'est jamais appelé par un autre processus ; `os.kill(pid, SIGTERM)`
  (ou toute valeur autre que `CTRL_C_EVENT`/`CTRL_BREAK_EVENT`) appelle
  `TerminateProcess` (mort sans préavis, code de sortie = valeur du signal).
- Seuls `SIGINT` et `SIGBREAK` peuvent être envoyés par un autre processus, et
  seulement vers un processus console (via événements console).
- `os.kill` sous Windows : `CTRL_C_EVENT` et `CTRL_BREAK_EVENT` sont les deux
  seuls signaux « console » ; toute autre valeur tue inconditionnellement via
  `TerminateProcess` avec `sig` comme code de sortie.
- Limites : les événements console se délivrent sur un thread dédié créé par le
  système (pas le thread principal) ; ciblage par groupe de processus, pas par
  PID individuel (d'où la confusion d'`uvicorn` en mode reload).
- `SIGINT`/`SIGBREAK` seuls utiles en Python pur ; `SIGABRT`/`SIGFPE`/`SIGILL`/
  `SIGSEGV` passent par SEH et sont incompatibles avec le traitement différé
  des handlers Python (utiliser `faulthandler`).

## 5. Job Objects (Microsoft Learn)

- Un Job Object regroupe des processus comme une unité : limites (mémoire, CPU,
  priorité, temps) et terminaison groupée.
- `CreateJobObject` + `AssignProcessToJobObject` ; l'association est
  irréversible ; jobs imbriqués depuis Windows 8 / Server 2012.
- Par défaut, **les processus enfants créés par `CreateProcess` rejoignent le
  job** (sauf `Win32_Process.Create` ou limites `JOB_OBJECT_LIMIT_BREAKAWAY_OK` /
  `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`).
- `TerminateJobObject` termine tous les processus du job.
- `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` : fermer le dernier handle du job tue
  tous les processus associés.
- Notifications (port de complétion), comptabilité ressources
  (`QueryInformationJobObject`).

## Contradictions / limites

- Aucune contradiction avec le brain existant (le brain ne documentait pas
  Windows). Le brain existant (`subprocess-python.md`) décrit les signaux et
  groupes POSIX (`os.setsid`, `SIG_IGN`, groupes `killpg`) : ces mécanismes
  n'ont pas d'équivalent Windows direct.
