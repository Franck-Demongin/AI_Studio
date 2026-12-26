# Configuration utilisateur — guide (création et migration depuis le legacy)

> La config est **hors dépôt** : `~/.config/ai-studio/settings.toml` (settings,
> XDG) et secrets `.env` — **emplacement recommandé**
> `~/.config/ai-studio/.env` (dossier de config utilisateur, indépendant du lieu
> d'installation et du répertoire de lancement ; Windows
> `%USERPROFILE%\.config\ai-studio\.env`), avec repli `.env` du dossier
> courant et `AI_STUDIO_ENV_FILE` (voir §2).
> **Aucun fallback** vers `~/.polystrata/` : si le fichier manque, l'erreur est
> explicite. La migration est **manuelle** (à la main de l'utilisateur).

## 1. Settings — `~/.config/ai-studio/settings.toml`

Créer le dossier puis le fichier :

```bash
mkdir -p ~/.config/ai-studio
cp docs/exemples/settings.toml ~/.config/ai-studio/settings.toml
# puis éditer les providers / chemins selon ton environnement
```

Le **schéma est identique** à celui du legacy (`~/.polystrata/settings.toml`,
PRD-033) : mêmes sections `[providers]` / `[providers.<id>]` / `[sandbox]`,
`kind` requis par provider, défauts dérivés par `kind`. Seuls les **chemins et
noms** changent :

| Élément | Legacy (gelé) | AI Studio |
| --- | --- | --- |
| Settings | `~/.polystrata/settings.toml` | `~/.config/ai-studio/settings.toml` |
| Chats | `~/.polystrata/chats/` | `~/.local/share/ai-studio/chats/` |
| Runs TheRing | `~/polystrata-forum-runs/` | `~/thering-runs/` (`AI_STUDIO_RUNS_DIR`) |
| Scénarios | `scripts/harness/scenarios/` | `ai_studio/thering/scenarios/` (`AI_STUDIO_SCENARIOS_DIR`) |
| Sandbox (exemple) | `~/Bureau/sandbox_polystrata` | `~/Bureau/sandbox_ai_studio` |
| Variables env | `POLYSTRATA_RUNS_DIR`, `POLYSTRATA_SCENARIOS_DIR`, `POLYSTRATA_TOOL_DELAY_S` | `AI_STUDIO_RUNS_DIR`, `AI_STUDIO_SCENARIOS_DIR`, `AI_STUDIO_TOOL_DELAY_S` |

**Inchangé** : `kind = "polystrata"`, `[providers.polystrata]`,
`directory = "~/Dev/PolyStrata"` (le moteur amont n'est pas renommé),
`PolystrataAdapter`, les autres `kind` (`ollama-native`, `opencode`,
`openai-chat`, `anthropic-messages`) et leurs clés.

### Migration pas à pas

1. Lire l'ancien fichier : `cat ~/.polystrata/settings.toml`.
2. Le recopier vers `~/.config/ai-studio/settings.toml` (mêmes sections/blocs
   `[providers.*]`).
3. Adapter uniquement les chemins locaux :
   - `[sandbox] root = "~/Bureau/sandbox_ai_studio"` (recommandé, dossier dédié) ;
   - éventuellement `default_model` / `default_thinking` / `parallel` /
     `max_concurrent` selon ton usage (inchangés par défaut).
4. Optionnel — rejouer/analyser d'anciens runs : exporter
   `AI_STUDIO_RUNS_DIR=~/polystrata-forum-runs` (lecture de fait, ne pas écrire).
5. Vérifier (une fois le portage T02 livré) : `uv run ai-studio providers` —
   affiche chaque provider avec la source de chaque valeur, sans réseau.

### Exemple minimal

Voir [`docs/exemples/settings.toml`](exemples/settings.toml) (trois providers :
`ollama`, `polystrata` (moteur), `opencode-go`, + `[sandbox]`).

## 2. Secrets — `.env` (emplacement recommandé : `~/.config/ai-studio/.env`)

Les clés API vivent dans des fichiers `.env` (`CLE=valeur`, UTF-8). Ordre de
recherche / précédence (du plus fort au plus faible) :

1. variables déjà présentes dans le processus (`export ...`, CI) — **jamais
   écrasées** ;
2. `AI_STUDIO_ENV_FILE` s'il est défini et lisible (sinon **ignoré avec un
   avertissement** non bloquant, une fois par processus) ;
3. `.env` trouvé en remontant depuis le dossier courant (le plus proche gagne)
   — pratique en développement / par projet ;
4. `.env` du **dossier de config utilisateur** :
   - Linux : `~/.config/ai-studio/.env` (ou `$XDG_CONFIG_HOME/ai-studio/.env`) ;
   - Windows : `%USERPROFILE%\.config\ai-studio\.env`.

Le module ne cherche **jamais** de `.env` dans le venv ni dans le dossier du
paquet (wheel installée) : le comportement est identique en dev et en
installation `pip`.

Au premier lancement, un modèle `~/.config/ai-studio/.env.example` est créé
s'il n'existe ni `.env` ni `.env.example` (jamais de `.env` automatique) ; il
liste `TAVILY_API_KEY` et les variables `api_key_env` des providers de
`settings.toml` quand il est lisible :

```bash
# Linux / macOS (emplacement recommandé)
cp ~/.config/ai-studio/.env.example ~/.config/ai-studio/.env
chmod 600 ~/.config/ai-studio/.env      # recommandé (non contrôlé par l'app)

# Windows (PowerShell)
Copy-Item "$env:USERPROFILE\.config\ai-studio\.env.example" "$env:USERPROFILE\.config\ai-studio\.env"
```

Renseigner ensuite les variables :

```bash
OPENCODE_API_KEY=...
TAVILY_API_KEY=...
```

En développement dans le dépôt, un `.env` à la racine reste lu (recherche depuis
le cwd) ; il est listé dans `.gitignore` — ne jamais le committer. Les
providers référencent le **nom** de la variable
(`api_key_env = "OPENCODE_API_KEY"`), jamais la clé en clair dans
`settings.toml`.

## 3. Données legacy (laissées en place)

- `~/.polystrata/` (settings, chats) : conservé tel quel pour le legacy ; plus
  utilisé par AI Studio.
- `~/polystrata-forum-runs/` : conservé (archive/oracle) ; pointer
  `AI_STUDIO_RUNS_DIR` dessus si besoin de relecture.
- `~/Bureau/sandbox_polystrata` : conservé ; la nouvelle sandbox est un dossier
  neuf (`~/Bureau/sandbox_ai_studio`).
