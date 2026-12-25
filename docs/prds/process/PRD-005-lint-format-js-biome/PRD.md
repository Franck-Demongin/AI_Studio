# PRD-005 — Lint et format JS de la Console avec Biome

> Exigences d'une initiative `process` (`docs/prds/process/`). Dossier : `PRD.md`
> + `tickets/TICKET-NN-*.md`.
> État : **terminé** (2026-12-25 — 3/3 tickets, gate vert, **mergé sur `main`**
> (merge `47d35be`)).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Origine : vivier `BACKLOG.md` (« Lint/format JS de la Console — process —
> 2026-12-25 »), outil **Biome** choisi par le demandeur (2026-12-25),
> demande d'installation du 2026-12-25.

## 1. Contexte et objectif

Le gate frontend de `check.sh` exécute `npm ci`, `npm run build` et
`npm test` (Vitest) : **aucun lint ni formatter JS**. `ruff` est Python-only
et ignore les `.jsx`. Constats vérifiés (2026-12-25) :

- 34 fichiers JS/JSX dans `src/ai_studio/thering/console/web/src` + 
  `vite.config.js` ; ligne la plus longue : 158 caractères ; 77 lignes > 88
  caractères ; 0 tabulation.
- 6 scripts JS/CJS de vérification dans `.agents/skills/console-ui-check/scripts/`
  (`probe.cjs` + 5 recettes, 1 308 lignes) — **inclus dans le périmètre**
  (demande demandeur 2026-12-25) et à amender (lint/format + docs du skill).
- `package.json` : devDependencies limitées à testing-library, plugin-react,
  jsdom, vite, vitest ; aucun script `lint`.
- Aucune config ESLint/Prettier/Biome ni référence dans le dépôt.
- `@biomejs/biome` 2.6.12 disponible sur npm ; Node 24.16.0 / npm 12.0.1.

**Objectif unique et vérifiable** : Biome installé en devDependency de la
Console, configuré et branché au gate `check.sh` ; `biome check` vert sur
l'existant formaté/corrigé ; scripts npm `lint` / `lint:fix` disponibles ;
`./check.sh` au vert.

## 2. Périmètre

### Inclus

1. **Installation et configuration**
   - Ajouter `@biomejs/biome` (^2.6.12) aux devDependencies du paquet Vite
     (`npm install -D @biomejs/biome`, `package-lock.json` mis à jour).
   - Créer `biome.json` **à la racine du dépôt** (le périmètre couvre le
     frontend Console **et** les scripts des skills) : `files.includes` =
     `src/ai_studio/thering/console/web/src/**/*.{js,jsx}`,
     `src/ai_studio/thering/console/web/vite.config.js`,
     `.agents/skills/**/*.{js,cjs}` ; formatage conforme au style existant
     (indent 2 espaces, quotes simples JS / doubles JSX, point-virgules,
     virgules finales, `lineWidth` 88) et règles recommandées (`preset:
     recommended`) + hooks React (`useExhaustiveDeps`). `vcs.useIgnoreFile:
     true` (exclut `node_modules/`, `dist/`, `.vite/`).
   - Scripts npm dans `package.json` : `"lint"` = `biome check` sur les sources
     JS/JSX de la Console + `vite.config.js` + `.agents/skills` (config racine
     via `--config-path`) ; `"lint:fix"` = idem avec `--write`.

2. **Rattrapage de l'existant et amendement des scripts/skills**
   - Appliquer `biome check --write` sur les 34 fichiers JS/JSX + `vite.config.js`
     et les 6 scripts `.cjs` du skill `console-ui-check` (formatage +
     auto-fixes : imports `node:`, variables inutilisées, chaînes optionnelles…)
     puis corriger manuellement les diagnostics restants (hooks, accessibilité,
     clés de listes…) sans changer le comportement.
   - Amender `.agents/skills/console-ui-check/SKILL.md` : conformité Biome des
     scripts/recettes (modèle de recette formaté, commande de vérification
     `npm run lint`) — les scripts de vérification JS sont couverts par le gate.
   - Critère observable : `npm run lint` passe sans erreur sur Console +
     skills ; `npm test`, `npm run build` et les recettes `console-ui-check`
     restent fonctionnels ; diff de formatage assumé.

3. **Branchement au gate**
   - Dans `check.sh`, bloc frontend : ajouter `npm run lint` avant le build et
     les tests (échec du gate si lint/format non conforme).
   - Vérification : `./check.sh` au vert (ruff/format/mypy, lint Biome, build
     Vite, Vitest, pytest).

### Exclus (hors périmètre)

- Formatage/lint CSS, JSON, HTML (`styles.css` aux règles compactes serait
  churné ; à réévaluer plus tard) et `package-lock.json`.
- Autres scripts Python/TOML des skills (déjà couverts par ruff/mypy ou hors
  outillage JS).
- ESLint/Prettier ou coexistence d'outils ; intégration éditeur/hooks Git.
- CI distante, règles personnalisées inventées, refactor fonctionnel des
  composants au-delà des corrections de lint.
- Autres apps / Python (déjà couverts par `ruff` + `mypy`).

## 3. Contraintes techniques

- **Stack** : npm (install devDependency dans `console/web`), Biome 2.x,
  `check.sh` — aucune nouvelle dépendance runtime.
- **Qualité** : `./check.sh` vert à chaque ticket ; pas de changement de
  comportement ni de tests désactivés pour faire passer le lint.
- **Gouvernance** : un ticket = un commit `[PRD-005/TICKET-NN]`, `STATUS.md` à
  jour (C-009), aucun merge vers `main` sans accord explicite (C-003).
- **C-013** : aucun ticket avant validation du présent PRD.
- **Skills** : les scripts JS de vérification (`.agents/skills/**/*.{js,cjs}`)
  sont dans le périmètre Biome ; `SKILL.md` amendé en conséquence.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Formater/linter le CSS (`styles.css`) | écarté pour ce PRD | réécriture massive des règles compactes ; à réévaluer après usage |
| Formater `package-lock.json` / JSON | écarté | hors périmètre |
| Intégration éditeur VS Code + hook pre-commit | écarté | confort local, hors gate |
| Règles Biome personnalisées (`noRestrictedImports`, etc.) | écarté | recommended + hooks React suffisent au départ |

## 5. Points ouverts

### Bloquants

1. **Périmètre** — confirmé par le demandeur : lint + format **JS/JSX uniquement**
   (`web/src/**/*.{js,jsx}`, `web/vite.config.js`) **+ scripts/skills de
   vérification JS** (`.agents/skills/**/*.{js,cjs}`), CSS/JSON exclus ;
   `biome.json` racine, `package.json`/`package-lock.json`, `check.sh`.
2. **Rattrapage dans le même PRD** — confirmé par le demandeur : reformater/
   corriger les 34 fichiers JS/JSX + `vite.config.js` + 6 scripts `.cjs` des
   skills dans ce PRD (grosses lignes de diff, gate vert derrière).

### Non bloquants (défauts proposés, veto-ables)

- `lineWidth` 88, indent 2 espaces, quotes simples JS / doubles JSX,
  point-virgules, virgules finales — aligné sur le style actuel des fichiers.
- Règles : `recommended: true` + `correctness/useExhaustiveDeps` ; domaines
  React/JSX activés par défaut du langage JSX.
- Scripts : `lint` = `biome check .`, `lint:fix` = `biome check --write .` ;
  gate : `npm run lint` juste avant `npm run build` dans le bloc frontend.

### Arbitrage (tranché par l'agent, signalé)

- **Config `biome.json` à la racine du dépôt** (amendé 2026-12-25 : le périmètre
  inclut `.agents/skills/` hors du paquet Vite) ; scripts npm de `console/web`
  pointent la config racine via `--config-path`.
- `@biomejs/biome` en devDependency stricte (`^2.6.12`), aucun binaire commité.
- Règle Biome v2 : `linter.rules.preset: "recommended"` (le champ `recommended`
  booléen est déprécié en 2.6).

### Validation (2026-12-25)

- Points 1 et 2 confirmés (« ok ») et défauts non bloquants validés ; demande
  additionnelle : **les skills et scripts chargés des vérifications JS sont
  amendés** (`.agents/skills/console-ui-check/scripts/**` + `SKILL.md`).

## 6. Journal de clôture (2026-12-25)

- **T01–T03 validés** (`15d92e1`, `84a5950`, commit T03) sur la branche
  `feat/lint-format-js-biome` : Biome 2.6.12 installé, `biome.json` racine
  (42 fichiers : sources JS/JSX Console + `vite.config.js` + 6 scripts `.cjs`
  des skills), scripts npm `lint`/`lint:fix`, rattrapage complet + amendement
  `SKILL.md`, gate `check.sh` (`npm run lint` avant build/Vitest).
- **Vérifications** : `npm run lint` 0 diagnostic ; 102 Vitest verts ; build
  Vite OK ; recette `console-ui-check` `smoke` PASS ; `./check.sh` vert
  (ruff/format/mypy, lint Biome, build Vite, Vitest, pytest 914 / 1 skipped).
- **Demande demandeur (2026-12-25)** : « les skills et scripts chargés des
  vérifs js devront être amendés » — inclus dans le périmètre (`.cjs` skill
  `console-ui-check`) et `SKILL.md` amendé.
- **Hors périmètre** : CSS/JSON/HTML (reste au vivier si besoin).
- **Merge** : effectué sur `main` le 2026-12-25 après accord explicite (C-003) —
  merge commit `47d35be`.
