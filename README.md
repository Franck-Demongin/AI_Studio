# AI Studio

**Le socle commun et deux applications produit : [KatIA](#katia--chatbot) (chatbot)
et [TheRing](#thering--harness--console) (harness, Console incluse).**

[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> **Avant tout, de quoi on parle ?** **AI Studio** est ce projet (ce dépôt).
> Il ne faut pas le confondre avec le **moteur d'inférence PolyStrata**
> ([dépôt amont][engine], distinct), qui est le programme qui fait tourner le
> modèle sur ton PC — c'est l'un des providers possibles (`kind = "polystrata"`).
> L'ancien dépôt du même nom que ce moteur est gelé : voir [docs/LEGACY.md](docs/LEGACY.md).

## État du chantier (2026-12-25)

**Version 0.1.0 : portage du legacy terminé (PRD-001, T01–T10 clos), validé
IRL.** Le socle `core`, **KatIA** (CLI/REPL) et **TheRing** (harness + Console
web) sont opérationnels dans la nouvelle structure ; le legacy PolyStrata reste
gelé comme oracle (`docs/LEGACY.md`).

- Reprise : [`STATUS.md`](STATUS.md) · Vivier : [`BACKLOG.md`](BACKLOG.md) ·
  Conventions : [`CONVENTIONS.md`](CONVENTIONS.md) · Glossaire : [`GLOSSARY.md`](GLOSSARY.md).
- Ancien projet (gelé, oracle) : [`docs/LEGACY.md`](docs/LEGACY.md) — dépôt
  `~/Dev/python/PolyStrata`, tag `legacy-final`.

## Les deux applications

### KatIA — chatbot

App produit de conversation avec un modèle : CLI aujourd'hui (REPL, messages
multilignes, streaming, raisonnement, outils filesystem en sandbox avec
validation, recherche web, sessions, images), webapp à l'étage 2 plus tard.
Entrée : `ai-studio katia` (paquet `ai_studio.katia`).

### TheRing — harness + Console

App produit de test multi-agents : concevoir/lancer des **tests** (fichiers TOML :
scénario, agents, déroulé, bornes, vérification), les observer (dashboard
terminal) et les analyser (rapports, log d'audit). Sa **Console web**
(`ai-studio thering console`) est l'UI de TheRing : pilotage, suivi live (SSE),
replay, visualisation des agents. Entrée : `ai-studio thering` (paquet
`ai_studio.thering`).

### Structure

```text
src/ai_studio/
  core/        # socle partagé : contrats, client, providers, tools, fs, sessions, settings…
  katia/       # app KatIA (chatbot)
  thering/     # app TheRing
    runtime/   #   runtime agents/forum/budget/journal/audit/persistance
    scenarios/ #   tests TOML livrés
    console/   #   UI de TheRing : api/ (FastAPI) + web/ (React/Vite)
```

Règles de dépendance : `core ← katia`, `core ← thering`, `thering ← thering.console`
(aucun import croisé entre apps, aucun `sys.path`). Détail :
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), garde-fous mécaniques dans
`tests/test_architecture.py`.

## Démarrage rapide

### Ce qu'il te faut

- Python 3.13 et [uv](https://docs.astral.sh/uv/).
- Un provider d'inférence (moteur local PolyStrata, Ollama, OpenCode Go, ou tout
  endpoint OpenAI/Anthropic compatible) — voir « Configuration ».
- Node/npm uniquement pour builder le frontend de la Console (pas au runtime).

### Installer

Depuis les sources (développement) :

```bash
uv sync                    # Python seul
uv sync --all-extras       # + extra console (FastAPI/uvicorn)
```

Depuis une **release GitHub** (wheel pure Python, sans `uv` — `pip` suffit) :

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell : .venv\Scripts\Activate.ps1
pip install ai_studio-X.Y.Z-py3-none-any.whl            # cœur
pip install "ai_studio-X.Y.Z-py3-none-any.whl[console]" # + Console (FastAPI/uvicorn)
ai-studio --help
```

Les assets (wheel, sdist, `SHA256SUMS`) sont attachés à la Release GitHub du tag
`vX.Y.Z` (voir « Release »).

**Installation vierge (sans dépôt)** : créer une fois les settings dans
`~/.config/ai-studio/settings.toml` (modèle :
[`docs/exemples/settings.toml`](docs/exemples/settings.toml) du dépôt), puis
renseigner les secrets dans `~/.config/ai-studio/.env` (un modèle
`.env.example` est créé au premier lancement — voir « Secrets »). La commande
`ai-studio` se lance ensuite depuis n'importe quel dossier.

### Lancer

```bash
uv run ai-studio --help
uv run ai-studio katia providers                 # config résolue, sans réseau
uv run ai-studio katia models --provider ollama  # inventaire d'un provider
uv run ai-studio katia chat                      # REPL (ou question en one-shot)
uv run ai-studio thering --test <scenario.toml> --dry-run
uv run ai-studio thering console --port 8000     # Console : http://127.0.0.1:8000
```

Console en développement (front Vite + proxy `/api`) :

```bash
cd src/ai_studio/thering/console/web
npm ci && npm run dev                            # http://localhost:5173
```

Scénarios embarqués : `python -c "from ai_studio.thering.scenarios import scenarios_dir; print(scenarios_dir())"`
(surcharge `AI_STUDIO_SCENARIOS_DIR`).

## Configuration

### Settings (`~/.config/ai-studio/settings.toml`)

Le chatbot, le harness et la Console lisent **la même section `[providers]`** dans
`~/.config/ai-studio/settings.toml` (XDG ; `$XDG_CONFIG_HOME/ai-studio/settings.toml`).
La section `[providers]` est **obligatoire** ; chaque provider déclare
**explicitement son `kind`** et seulement ce que tu connais (URL, clé, modèle par
défaut, options) — le reste est dérivé par l'adaptateur du `kind`.

Exemple minimal (voir aussi [`docs/exemples/settings.toml`](docs/exemples/settings.toml)) :

```toml
[providers]
default = "ollama"

[providers.ollama]                 # Ollama local
kind = "ollama-native"
default_model = "gemma4:e4b"

[providers.polystrata]             # Moteur PolyStrata local (managed)
kind = "polystrata"
directory = "~/Dev/PolyStrata"
default_model = "qwen4-35b-a3b-ud-iq4_xs"

[providers."opencode-go"]          # OpenCode Go (cloud)
kind = "opencode"
base_url = "https://opencode.ai/inference/go/openai/v1"
api_key_env = "OPENCODE_API_KEY"
default_model = "deepseek-v4.1-flash-fast"

[sandbox]
root = "~/Bureau/sandbox_ai_studio"
```

**Aucun fallback automatique** vers l'ancien `~/.polystrata/` : config absente =
erreur explicite. La migration depuis le legacy est **manuelle** (copier/éditer
le fichier) ; guide complet : [`docs/CONFIG.md`](docs/CONFIG.md).


### Providers et modèle — référence complète

Le chatbot, le harness et la console web lisent **la même section `[providers]`**
dans les settings utilisateur (XDG, `~/.config/ai-studio/settings.toml`) — seule
source de vérité de la configuration. La section `[providers]` est **obligatoire**
et doit déclarer au moins un provider ; `[providers].default` désigne le provider
par défaut (requis s'il y a plusieurs providers, auto-sélectionné s'il n'y en a
qu'un). Chaque provider déclare **explicitement son `kind`** et seulement ce que
l'utilisateur connaît ; **tout le reste (cycle de vie, sondes, capacités,
thinking, en-têtes de session) est dérivé par l'adaptateur du `kind`**.

#### Exemples minimaux par `kind`

```toml
[providers]
default = "ollama"

[providers.ollama]                     # Ollama local (défauts : external, /api/tags, thinking off/on)
kind = "ollama-native"
default_model = "gemma4:e4b"

[providers.polystrata]                 # PolyStrata local (défauts : managed, /health, /props, thinking high)
kind = "polystrata"
directory = "~/Dev/PolyStrata"
default_model = "qwen4-35b-a3b-ud-iq4_xs"

[providers."opencode-go"]              # OpenCode Go (défaut : remote, catalogue console, x-opencode-session)
kind = "opencode"
base_url = "https://opencode.ai/inference/go/openai/v1"
api_key_env = "OPENCODE_API_KEY"
default_model = "deepseek-v4.1-flash-fast"

[providers."openai-perso"]             # tout endpoint OpenAI Chat Completions
kind = "openai-chat"
base_url = "https://api.exemple.com/v1"
api_key_env = "MON_PROVIDER_CLE"
default_model = "mon-modele"

[providers."claude"]                   # Anthropic Messages (défaut : remote, thinking off/low/medium/high)
kind = "anthropic-messages"
api_key_env = "ANTHROPIC_API_KEY"
default_model = "claude-sonnet"
```

#### Clés — surface utilisateur

| Clé | Type | Valeurs possibles | Requis | Défaut |
| --- | --- | --- | --- | --- |
| `kind` | chaîne | `openai-chat`, `ollama-native`, `polystrata`, `opencode`, `anthropic-messages` | **oui** | — (aucun défaut ; erreur si absent/inconnu) |
| `base_url` | URL | racine de l'API (ex. `https://api.exemple.com/v1`) ; une URL complète `…/chat/completions` est conservée telle quelle | requis si le `kind` n'a pas de défaut | voir tableau des défauts par `kind` |
| `api_key_env` | chaîne | **nom** de la variable d'environnement / `.env` contenant la clé (jamais la clé) | requis pour un provider à clé (`remote` avec clé) | — |
| `default_model` | chaîne | nom exact du modèle par défaut du provider | non (mais requis pour résoudre un agent sans modèle, ou utiliser `--model`) | — |
| `default_thinking` | chaîne | valeur canonique supportée par le modèle par défaut : `off`, `on`, `low`, `medium`, `high`, `xhigh`, `max` (selon descripteur) | non | défaut du descripteur du modèle |
| `max_concurrent` | entier ≥ 1 | plafond **client** de requêtes simultanées envoyées à ce provider (harness/console) | non | sonde `capacity_url` si elle existe, sinon 1 |
| `parallel` | entier 1..1024 | nombre de slots du **serveur local lançable** (argument `--parallel N`), **réservé à `kind = "polystrata"` + `lifecycle = "managed"`** | non | valeur du run config upstream |
| `directory` | chemin | répertoire de lancement/installation du serveur local (`managed`) | requis pour un serveur local lançable | — |
| `command` | liste de chaînes | commande de lancement du serveur local (`managed`), ex. `["run-server"]` | non (alternative à `directory` pour `polystrata`) | — |

#### Clés — overrides avancés

Dérivées par défaut du `kind` ; à ne déclarer qu'exceptionnellement pour forcer
un comportement.

| Clé | Type | Valeurs possibles | Défaut |
| --- | --- | --- | --- |
| `lifecycle` | chaîne | `managed` (serveur local lancé/arrêté par l'app si absent), `external` (service déjà lancé ailleurs, sondé seulement), `remote` (cloud, clé requise) | défaut du `kind` |
| `probe_url` | URL | URL de sonde de disponibilité | dérivé du `kind` (`/health` polystrata, `/api/tags` ollama) |
| `capacity_url` | URL | URL de sonde de capacité (`total_slots`) | dérivé du `kind` (`/props` polystrata) |
| `check_models` | booléen | `true`/`false` — vérifier l'inventaire des modèles au démarrage live | `true` (`false` pour `polystrata`) |
| `local` | booléen | `true`/`false` — consomme l'unique slot local | selon `kind` (`true` ollama/polystrata, `false` opencode) sinon suffixe `cloud` |
| `session_header` | chaîne | en-tête de session injecté (ex. `x-opencode-session`) | `x-opencode-session` pour `opencode` |
| `capabilities` | table | overrides : `streaming`, `tools`, `usage`, `seed`, `temperature` (booléens) et `thinking` (descripteur : `supported`, `values`, `default`, `request_param` ∈ `think`/`reasoning_effort`/`thinking`, `response_field`) | défauts du `kind` (voir ci-dessous) |
| `models.<nom>` | table | overrides par modèle : `local` (booléen), `capabilities` (mêmes clés) | héritées du provider |

> `models` est la table parente des overrides par modèle
> (`[providers.<id>.models.<nom>]`).
>
> Les clés `reasoning` / `reasoning_effort` dans `capabilities` sont **supprimées**
> (erreur explicite au chargement) : utiliser le descripteur `thinking`.
> `parallel` hors `managed` et `command`/`directory` hors `managed` sont refusés.

#### Défauts par `kind`

| `kind` | `base_url` défaut | `lifecycle` | Sondes dérivées | `check_models` | `local` | `session_header` | Capacités défaut | Thinking défaut |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `openai-chat` | requis | `remote` | — | `true` | suffixe `cloud` | — | streaming, tools, usage, temperature (`true`) ; seed `false` | non supporté (à déclarer) |
| `ollama-native` | `http://127.0.0.1:11434/v1` | `external` | `probe_url = /api/tags` | `true` | `true` | — | streaming, tools, usage, temperature, seed (`true`) | booléen `off`/`on` (`request_param = think`, réponse `reasoning`) |
| `polystrata` | `http://127.0.0.1:8080/v1` | `managed` | `probe_url = /health`, `capacity_url = /props` | `false` | `true` | — | streaming, tools, usage, temperature, seed (`true`) | niveaux `off/low/medium/high/xhigh`, défaut `high` (`reasoning_content`) |
| `opencode` | requis | `remote` | catalogue console OpenCode | `true` | `false` | `x-opencode-session` | streaming, tools, usage (`true`) + métadonnées catalogue | issu du catalogue (fallback déclaratif) |
| `anthropic-messages` | `https://api.anthropic.com/v1` | `remote` | — | `true` | suffixe `cloud` | — | streaming, tools, usage, temperature (`true`) | niveaux `off/low/medium/high` (réponse `thinking`) |

#### Exemples avancés

```toml
# Serveur local lançable par une commande explicite
[providers."mon-serveur"]
kind = "openai-chat"
base_url = "http://127.0.0.1:9000/v1"
lifecycle = "managed"
command = ["/opt/serveur/run.sh"]
default_model = "mon-modele"

# Surcharge ponctuelle : modèle sans température + thinking booléen déclaré
[providers."openai-perso".capabilities.thinking]
supported = true
values = ["off", "on"]
default = "on"
request_param = "think"
response_field = "reasoning_content"

[providers."openai-perso".models."modele-sans-temp"]
local = false
capabilities = { temperature = false }
```

#### Migration depuis l'ancien format

- `[providers]` est **obligatoire** (plus de catalogue par défaut ni de preset
  `polystrata` caché) : déclarer explicitement `[providers.polystrata]` avec
  `kind = "polystrata"`, `directory`, `default_model` (le preset n'existe plus).
- **`kind` est requis** pour tous les providers (`openai-chat` n'est plus
  implicite) ; `ollama` → `kind = "ollama-native"`, `opencode-go` →
  `kind = "opencode"`.
- Les clés dérivables (`lifecycle`, `probe_url`, `capacity_url`, `check_models`,
  `local`, `session_header`, capacités) peuvent être supprimées quand elles
  correspondent aux défauts du `kind`.
- Les booléens `capabilities.reasoning` / `reasoning_effort` sont supprimés :
  utiliser le descripteur `thinking` (ou le défaut du `kind`).
- Les variables legacy (`POLYSTRATA_URL`, etc.), les options `--url`/`--token` et
  la section `[server]` ne sont plus lues (AI Studio utilise `AI_STUDIO_*`).
- `parallel` est réservé à `kind = "polystrata"` + `lifecycle = "managed"`.

Avant (ancien format) :
```toml
[providers.polystrata]
base_url = "http://127.0.0.1:8080/v1"
lifecycle = "managed"
directory = "~/Dev/PolyStrata"
default_model = "qwen4-35b-a3b-ud-iq4_xs"
```
Après :
```toml
[providers.polystrata]
kind = "polystrata"
directory = "~/Dev/PolyStrata"
default_model = "qwen4-35b-a3b-ud-iq4_xs"
```

#### Voir la configuration résolue

`uv run ai-studio katia providers` affiche, sans aucun contact réseau, chaque provider
avec ses valeurs effectives et la **source** de chaque valeur (`[settings.toml]`,
`[défaut kind]`, `[dérivé kind]`) :

```
provider : polystrata  (défaut)
  kind             = polystrata  [settings.toml]
  base_url         = http://127.0.0.1:8080/v1  [défaut kind]
  lifecycle        = managed  [défaut kind]
  default_model    = qwen4-35b-a3b-ud-iq4_xs  [settings.toml]
  default_thinking = medium  [settings.toml]
  parallel         = 1  [settings.toml]
  probe_url        = http://127.0.0.1:8080/health  [dérivé kind]
  capacity_url     = http://127.0.0.1:8080/props  [dérivé kind]
  check_models     = false  [défaut kind]
  local            = true  [défaut kind]
  capabilities     = streaming, tools, usage, seed, temperature, thinking(off/low/medium/high/xhigh, défaut=high, param=reasoning_effort)  [défaut kind]
```


### Secrets (`.env`, ignoré par Git)

Les secrets (clés API) sont lus depuis des fichiers `.env` (`CLE=valeur`, UTF-8).
Ordre de recherche / précédence (du plus fort au plus faible) :

1. variables déjà définies dans le processus (`export ...`, CI) — **jamais
   écrasées** ;
2. `AI_STUDIO_ENV_FILE` si défini et lisible (sinon ignoré avec un
   avertissement non bloquant, une fois par processus) ;
3. `.env` trouvé en remontant depuis le dossier courant (le plus proche gagne)
   — pratique en développement ou par projet ;
4. `.env` du **dossier de config utilisateur** :
   - Linux : `~/.config/ai-studio/.env` (ou `$XDG_CONFIG_HOME/ai-studio/.env`)
   - Windows : `%USERPROFILE%\.config\ai-studio\.env`

**Emplacement recommandé** (installation comme développement) : le `.env` du
dossier de config utilisateur, à côté de `settings.toml` — indépendant du lieu
d'installation du module et du répertoire de lancement. Le module ne cherche
**jamais** de `.env` dans le venv ou le dossier du paquet.

Au premier lancement, un modèle `~/.config/ai-studio/.env.example` est créé
s'il n'existe ni `.env` ni `.env.example` (jamais de `.env` automatique) :

```bash
# Linux / macOS
cp ~/.config/ai-studio/.env.example ~/.config/ai-studio/.env
chmod 600 ~/.config/ai-studio/.env     # recommandé

# Windows (PowerShell)
Copy-Item "$env:USERPROFILE\.config\ai-studio\.env.example" "$env:USERPROFILE\.config\ai-studio\.env"
```

Renseigner ensuite les variables (exemple) :

```bash
OPENCODE_API_KEY=...
TAVILY_API_KEY=...
```

Les providers référencent le **nom** de la variable (`api_key_env =
"OPENCODE_API_KEY"`), jamais la clé en clair dans `settings.toml`.

### Chemins par défaut

| Donnée | Chemin | Surcharge |
| --- | --- | --- |
| Settings | `~/.config/ai-studio/settings.toml` | — |
| Secrets (`.env`) | `~/.config/ai-studio/.env` (recommandé) ou `.env` du cwd | `AI_STUDIO_ENV_FILE` |
| Modèle secrets | `~/.config/ai-studio/.env.example` (créé au 1er lancement) | — |
| Chats | `~/.local/share/ai-studio/chats/` | — |
| Runs TheRing | `~/thering-runs/` | `AI_STUDIO_RUNS_DIR` |
| Scénarios TheRing | `ai_studio/thering/scenarios/` (paquet) | `AI_STUDIO_SCENARIOS_DIR` |

## Release

- **Déclencheur** : workflow GitHub Actions `.github/workflows/release.yml`,
  exécuté **uniquement sur push d'un tag `v*`** (sur `main`) ou par
  `workflow_dispatch` sur un tag. **Aucune branche de développement n'est
  poussée** sur le remote (`main` + tags uniquement).
- **Jobs** : `gate` (matrice `ubuntu-latest` + `windows-latest` : ruff, format,
  mypy `--strict`, frontend `npm lint/build/test`, pytest) ; `build` (frontend
  Vite puis `uv build` → wheel + sdist + `SHA256SUMS`, vérification de la wheel) ;
  `smoke-pip` (installation de la wheel avec `pip` dans un venv propre, Linux et
  Windows, extra `[console]`) ; `release` (GitHub Release + assets).
- **Vérifications bloquantes** : la `version` de `pyproject.toml` doit égaler le
  tag (`v0.2.0` ↔ `0.2.0`) et le tag doit être un ancêtre de `origin/main`.
- **Notes de release** : `docs/releases/<tag>.md` s'il existe (première release
  descriptive des packages / releases majeures) ; sinon la section `[X.Y.Z]` du
  `CHANGELOG.md` ; à défaut la liste des commits depuis le tag précédent (lien
  `Full Changelog` ajouté).
- **Procédure** :
  1. mettre à jour `CHANGELOG.md` (section `[X.Y.Z]`) et la version dans
     `pyproject.toml` (SemVer strict) ;
  2. pour la première release (ou une release à décrire), ajouter
     `docs/releases/vX.Y.Z.md` ;
  3. commiter sur `main`, taguer `git tag -a vX.Y.Z -m "vX.Y.Z"`, pousser
     `git push origin main --follow-tags` ;
  4. le workflow valide, construit et publie la GitHub Release avec wheel,
     sdist et `SHA256SUMS` ; l'échec d'un job annule la release.

## Qualité et gouvernance

- **Gate racine** : `./check.sh` — frontend Console d'abord (`npm ci &&
  npm run build && npm test` dans `src/ai_studio/thering/console/web/`), puis
  Python (ruff check + format, mypy `--strict`, pytest). L'ordre compte : le
  test wheel (`tests/test_garde_fous.py`) exige `dist/` buildé (gitignoré).
- **Travail** : PRD dans `docs/prds/{core,katia,thering,process}/` (périmètre
  puis nature en métadonnée, C-008), études à plat dans `docs/etudes/`,
  vivier dans `BACKLOG.md`, point de reprise `STATUS.md`, règles de code dans
  `CONVENTIONS.md`, vocabulaire dans `GLOSSARY.md`, connaissances dans `brain/`.
- **Skills projet** : `.agents/skills/documentaliste/` (second cerveau) et
  `.agents/skills/relecteur/` (relecture post-ingestion).
- **Hook pre-commit** (lint `brain/`) : `git config core.hooksPath .githooks`.

## Licence

Ce projet est publié sous licence **MIT** — voir le fichier [LICENSE](LICENSE).

[engine]: https://github.com/simplexai-labs/PolyStrata
