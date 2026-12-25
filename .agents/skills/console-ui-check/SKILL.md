---
name: console-ui-check
description: >
  Vérificateur visuel de la Console TheRing (Playwright/Firefox) : lance une
  Console isolée avec fixtures déterministes, exécute des recettes de mesure et
  de captures (`smoke`, `history`) et répond directement (mesures, checks
  PASS/FAIL, chemins des captures, code 0/1). Utiliser pour toute vérification
  visuelle ou de layout de l'UI Console (ticket/PRD UI, revue IRL, avant/après
  CSS) au lieu de supposer le CSS (C-001).
---

# console-ui-check — vérification visuelle de la Console

Mission unique : mesurer et capturer l'UI de la Console TheRing dans un
navigateur réel (Firefox Playwright), sur une **Console isolée** alimentée par
des fixtures déterministes, et répondre directement — sans fichier annexe
imposé.

## Prérequis (outil hôte, hors dépôt)

- `uv` + dépendances du dépôt (extra console installé : `uv sync --extra console`).
- Node/npm (pour le build frontend et Playwright).
- **Playwright global npm** (pas de dépendance Playwright dans `package.json`) :

  ```bash
  npm install -g playwright@1.64.0
  playwright install firefox
  ```

  Le paquet global est attaché au Node nvm courant (`npm root -g`) : après un
  changement de version Node, réinstaller Playwright et Firefox.
- Aucun fallback `~/.hermes` : l'outil résout le paquet global via
  `npm root -g` (surcharges : `PLAYWRIGHT_GLOBAL_ROOT`, `PLAYWRIGHT_MODULE`) et
  échoue explicitement si le paquet ou Firefox manque.

## Commandes

Depuis la racine du dépôt :

```bash
# Recette de référence (Historique, invariants PRD-002) — recette par défaut
uv run python .agents/skills/console-ui-check/scripts/run_check.py \
  --recipe history

# Vérification rapide de chargement
uv run python .agents/skills/console-ui-check/scripts/run_check.py \
  --recipe smoke

# Pop-up de sélection providers/modèles (routes mockées, capture ciblée)
uv run python .agents/skills/console-ui-check/scripts/run_check.py \
  --recipe provider-menu

# Cibler des largeurs / un dossier de captures / sauter le build
uv run python .agents/skills/console-ui-check/scripts/run_check.py \
  --recipe history --widths 1440,1024,900,800 --out /tmp/mon-probe --no-build

# Sortie JSON (debug uniquement, hors contrat de preuve)
uv run python .agents/skills/console-ui-check/scripts/run_check.py --recipe smoke --json
```

Options : `--recipe` (défaut `history`), `--widths`
(défaut `1600,1440,1280,1024,900,800,700`), `--height` (défaut `900`), `--out`
(défaut `/tmp/console-ui-probe/<horodatage>/`), `--device-scale-factor`
(défaut `1` — DPR/netteté des captures), `--no-build`, `--json`.

## Workflow

1. Choisir la recette (`history`, `smoke`) ou en ajouter une (voir ci-dessous).
2. Lancer la commande : l'orchestrateur construit le frontend (sauf
   `--no-build`), génère les fixtures dans un dossier temporaire, démarre la
   Console sur un **port libre** avec `AI_STUDIO_RUNS_DIR`,
   `AI_STUDIO_SCENARIOS_DIR`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME` isolés, attend
   `/api/health` (`web_built=true`), exécute le probe puis arrête la Console et
   nettoie les fixtures.
3. Lire la **réponse directe stdout** : par largeur, mesures clés, checks
   `PASS`/`FAIL`, chemin de la capture et erreurs console ; code de sortie `0`
   si tout passe, `1` sinon.
4. Preuve de ticket/PRD : coller le résumé stdout et les chemins des captures
   dans le journal. Aucun `report.json` n'est exigé.

## Contenu du skill

- `scripts/fixtures.py` — fixtures déterministes : 2 scénarios TOML
  (`TEST-101` trois agents par défaut, `TEST-102` provider/modèle explicites),
  17 runs (multi providers/modèles, run sans `inference`, trois agents
  `défaut`, verdicts variés, run interrompu et run sans rapport ; runs
  génériques pour dépasser la hauteur du tableau), `settings.toml` de fixture
  avec providers `openai-chat` `lifecycle=remote` (aucune sonde réseau).
- `scripts/run_check.py` — orchestrateur isolé (port libre, build par défaut,
  attente `/api/health`, arrêt propre y compris sur signal, nettoyage).
- `scripts/probe.cjs` — probe Playwright/Firefox (CommonJS, résolution globale
  npm), boucle de largeurs, captures (viewport par défaut ou multiples ciblées
  `selector`/`clip` + `padding` demandées par la recette, DPR via
  `--device-scale-factor`), collecte des erreurs console, réponse directe et
  code `0`/`1` ; `--json` pour debug.
- `scripts/recipes/smoke.cjs` — chargement Console, absence de débordement
  horizontal global.
- `scripts/recipes/history.cjs` — invariants de l'Historique : bandeau sur une
  ligne à `width >= 1024`, wrap à `width <= 900`, bottom bar sticky, scroll
  vertical interne du tableau (en-tête sticky visible), zéro erreur console.
- `scripts/recipes/provider-menu.cjs` — pop-up ProviderMenu : ouverture, deux
  colonnes, providers listés (badge `défaut`), modèles et capacités, sélection
  d'un autre provider avec rechargement des modèles, zéro mutation d'API ;
  `/api/providers` et `/api/providers/*/models` sont mockés dans la recette
  (hors ligne, aucun POST) ; captures viewport + pop-up ciblé.

## Ajouter une recette

Créer `scripts/recipes/<nom>.cjs` exportant une fonction asynchrone :

```js
module.exports = async ({ page, width, height, baseUrl, outputDir }) => ({
  measures: { /* valeurs mesurées lisibles */ },
  checks: [{ name: 'mon_check', ok: true, detail: 'détail lisible' }],
  captures: [
    { name: 'viewport' },
    { name: 'popup', selector: '.provider-popup', padding: 8 },
    // ou une zone : { name: 'zone', clip: { x: 20, y: 20, width: 300, height: 200 } }
  ],
});
```

- Sans `captures`, le probe prend une capture **viewport** unique
  `<recette>-<largeur>.png` (comportement historique).
- Avec `captures`, chaque entrée produit `<recette>-<largeur>-<nom>.png` :
  - `selector` : cadrage sur l'élément visible (+ `padding` autour, défaut 0),
    clippé au viewport ;
  - `clip` : `{ x, y, width, height }` (+ `padding`), clippé au viewport ;
  - ni l'un ni l'autre : viewport complet ;
  - `selector` et `clip` sont mutuellement exclusifs (une entrée qui combine
    les deux est un `FAIL`) ; un élément introuvable ou un clip invalide produit un check
    `capture_<nom>` en `FAIL` et un code de sortie 1.
- `--device-scale-factor 2` double la résolution des PNG (netteté) sans changer
  le layout CSS / les largeurs de référence.

Le probe ajoute automatiquement le check `no_console_errors` et les captures.

## Recettes

- `history` — invariants layout de l'Historique (recette par défaut).
- `smoke` — chargement Console, absence de débordement horizontal global.
- `provider-menu` — pop-up providers/modèles (routes mockées, action de
  changement de provider, capture ciblée du pop-up).

## Limites

- **Pas un gate CI** : Playwright/Firefox sont des outils hôtes (nvm, cache
  `~/.cache/ms-playwright`). Les régressions durables restent couvertes par
  Vitest/React et pytest ; `./check.sh` n'exécute pas ce skill.
- **Firefox uniquement** ; pas de baseline pixel/accessibilité/E2E complet.
- **Lecture seule** : jamais d'écriture dans `~/thering-runs`,
  `~/.config/ai-studio` ni dans les serveurs de dev (`:8000`, `:5173`, `:8765`) ;
  aucun lancement d'inférence ou de serveur moteur.
- `--no-build` peut mesurer un `dist/` périmé ; préférer le build par défaut
  pour vérifier une modification en cours.
- `--json` est un mode debug, pas le contrat de preuve.

## Dépannage

- `Playwright introuvable` → `npm install -g playwright@1.64.0` puis vérifier
  `npm root -g` / définir `PLAYWRIGHT_GLOBAL_ROOT` (ou `PLAYWRIGHT_MODULE`).
- `lancement de Firefox Playwright impossible` → `playwright install firefox`
  (avec le Playwright global courant).
- `web_built=false` ou build absent → retirer `--no-build` ou lancer
  `npm run build` dans `src/ai_studio/thering/console/web`.
- `recette inconnue` → le message liste les recettes disponibles.
- Après un changement de version Node (nvm), réinstaller le paquet global et
  Firefox. En cas d'interruption, vérifier qu'aucun processus Console du skill
  ne subsiste (`pgrep -af "ai-studio thering console"`), sans toucher au serveur
  de dev de l'utilisateur.
