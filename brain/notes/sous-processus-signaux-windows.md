---
type: concept
title: Sous-processus et signaux sous Windows — TerminateProcess, groupes console, Job Objects
summary: Pas de SIGTERM système : TerminateProcess brutal, Job Objects pour l'arbre, CTRL_BREAK pour la console.
tags: [windows, subprocess, signaux, processus, job-objects, portabilite]
created: 2026-12-26
updated: 2026-12-26
sources: [raw/2026-12-26-windows-processus-signaux-python.md, raw/2026-12-26-python-os-windows-disponibilites.md]
---

# Sous-processus et signaux sous Windows

> Concept général dérivé des docs officielles Python et Microsoft Learn :
> [source brute](../raw/2026-12-26-windows-processus-signaux-python.md).
> Contrepartie POSIX : [subprocess-python](subprocess-python.md). Serveur
> local : [serveur-polystrata](serveur-polystrata.md).

## Ce qui n'existe pas sous Windows

- **Pas de signaux POSIX système** : `SIGKILL`, `SIGHUP`, `SIGCHLD` n'existent
  pas ; `SIGTERM` n'est pas un signal noyau et un handler `SIGTERM` n'est jamais
  déclenché par un autre processus.
- **Pas de `setsid` / `setpgid` / `killpg`** : `start_new_session`,
  `process_group`, `preexec_fn`, `pass_fds`, `restore_signals` sont POSIX-only
  (les passer sous Windows lève `ValueError` ou est sans effet).
- **Pas de groupes de processus POSIX** : `killpg` / `getpgid` sont
  indisponibles (`os.getpgid` : Unix).

## Terminaison : `TerminateProcess` (brutal)

- `Popen.terminate()` = `TerminateProcess` ; `Popen.kill()` = alias de
  `terminate()`. Aucune chance d'exécuter du code de terminaison, DLL non
  notifiées ; pas de distinction TERM/KILL.
- **Un processus tué ne tue pas ses enfants** : l'arbre survit (comme sur POSIX
  sans `killpg`, mais sans groupe pour rattraper).
- `os.kill(pid, sig)` sous Windows : `CTRL_C_EVENT` / `CTRL_BREAK_EVENT` sont
  les seuls cas « console » ; **toute autre valeur appelle `TerminateProcess`**
  avec `sig` comme code de sortie.
- `returncode` n'est jamais négatif sous Windows (pas de notion « tué par
  signal »).

## Contrôle console : `CREATE_NEW_PROCESS_GROUP` + `CTRL_BREAK_EVENT`

- Lancer avec `creationflags=subprocess.CREATE_NEW_PROCESS_GROUP` ; le PID
  devient l'identifiant du groupe console (descendants inclus).
- `os.kill(pid, signal.CTRL_BREAK_EVENT)` (ou `Popen.send_signal`) envoie
  `CTRL_BREAK` au groupe ; c'est le seul signal fiable pour une terminaison
  « propre » coopérative (handler `SIGBREAK` / `SetConsoleCtrlHandler`), sinon le
  handler par défaut termine le processus (`STATUS_CONTROL_C_EXIT`).
- `CTRL_C_EVENT` ne peut pas être limité à un groupe et est ignoré par défaut
  dans un nouveau groupe (sauf `SetConsoleCtrlHandler` coopératif) :
  `CTRL_BREAK_EVENT` est plus fiable.
- Seuls les processus du groupe partageant la console de l'appelant reçoivent le
  signal ; cibler `dwProcessGroupId=0` atteint tout le monde (y compris
  l'appelant sans handler).
- `signal.signal()` sous Windows accepte seulement `SIGABRT`, `SIGFPE`,
  `SIGILL`, `SIGINT`, `SIGSEGV`, `SIGTERM`, `SIGBREAK`. En pratique, seuls
  `SIGINT` et `SIGBREAK` sont envoyables depuis un autre processus (processus
  console).

## Arbres de processus : Job Objects

- Un **Job Object** (`CreateJobObject`, `AssignProcessToJobObject`) regroupe
  des processus ; par défaut les enfants créés par `CreateProcess` rejoignent le
  job (pas `Win32_Process.Create`, sauf breakaway).
- `TerminateJobObject` tue tous les processus du job ;
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` tue tout le job quand le dernier handle
  est fermé — moyen de ne pas laisser d'orphelins (équivalent fonctionnel de
  fait du groupe/session POSIX).
- Jobs imbriqués depuis Windows 8 / Server 2012 ; limites mémoire/CPU/priorité.
- Pas d'API Python stdlib : il faut `ctypes` (`_winapi` interne non public) ou
  une bibliothèque (ex. `psutil` ne gère pas le job object à lui seul).

## Inventaire PIDs / ports

> *Inférence hors source brute ingérée* (à documenter/ingérer si le sujet
> devient un PRD) : les outils ci-dessous ne figurent pas dans `raw/`.

- Pas de `/proc`, pas de `ss` (Linux) : l'équivalent Windows est
  `Get-NetTCPConnection -LocalPort` (PowerShell), `netstat -ano`,
  `tasklist`, ou `psutil.net_connections()` / `process_iter()`.
- Le `cmdline` d'un processus se lit via WMI/CIM
  (`Get-CimInstance Win32_Process -Filter "ProcessId=…"`) ou `psutil`.
- `taskkill /PID <pid> /T /F` tue un arbre, mais c'est un outil externe (pas une
  API), et `/F` est brutal.

## Autres différences `subprocess` utiles

- Résolution de l'exécutable : `shell=False` ne surcharge ni le répertoire
  courant via `cwd` ni `PATH` via `env` → utiliser un chemin complet ou
  `shutil.which()`.
- `env` : fournir `SystemRoot` / `SystemDrive` (souvent requis).
- `shell=True` → `COMSPEC` (`cmd.exe /c`) ; `.bat` / `.cmd` peuvent être
  lancés par un shell par l'OS même sans `shell=True` (parsing sans échappement
  Python).
- Argument `args` en séquence converti en ligne unique selon les règles MS C
  runtime.
- Éviter la fenêtre console d'un enfant : `creationflags=CREATE_NO_WINDOW`.

## Conséquences pour une base de code POSIX

- Un arrêt « propre » (`SIGTERM` → handler → rapport minimal) ne se transpose
  pas : soit accepter `TerminateProcess` (brutal, aucun rapport), soit passer
  par un canal coopératif (fichier `STOP`, comme déjà fait pour les runs
  Console, ou `CTRL_BREAK_EVENT` + handler, ou Job Object).
- Les tests qui envoient `SIGTERM` / vérifient `os.kill` / masquent `SIGINT`
  (`SigIgn` dans `/proc/<pid>/status`) sont Linux-only par construction.
- Le lancement d'un serveur local possédé par l'app doit prévoir l'arrêt de
  l'arbre (Job Object ou `taskkill /T`) sinon orphelin.
