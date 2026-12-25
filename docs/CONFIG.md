# Configuration utilisateur — guide (création et migration depuis le legacy)

> La config est **hors dépôt** : `~/.config/ai-studio/settings.toml` (settings,
> XDG) et `.env` à la racine d'AI Studio (secrets, ignoré par Git).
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

## 2. Secrets — `.env` (racine d'AI Studio)

```bash
cd /home/franck/Dev/python/AI_Studio
# recopier/inspirer du legacy (non versionné) :
# cat /home/franck/Dev/python/PolyStrata/.env
cat > .env <<'EOF'
OPENCODE_API_KEY=...
TAVILY_API_KEY=...
EOF
chmod 600 .env
```

`.env` est listé dans `.gitignore` — ne jamais le committer. Les providers
référencent le **nom** de la variable (`api_key_env = "OPENCODE_API_KEY"`), jamais
la clé en clair dans `settings.toml`.

## 3. Données legacy (laissées en place)

- `~/.polystrata/` (settings, chats) : conservé tel quel pour le legacy ; plus
  utilisé par AI Studio.
- `~/polystrata-forum-runs/` : conservé (archive/oracle) ; pointer
  `AI_STUDIO_RUNS_DIR` dessus si besoin de relecture.
- `~/Bureau/sandbox_polystrata` : conservé ; la nouvelle sandbox est un dossier
  neuf (`~/Bureau/sandbox_ai_studio`).
