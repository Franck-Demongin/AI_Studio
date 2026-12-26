# TICKET-03 — GitHub Release automatique, notes de release et documentation

- PRD : `PRD-011-ci-github-actions-releases`
- App / périmètre : process (release/docs)
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-26

## Objectif (atomique)

Le tag `vX.Y.Z` publié sur `main` crée automatiquement une **GitHub Release**
portant la wheel, la sdist et `SHA256SUMS`, avec des notes **auto-générées
depuis les commits** — sauf la **première release**, qui utilise une description
descriptive des packages — et la procédure release/installation `pip` est
documentée.

## Périmètre

- Job `release` du workflow (après `gate` + `build` + `smoke-pip` réussis,
  `needs:`, `permissions: contents: write`) :
  - récupère les artefacts de build (wheel, sdist, `SHA256SUMS`) ;
  - **corps de la note** : si `docs/releases/<tag>.md` existe (ex.
    `docs/releases/v0.2.0.md`), l'utiliser comme corps ; sinon générer les
    notes depuis les commits via GitHub (`gh release create "$TAG" --generate-notes`
    ou API `generate-notes`) ;
  - publie/mets à jour la Release du tag avec les assets (wheel, sdist,
    `SHA256SUMS`) — idempotent en cas de rejeu (`gh release view`/`upload -—clobber`
    ou `softprops/action-gh-release`).
- Première release descriptive : créer `docs/releases/v0.2.0.md` (ou tag retenu
  au moment de la release) décrivant les packs/packages : wheel pure Python
  `ai-studio` (CLI `ai-studio`, KatIA, TheRing, Console web buildée +
  scénarios embarqués), extra `[console]`, installation `pip` (Windows/Linux)
  et `uv`, limites Windows/WSL (moteur local/sandbox hors support natif) ;
  renvoi au `CHANGELOG.md`.
- Documentation dans `README.md` (PRD-011 §5 pt 6) : section « Release » —
  procédure (bump `pyproject.toml`, `CHANGELOG.md`, commit `main`, tag annoté
  `vX.Y.Z`, `git push origin main --follow-tags`), déclenchement du workflow,
  où trouver les assets ; installation utilisateur avec `pip` depuis la Release
  (`pip install ai_studio-X.Y.Z-py3-none-any.whl`, `[console]`) et `uv`.
- Aucun secret supplémentaire (GITHUB_TOKEN), pas de fuite de poids/secrets.

Hors périmètre : publication PyPI (hors v1), notes de release au-delà du
mécanisme (`docs/releases/<tag>.md` prioritaire sinon auto-notes), CI sur
branches, `docs/RELEASE.md` séparé (doc dans `README.md`).

## Critères d'acceptation

- [ ] Sur tag `v*`, la Release GitHub est créée/mise à jour avec wheel, sdist
      et `SHA256SUMS` en assets, uniquement si les jobs amont réussissent.
- [ ] Notes : contenu de `docs/releases/<tag>.md` utilisé s'il existe (première
      release descriptive présente dans le dépôt) ; sinon notes auto-générées
      depuis les commits (`--generate-notes` / API).
- [ ] Rejeu du workflow / release idempotent (pas d'échec si release/assets
      existent déjà, mise à jour propre).
- [ ] `README.md` documente la procédure release et l'installation `pip`
      (wheel de la Release) + `uv` ; `docs/releases/v0.2.0.md` décrit les
      packages/contenu/limites.
- [ ] `./check.sh` local vert (documentation incluse) ; commit référencé
      `[PRD-011/TICKET-03]`.

## Plan d'attaque

1. Ajouter le job `release` au workflow (dépendances, permissions, récupération
   des artefacts, logique `docs/releases/<tag>.md` sinon `--generate-notes`).
2. Rédiger `docs/releases/v0.2.0.md` (description des packages) et la section
   « Release » / installation dans `README.md`.
3. Vérifier le comportement en simulation locale si possible (YAML, `gh`
   commandes) ; consigner la validation réelle IRL au premier tag.
4. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-011 §5 pts 3, 6, 7 + exigence demandeur (2026-12-26) : notes auto depuis
les commits pour les releases suivantes, **première release descriptive des
packages** ; convention retenue `docs/releases/<tag>.md` prioritaire sinon
auto-notes ; pas de `docs/RELEASE.md` (section dans `README.md`) ; installation
`pip` prioritaire pour Windows sans `uv`.

- Implémenté le 2026-12-26 : job `release` ajouté à
  `.github/workflows/release.yml` (`needs: [build, smoke-pip]`,
  `permissions: contents: write`, checkout + download-artifact, corps de note
  `docs/releases/<tag>.md` s'il existe sinon `gh release create
  --generate-notes` / API `generate-notes` en rejeu, upload `--clobber` des
  assets `dist/ai_studio-*` + `SHA256SUMS`). `docs/releases/v0.2.0.md` créé
  (description des packages : wheel/contenu/extra console/installation/limites
  Windows). `README.md` : installer depuis une release avec `pip` (sans `uv`)
  + section « Release » (déclencheur tag `v*`, jobs, vérifs version/tag/main,
  notes, procédure). Validation locale : YAML parsé (jobs `build`, `gate`,
  `release`, `smoke-pip` ; trigger `push.tags: ["v*"]` + `workflow_dispatch`) ;
  exécution GitHub réelle au premier tag `v0.2.0` à consigner. `./check.sh`
  vert.
