# PRD-011 — CI GitHub Actions et diffusion des releases

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/process/PRD-011-ci-github-actions-releases/` (périmètre
> `process`, nature `process`). Point de reprise global : `STATUS.md`.
> État : **terminé** (2026-12-26 — 3/3 tickets validés, gate `./check.sh` vert ;
> **mergé sur `main`** (merge `2c92466`, branche `feat/ci-github-actions-releases`) ;
> **exécution réelle validée** : run `51958782755` vert (gate Ubuntu + Windows, build,
> smoke `pip` Ubuntu + Windows, GitHub Release `v0.2.0` publiée avec wheel,
> sdist et `SHA256SUMS`)).

## 1. Contexte et objectif

Le dépôt est désormais associé à un dépôt GitHub dédié
(`git@github.com:Franck-Demongin/AI_Studio.git`) mais n'a **aucune
automatisation** : pas de `.github/`, gate `./check.sh` lancé à la main (bash +
`uv` + Node), release purement manuelle (`uv build` + tag annoté), pas de
diffusion de wheel. L'entrée `BACKLOG.md` « CI GitHub Actions et diffusion des
releases (wheel/sdist) » (2026-12-26) est retirée pour être instruite ici.

**Contraintes de cadrage du demandeur** (2026-12-26) :

- **seules `main` et les tags sont poussés** — **aucune branche de dev** n'est
  poussée sur GitHub ;
- la CI/release est **déclenchée au push de `main` avec un nouveau tag**
  (`vX.Y.Z`) — pas de CI par commit/PR ;
- le post Windows du demandeur n'a **que `pip`** (pas `uv`) : la diffusion doit
  fournir un **wheel installable avec `pip`**, et le workflow doit vérifier ce
  chemin d'installation ;
- la wheel est **pure Python** (`py3-none-any`) et embarque déjà
  `console/web/dist/` (frontend Vite buildé) + les scénarios TheRing
  (`tests/test_garde_fous.py`) ; `dist/` est gitignoré → le build frontend
  (`npm ci && npm run build`) doit précéder `uv build`.

**Objectif unique et vérifiable** : pousser un tag `vX.Y.Z` sur `main` exécute
un workflow GitHub Actions qui valide le code (Linux + Windows), construit le
frontend et la distribution (wheel + sdist), crée une **GitHub Release** sur ce
tag avec les artefacts téléchargeables, et échoue si le tag et la version du
projet ne concordent pas ou si un test échoue — sans jamais nécessiter de
branche de développement sur le remote.

## 2. Périmètre

### Inclus

1. **Workflow GitHub Actions déclenché par tag**
   - Déclencheur : `push` de tag `v*` (créé sur `main`), plus
     `workflow_dispatch` optionnel pour rejouer manuellement.
   - **Aucun** déclenchement sur `push` de branches (`main` ordinaire ou `feat/*`)
     ni sur `pull_request`.
2. **Gate de validation (matrice Linux + Windows)**
   - Job(s) `ubuntu-latest` et `windows-latest` (Python 3.13, Node LTS, `uv`
     installé par l'action CI — l'utilisateur final reste sur `pip`).
   - Étapes : `uv sync --all-extras`, `ruff check`, `ruff format --check`,
     `mypy --strict src/ai_studio`, frontend Console `npm ci && npm run lint &&
     npm run build && npm test`, `pytest`.
   - **Conditionnement des tests POSIX sous Windows** (nécessaire à la CI
     Windows verte) : marquer/skip `sys.platform != "linux"` les tests
     intrinsèquement POSIX (faux exécutables `#!/bin/sh` + `chmod`, `chmod
     0o000`, `/tmp`, `HOME`/`XDG_*`, `SIGTERM`, `ss`/`/proc`, tests du skill
     `console-ui-check`), sans affaiblir leur exécution sous Linux.
3. **Build de la distribution**
   - Vérification de cohérence : `version` de `pyproject.toml` == tag
     (`v0.2.0` ↔ `0.2.0`) ; échec explicite sinon.
   - Build frontend **avant** `uv build` (la wheel doit contenir
     `ai_studio/thering/console/web/dist/index.html` ; garde-fou
     `tests/test_garde_fous.py`).
   - Artefacts : `dist/ai_studio-X.Y.Z-py3-none-any.whl`,
     `dist/ai_studio-X.Y.Z.tar.gz`, `SHA256SUMS`.
   - Smoke install **avec `pip`** dans un venv propre (Linux et Windows) :
     `pip install ai_studio-X.Y.Z-py3-none-any.whl` puis `ai-studio --help`
     (et `pip install "ai_studio-X.Y.Z-py3-none-any.whl[console]"` pour
     l'extra Console si applicable).
4. **GitHub Release sur le tag**
   - Création/mise à jour de la Release GitHub pour le tag `vX.Y.Z` avec les
     assets (wheel, sdist, `SHA256SUMS`) (`permissions: contents: write` via
     `GITHUB_TOKEN`, aucun secret supplémentaire).
   - **Notes de release** : si un fichier `docs/releases/<tag>.md` existe
     (convention proposée, notamment pour la **première release** descriptive
     des packages : wheel, contenu — KatIA/TheRing/Console `dist`, scénarios,
     extra `[console]`, installation `pip`/`uv`, limites Windows/WSL), il est
     utilisé comme corps ; sinon la section `[X.Y.Z]` du `CHANGELOG.md` ; à
     défaut la liste des commits depuis le tag précédent (lien `Full
     Changelog`). `--generate-notes` de GitHub a été abandonné (note vide sans
     PR fusionnée).
   - La Release n'est publiée que si tous les jobs de validation/build
     réussissent.
5. **Documentation d'installation et de release**
   - Procédure de release (bump SemVer `pyproject.toml`, `CHANGELOG.md`, commit
     sur `main`, tag annoté `vX.Y.Z`, `git push origin main --follow-tags`) —
     où la placer (`README.md` ou `docs/RELEASE.md`) tranchée en §5.
   - Installation utilisateur **pip** (wheel de la Release + extra `[console]`)
     et `uv` ; WSL2 pour le moteur local / la sandbox (renvoi ETUDE-001).
6. **Tests / garde-fous du workflow**
   - Le workflow échoue si version ≠ tag, si un test/lint échoue, si la wheel
     n'embarque pas `console/web/dist`, ou si l'install `pip` ne fonctionne pas.
   - Aucun poids de modèle ni secret dans les artefacts ; permissions minimales.

### Exclus (hors périmètre)

- **CI sur branches de dev / PR** : interdit par la politique de cadrage (aucune
  branche de dev poussée) ; à réévaluer plus tard si le besoin apparaît.
- **Publication PyPI / Trusted Publishing** : hors v1 (GitHub Release d'abord) ;
  à réévaluer (nom `ai-studio` à vérifier sur PyPI).
- **Build hook custom pour le frontend** (forcer `uv build` seul à builder Vite) :
  hors v1 — le workflow ordonne build frontend → `uv build` ; un script de build
  documenté suffit.
- **Playwright / `console-ui-check` dans la CI** : hors v1 (plus lourd, non
  bloquant ; reste local).
- **Moteur local PolyStrata sous Windows, sandbox Windows, adaptateur processus
  Windows** : hors périmètre (ETUDE-001 §5).
- **Déploiement multi-plateformes / binaire autonome** (PyInstaller…) : hors
  périmètre.
- **CI macOS** : hors v1 (support cible Linux/Windows remote-first).

## 3. Contraintes techniques

- **Politique Git** : `main` + tags uniquement sur le remote ; les branches
  `feat/*` restent locales (merge sur `main` après validation, accord explicite
  — C-003/C-011). Le premier tag après ce PRD sera probablement `v0.2.0` (après
  merge de `feat/portabilite-windows-v1` local et validation).
- **Actions épinglées** (versions majeures stables : `actions/checkout`,
  `actions/setup-python`, `actions/setup-node`, `astral-sh/setup-uv`) ;
  `permissions` minimales (`contents: write` limité au job release).
- **Build** : Node LTS + `npm ci` dans `src/ai_studio/thering/console/web` ;
  `uv build` (backend `uv_build`) ; wheel pure Python (`requires-python >= 3.13`).
- **Compatibilité pip** : la wheel ne doit rien exiger de `uv` au runtime ni à
  l'installation ; dépendances core `prompt-toolkit`, `python-dotenv`, `rich`,
  `tzdata` (PRD-010) ; extra `[console]` `fastapi`, `uvicorn[standard]`.
- **Règles du dépôt** : `check.sh` reste le gate local Linux ; le workflow
  reprend les mêmes étapes (sans dupliquer les règles de `CONVENTIONS.md`) ;
  CHANGELOG Keep a Changelog, SemVer strict (AGENTS.md).
- **Tests Windows** : conditionner via `sys.platform` / `pytest.mark.skipif`
  sans masquer les tests multi-plateformes (dont ceux de PRD-010).

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| CI sur branches de dev / PR | rejeté (politique cadrage) | aucune branche de dev poussée ; à réévaluer plus tard |
| Publication PyPI (Trusted Publishing OIDC) | hors v1 | après GitHub Release ; vérifier disponibilité du nom |
| Workflow macOS | hors v1 | support remote-first Linux/Windows |
| Playwright / `console-ui-check` en CI | hors v1 | validation visuelle IRL locale |
| Build hook Vite (`hatchling`/custom) pour `uv build` seul | hors v1 | le workflow ordonne build frontend → `uv build` |
| Signature des artefacts / attestations provenance | hors v1 | à évaluer après première release |
| Installation via `pip install git+https://…` | hors v1 | la Release wheel est le chemin officiel |

## 5. Points ouverts

Questions à trancher avant implémentation (propositions de l'agent) :

1. **Déclencheur exact** — *bloquant* : **Proposition** : `on.push.tags:
   ["v*"]` uniquement, plus `workflow_dispatch` (rejeu manuel) ; aucun
   déclenchement sur push `main` sans tag ni sur branches. *(À confirmer : le
   demandeur a indiqué « déclenché quand on pousse main avec un nouveau tag ».)*
2. **Matrice des runners** — *non bloquant* : **Proposition** :
   `ubuntu-latest` + `windows-latest` (pas de macOS en v1) ; build wheel sur
   Ubuntu puis smoke install `pip` sur les deux OS.
3. **Contenu de la GitHub Release** — *non bloquant* : **Proposition** :
   assets `ai_studio-X.Y.Z-py3-none-any.whl`, `ai_studio-X.Y.Z.tar.gz`,
   `SHA256SUMS` ; notes générées depuis la section `[X.Y.Z]` de `CHANGELOG.md`
   (échec si section absente) ; publication automatique sur tag.
4. **Vérification tag ↔ `main` ↔ version** — *non bloquant* : **Proposition** :
   échec si `pyproject.toml` ≠ tag ; échec si le tag n'est pas un ancêtre de
   `origin/main` (fetch de `main` puis `git merge-base --is-ancestor`).
5. **Conditionnement des tests POSIX** — *non bloquant* : **Proposition** :
   `pytest.mark.skipif(sys.platform != "linux")` sur les tests concernés
   (inventaire au ticket), aucun test multi-plateforme skippé.
6. **Emplacement de la documentation release** — *arbitrage* : **Proposition** :
   section « Release » dans `README.md` + `CHANGELOG.md` (pas de nouveau fichier
   `docs/RELEASE.md`).
7. **Installation Windows sans `uv`** — *arbitrage* : **Proposition** : documenter
   `pip install ai_studio-X.Y.Z-py3-none-any.whl` (+ `[console]`) depuis la
   GitHub Release ; `uv` reste optionnel pour le développement ; note rapide
   `pip install uv` pour tester depuis les sources.

**Validation (2026-12-26, demandeur)** : PRD **validé** ; points 1–7 confirmés
tels que proposés. **Exigence ajoutée** : notes de release auto-générées depuis
les messages de commit (releases suivantes), sauf la première release qui porte
une description descriptive des packages (wheel/contenu/installation).
Convention retenue pour l'implémentation : `docs/releases/<tag>.md` prioritaire,
sinon `--generate-notes`. Tickets créés : TICKET-01 à TICKET-03 (C-013).
