# docs/prds/ — PRD classés par périmètre

PRD et tickets de toutes les initiatives du projet, rangés dans **4 sous-dossiers
de périmètre** (C-008) :

| Périmètre | Contenu | Exemples |
| --- | --- | --- |
| `core/` | Socle partagé (`ai_studio.core`) et sujets **transverses / multi-apps** | contrats, providers, tools & sandbox, sécurité, packaging, garde-fous, portage |
| `katia/` | Évolutions **spécifiques de KatIA** (chatbot, CLI/REPL, future webapp) | UI web KatIA, commandes REPL |
| `thering/` | Évolutions **spécifiques de TheRing** : runtime, harness, scénarios, **Console** (UI de TheRing) | scénario, dashboard, Console Scène 2D, Historique |
| `process/` | **Méthode et outillage transverse** : skills, `AGENTS.md`, `STATUS.md`, `brain/`, conventions, templates, hook, gate, organisation du travail | capture des marqueurs, rituel QA, refonte d'un skill |

## Règles de classement

- **Un seul axe : le périmètre** (`core` | `katia` | `thering` | `process`).
  La **nature** (`feat`/`tech`/`docs`/`process`) reste une **métadonnée dans
  l'en-tête du PRD** — pas de sous-dossiers par nature.
- **Multi-apps, socle ou doute → `core/`**. Un PRD = **un seul dossier** (jamais
  dupliqué dans plusieurs périmètres).
- **Console → `thering/`** (la Console est l'UI de TheRing, `ai_studio.thering.console`).
- **`process/` = méthode et outillage transverse**, jamais du TheRing applicatif
  (cf. `GLOSSARY.md` : « Process » ≠ TheRing/Console).
- **Numérotation globale partagée `PRD-NNN`** sur les 4 sous-dossiers : prochain
  numéro = max global + 1, jamais réutilisé (C-008). Le dossier porte le
  périmètre, pas un préfixe de numéro.
- **Études** (`docs/etudes/`) : restent **à plat**, avec leur compteur propre
  `ETUDE-NNN` (une étude définit son propre périmètre, potentiellement transverse
  et débouchant sur plusieurs PRD).

## Procédure de lancement

1. **Cadrage préalable** (avant toute rédaction) — analyser la demande et les
   faits (C-001/C-006 : forme réelle, inventaire de l'existant), identifier les
   **besoins** et le problème, puis formuler les **questions/décisions** avec les
   propositions de l'agent, triées bloquant / non bloquant / arbitrage (en-tête
   de `CONVENTIONS.md`). Les décisions **bloquantes** attendent la réponse du
   demandeur. Une demande vague ou exploratoire peut d'abord passer par une
   **étude** (`docs/etudes/README.md`).
2. **Numéro** — vérifier le prochain `PRD-NNN` libre : max des dossiers des
   **4 sous-dossiers** de `docs/prds/` + 1 (numéros non réutilisables — compteur
   global, C-008).
3. **Rédaction du PRD** — choisir le **périmètre** (`core` | `katia` |
   `thering` | `process`) et créer le dossier `docs/prds/<périmètre>/PRD-NNN-<slug>/`
   avec `PRD.md` depuis `docs/prds/templates/PRD.md`, **état `brouillon`, sans
   dossier `tickets/`** (C-013). Retirer l'entrée correspondante du vivier
   `BACKLOG.md` et mettre `STATUS.md` à jour (C-009).
4. **Validation** — le demandeur valide le PRD (points ouverts §5 tranchés) :
   état **`validé`** (C-003). Aucun ticket avant cette validation (C-013).
5. **Tickets** — créer les tickets `tickets/TICKET-NN-<slug>.md` depuis
   `docs/prds/templates/TICKET.md`, atomiques et conformes aux décisions
   validées (« rien ne doit rester flou à l'ouverture d'un ticket »).

**Templates** : `docs/prds/templates/PRD.md` et `docs/prds/templates/TICKET.md`
(consommés ici ; les études ont les leurs dans `docs/etudes/templates/`).

## Initiatives

- **`core/`**
  - **PRD-012-chargement-env-robuste** — Chargement robuste des secrets `.env`
    (nature `tech`, depuis la validation IRL de la wheel `v0.2.0`) : module
    central `core/env.py` (cwd + `~/.config/ai-studio/.env` + `AI_STUDIO_ENV_FILE`
    ignoré avec avertissement, env processus prioritaire, jamais le venv),
    migration des 5 `load_dotenv()`, `.env.example` au premier lancement,
    compatibilité Windows, doc, release `v0.2.1` — **terminé** (2026-12-26,
    3/3 tickets validés, **mergé sur `main`** (merge `40b0068`, branche
    `feat/env-robuste`) ; release `v0.2.1` à couper).
  - **PRD-010-portabilite-windows-v1** — Portabilité Windows v1 : quick wins et
    garde-fous fail-closed (nature `tech`, depuis ETUDE-001 validée) : encodage
    UTF-8 explicite des sous-processus, dépendance `tzdata`, détection des
    chemins d'image Windows, sandbox fichiers désactivée fail-closed hors Linux,
    contrôle des serveurs préexistants fail-closed hors Linux — **terminé**
    (2026-12-26, 6/6 tickets validés, **mergé sur `main`** (merge `9013038`,
    branche `feat/portabilite-windows-v1`) ; validation IRL Windows restant à
    faire via la release).
  - **PRD-001-portage-legacy** — Portage du legacy PolyStrata vers AI Studio
    (nature `tech`) : core, KatIA, TheRing, Console, cutover — 10 tickets T01–T10.
    Clos le 2026-12-25.
- **`katia/`** — _aucune initiative au 2026-12-25._
- **`thering/`**
  - **PRD-009-possession-serveur-console** — Possession serveur et message de
    confirmation de la Console TheRing (nature `tech`) : détection par endpoint
    des providers `polystrata` partageant `127.0.0.1:8080`, suppression des
    fausses modales « serveur préexistant » quand le serveur est possédé par
    l'application, confirmation réservée au vrai serveur externe avec message
    par endpoint/port, modale de chargement du modèle avec spinner — **clos 3/3
    le 2026-12-26**, validé IRL, **mergé sur `main`** (branche
    `feat/possession-serveur-console`, merge `1912d83`).
  - **PRD-008-hero-ecran-accueil** — Hero en écran d'accueil hors onglets de la
    Console TheRing (nature `feat`) : Hero affiché uniquement au
    chargement/rechargement, sans onglets ni Lancer redondant, lien discret
    « Afficher le test » sous `Lancer` ouvrant la fiche Test sans lancer, header
    `TheRing` + sous-titre, run actif → Console, retour Hero via Test sans test,
    correction IRL header/badge et titre Hero, tooltip résumé du test au survol
    du sélecteur — **clos 4/4 le 2026-12-25**, validé IRL, **mergé sur `main`**
    (branche `feat/hero-ecran-accueil`, merge `662669c`, corrections IRL
    incluses).
  - **PRD-007-sidebar-repliable** — Sidebar repliable de la Console TheRing
    (nature `feat`) : bascule dépliée/repliée animée ease-out, persistance
    `localStorage` (JSON extensible), poussée du contenu, rail d'icônes
    Modèle/Run avec pop-up équivalentes, bottom bar verticale sticky, icônes
    sans background ni border, ≤ 900 px bouton masqué/repli ignoré — **clos
    4/4 le 2026-12-25**, validé IRL, **mergé sur `main`** (branche
    `feat/sidebar-repliable`, merge `60bb1e9`, réorganisations/ajustements
    finaux inclus).
  - **PRD-002-refonte-historique-console** — Refonte de l'Historique de la
    Console TheRing (nature `feat`) : sortie des onglets + bottom bar sticky de la
    sidebar, données exactes (provider/modèle réel, ordre chronologique), bandeau
    de filtres, replay des réglages archivés — **clos 5/5 le 2026-12-25**, validé
    IRL, mergé sur `main` (branche `feat/refonte-historique-console`).
  - **PRD-006-reorganisation-ui-console** — Réorganisation de l'UI Console : tab
    Test point d'entrée (Hero modernisé), sidebar allégée (« Piloter »
    commentée), ligne sélecteur + pop-up options, switch Lancer/Arrêter +
    Reload, ligne d'infos commune `RunInfoBar` (nature `feat`) — **clos 5/5 le
    2026-12-25**, validé IRL, **mergé sur `main`** (branche
    `feat/reorganisation-ui-console`, merge `9c2bba9`).
  - **PRD-004-infobulles-unifiees-console** — Infobulles unifiées de la Console
    TheRing (nature `feat`) : composant `Tooltip` dédié (portail, clamp viewport,
    alignement souris/focus, thème via variables CSS) et migration des 35
    `title` natifs (12 fichiers) — **clos 3/3 le 2026-12-25**, validé IRL,
    **mergé sur `main`** (branche `feat/infobulles-unifiees-console`, merge
    `24239b0`).
- **`process/`**
  - **PRD-011-ci-github-actions-releases** — CI GitHub Actions et diffusion des
    releases (nature `process`) : workflow déclenché sur tag `v*` poussé sur
    `main` (aucune branche de dev sur le remote), gate Linux + Windows
    (ruff/format/mypy/frontend/pytest, tests POSIX conditionnés), build
    frontend + wheel/sdist, GitHub Release avec assets, smoke install `pip`,
    documentation release/installation, notes de release auto-générées depuis
    les commits sauf la première release (descriptive des packages) — **terminé**
    (2026-12-26, 3/3 tickets validés, **mergé sur `main`** (merge `2c92466`,
    branche `feat/ci-github-actions-releases`) ; **workflow réel vert** au tag
    `v0.2.0` — première GitHub Release publiée, run `51958782755`).
  - **PRD-005-lint-format-js-biome** — Lint et format JS de la Console avec
    Biome (nature `process`) : `@biomejs/biome` en devDependency, `biome.json`
    racine (Console + scripts `.cjs` des skills), scripts `lint`/`lint:fix`,
    rattrapage 42 fichiers, amendement `SKILL.md`, branchement au gate
    `check.sh` — **clos 3/3 le 2026-12-25**, **mergé sur `main`** (branche
    `feat/lint-format-js-biome`, merge `47d35be`).
  - **PRD-003-skill-verification-visuelle-console** — Skill `console-ui-check`
    (Playwright global/Firefox, Console isolée + fixtures ou données réelles en
    copie lecture seule, probe mesures/captures, réponse directe sans
    `report.json`) — **clos 6/6 le 2026-12-25**, validé IRL en session Pi vierge,
    mergé sur `main` (branche `feat/skill-console-ui-check`).
