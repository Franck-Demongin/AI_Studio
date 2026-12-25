# AGENTS.md — AI Studio

Socle commun et **deux apps produit** : **KatIA** (chatbot) et **TheRing** (harness,
dont la **Console** est l'UI). Dépôt `~/Dev/python/AI_Studio`, distribution
`ai-studio`, paquet `ai_studio`. Le moteur d'inférence amont s'appelle
**PolyStrata** (`~/Dev/PolyStrata`, dépôt distinct) — ne pas confondre.

## Stack

- Python 3.13
- Gestionnaire : `uv` (`uv sync`, `uv run`, `uv add`)
- Cibles : CUDA, CPU (AVX2)
- Frontend Console : React/Vite + Vitest (dans `src/ai_studio/thering/console/web/`)

## Architecture (règles de dépendance)

```text
core        ← katia             (KatIA dépend de core)
core        ← thering           (TheRing dépend de core)
thering     ← thering.console   (Console = UI de TheRing)
```

Interdits (vérifiés par `tests/test_architecture.py`) :

- `core` n'importe ni `katia`, ni `thering`, ni `thering.console` ;
- `katia` n'importe ni `thering`, ni `thering.console` ;
- `thering` n'importe pas `katia` ;
- `thering.console` n'importe jamais `katia` ;
- aucun `sys.path.insert`/`append`, aucun import top-level legacy
  (`harness.*`, `forum_poc.*`, `polystrata.*`), aucun chemin/nom legacy
  (`~/.polystrata`, `POLYSTRATA_*`, `scripts/harness`, `apps/console`) dans le
  code — le moteur PolyStrata et `kind = "polystrata"` restent légitimes.

Détail de la cible : `docs/ARCHITECTURE.md`. Legacy gelé : `docs/LEGACY.md`.

## Règles de code

- Style : ruff (lint + format), largeur de ligne par défaut (88).
- Typage : annotations complètes, `mypy --strict` sur `src/ai_studio/`.
- Pas de code mort, pas de TODO non daté.
- Docstrings Google-style sur les modules et fonctions publiques.
- Code async uniquement pour le scheduler ; le reste est synchrone.
- Tests : pytest, un fichier par module (`tests/<famille>/test_<module>.py`).
- Chaque PR : `./check.sh` — gate unique, ordre imposé : ruff, format, mypy
  `--strict`, lint Biome + frontend Console buildé + Vitest, puis pytest (le
  test wheel exige `console/web/dist/`, gitignoré — d'où le build frontend avant
  pytest).

## Politique de versionning

- SemVer strict : `MAJOR.MINOR.PATCH` (ex. `0.1.0`).
- `MAJOR` : rupture d'API ou changement de format de poids.
- `MINOR` : nouvelle fonctionnalité, rétrocompatible.
- `PATCH` : correction de bug.
- Branches : `main` (stable, taggué), `dev` (intégration), `feat/*`, `fix/*`.
- Commits : [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `chore:`, …).
- Tags annotés sur `main` uniquement. `CHANGELOG.md` tenu à jour (Keep a Changelog).
- Version source unique dans `pyproject.toml`, lue par `ai_studio.__version__`.
- Version initiale : **`0.1.0`** ; tag initial `v0.1.0` au cutover (PRD-001/T10).

## Fichiers ressources

- `pyproject.toml` — métadonnées, dépendances, config uv/ruff/mypy/pytest.
- `check.sh` — gate racine unifié (frontend Console lint Biome + buildé, puis Python).
- `README.md` — présentation, installation, config, usage.
- `STATUS.md` (racine) — point de reprise ; `BACKLOG.md` (racine) — vivier
  d'initiatives anonymes, numérotation au lancement.
- `brain/` (racine) — second cerveau (wiki de connaissances du projet, pattern
  LLM Wiki) : `SCHEMA.md` (conventions), `raw/` (sources immuables),
  `notes/` (wiki), `INDEX.md`, `LOG.md`. Géré par le skill `documentaliste`.
- `.agents/skills/documentaliste/`, `.agents/skills/relecteur/` et
  `.agents/skills/console-ui-check/` — skills projet.
- `docs/etudes/` — études (ETUDE-NNN, hors PRD), depuis
  `docs/etudes/templates/ETUDE.md` ; mécanisme : `docs/etudes/README.md`.
- `docs/prds/` — PRD classés par périmètre : `core/` (socle partagé et
  transverse/multi-apps), `katia/`, `thering/` (TheRing + Console), `process/`
  (méthode et outillage transverse : skills, AGENTS/STATUS, brain, conventions,
  templates, hook, gate). Numérotation `PRD-NNN` globale partagée (C-008).
- `docs/ARCHITECTURE.md` — structure cible et règles de dépendance.
- `docs/LEGACY.md` — pointeur vers le legacy PolyStrata gelé (chemin, tag, date,
  règles).
- `CHANGELOG.md` — historique des versions.
- `LICENSE` — licence du projet.
- `.gitignore` — artefacts Python, poids, modèles, node_modules.
- `src/ai_studio/` — code source : `core/`, `katia/`, `thering/`
  (`runtime/`, `scenarios/`, `console/api/`, `console/web/`).
- `tests/` — tests pytest, miroir des familles (`core/`, `katia/`, `thering/`,
  `console/`) + `tests/test_architecture.py`.
- `scripts/` — utilitaires (convert, bench) — à créer au besoin.
- `.githooks/` — hooks Git (pre-commit lint brain).
- `_pending/` — brouillons de design temporaires, liés au vivier.

## Organisation du travail

- L'état du projet vit dans le dépôt : `STATUS.md` (racine) est le **point de
  reprise unique** ; `docs/prds/<périmètre>/PRD-NNN-<slug>/` avec `périmètre` ∈
  `core` | `katia` | `thering` | `process` contient un dossier par initiative
  (PRD + `tickets/TICKET-NN-<slug>.md`, un ticket = une action atomique ≈ un
  commit) — règles de classement, périmètres et numérotation partagée : C-008
  et `docs/prds/README.md`.
- PRD et tickets se rédigent depuis `docs/prds/templates/` (templates consommés
  par `docs/prds/` ; ceux des études vivent dans `docs/etudes/templates/`). Un
  PRD `brouillon` ne porte pas de `tickets/` avant validation par le demandeur
  (C-013, procédure : `docs/prds/README.md`).
- Les initiatives non lancées vivent dans `BACKLOG.md` (racine), **anonymes** :
  le numéro `PRD-NNN` est attribué **au lancement**, jamais à l'idéation. Une
  entrée peut déboucher sur une **étude** préalable (`docs/etudes/`) si l'idée
  exige un creusement avant PRD.
- Conventions et leçons de code : `CONVENTIONS.md` (racine) — **lire avant toute
  modification de code** ; document normatif : chaque entrée déclare son mode
  d'application et son déclencheur, le triage des décisions (bloquant / non
  bloquant / arbitrage) est en en-tête.
- Connaissances du projet : consulter **d'abord** `brain/` (skill
  `documentaliste`, priorités du SCHEMA : notes indexées → sources brutes → web).
- Reprise : lire `STATUS.md` puis `git log` ; mettre `STATUS.md` à jour à chaque
  jalon. Travail sur branche `feat/*` pour les modifications importantes (UI de
  fond, core) ; la fusion vers `main` n'a lieu qu'après validation d'un PRD
  **complet** (les validations de tickets restent sur la branche ; `main` = jalons
  complets et éprouvés, accord explicite requis — C-003). Les broutilles validées
  en cours de session (retouches UI cosmétiques, libellés, sans impact
  fonctionnel) se commitent directement sur `main` (cf. C-011).

## Interdits pour les agents

- **Périmètre d'écriture** : travailler dans `/home/franck/Dev/python/AI_Studio`.
  Le legacy `/home/franck/Dev/python/PolyStrata` (gelé, tag `legacy-final`) et le
  dépôt du moteur `/home/franck/Dev/PolyStrata` sont **lecture seule** (le legacy
  n'est jamais modifié ; le moteur n'est jamais modifié). Toute modification hors
  de ce répertoire exige une demande expresse de l'utilisateur.
- Ne jamais importer de code du legacy sans décision tracée (`docs/LEGACY.md`) :
  le portage se fait par tickets du PRD-001, tests legacy comme oracle.
- Ne jamais committer de poids de modèle (`*.gguf`, `*.safetensors`) ni de secrets
  (`.env` ignoré).
- Ne pas modifier la version sans tag correspondant.
- Dépendances : bienvenues quand l'écosystème apporte une vraie valeur (ne pas
  réinventer la roue) ; ajout systématique via `uv add`, jamais à la main.
- Config utilisateur : `~/.config/ai-studio/settings.toml` et `.env` (racine) sont
  créés/migrés par l'utilisateur ; aucun fallback automatique vers
  `~/.polystrata/`.

## Mode de fonctionnement (autonomie de l'agent)

- Le serveur `polystrata` (moteur amont) est **utilisable** par l'agent :
  requêtes (`/health`, `/v1/models`, inférences bornées via scripts et CLI) **et
  cycle de vie** (lancer / arrêter des instances de test isolées, port dédié).
  L'interdiction formelle demeure sur la **modification des fichiers du moteur**
  (`/home/franck/Dev/PolyStrata`). Prudence : ne jamais perturber le serveur de
  dev existant ni celui qui fournit l'inférence de l'agent.
- L'agent **agit de manière autonome**, sans demande préalable à l'utilisateur :
  - exécuter les outils statiques (ruff, mypy, etc.) et appliquer les correctifs ;
  - installer des dépendances via `uv add` / `uv add --dev`, puis `uv sync` ;
  - lancer les tests (`uv run pytest`) et les scripts du dépôt, y compris ceux
    qui interrogent le serveur en cours ;
  - lire les logs et l'état serveur (dépôt moteur en lecture seule).
- Seule prudence restante : les **workloads lourds ou longs** (benchmarks complets,
  tests long contexte, générations non bornées) peuvent saturer la machine
  partagée avec l'inférence de l'agent. Les lancer uniquement si utile à la tâche,
  en les bornant (`--max-tokens`, échantillons réduits) et en l'annonçant dans la
  réponse — sans demande d'autorisation systématique.
- Protocole de livraison : l'agent écrit le code **et le valide lui-même** (lint,
  typage, tests, smoke CLI) avant de rendre la main. L'utilisateur ne garde que ce
  qui dépend de lui : changements de config moteur, benchmarks de référence, config
  utilisateur (`~/.config/ai-studio/settings.toml`, `.env`), validation IRL.
- Mode « PRD en autonomie totale » (cf. `CONVENTIONS.md` C-003) : sur autorisation
  explicite de l'utilisateur, l'agent enchaîne les tickets d'un PRD seul
  (dépendances respectées, gates au vert, un commit par ticket, `STATUS.md` à
  jour). Il s'arrête à la consommation du dernier ticket, rapporte les
  modifications, et attend le retour final de l'utilisateur. **Aucun merge vers
  `main` sans accord explicite**, même PRD complet.
