# TICKET-02 — Orchestrateur isolé, probe Playwright et recette `smoke`

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Rendre le skill exécutable de bout en bout : lancer une Console isolée avec
fixtures sur port libre, exécuter le probe Playwright/Firefox avec la recette
`smoke`, et répondre directement en stdout avec un code 0/1.

## Périmètre

- `.agents/skills/console-ui-check/scripts/run_check.py` (orchestrateur Python) :
  - build frontend `npm run build` dans `console/web` par défaut, `--no-build`
    pour le sauter ;
  - génère les fixtures (T01) dans un dossier temporaire et lance
    `uv run ai-studio thering console --host 127.0.0.1 --port <port libre>` avec
    `AI_STUDIO_RUNS_DIR`, `AI_STUDIO_SCENARIOS_DIR`, `XDG_CONFIG_HOME`,
    `XDG_DATA_HOME` isolés ;
  - attend `GET /api/health` (`status=ok`, `web_built=true`) avec timeout et
    message clair en cas d'échec ;
  - exécute `probe.cjs`, relaie stdout/stderr et le code de sortie, arrête
    proprement la Console (y compris erreur/signal) et nettoie le dossier
    temporaire de fixtures ; le dossier de captures est conservé ;
  - options : `--recipe` (défaut `history` ; `smoke` doit être disponible),
    `--widths`, `--height`, `--out` (défaut `/tmp/console-ui-probe/<horodatage>/`),
    `--no-build`, `--json` (passthrough debug uniquement).
- `.agents/skills/console-ui-check/scripts/probe.cjs` (Node CommonJS, contrainte
  Playwright global) :
  - résout `playwright` global via `npm root -g` (surcharge par variable
    d'environnement), sans fallback `~/.hermes` ni `executablePath` codé en dur ;
    échec explicite non nul si paquet ou navigateur Firefox absent ;
  - lance Firefox headless, boucle sur les largeurs (défaut
    `1600,1440,1280,1024,900,800,700`, hauteur 900, surchargables), charge la
    recette (`scripts/recipes/<recipe>.cjs`), capture `console`/`pageerror`,
    prend une capture par largeur ;
  - **réponse directe stdout** : par largeur mesures clés, checks `PASS`/`FAIL`,
    chemin de capture, erreurs console ; code de sortie `0` si tous les checks
    passent, `1` sinon ; `--json` optionnel pour debug uniquement (pas de fichier
    imposé).
- `.agents/skills/console-ui-check/scripts/recipes/smoke.cjs` : chargement de la
  Console, attente du rendu initial, absence de débordement horizontal global
  (`scrollWidth <= innerWidth`), zéro erreur console/page.

Hors périmètre : recette `history` et documentation (T03), CI/E2E, dépendance
Playwright dans le dépôt, autres écrans.

## Critères d'acceptation

- [x] `uv run python .agents/skills/console-ui-check/scripts/run_check.py --recipe smoke --no-build`
      (ou avec build) passe sur la Console actuelle : stdout lisible, captures
      présentes dans `--out`, code 0.
- [x] Les options `--widths`, `--height`, `--out`, `--no-build`, `--json` sont
      honorées ; les largeurs par défaut sont bien celles du PRD.
- [x] Un check en échec produit un code de sortie 1 (cas vérifié, par ex. check
      volontairement faux ou largeur/recette adaptée) sans masquer la sortie.
- [x] Playwright ou Firefox absent → message d'erreur explicite et code non nul
      (C-001), sans trace confuse ni fallback `~/.hermes`.
- [x] Après exécution : aucun processus Console résiduel, port libéré, dossier
      temporaire de fixtures supprimé, `~/thering-runs` et
      `~/.config/ai-studio` inchangés.
- [x] `./check.sh` au vert ; commit référencé `[PRD-003/TICKET-02]`.

## Plan d'attaque

1. Réutiliser les mesures des scripts `/tmp/check-*.js` du PRD-002 (launch
   Firefox sans `executablePath`, bounding boxes, captures) sans reprendre les
   chemins hôte codés en dur (C-006).
2. Choisir un port libre via socket bind ; lancer uvicorn/console en
   sous-processus, attendre `/api/health` par polling HTTP ; nettoyage
   `try/finally` + gestion SIGINT/SIGTERM.
3. Définir le contrat recette (module CJS exportant une fonction asynchrone
   recevant `page`, `ctx` et retournant mesures + checks) ; `probe.cjs` imprime
   le résumé direct et gère le code de sortie.
4. Vérifier succès, échec provoqué, absence de Playwright (simulée via PATH /
   variable d'env) et absence de fuite processus/port.

## Notes / décisions

- PRD-003 B2/N2/N3 : réponse directe sans `report.json`, Playwright global
  uniquement, build par défaut, captures sous `/tmp/console-ui-probe/...`.
- Ne jamais toucher aux serveurs de dev (`:8000`, `:5173`, `:8765`) ni lancer
  d'inférence/serveur moteur.
- **Journal (2026-12-25)** : `run_check.py` (orchestrateur), `probe.cjs` (Node
  CJS, résolution Playwright global via `npm root -g`/`PLAYWRIGHT_GLOBAL_ROOT`,
  Firefox sans `executablePath`, sortie directe + `--json` debug) et
  `recipes/smoke.cjs`. Vérifié : smoke 3 largeurs PASS (code 0), build par
  défaut PASS, `--json` valide, échec check/URL injoignable → FAIL code 1,
  Playwright absent (override) → message explicite code 1, fixtures temporaires
  supprimées et aucun processus Console laissé par l'outil.
