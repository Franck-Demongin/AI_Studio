# PRD-003 — Skill de vérification visuelle de la Console (Playwright)

> Exigences d'une initiative `process` (outillage transverse). Dossier : `PRD.md`
> + `tickets/TICKET-NN-*.md` (aucun ticket avant validation, C-013).
> Emplacement : `docs/prds/process/PRD-003-skill-verification-visuelle-console/`.
> État : **terminé (2026-12-25)** — T01–T06 validés, validation IRL acquise en
> session Pi vierge ; branche `feat/skill-console-ui-check` prête, **merge sur
> `main` en attente de l'accord explicite du demandeur (C-003)**.
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Branche : `feat/skill-console-ui-check`.
> Origine : vivier `BACKLOG.md` (« Vérification visuelle de l'UI Console via
> Playwright (skill) — process — 2026-12-25 »), cadrage 2026-12-25.

## 1. Contexte et objectif

### Constat (vérifié)

- La refonte de l'Historique (PRD-002, 2026-12-25) a été validée par des mesures
  **Playwright/Firefox réelles** (bounding boxes, retours à la ligne, sticky,
  scroll, captures) plutôt que par supposition CSS (C-001). Les scripts utilisés
  sont restés **ad hoc** dans `/tmp/check-*.js` : `require('playwright')` avec
  `NODE_PATH` emprunté à un autre projet, `executablePath` codé en dur
  (`firefox-1572`), URL fixe `http://127.0.0.1:8765/`, Console lancée à la main,
  fixtures/routes mockées au cas par cas, format de preuve non standardisé.
- **Environnement hôte assaini (2026-12-25)** : `playwright@1.64.0` installé
  **globalement** via npm (Node `v24.16.0` nvm, `npm root -g`), CLI `playwright`
  disponible, Firefox `157.0` (`firefox-1555`) installé dans
  `~/.cache/ms-playwright`. Aucune dépendance Playwright dans le dépôt
  (`console/web/package.json` inchangé).
- **Console** : `uv run ai-studio thering console --host 127.0.0.1 --port <p>`
  sert l'API FastAPI et le build statique `console/web/dist` ;
  `GET /api/health` renvoie `{status, runs_dir, scenarios_dir, web_built}`.
  L'isolation est possible par environnement : `AI_STUDIO_RUNS_DIR`,
  `AI_STUDIO_SCENARIOS_DIR`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`. L'UI charge au
  démarrage `/api/scenarios`, `/api/runs`, `/api/active`, `/api/defaults` ;
  `/api/defaults` peut sonder un provider `managed` toutes les 10 s (à éviter en
  fixtures).
- **Patrons existants** : skills projet dans `.agents/skills/<name>/SKILL.md`
  (frontmatter `name`/`description`, workflow français, scripts sous `scripts/`,
  références sous `references/`), listés dans `AGENTS.md` ; le skill
  `documentaliste` fournit l'exemple de scripts pré-écrits réutilisables.
- Le format Playwright global n'est **pas** résolu par un import ESM nu : il faut
  passer par CommonJS (`NODE_PATH="$(npm root -g)"` + `require('playwright')`)
  ou résoudre depuis `$(npm root -g)`. Le global est attaché au Node nvm courant
  et les navigateurs vivent dans `~/.cache/ms-playwright`.

### Besoin

Disposer d'un **outil hôte réutilisable** pour vérifier visuellement et mesurer
l'UI Console à chaque ticket/revue IRL : lancer une Console isolée avec des
fixtures déterministes, exécuter des recettes pré-écrites dans Firefox, obtenir
une réponse directe (mesures + PASS/FAIL + captures) sans toucher aux
runs/config utilisateur ni au serveur de dev.

### Objectif

Un agent (ou un utilisateur) peut, via un skill projet documenté et **sans
redécouvrir la configuration fragile**, lancer une Console isolée avec fixtures,
exécuter le probe Playwright aux largeurs de référence et obtenir une réponse
directe et lisible (mesures, checks PASS/FAIL, chemins des captures, code de
sortie) exploitable dans un journal de ticket/PRD, sans fichier annexe imposé.

## 2. Périmètre

### Inclus

1. **Skill projet** `.agents/skills/console-ui-check/` :
   - `SKILL.md` (frontmatter Pi, mission unique, déclencheurs, prérequis et
     vérifications, workflow, commandes, format de preuve, limites, dépannage) ;
   - pointage dans `AGENTS.md` (section « Fichiers ressources »).
2. **Scripts pré-écrits** (réutilisables, paramétrables, aucune recopie par
   ticket) :
   - **orchestrateur** : lance la Console sur un **port libre** avec un
     environnement et des dossiers temporaires isolés (`AI_STUDIO_RUNS_DIR`,
     `AI_STUDIO_SCENARIOS_DIR`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`), attend
     `/api/health` (`status=ok`, `web_built=true`), exécute le probe, arrête
     proprement la Console (y compris sur erreur/signal) et nettoie l'éphémère ;
     build frontend par défaut avant lancement (N3) ;
   - **fixtures déterministes** : génèrent un dossier temporaire de scénarios +
     runs minimalistes couvrant les cas de l'Historique (providers/modèles
     multiples, run sans `inference`, 3 agents en `défaut`, verdicts variés,
     run interrompu/sans rapport), avec un `settings.toml` de fixture **sans
     provider `managed`** (aucun contact réseau/serveur moteur) ;
   - **probe Playwright** : script Node **CommonJS** (contrainte `NODE_PATH`
     global), résolution Playwright/Firefox avec erreur explicite si absents,
     lancement Firefox headless sans `executablePath`, boucle de largeurs de
     référence (défaut `1600,1440,1280,1024,900,800,700`, hauteur 900,
     surchargables), recettes pré-écrites, **captures génériques** : capture
     viewport par défaut (compatibilité) ou multiples ciblées demandées par la
     recette (`captures: [{name, selector? | clip?, padding?}]` — cadrage d'un
     élément ou d'une zone), `--device-scale-factor` (netteté/DPR, défaut 1),
     collecte des erreurs console, **sortie standard lisible directement**
     (mesures + checks + chemins captures) ; `--json` optionnel pour debug
     uniquement ;
   - **recettes initiales** : `history` (référence PRD-002 : bandeau sur une ligne
     ≥ 1024 px, wrap ≤ 900 px, bottom bar sticky, scroll interne du tableau,
     zéro erreur console), `smoke` (chargement Console, absence de débordement
     horizontal global, zéro erreur console) et `provider-menu` (pop-up de
     sélection providers/modèles : ouverture, deux colonnes, liste providers,
     modèles mockés par routes, changement de provider, capacités, captures
     viewport + pop-up ciblé). Extensibles par ajout d'un petit module de
     recette, sans modifier le probe.
3. **Contrat de réponse** (B2) : sortie standard lisible directement (largeurs,
   mesures, vérifications PASS/FAIL, chemins des captures — viewport et
   captures ciblées nommées —, erreurs console) + captures dans un dossier de
   sortie (`/tmp/console-ui-probe/<horodatage>/` par défaut, `--out`
   surchargeable, rien de versionné) ; code de sortie `0` si toutes les
   vérifications passent, `1` sinon ; **aucun `report.json` imposé** (`--json`
   optionnel pour debug/automatisation future) ; le résumé stdout est copiable
   tel quel dans le journal du ticket.
4. **Vérification d'acceptation** de l'outil : exécution réelle sur la Console
   actuelle (recette `history` conforme aux mesures PRD-002), recette
   `provider-menu` (ouverture/action/capture ciblée du pop-up), capture
   ciblée/DPR (`--device-scale-factor`), cas d'échec volontaire (code de sortie
   non nul), absence de fuite de processus/port, non modification de
   `~/thering-runs` et `~/.config/ai-studio`, message clair si
   Playwright/Firefox manquant (C-001).
5. **Documentation** : `AGENTS.md`, `CHANGELOG.md` (`[Unreleased]`), retrait de
   l'entrée du vivier `BACKLOG.md` au lancement (déjà fait ici), `STATUS.md`.

### Exclus (hors périmètre)

- Ajouter Playwright aux dépendances npm/python du dépôt ou télécharger des
  navigateurs depuis le dépôt ; modifier `package.json`/`pyproject.toml`.
- Intégrer le probe dans `./check.sh` ou une CI ; les régressions durables
  restent couvertes par Vitest/React et pytest (le skill est un outil de
  diagnostic/preuve, pas un gate).
- Tests E2E fonctionnels complets, comparaison pixel à pixel / baseline visuelle,
  tests d'accessibilité automatisés, tests de performance/charge.
- Vérification d'autres applications (KatIA) ou d'autres écrans tant que non
  demandés (Piloter, Scène 2D, Test, modales hors ProviderMenu, AgentPanel) :
  recettes différées.
- Mini-framework/DSL de scénarios JSON dans le probe : les interactions restent
  dans des recettes JS courtes ; pas de zoom navigateur réel (largeurs/DPR
  suffisent).
- Navigateurs autres que Firefox (Chromium/WebKit) : pas de besoin identifié.
- Lancers réels/inférences, contact provider/serveur moteur, écriture dans les
  runs/config utilisateur, mutation de la config globale, pilotage d'un run.
- Corriger des défauts UI (ex. infobulles unifiées : vivier séparé) : ce PRD
  outille la mesure, il ne change pas l'UI.

## 3. Contraintes techniques

- **Stack** : Python 3.13 / `uv` (orchestrateur + fixtures, stdlib et outils du
  projet, `uv run ai-studio thering console`) ; Node CommonJS pour le probe
  (`playwright@1.64.0` **global** via `npm root -g`, Firefox cache
  `~/.cache/ms-playwright`) ; aucune nouvelle dépendance dans le dépôt.
- **Isolation** : jamais d'écriture dans `~/thering-runs` ni
  `~/.config/ai-studio` ; répertoires temporaires supprimés en fin d'exécution ;
  port libre choisi dynamiquement ; Console arrêtée sur succès, échec et signal ;
  ne jamais toucher aux serveurs de dev (`:8000`, `:5173`, `:8765`) ni perturber
  l'inférence de l'agent.
- **Fiabilité** : résolution du Playwright global avec surcharge d'environnement
  (N2), aucune dépendance à `~/.hermes` ni à une révision Firefox codée en dur ;
  échec explicite et sans supposition si prérequis absent (C-001) ; build
  frontend par défaut pour ne pas mesurer un `dist/` périmé (N3).
- **Style** : scripts Python annotés et docstrings utiles (cohérence projet),
  script Node lisible et sans dépendance hors Playwright ; `SKILL.md` en français
  suivant le patron `.agents/skills/`.
- **Architecture / qualité** : rien ne change dans `src/ai_studio/` ; respect
  `docs/ARCHITECTURE.md` et `tests/test_architecture.py` ; `./check.sh` au vert ;
  C-013 ; un ticket = un commit référencé `[PRD-003/TICKET-NN]`, `STATUS.md` à
  jour à chaque jalon (C-009), arrêts C-003.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Recettes pour les autres écrans (Piloter, Scène 2D, Test, modales, AgentPanel) | différé | à ajouter au fil des besoins UI ; le mécanisme de recettes est prévu |
| DSL de scénarios JSON / zoom navigateur réel | écarté | le probe reste générique (largeurs + DPR + captures ciblées) ; les interactions vivent dans des recettes JS |
| Tests Playwright versionnés / CI (E2E) | écarté pour ce PRD | exigerait devDependency npm + navigateurs en CI ; Vitest/pytest restent la référence |
| Comparaison de captures / baseline pixel | différé | utile si les régressions visuelles deviennent fréquentes |
| Vérification d'accessibilité automatisée | différé | hors outil de mesure layout/captures |
| Routes API mockées personnalisées par scénario JSON | différé | les fixtures disque couvrent les cas connus ; à ajouter si un cas l'exige |
| Autres navigateurs (Chromium/WebKit) | écarté | Firefox est l'outil hôte disponible et testé |
| Correctifs UI (ex. infobulles unifiées) | hors PRD | vivier `BACKLOG.md` séparé |

## 5. Points ouverts

### Décisions tranchées par le demandeur (2026-12-25)

- **B1 — Périmètre livré** : validé — skill `console-ui-check` + orchestrateur
  Python + générateur de fixtures + probe Node CJS + recettes `history` et
  `smoke` + `SKILL.md`/`AGENTS.md`/`CHANGELOG.md` + vérification d'acceptation.
  Pas de Playwright en dépendance, pas de CI, pas d'autres écrans.
- **B2 — Contrat de réponse et verdict** : validé — le probe répond directement
  sur stdout (mesures + checks PASS/FAIL + chemins des captures + erreurs
  console) et sort `0`/`1` ; les checks de la recette `history` reprennent les
  invariants validés du PRD-002 (bandeau 1 ligne ≥ 1024 px, wrap ≤ 900 px, bottom
  bar sticky, scroll interne du tableau) et l'absence d'erreur console ; aucun
  `report.json` imposé ; résumé stdout copiable en preuve de ticket.
- **N1 — Nom et emplacement du skill** : tranché — `console-ui-check`,
  `.agents/skills/console-ui-check/`, frontmatter `name: console-ui-check`,
  description en français (« Vérificateur visuel de la Console (Playwright) »),
  pointage dans `AGENTS.md`. Convention adoptée : futurs skills en anglais
  explicite kebab-case (renommage des deux skills existants renvoyé au vivier
  `BACKLOG.md`).
- **N2 — Résolution Playwright** : validé — Playwright global uniquement
  (`npm root -g`, surcharge d'environnement), Firefox sans `executablePath`
  (révision gérée par le paquet global), aucun fallback `~/.hermes`, erreur
  explicite si paquet ou navigateur absent ; rappel du couplage nvm dans
  `SKILL.md`.
- **N3 — Build et artefacts** : validé — `npm run build` par défaut avant
  lancement (option `--no-build`), artefacts par défaut sous
  `/tmp/console-ui-probe/<horodatage>/` (`--out` surchargeable), aucun artefact
  versionné, aucun `.gitignore` à modifier.

### Amendement validé par le demandeur (2026-12-25)

- **A1 — Primitives de capture génériques** : validé — le contrat de recette
  accepte `captures: [{name?, selector? | clip?, padding?}]` (défaut : capture
  viewport unique, compatibilité ascendante) + `--device-scale-factor` (DPR,
  défaut 1) ; captures multiples/nommées, cadrage élément ou zone ; aucun
  sélecteur ni option spécifique à un écran dans le probe, pas de DSL.
- **A2 — Recette `provider-menu`** : validée — recette courte dédiée au pop-up
  ProviderMenu (routes `/api/providers` et `/api/providers/*/models` mockées
  dans la recette pour rester hors ligne), ouverture du pop-up, vérification
  des deux colonnes/modèles/capacités, action de changement de provider,
  captures viewport + pop-up ciblé (`selector: .provider-popup`) ; tickets T05
  (primitives probe) et T06 (recette + docs), T04 dépend de T03/T05/T06 et
  reste en attente de la confirmation IRL en session Pi vierge.

### Compléments validés pendant la validation IRL (2026-12-25)

- **A3 — Données réelles et recettes complémentaires** : `--real-config` (copie
  lecture seule de `settings.toml` + runs utilisateur dans le bac à sable),
  recette `provider-menu-live` (pop-up sur catalogue réel, GET uniquement),
  recette `history-run-tabs` (`UI_CHECK_TEST_ID`, défaut `TEST-015` : ouverture
  du premier run ciblé + captures Console/Scène) et hook optionnel `prepare`
  par capture dans le probe (sélection d'onglet/attente avant prise de vue).

Les tickets T01–T06 sont créés dans `tickets/` (C-013).

## 6. Journal de validation et de clôture

- **T01–T03** implémentés et validés (`8cb1c28`, `8b20251`, `ac9f179`) :
  fixtures déterministes (2 scénarios, 17 runs, settings `remote` sans sonde),
  orchestrateur isolé + probe Playwright/Firefox (sortie directe, code 0/1),
  recettes `smoke`/`history`, `SKILL.md`, pointage `AGENTS.md`/`CHANGELOG.md`.
- **Amendement (2026-12-25)** : à la demande du demandeur, ajout des primitives
  génériques de capture ciblée/DPR et de la recette `provider-menu` (T05–T06) —
  le skill reste un socle générique + recettes courtes, sans DSL ; validation
  IRL finale (T04) toujours en attente en session Pi vierge.
- **T05–T06 validés (2026-12-25)** : T05 (`a2313ea`) captures génériques
  multiples (`selector`/`clip`/`padding`) + `--device-scale-factor` (vérifié
  DPR 2 : PNG 2880×1800, bar 614×102/2, clip 600×400 ; échec capture → FAIL
  code 1 ; compatibilité `history` conservée) ; T06 recette `provider-menu`
  (routes mockées, 2 colonnes, providers/modèles/capacités, changement de
  provider, zéro mutation, captures viewport + `.provider-popup` 696×406 ;
  PASS 2 largeurs / 14 checks, DPR 2 vérifié, échec FAIL code 1). T04 reste la
  seule étape ouverte (IRL en session Pi vierge).
- **Validation des scripts par l'agent (2026-12-25)** :
  - `--recipe history` (largeurs par défaut, build par défaut) : **PASS 7
    largeurs / 28 checks / 0 échec** — bandeau 1 ligne à 1600→1024 (34 px),
    wrap à 900/800/700, bottom bar sticky (`bottom=900`, h=47), scroll interne
    du tableau avec `th` sticky (`outerScroll=0`), zéro erreur console ;
  - `--recipe smoke` : PASS (chargement, pas de débordement horizontal, zéro
    erreur console) ;
  - cas d'échec : `FAIL` + code 1 vérifiés (check inversé via recette
    temporaire supprimée ; URL injoignable ; Playwright absent via override →
    message explicite) ;
  - cleanup : aucun processus Console résiduel, aucun dossier de fixtures
    temporaire, `~/thering-runs` et `~/.config/ai-studio` non modifiés ;
  - capture ponctuelle du **pop-up ProviderMenu** (Console locale `:8000`,
    lecture seule, script Playwright ad hoc) : pop-up 680×390 px, 3 providers
    (`ollama`, `opencode-go`, `polystrata défaut`), 1 modèle polystrata / 29
    modèles ollama chargés, zéro erreur console — captures
    `/tmp/provider-menu-1440.png` et `/tmp/provider-menu-ollama-1440.png`.
- **T04 — validé et PRD-003 clôturé (2026-12-25, session Pi vierge)** :
  - skill découvert et invoqué en nouvelle session Pi ; validation IRL du
    demandeur acquise (« ce dernier termine la série de vérifications IRL ») ;
  - cas d'échec Playwright absent vérifié (`PLAYWRIGHT_GLOBAL_ROOT=/tmp/nonexistent`,
    `smoke --no-build`) : message explicite, code de sortie `1`, aucun
    processus/fixture résiduel ;
  - `provider-menu-live --real-config` (providers/modèles réels, GET seulement,
    zéro mutation) PASS, captures `/tmp/console-ui-probe/provider-menu-live-1440/` ;
  - `history --real-config` sur runs réels en lecture seule ;
  - `history-run-tabs --real-config --widths 1440 --height 900
    --device-scale-factor 2` : premier `TEST-015` de l'Historique (ligne 11/16,
    run `20261225-1344_017304`) ouvert, onglets Console et Scène capturés
    (`/tmp/console-ui-probe/test-015-tabs/history-run-tabs-1440-{console,scene}.png`),
    checks `run_opened`/`no_console_errors` PASS, code `0` ;
  - compléments livrés et documentés (A3) : `--real-config`,
    `provider-menu-live`, `history-run-tabs`, hook `prepare` par capture ;
  - `PRD.md` `terminé`, `STATUS.md`/`CHANGELOG.md`/`docs/prds/README.md` à jour,
    tickets T01–T06 validés, gate `./check.sh` vert.
- **Limites reportées** : recettes autres écrans/pop-ups (backlog §4), renommage
  des skills existants (`documentaliste`, `relecteur` → anglais explicite,
  vivier `BACKLOG.md`), pas de CI/Playwright dans le dépôt.
- **Gate actuel** : `./check.sh` vert (914 pytest / 1 skipped, 93 Vitest,
  ruff/format/mypy ✓).
- **Merge** : non effectué — en attente de l'accord explicite de l'utilisateur
  (C-003) ; branche `feat/skill-console-ui-check`.
