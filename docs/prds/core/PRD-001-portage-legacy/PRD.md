# PRD-001 — Portage du legacy PolyStrata vers AI Studio (P2–P6)

> Exigences d'initiative `tech` (docs/prds/core/). Dossier : `PRD.md` +
> `tickets/TICKET-NN-*.md`.
> État : **clôturé (2026-12-25) — 10/10 tickets, validé IRL utilisateur,
> mergé sur `main`** (pas de tag `v0.1.0` : décision utilisateur, non jugé
> nécessaire).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Branche : `feat/portage-legacy` — mergée sur `main` après validation IRL
> utilisateur et accord explicite (C-003).
> Référence : legacy `/home/franck/Dev/python/PolyStrata` gelé au tag
> `legacy-final` (`docs/LEGACY.md`) ; décisions : ETUDE-009 §5 (dans le legacy).

## 1. Contexte et objectif

Le reboot AI Studio a créé le dépôt neuf (bootstrap P1 : structure, procédures,
brain, gates vides, squelette `ai_studio.{core,katia,thering}`) et gelé le legacy
PolyStrata comme oracle. Ce PRD **porte le code legacy** vers la structure cible
— **sans réécriture fonctionnelle** et **sans fonctionnalité nouvelle** — avec les
tests legacy comme oracle et des validations IRL bornées aux jalons.

**Objectif unique et vérifiable** : à la fin du PRD, les deux apps produit
(**KatIA**, **TheRing** + sa **Console**) sont portées dans
`src/ai_studio/{core,katia,thering}`, leurs tests oracles passent dans la nouvelle
arborescence, les règles de dépendance sont vérifiées mécaniquement, la validation
IRL utilisateur est acquise et le dépôt est tagué `v0.1.0`.

## 2. Périmètre

### Inclus (10 tickets, séquence imposée par les dépendances)

- **T01 — core contrats & config** : `core/contracts.py` (ex-`chat_base.py` :
  `ChatMessage`, `ChatSession`, `StreamEvent`, erreurs, `sse_chunks`/`extract_*`),
  `core/settings.py`, `core/sessions.py`, constantes provider partagées
  (`DEFAULT_MODEL`/`DEFAULT_URL`, ex-KatIA → core), tests portés, extension du test
  d'architecture.
- **T02 — core providers & client** : `core/client.py`, `core/providers*.py`,
  `core/ollama_native.py`, `core/server_lifecycle.py` (infra partagée), tests
  portés (`client`, `providers`, `ollama_native`, `server_lifecycle`).
- **T03 — core outils** : `core/tools.py`, `core/filesystem.py`, `core/images.py`,
  `core/tavily.py`, `core/confirm.py`, tests portés (`tools`, `filesystem`,
  `filesystem_integration`, `images`/`chat` liés, `tavily`, `confirm`).
- **T04 — KatIA** : `katia/chat.py` (REPL, commandes, affichage), `katia/cli.py`
  (CLI + entrée `ai-studio katia`), tests portés (`chat`, `chat_base`→contrats,
  `cli`), smoke CLI/one-shot borné, config nouvelle lue (aucun accès
  `~/.polystrata`).
- **T05 — TheRing runtime** : partie vivante de `scripts/forum_poc/` absorbée dans
  `thering/runtime/` (`agent_loop`, `budget`, `journal`, `audit`, `poc_tools`,
  `autonomous_tools`, `persistence`, `orchestrator`/`setup_run_dir`, `tasks`),
  tests portés (`forum_poc`, `persistence`, `autonomous_tools`).
- **T06 — TheRing app** : `thering/{cli,testfile,factory,lifecycle,supervisor,
  verification,report,observability,dashboard,calibration}.py`, scénarios TOML
  dans `thering/scenarios/`, entrée `ai-studio thering`, tests portés
  (`harness_*`), dry-run `smoke`, run live borné sur instance isolée.
- **T07 — Console API** : `thering/console/api/*` (main, config, providers_api,
  inference, run_manager, scenarios, defaults_service), `thering/console/replay.py`
  — plus aucun `sys.path`, chemins dérivés, tests portés (`console_api`,
  `console_defaults_lifecycle_ui`, `console_inference`, `console_pilotage`,
  `console_providers_ui`, `console_replay`).
- **T08 — Console web** : frontend React/Vite dans `thering/console/web/`
  (`package.json`, `package-lock.json`, `vite.config.js`, `src/`, tests Vitest
  84), build `dist/` dans `src/` + service par FastAPI, `ai-studio thering
  console`, gate frontend dans `check.sh`, smoke API/UI borné.
- **T09 — Garde-fous étendus** : extension de `tests/test_architecture.py` et
  tests de non-régression : interdiction des imports legacy, des `sys.path`, des
  chemins/noms legacy (`scripts/harness`, `apps/console`, `~/.polystrata`,
  `POLYSTRATA_*`, `harness.*`, `forum_poc.*`, `polystrata.*`) hors liste blanche
  (moteur PolyStrata, `kind = "polystrata"`), vérification de la doc providers
  (README documente toutes les clés), test « aucun fallback `~/.polystrata` »,
  vérification des ressources empaquetées.
- **T10 — Cutover** : README/CHANGELOG/GLOSSARY/STATUS finalisés, guide migration
  settings/.env validé, validation IRL utilisateur des deux apps (+ Console),
  contrôle de non-régression (suite legacy intacte), tag `v0.1.0`, legacy intact.

### Exclus (hors périmètre)

- **Aucune fonctionnalité nouvelle** ; toute envie → `BACKLOG.md` (feature freeze).
- Scripts historiques et PoC gelé (`scripts/one_shot.py`,
  `long_context_test.py`, `check_pi_models.py`, `forum_poc/{run,autonomous,
  autonomous_tasks,presentation}.py` et tests associés) : restent dans le legacy.
- Retrait/ajout de providers ou changement de sémantique (`kind`, capacités,
  thinking, `parallel`/`max_concurrent`) : portage à l'identique (PRD-033 legacy).
- Performance des agents parallèles et finitions UI Console (Scène 2D,
  Historique) : au `BACKLOG.md`, pas ici.
- Migration des données utilisateur (`~/.polystrata/` → `~/.config/ai-studio/`,
  `.env`) : **manuelle, à la charge de l'utilisateur** (`docs/CONFIG.md`).
- Publication PyPI, remote Git, uv workspace multi-paquets.

## 3. Contraintes techniques

- **Legacy intact** : lecture seule (jamais modifié, y compris ses docs) ; oracle
  = ses tests (907 pytest / 3 skipped, 84 Vitest au gel). Les tests portés gardent
  **les mêmes assertions** ; seules les cibles de monkeypatch/chemins sont
  redirigées mécaniquement. Un oracle qui doit changer au-delà d'une redirection
  mécanique = **arrêt et demande** (C-003).
- **Règles de dépendance** (`docs/ARCHITECTURE.md`, `tests/test_architecture.py`) :
  `core ← katia`, `core ← thering`, `thering ← thering.console` ; aucun import
  croisé entre apps ; aucun `sys.path` ; aucun import top-level legacy ; aucun
  chemin/nom legacy dans le code (liste blanche moteur PolyStrata /
  `kind = "polystrata"`).
- **Stack et qualité** : Python 3.13, uv, ruff/format, mypy `--strict` sur
  `src/ai_studio`, pytest ; frontend React/Vite + Vitest (npm ci/build/test).
  Gate racine `./check.sh` au vert à chaque ticket.
- **Dépendances** : prod `prompt-toolkit`, `python-dotenv`, `rich` ; extra
  `console` `fastapi`, `uvicorn[standard]` ; dev `pytest`, `ruff`, `mypy` — pas de
  `httpx2` (inutilisé, retiré au bootstrap).
- **Config et chemins** (dérivés au runtime, pas de constante en dur) : settings
  `$XDG_CONFIG_HOME/ai-studio/settings.toml` (défaut `~/.config/ai-studio/…`),
  chats `$XDG_DATA_HOME/ai-studio/chats/`, runs `~/thering-runs/`
  (`AI_STUDIO_RUNS_DIR`), scénarios `thering/scenarios/` (`AI_STUDIO_SCENARIOS_DIR`),
  env `AI_STUDIO_*`. **Aucun fallback `~/.polystrata/`** : config absente =
  erreur explicite avec exemple minimal.
- **Ressources empaquetées** : `[tool.uv.build-backend] source-include` (spike P1
  validé) embarque `scenarios/` et `console/web/` ; chemins résolus depuis
  `__file__`/ressources du paquet, jamais le CWD ; `dist/` et `node_modules/`
  ignorés et servis uniquement au build.
- **Gouvernance** : un ticket = un commit référencé `[PRD-001/TICKET-NN]`,
  `STATUS.md` à jour à chaque jalon (C-009), arrêts C-003 (nouvelle arête, couture
  publique, oracle à modifier, périmètre qui grossit).

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Porter aussi `scripts/one_shot.py` / `long_context_test.py` / `check_pi_models.py` | écarté | outils urllib/env legacy redondants avec la CLI/providers (§5.7) |
| Renommer `chat_base` → `core/contracts.py` | retenu | moindre diff, sémantique de contrat de transport (T01) |
| `katia/web/` (webapp étage 2) | hors PRD | réservé dans la structure, backlog |
| Tests live serveur (skipped legacy) | conservé | politique de skip reprise à l'identique (T02/T04/T06) |

## 5. Points ouverts

Aucun point bloquant : les arbitrages sont tranchés (ETUDE-009 §5, 2026-12-25).
Choix d'implémentation laissés aux tickets (documentés dans leurs notes) :

1. **T01** — nom exact du module de contrats : `core/contracts.py` (recommandé) ou
   `core/chat_base.py` (moindre diff). Retenu : `core/contracts.py`, avec
   ré-export éventuel documenté.
2. **T06** — emplacement de `orchestrator.py`/`tasks.py` vivants vs PoC gelé :
   cartographie précise au ticket (imports du CLI/runtime vivant), le reste reste
   legacy.
3. **T08** — fallback éventuel `web/` hors `src/` : **interdit sans arrêt et
   demande** (option D non retenue, le spike P1 a validé `src/`).
4. **T10** — version taguée : `v0.1.0` (déjà actée §5.6).
