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

**Bootstrap P1 terminé : la structure de fichiers, les procédures et le brain sont
en place ; le portage du code legacy est planifié (PRD-001, tickets T01–T10).**
Les commandes `ai-studio katia` / `ai-studio thering` sont des **squelettes** qui
répondent « portage à venir » tant que les tickets ne sont pas déroulés.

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

```bash
uv sync                    # Python seul
uv sync --all-extras       # + extra console (FastAPI/uvicorn)
```

### Lancer (après portage — squelettes aujourd'hui)

```bash
uv run ai-studio --help
uv run ai-studio katia chat "Explique-moi les MoE en une phrase."
uv run ai-studio thering run --test scenarios/smoke.toml --dry-run
uv run ai-studio thering console --port 8000     # http://127.0.0.1:8000
```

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

### Secrets (`.env`, racine du dépôt, ignoré par Git)

```bash
OPENCODE_API_KEY=...
TAVILY_API_KEY=...
```

### Chemins par défaut

| Donnée | Chemin | Surcharge |
| --- | --- | --- |
| Settings | `~/.config/ai-studio/settings.toml` | — |
| Chats | `~/.local/share/ai-studio/chats/` | — |
| Runs TheRing | `~/thering-runs/` | `AI_STUDIO_RUNS_DIR` |
| Scénarios TheRing | `ai_studio/thering/scenarios/` (paquet) | `AI_STUDIO_SCENARIOS_DIR` |

## Qualité et gouvernance

- **Gate racine** : `./check.sh` (ruff check + format, mypy `--strict`,
  pytest ; frontend console ajouté au portage T08).
- **Travail** : PRD dans `docs/prds/` (apps, `feat`/`tech`/`docs`) et
  `docs/process/` (méthode/outillage transverse), études dans `docs/etudes/`,
  vivier dans `BACKLOG.md`, point de reprise `STATUS.md`, règles de code dans
  `CONVENTIONS.md`, vocabulaire dans `GLOSSARY.md`, connaissances dans `brain/`.
- **Skills projet** : `.agents/skills/documentaliste/` (second cerveau) et
  `.agents/skills/relecteur/` (relecture post-ingestion).
- **Hook pre-commit** (lint `brain/`) : `git config core.hooksPath .githooks`.

## Licence

Ce projet est publié sous licence **MIT** — voir le fichier [LICENSE](LICENSE).

[engine]: https://github.com/simplexai-labs/PolyStrata
