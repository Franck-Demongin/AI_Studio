# Source : Répertoires utilisateur par OS (`platformdirs`) — XDG vs Known Folders Windows

> Dépôt : 2026-12-26 (agent, ETUDE-001 AI Studio « portabilité Windows/Linux »).
> **Immuable.** Extraction curatée fidèle de la documentation officielle
> `platformdirs` (platforms, explanation, API) ; exemples omis.

## Sources d'origine

- https://platformdirs.readthedocs.io/en/stable/platforms.html
- https://platformdirs.readthedocs.io/en/stable/explanation.html
- https://platformdirs.readthedocs.io/en/stable/api.html

---

## 1. Linux / Unix — XDG Base Directory Specification

- `user_data_dir` : `~/.local/share/<App>` (`XDG_DATA_HOME`)
- `user_config_dir` : `~/.config/<App>` (`XDG_CONFIG_HOME`)
- `user_cache_dir` : `~/.cache/<App>` (`XDG_CACHE_HOME`)
- `user_state_dir` : `~/.local/state/<App>` (`XDG_STATE_HOME`)
- `user_runtime_dir` : `$XDG_RUNTIME_DIR/<App>` (défaut `/run/user/<uid>`,
  vérifications de propriété/mode `0700`)
- `user_log_dir` : `~/.local/state/<App>/log`
- Site : `/usr/local/share/<App>`, `/etc/xdg/<App>`, `/var/cache/<App>`,
  `/var/lib/<App>`, `/var/log/<App>`, `/run/<App>`.

## 2. Windows — Known Folders / AppData

- `platformdirs` interroge les **Known Folders** Shell via `SHGetKnownFolderPath`
  (`ctypes`), avec repli registre « Shell Folders » puis variables
  d'environnement (`APPDATA`, `LOCALAPPDATA`, `ALLUSERSPROFILE`, `USERPROFILE`,
  `PUBLIC`, `PROGRAMDATA`).
- Structure par défaut (avec `appname="SuperApp"`, `appauthor="Acme"`, non
  roaming) :
  - `user_data_dir` : `C:\Users\<User>\AppData\Local\Acme\SuperApp`
    (roaming=True → `AppData\Roaming\Acme\SuperApp`)
  - `user_config_dir` : **identique à `user_data_dir`** (Local par défaut ;
    roaming=True pour synchro de domaine)
  - `user_state_dir` : identique à `user_data_dir`
  - `user_cache_dir` : `...\AppData\Local\Acme\SuperApp\Cache`
  - `user_log_dir` : `...\AppData\Local\Acme\SuperApp\Logs`
  - `user_runtime_dir` : `...\AppData\Local\Temp\Acme\SuperApp`
  - `user_documents_dir` : `C:\Users\<User>\Documents` (Known Folder, suit
    déplacement/OneDrive)
- `appauthor` : niveau éditeur `Author\App` ; `appauthor=None` (défaut) le
  duplique (`App\App`) ; `appauthor=False` → `AppData\Local\App` sans niveau
  éditeur. (`appauthor` ignoré hors Windows.)
- Home Windows : `USERPROFILE`, sinon `HOMEDRIVE` + `HOMEPATH` ; **`HOME` est
  ignoré**.
- Site : `C:\ProgramData\Acme\SuperApp` (tout utilisateur peut créer des
  dossiers dans `ProgramData` ; ne pas faire confiance à son contenu pour une
  décision de sécurité).
- Surcharges propres : variables `WIN_PD_OVERRIDE_<CSIDL>` (ex.
  `WIN_PD_OVERRIDE_LOCAL_APPDATA=D:\appdata`) ; Windows n'a pas de convention
  native d'override par app.
- **Python Microsoft Store (MSIX)** : Windows redirige les nouveaux fichiers
  créés sous `AppData` vers un chemin par paquet
  (`AppData\Local\Packages\PythonSoftwareFoundation.Python.3.X_<hash>\LocalCache\Local\...`).
  `platformdirs` retourne le chemin logique `AppData` ; pour obtenir le chemin
  réel on-disk, créer le dossier puis `os.path.realpath()`.
- macOS (pour mémoire) : `~/Library/Application Support/<App>` pour data et
  config, `~/Library/Caches/<App>`, `~/Library/Logs/<App>`.

## 3. Règles de choix

- Données internes à l'app → `user_data_dir` (persistant), `user_cache_dir`
  (régénérable), `user_runtime_dir` (session), `user_config_dir` (réglages),
  `user_log_dir` (logs).
- Fichiers destinés à l'utilisateur → dossiers média (`user_documents_dir`,
  etc.), pas les dossiers privés de l'app.
- Isolation de tests : `platformdirs.testing.isolated_dirs(root)` ou fixture
  pytest `platformdirs_isolated`.

## Contradictions / limites

- Le projet AI Studio n'utilise pas `platformdirs` aujourd'hui : il code les
  chemins XDG à la main (`core/settings.py`). Aucune contradiction de fond,
  juste un écart de portabilité à évaluer.
