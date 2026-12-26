# TICKET-02 — Workflow GitHub Actions sur tag `v*` (gate Linux + Windows, build, artefacts)

- PRD : `PRD-011-ci-github-actions-releases`
- App / périmètre : process (CI)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-26

## Objectif (atomique)

Un workflow GitHub Actions déclenché **uniquement par un tag `v*` poussé sur
`main`** (aucune branche de dev) valide le code sur Linux et Windows, construit
le frontend puis la distribution (`wheel` + `sdist` + `SHA256SUMS`) et vérifie
l'installation du wheel avec `pip`.

## Périmètre

- `.github/workflows/release.yml` (ou nom idoine) :
  - déclencheur `on: push: tags: ["v*"]` + `workflow_dispatch` ; **aucun**
    déclenchement `push` de branche ni `pull_request` ;
  - permissions minimales (`contents: read` par défaut ; `contents: write`
    réservé au job release de TICKET-03) ;
  - job `gate` (matrice `ubuntu-latest`, `windows-latest`) : Python 3.13
    (`actions/setup-python`), Node LTS (`actions/setup-node`), `uv`
    (`astral-sh/setup-uv`, actions épinglées) ; étapes `uv sync --all-extras`,
    `ruff check`, `ruff format --check`, `mypy --strict src/ai_studio`,
    frontend `npm ci && npm run lint && npm run build && npm test`, `pytest` ;
  - vérifications de tag (job ou étape) : `version` `pyproject.toml` == tag sans
    `v` ; tag ancêtre de `origin/main` (`git fetch origin main` +
    `git merge-base --is-ancestor HEAD origin/main`) — échec explicite sinon ;
  - job `build` (ubuntu) : build frontend (`npm ci && npm run build`) **puis**
    `uv build` ; vérification wheel (`console/web/dist/index.html` présent,
    pas de `node_modules`) ; génération de `dist/SHA256SUMS` (sha256sum des
    wheel + sdist) ; upload des artefacts (Actions `upload-artifact`) ;
  - job `smoke-pip` (matrice `ubuntu-latest`, `windows-latest`) : crée un venv
    propre, `pip install` de la wheel téléchargée, `ai-studio --help` (et
    vérification de l'import) — valide le chemin utilisateur **sans `uv`** ;
    option : `pip install "…whl[console]"` si l'extra s'applique.
- Pas de secrets supplémentaires (`GITHUB_TOKEN` uniquement).

Hors périmètre : publication de la GitHub Release et notes (TICKET-03),
publication PyPI, CI sur branches/PR, Playwright/`console-ui-check`, macOS,
poids de modèles.

## Critères d'acceptation

- [ ] Le workflow ne se déclenche que sur tag `v*` (ou dispatch manuel) —
      jamais sur push de branche ni PR.
- [ ] Matrice Linux + Windows verte (gate) ; les tests POSIX conditionnés
      (TICKET-01) ne font plus échouer Windows.
- [ ] Échec explicite si `version` ≠ tag ou si le tag n'est pas ancêtre de
      `origin/main`.
- [ ] La wheel construite contient `ai_studio/thering/console/web/dist/index.html`
      et pas `node_modules` ; sdist + `SHA256SUMS` produits en artefacts.
- [ ] Smoke install `pip` réussi sur Linux et Windows depuis la wheel.
- [ ] `./check.sh` local reste vert ; commit référencé `[PRD-011/TICKET-02]`.

## Plan d'attaque

1. Rédiger le workflow (jobs gate / build / smoke-pip) avec actions épinglées.
2. Vérifier la syntaxe YAML et la cohérence des commandes avec `check.sh`.
3. Documenter les limites (pas de test live serveur/GPU en CI).
4. Lancer `./check.sh` ; test réel du workflow au premier tag (validation IRL
   au moment de la release, consignée dans les notes).

## Notes / décisions

PRD-011 §5 pts 1–4, 7 validés : déclencheur `tags: ["v*"]` + `workflow_dispatch` ;
matrice `ubuntu-latest` + `windows-latest` ; échec si version ≠ tag ou tag hors
`main` ; build frontend avant `uv build` ; smoke install avec `pip` (le post
Windows du demandeur n'a pas `uv`). Dépend de TICKET-01 pour la matrice Windows.

- Implémenté le 2026-12-26 : `.github/workflows/release.yml` (jobs `gate`
  matrice ubuntu/windows, `build`, `smoke-pip` matrice ubuntu/windows ;
  déclencheur unique `push.tags: ["v*"]` + `workflow_dispatch` ; vérif
  ref=tag, version pyproject == tag, tag ancêtre de `origin/main` ; build
  frontend puis `uv build` ; vérif wheel `console/web/dist/index.html` sans
  `node_modules` ; `SHA256SUMS` ; smoke install venv propre `pip install
  "${WHEEL}[console]"` + import console API + `ai-studio --help`). Validation
  locale : YAML parsé, `uv build` réel, wheel vérifiée, `sha256sum`, smoke pip
  Linux OK (installation `[console]` comprise) ; exécution GitHub réelle au
  premier tag `v0.2.0` (à consigner). `./check.sh` vert.
