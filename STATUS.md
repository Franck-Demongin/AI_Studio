# STATUS — AI Studio

> **Point de reprise unique du projet.** Protocole : `AGENTS.md` § « Organisation du
> travail ». Vivier : `BACKLOG.md`. Conventions : `CONVENTIONS.md` (lire avant toute
> modification de code). Dernière mise à jour : 2026-12-25 (agent, `main`).
>
> **Historique** : jalons dans `git log STATUS.md`, les dossiers `docs/prds/` et
> `CHANGELOG.md`. Legacy gelé : `docs/LEGACY.md`.
> Gates `main` : **verts** — 914 pytest / 1 skipped, ruff/format/mypy ✓, lint
> Biome ✓, 109 Vitest + build Vite ✓ ; version `0.1.0` **tagguée `v0.1.0`** (annoté, `main`).

## État courant

**PRD-001 (portage legacy) clôturé — 10/10 tickets, validé IRL, mergé sur `main`.
Version 0.1.0 opérationnelle, tagguée `v0.1.0` (annoté). Nettoyage d'identité effectué
(références PolyStrata limitées à l'adaptateur/settings/moteur). PRD segmentés
par périmètre : `docs/prds/{core,katia,thering,process}/` (C-008 révisée,
`docs/process/` supprimé, études à plat ; templates dans `docs/prds/templates/`).
**Post-cutover (2026-12-25, validé par le demandeur)** : gate réordonné
(frontend buildé avant pytest), C-012 + `docs/LEGACY.md` (références
`PRD-NNN`/`ETUDE-NNN` non qualifiées dans le code = legacy), carte
`core/providers*` dans `docs/ARCHITECTURE.md`, tag `v0.1.0` posé.**

- **Console — désélection du test depuis la fiche Test** (branche
  `feat/deselection-test`) : icône discrète à droite du titre (`X`, tooltip,
  sans fond ni bordure), désélectionne test + run archivé et revient au Hero ;
  verrouillée pendant un run (`running`) ; placeholders Console/Scène/Timeline/
  Forum sans run mis à jour (renvoi onglet Test / bouton Lancer) ; tests DeselectTestButton/
  ScenarioDetail/App, recette ponctuelle 12 checks PASS 1440/1024/900, gate
  vert (127 Vitest, 914 pytest / 1 skipped) — **validé IRL (2026-12-25)**,
  accord explicite de merge attendu (C-003).
- **PRD-008 — Hero en écran d'accueil hors onglets (Console TheRing)**
  (`docs/prds/thering/PRD-008-hero-ecran-accueil/`, nature `feat`,
  périmètre `thering`) : **validé** (2026-12-25) — points §5 tranchés
  (run actif au rechargement → Console + live ; lien « Afficher le test »
  désactivé sans test ; retour au Hero si clic Test sans test sélectionné ;
  header toujours `TheRing` + sous-titre contextuel/fallback `Console` ;
  Lancer → flux existant) ; **T01 validé** (header `TheRing` + sous-titre
  contextuel/fallback `Console`, test dédié) ; **T02 validé** (Hero hors
  onglets, toolbar masquée, run actif → Console + live, transitions et retour
  Hero via Test sans test) ; **T03 validé** (lien discret « Afficher le test »
  sous Lancer, désactivé sans test, ouvre la fiche Test sans `POST /api/runs`)
  ; **T04 validé** (vérifications visuelles/gate verts : recette ponctuelle
  accueil 27 checks PASS 1440/1024/900, `smoke` 21, `history` 28,
  `provider-menu` 49, 121 Vitest, 914 pytest / 1 skipped) ; **correction IRL
  header** (badge provider/modèle aligné en haut à droite, sélecteur intégré
  dans le badge, recette ponctuelle 9 checks PASS) ; **titre Hero** (`TheRing`
  + sous-titre « LÂCHEZ VOS AGENTS IA DANS L'ARÈNE » muted/light/spacing +
  ligne d'accent, recette ponctuelle 9 checks PASS, marge haute 60 px) ;
  **tooltip résumé du test** au survol des entrées du sélecteur (Hero + fiche
  Test, recette ponctuelle 6 checks PASS, 122 Vitest) — **clôturé 4/4
  (2026-12-25), validé IRL** ; **mergé sur `main`** (merge `662669c`, branche
  `feat/hero-ecran-accueil`).
- **PRD-007 — Sidebar repliable de la Console TheRing**
  (`docs/prds/thering/PRD-007-sidebar-repliable/`, nature `feat`, branche
  `feat/sidebar-repliable`) : **validé** (2026-12-25) — points §5 tranchés
  (dépliée par défaut, persistance `localStorage` JSON extensible ; ≤ 900 px
  empilé sans repli) ; **T01 validé** (bascule repli/déplié, `uiPrefs.js`
  `localStorage` extensible, animation ease-out, poussée du contenu, ≤ 900 px
  masqué) ; **T02 validé** (rail icônes Modèle/Run, `SidebarRunSection` extrait,
  pop-up portail équivalentes `ModelSettings`/Run, fermetures extérieur/Échap/
  re-clic/dépliage) ; **T03 validé** (bottom bar verticale sticky, icônes
  ouverture/Modèle/Run/History transparentes sans bordure, zone 34×34, hover
  couleur, focus-visible) ; **T04 vérifications/gate verts** (recettes
  `smoke`/`history`/`provider-menu` + recette ponctuelle sidebar 54 checks PASS
  en 1440/1024/900, correctif bottom bar repliée `margin-top: auto`, 117
  Vitest, 914 pytest / 1 skipped) ; **retours IRL intégrés** (toggle adouci
  `--muted` opacité 0.55, fermeture alignée à droite dépliée, History alignée
  à gauche dépliée) ; **ajustements finaux intégrés** (icônes Brain/Activity
  dans les cartes Modèle/Run dépliées, Hero recentré sur le contenu, en-tête
  fiche Test sans padding hérité) — **clôturé 4/4 (2026-12-25), validé IRL** ;
  **mergé sur `main`** (merge `60bb1e9`, branche `feat/sidebar-repliable`).
- **PRD-006 — Réorganisation de l'UI Console (tab Test point d'entrée)**
  (`docs/prds/thering/PRD-006-reorganisation-ui-console/`, nature `feat`) :
  **validé** (2026-12-25, branche `feat/reorganisation-ui-console`) — points §5
  tranchés, **T01–T04 validés** (`RunInfoBar` partagé ; toolbar switch
  Lancer/Arrêter + Reload ; Hero tab Test sans présélection auto, sidebar
  « Piloter » commentée ; ligne sélection/pop-up options dans la fiche Test,
  champs verrouillés pendant un run) ; **T05 validé — PRD-006 clôturé 5/5
  (2026-12-25)**, validé IRL — vérifications visuelles PASS, retours IRL
  intégrés (badges sous le sous-titre, Hero modernisé, `Lancer` centré, stepper
  −/+, ligne de séparation, hover/cursors) ; **mergé sur `main`** (merge
  `9c2bba9`, branche `feat/reorganisation-ui-console`).
- **PRD-005 — Lint et format JS de la Console avec Biome**
  (`docs/prds/process/PRD-005-lint-format-js-biome/`, nature `process`) :
  **clôturé 3/3 (2026-12-25)** — `@biomejs/biome` 2.6.12, `biome.json` racine
  (42 fichiers : sources JS/JSX Console + `vite.config.js` + 6 scripts `.cjs`
  des skills), scripts `lint`/`lint:fix`, rattrapage + `SKILL.md` amendé,
  `npm run lint` branché au gate `check.sh` ; **mergé sur `main`** (merge
  `47d35be`, branche `main`).
- **PRD-004 — Infobulles unifiées de la Console TheRing**
  (`docs/prds/thering/PRD-004-infobulles-unifiees-console/`, nature `feat`) :
  **clôturé 3/3 (2026-12-25)**, validé IRL — composant `Tooltip` dédié
  (portail, clamp, alignement souris au survol / trigger au focus, thème
  `var(--bg)`, min 140 px / max 320 px, ellipsis par ligne) et migration des 35
  `title` natifs (12 fichiers) ; **mergé sur `main`** (merge `24239b0`, branche
  `feat/infobulles-unifiees-console`).
- **PRD-002 — Refonte de l'Historique de la Console TheRing**
  (`docs/prds/thering/PRD-002-refonte-historique-console/`, nature `feat`) :
  **clôturé 5/5 (2026-12-25)**, validé IRL, **mergé sur `main`** (merge
  `b28f6a0`) — API `/api/runs`, bottom bar sticky sidebar (Historique sorti des
  onglets), tableau/bandeau/libellés, replay des réglages archivés en lecture
  seule.
- **PRD-003 — Skill de vérification visuelle de la Console
  (`console-ui-check`)**
  (`docs/prds/process/PRD-003-skill-verification-visuelle-console/`, nature
  `process`) : **clôturé 6/6 (2026-12-25)**, validé IRL en session Pi vierge —
  fixtures, orchestrateur + probe, recettes `smoke`/`history`/`provider-menu`,
  `--real-config` + `provider-menu-live` + `history-run-tabs` (captures
  Console/Scène sur `TEST-015`), hook `prepare`, cas d'échec Playwright absent
  (message explicite + code 1) ; **mergé sur `main`** (merge `3cea0b1`).
- **Dépôt AI Studio** (`/home/franck/Dev/python/AI_Studio`, paquet `ai-studio`) :
  structure cible remplie — `core/`, `katia/`, `thering/` (`runtime/`,
  `scenarios/`, `console/{api,web}/`), dispatcher `ai-studio`, `check.sh`
  (frontend buildé puis Python), `tests/test_architecture.py` +
  `tests/test_garde_fous.py`.
- **Packaging** : wheel `ai-studio` (~0,5 Mo) embarque `scenarios/` (16 TOML)
  et `console/web/` (sources + `dist/`, sans `node_modules`) via
  `source-include`/`source-exclude` (`tests/test_garde_fous.py`).
- **Procédures et savoir transportés** : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-013
  adaptées) — **refonte 2026-12-25** : format d'entrée borné (déclencheur, règle,
  bornes, vérification), triage des décisions en en-tête (bloquant / non bloquant
  / arbitrage), **C-013** (un PRD brouillon ne porte pas de tickets) + gate
  pytest ; procédure de lancement PRD corrigée (cadrage → PRD brouillon →
  validation → tickets) dans `docs/prds/README.md`, `BACKLOG.md` et les templates
  (snapshot temporaire avant refonte : `_pending/conventions-avant-refonte.md`),
  `GLOSSARY.md` (refondu : AI Studio, KatIA, TheRing, Console = UI de
  TheRing, Core, Process = transverse), templates PRD/TICKET
  (`docs/prds/templates/`) et ETUDE (`docs/etudes/templates/`),
  `docs/etudes/README.md`, `docs/ARCHITECTURE.md`, `docs/LEGACY.md`,
  `docs/CONFIG.md` + exemple, `_pending/` (README + 2 brouillons + snapshot
  temporaire des conventions),
  `.githooks/pre-commit` (actif via `core.hooksPath`), `LICENSE`, `README.md`,
  `CHANGELOG.md`, `BACKLOG.md` (curé).
- **Brain** : `SCHEMA.md`, skills `documentaliste` + `relecteur` (adaptés),
  `raw/` (22 sources), `notes/` (34 notes), `INDEX.md` régénéré, `LOG.md` (entrée
  `init`), `lint.py` vert.
- **Legacy PolyStrata** (`~/Dev/python/PolyStrata`) : gelé, tag `legacy-final`
  (2026-12-25, commit `9801bb7`), intact — lecture seule.
- **PRD-001 — Portage du legacy vers AI Studio** (nature `tech` →
  `docs/prds/core/PRD-001-portage-legacy/`, branche `feat/portage-legacy` mergée
  sur `main`) : **clôturé 10/10** — core, KatIA, TheRing (runtime + harness +
  scénarios), Console (API + frontend React/Vite), garde-fous étendus, cutover.
  Validation IRL utilisateur : **bilan vert** (KatIA : providers, models, chat
  sur les 3 providers, tools ; TheRing : scénarios principaux sur les 3
  providers).
- **Environnement** : config AI Studio **en place** —
  `~/.config/ai-studio/settings.toml` (copie de `docs/exemples/settings.toml`,
  à personnaliser au besoin) et `.env` racine (`TAVILY_API_KEY`,
  `OPENCODE_API_KEY`) ; legacy `~/.polystrata/` intact en consultation.

## Prochaine action

1. **Console — désélection test (branche `feat/deselection-test`) — validé
   IRL** : merge sur `main` après accord explicite (C-003).
2. Sinon, vivier `BACKLOG.md` : option « onglet de destination au lancement »,
   renommage des skills en anglais explicite, UI Console Scène 2D, performance
   des agents parallèles — étude puis PRD, UI Web de KatIA étage 2, capture
   des marqueurs de session, outils shell sandbox, etc.
2. Sinon, vivier `BACKLOG.md` : option « onglet de destination au lancement »,
   renommage des skills en anglais explicite, UI Console Scène 2D, performance
   des agents parallèles — étude puis PRD, UI Web de KatIA étage 2, capture
   des marqueurs de session, outils shell sandbox, etc.

## Situation des chantiers

| Chantier | État |
| --- | --- |
| Bootstrap P1 (structure, procédures, brain) | **terminé** (commit initial + PRD-001) |
| PRD-001 portage legacy (T01–T10) | **clôturé 10/10** — mergé sur `main`, IRL vert |
| Config utilisateur AI Studio | **en place** (settings XDG + `.env`) — 3 providers validés IRL |
| Legacy PolyStrata | **gelé** (`legacy-final`, 2026-12-25) |
| Post-cutover : gate, traçabilité legacy, carte providers, tag `v0.1.0` | **terminé** (commit + tag annoté) |
| Refonte `CONVENTIONS.md` + procédure PRD (C-013 et gate) | **terminé** (2026-12-25) |
| PRD-002 refonte Historique Console | **clôturé 5/5** (2026-12-25, validé IRL) — mergé sur `main` |
| PRD-003 skill vérification visuelle Console | **clôturé 6/6** (2026-12-25, validé IRL) — mergé sur `main` |
| PRD-004 infobulles unifiées Console | **clôturé 3/3** (2026-12-25, validé IRL) — mergé sur `main` |
| PRD-005 lint/format JS Biome | **clôturé 3/3** (2026-12-25) — mergé sur `main` |
| PRD-006 réorganisation UI Console | **clôturé 5/5** (2026-12-25, validé IRL) — mergé sur `main` |
| PRD-007 sidebar repliable Console | **clôturé 4/4** (2026-12-25, validé IRL) — mergé sur `main` |
| PRD-008 Hero en écran d'accueil hors onglets | **clôturé 4/4** (2026-12-25, validé IRL) — mergé sur `main` |
| Console — désélection test fiche Test | **validé IRL** (2026-12-25, branche `feat/deselection-test`) — accord de merge attendu |

## Comment reprendre

1. Ce fichier (`STATUS.md`) + `BACKLOG.md` + `CONVENTIONS.md` +
   `git log --oneline -10` + `git status`.
2. Ouvrir le PRD ou l'étude concernée : sa section « Notes / décisions » (ou §5)
   porte le détail de la reprise.
3. **Mettre ce fichier à jour à chaque jalon (commit inclus) — C-009** ; y garder
   l'état courant, pas l'historique.
