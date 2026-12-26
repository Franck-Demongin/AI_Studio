# Changelog

Toutes les évolutions notables d'AI Studio sont consignées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Modifié

- **CI — actions GitHub passées à Node 24 et notes de release robustes** :
  `actions/checkout@v7`, `actions/setup-python@v7`, `actions/setup-node@v7`,
  `actions/upload-artifact@v7`, `actions/download-artifact@v8`,
  `astral-sh/setup-uv@v10.4.2` (fin du warning Node.js 20) ; corps de la Release
  = `docs/releases/<tag>.md` s'il existe, sinon section `[X.Y.Z]` du
  `CHANGELOG.md`, sinon commits depuis le tag précédent + lien `Full Changelog`
  (`gh --generate-notes` produisait une note vide sans PR).

## [0.2.1] — 2026-12-26

### Corrigé

- **Chargement des secrets `.env` en wheel installée (PRD-012, T01–T03)** : les
  `load_dotenv()` cherchaient `.env` depuis le fichier du module (`site-packages`
  en wheel installée) au lieu du dossier courant → clés Tavily/providers
  introuvables hors dépôt. Chargement centralisé (`core/env.py`) indépendant du
  lieu d'installation : précédence variables du processus >
  `AI_STUDIO_ENV_FILE` (invalide → avertissement non bloquant unique) > `.env`
  du cwd le plus proche > `.env` du dossier de config utilisateur
  (`~/.config/ai-studio/.env`, Windows `%USERPROFILE%\.config\ai-studio\.env`) ;
  migration des 5 appelants et chargement aux entrées CLI/Console ; création
  best-effort de `~/.config/ai-studio/.env.example` au premier lancement (jamais
  de `.env` automatique) ; documentation README/`docs/CONFIG.md`.

## [0.2.0] — 2026-12-26

### Ajouté

- **Outillage — CI GitHub Actions et diffusion des releases (PRD-011, T01–T03)** :
  workflow `.github/workflows/release.yml` déclenché **uniquement sur tag `v*`**
  poussé sur `main` (aucune branche de dev sur le remote ; `workflow_dispatch`
  sur tag) — gate Linux + Windows (ruff, format, mypy `--strict`, frontend
  `npm lint/build/test`, pytest avec tests POSIX conditionnés `sys.platform`),
  vérifications version `pyproject.toml` == tag et tag ancêtre de `main`, build
  frontend puis `uv build` (wheel + sdist + `SHA256SUMS`, contrôle du frontend
  embarqué), smoke install `pip` dans un venv propre (Linux + Windows, extra
  `[console]`), GitHub Release automatique avec assets et notes
  (`docs/releases/<tag>.md` prioritaire — `v0.2.0` descriptif des packages —
  sinon notes auto-générées depuis les commits) ; README : installation depuis
  une release avec `pip` (sans `uv`) + section « Release ».
- **Console — possession serveur, confirmation externe et chargement du modèle
  (PRD-009, T01–T03)** : suivi de possession des serveurs `polystrata` par
  endpoint local (plus de fausse modale « serveur préexistant » quand plusieurs
  providers partagent `127.0.0.1:8080` ; bascule à chaud sans modale ; changement
  de provider frère sans modale) ; confirmation conservée pour un vrai serveur
  externe avec message par endpoint/port et couple cible (sans `provider_id`
  ambigu) ; modale dédiée avec spinner pendant le chargement d'un modèle
  sélectionné.
- **Console — désélection du test depuis la fiche Test** : icône discrète à
  droite du titre du test (`X`, 26×26, sans fond ni bordure, tooltip), qui
  désélectionne le test (et le run archivé éventuel) et ramène au Hero ;
  verrouillée pendant un run en cours ; placeholder mis à jour sur Console/
  Scène/Timeline/Forum sans run (« Aucun run à afficher — Sélectionne un test
  depuis l'onglet « Test » ou lance le test sélectionné en cliquant sur
  « Lancer ». »).
- **Console — Hero en écran d'accueil hors onglets (PRD-008, T01–T04)** : le
  Hero (« Bienvenue dans TheRing ») devient un écran d'accueil hors onglets,
  affiché au chargement/rechargement sans `.toolbar` (onglets et `Lancer`
  redondant masqués), header et sidebar conservés ; lien discret « Afficher le
  test » sous `Lancer` (désactivé sans test, style lien texte, hover/focus
  accent) ouvrant la fiche du test dans l'onglet Test sans lancer de run ;
  run actif au chargement → retour direct sur Console avec sélection et live
  rattaché ; clic sur Test sans test sélectionné → retour au Hero ; header
  unique `TheRing` + sous-titre contextuel (fallback `Console`) sur toutes les
  pages ; badge provider/modèle aligné en haut à droite du header avec le
  sélecteur de modèle (chevron) intégré dans le badge ; Hero titré `TheRing`
  avec sous-titre fun (« LÂCHEZ VOS AGENTS IA DANS L'ARÈNE », muted, light,
  letter-spacing élargi) et ligne d'accent colorée sous le sous-titre ;
  tooltip de résumé du test (`question`) au survol des entrées du sélecteur de
  test (Hero et fiche Test, texte multiligne max 320 px).
- **Console — sidebar repliable (PRD-007, T01–T04)** : sidebar escamotable
  (300 px ↔ rail 52 px) animée en ease-out (désactivée en
  `prefers-reduced-motion`), poussant le contenu ; état persisté dans
  `localStorage` (`ai-studio.console.ui`, objet JSON extensible
  `{"sidebar":{"collapsed":bool}}`, dépliée par défaut, fallback sûr) ;
  rail replié avec icônes `Modèle` (`Brain`) et `Run` (`Activity`) ouvrant des
  pop-up portail non modales (`ModelSettings` et section Run extraite
  `SidebarRunSection`), une seule à la fois, fermeture clic extérieur/`Échap`/
  re-clic/dépliage ; bottom bar verticale sticky en bas ; icônes
  ouverture/fermeture, Modèle, Run et Historique sans fond ni bordure (zone
  34×34, hover couleur, `focus-visible`) ; ≤ 900 px : bouton de repli masqué,
  sidebar dépliée, préférence persistée conservée ; icônes `Brain`/`Activity`
  reprises dans les cartes Modèle/Run, Hero tab Test recentré sur le contenu,
  en-tête de fiche Test sans padding hérité.
- **Console — réorganisation UI (PRD-006, T01–T05)** : tab Test point d'entrée
  avec Hero modernisé (objectif TheRing, sélecteur pill, réglages avec stepper
  −/+, `Lancer` centré) ; plus de présélection auto ; sidebar allégée (carte
  « Piloter » commentée dans le code) ; fiche Test avec ligne sélecteur +
  bouton `option` (pop-up réveil/dry-run/durée conditionnelle, champs
  verrouillés pendant un run) ; toolbar : switch unique `Lancer`/`Arrêter` +
  `Reload` conservé, pills/tags lifecycle retirées ; ligne d'infos commune
  `RunInfoBar` sur Console/Scène/Timeline/Forum (Console = résumé objectif +
  métriques, autres = compacte, tons selon l'état running/paused/pass/fail/
  warning/interrupted, badges sous le sous-titre alignés à gauche).
- **Outillage — lint/format JS Console et skills (PRD-005, T01–T03)** :
  `@biomejs/biome` 2.6.12 en devDependency de la Console, `biome.json` racine
  couvrant `console/web/src/**/*.{js,jsx}`, `vite.config.js` et
  `.agents/skills/**/*.{js,cjs}` (formatter 2 espaces/88/quotes simples JS,
  `preset: recommended` + hooks React, git ignore) ; scripts npm `lint` /
  `lint:fix` ; rattrapage complet des sources JS/JSX et des scripts `.cjs` du
  skill `console-ui-check` (42 fichiers, 0 diagnostic) ; `SKILL.md` amendé ;
  `npm run lint` branché au gate `check.sh` avant build/Vitest.
- **Console — infobulles unifiées (PRD-004, T01–T03)** : composant `Tooltip`
  dédié (portail `document.body`, `position: fixed`, clamp viewport + bascule
  au-dessus, survol souris et focus clavier, Échap, `role="tooltip"` +
  `aria-describedby`), thème via variables CSS (fond `--bg`, texte `--text`,
  bordure `--line`), alignement au curseur (+ gap 8 px) au survol et au trigger
  au focus clavier, `min-width` 140 px / `max-width` 320 px avec ellipsis par
  ligne trop longue ; migration des 35 `title` natifs de la Console
  (12 fichiers, prop `Select.tooltip`), une seule infobulle ouverte à la fois.
- **Console — Historique refondu (PRD-002, T01–T05)** : bottom bar sticky de la
  sidebar avec icône `Historique` (onglet et bouton de la section Run retirés) ;
  colonne `Provider / modèle` = couple sélectionné au niveau de l'app
  (ellipsis) ; colonne `Agents` avec infobulle par agent (`provider/modèle` ou
  `défaut` selon la fiche) ; tri global par `started_at` décroissant ; `Quand`
  issu de `started_at` ; bandeau de filtres sur une ligne aux largeurs usuelles
  (wrap ≤ 900 px) ; actions `Live` + icône `Arrêter` pour un run en cours,
  `Ouvrir` sinon ; scroll vertical limité au tableau (en-tête sticky, filtres
  fixes).
- **Console API / replay** : `/api/runs` expose `provider`, `model`,
  `inference`, `test_file_sha256` et trie globalement par date ;
  `/api/scenarios` expose `agent_specs` et `test_file_sha256` ; la vue de replay
  restitue `requested_model` et `thinking` par agent ; les vues de replay
  affichent les réglages archivés du run (y compris modèle disparu/config
  globale changée), en lecture seule, et distinguent la config globale courante.
- **Process** : `CONVENTIONS.md` refondu (entrées bornées, triage bloquant /
  non bloquant / arbitrage, C-013 « un PRD brouillon ne porte pas de tickets »
  + gate pytest) ; procédure de lancement PRD corrigée (cadrage → PRD brouillon
  → validation → tickets) ; snapshot temporaire
  `_pending/conventions-avant-refonte.md`.
- **Outillage — skill `console-ui-check` (PRD-003, T01–T06)** :
  vérification visuelle de la Console via Playwright/Firefox global — fixtures
  déterministes (scénarios TOML, runs, settings isolé), orchestrateur Python
  (Console isolée sur port libre, build frontend par défaut, nettoyage/arrêt
  propre), probe Node CJS avec captures ciblées multiples
  (`selector`/`clip`/`padding`, `prepare` par capture, `--device-scale-factor`
  pour le DPR) et recettes `smoke`/`history`/`provider-menu` avec réponse
  directe sur stdout (mesures, PASS/FAIL, captures, code 0/1 ; pas de
  `report.json`) ; `--real-config` (copie lecture seule de `settings.toml` +
  runs utilisateur) avec recettes `provider-menu-live` et `history-run-tabs`
  (`UI_CHECK_TEST_ID`, captures Console/Scène) ; convention de nommage des
  futurs skills : anglais explicite kebab-case.

### Modifié

- **Portabilité Windows v1 (PRD-010, T01–T06)** — quick wins et garde-fous
  fail-closed issus d'ETUDE-001 : encodage UTF-8 explicite (`encoding="utf-8",
  errors="replace"`) des sous-processus (`providers_upstream`, `audit`,
  `run_manager`, `inference`) ; dépendance `tzdata` inconditionnelle ; détection
  des chemins d'image Windows (lecteurs, UNC, séparateur `\`, espaces) ;
  sandbox fichiers désactivée fail-closed hors Linux (`sandbox_supported()` —
  KatIA sans tools fichiers + message WSL2, TheRing runtime sans tools
  workspace et run refusé explicitement au lancement) ; fermeture d'un serveur
  préexistant refusée explicitement hors Linux (sans `ss`/`/proc`).
- `CONVENTIONS.md` C-001…C-012 consolidées (format Application / Déclencheur /
  Règle / Bornes / Vérification / Origine), `AGENTS.md`, templates et `BACKLOG.md`
  alignés.

## [0.1.0] — 2026-12-25

Version initiale du reboot AI Studio (ETUDE-009, legacy PolyStrata gelé au tag
`legacy-final`) : nouveau dépôt local, socle revu, portage complet du legacy
(PRD-001, T01–T10), validation IRL des deux apps et de la Console.

### Ajouté

- **Bootstrap P1** : projet uv `ai-studio` (paquet `ai_studio`, Python 3.13),
  structure `core/`, `katia/`, `thering/` (`runtime/`, `scenarios/`,
  `console/api/`, `console/web/`), dispatcher `ai-studio`
  (`ai-studio katia`, `ai-studio thering`, `ai-studio thering console`).
- **Core** : contrats de transport (`contracts.py`), settings XDG (`settings.py`,
  `sessions.py`), client HTTP, providers/adaptateurs (`providers*.py`,
  `ollama_native.py`), cycle de vie serveur, tools/filesystem (sandbox, HITL),
  images, Tavily, confirmation.
- **KatIA** : CLI/REPL (`ai-studio katia chat|models|providers`) — streaming,
  raisonnement, outils sandbox, web, sessions, images.
- **TheRing** : harness (`ai-studio thering`), runtime (`thering/runtime/`),
  16 scénarios TOML embarqués dans le paquet, 3 providers validés IRL.
- **Console** : API FastAPI (`thering/console/api/`), replay, frontend
  React/Vite (`thering/console/web/`, 84 tests Vitest) servi par l'API ;
  `ai-studio thering console [--port 8000]`.
- **Garde-fous** : `tests/test_architecture.py` durci (dépendances, zéro
  `sys.path`, zéro nom/chemin legacy), `tests/test_garde_fous.py` (config
  absente → erreur explicite sans fallback, ressources du wheel).
- **Configuration** : `docs/CONFIG.md` + exemple ; settings
  `~/.config/ai-studio/settings.toml`, chats XDG data, runs `~/thering-runs`
  (`AI_STUDIO_RUNS_DIR`), scénarios (`AI_STUDIO_SCENARIOS_DIR`), env
  `AI_STUDIO_*` ; aucun fallback `~/.polystrata/`.
- Procédures et savoir : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-011),
  `GLOSSARY.md` refondu, templates PRD/TICKET/ETUDE, `docs/ARCHITECTURE.md`,
  `docs/LEGACY.md`, `_pending/`, hook `.githooks/pre-commit`, `LICENSE`, brain
  (`SCHEMA.md`, skills `documentaliste` + `relecteur`, 22 sources, 34 notes).

### Modifié

- Gate racine `./check.sh` : frontend Console d'abord (`npm ci`, build Vite,
  Vitest), puis Python (ruff, format, mypy `--strict`, pytest) — ordre imposé
  par le test wheel (`console/web/dist/` est gitignoré).
- `CONVENTIONS.md` : C-012 (références `PRD-NNN`/`ETUDE-NNN` non qualifiées
  dans le code = legacy) ; `docs/ARCHITECTURE.md` : carte du cluster
  `core/providers*`.
- Dépendances dev ajoutées pour les tests/app : `httpx2`, `fastapi`, `uvicorn`.
- Identité client : User-Agent `ai-studio/<version>` ; variable
  `AI_STUDIO_URL` (ex-`POLYSTRATA_URL`).
- `pyproject.toml` : `source-exclude` `**/node_modules/**` (wheel ~0,5 Mo).
- Nettoyage d'identité post-portage : `DEFAULT_MODEL` retiré de
  `core/contracts.py` (le modèle par défaut vient de `[providers.<id>].default_model`
  dans les settings ; `ChatSession.model` vaut `""` par défaut, clé `model`
  omise du payload si vide), façade `core/providers.py` neutralisée (docstrings
  génériques, `switch_polystrata_model` non ré-exporté), libellés KatIA/TheRing
  corrigés (help `ai-studio katia`, titre OpenAPI Console, docs `testfile`/
  `factory`).

### Notes

- Taggé **`v0.1.0`** (annoté) sur `main` le 2026-12-25 — reprise de la
  politique AGENTS.md (« tag initial `v0.1.0` au cutover »).
- Legacy `~/Dev/python/PolyStrata` intact au tag `legacy-final`.
- Validation IRL : KatIA (providers, models par provider, chat sur les 3
  providers, tools date/web/filesystem) et TheRing (scénarios principaux sur
  les 3 providers) — **bilan vert**.

