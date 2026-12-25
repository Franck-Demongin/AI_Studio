# PRD-005 — Lint et format JS de la Console avec Biome

> Exigences d'une initiative `process` (`docs/prds/process/`). Dossier : `PRD.md`
> + `tickets/TICKET-NN-*.md`.
> État : **brouillon** (aucun ticket avant validation, C-013).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Origine : vivier `BACKLOG.md` (« Lint/format JS de la Console — process —
> 2026-12-25 »), outil **Biome** choisi par le demandeur (2026-12-25),
> demande d'installation du 2026-12-25.

## 1. Contexte et objectif

Le gate frontend de `check.sh` exécute `npm ci`, `npm run build` et
`npm test` (Vitest) : **aucun lint ni formatter JS**. `ruff` est Python-only
et ignore les `.jsx`. Constats vérifiés (2026-12-25) :

- 34 fichiers JS/JSX dans `src/ai_studio/thering/console/web/src` ; ligne la
  plus longue : 158 caractères ; 77 lignes > 88 caractères ; 0 tabulation.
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
   - Créer `src/ai_studio/thering/console/web/biome.json` : périmètre
     **JS/JSX** (`src/**/*.{js,jsx}`), formatage conforme au style existant
     (indent 2 espaces, quotes simples JS / doubles JSX, point-virgules,
     virgules finales, `lineWidth` 88) et règles recommandées + hooks React
     (`useExhaustiveDeps`). `vcs.useIgnoreFile: true` (exclut `node_modules/`,
     `dist/`, `.vite/`).
   - Scripts npm dans `package.json` : `"lint": "biome check ."`,
     `"lint:fix": "biome check --write ."`.

2. **Rattrapage de l'existant**
   - Appliquer `biome check --write .` sur les 34 fichiers JS/JSX (formatage +
     auto-fixes) puis corriger manuellement les diagnostics restants (règles
     non auto-fixables : hooks, accessibilité, imports morts…) sans changer le
     comportement.
   - Critère observable : `npm run lint` passe sans erreur ; `npm test` et
     `npm run build` restent verts ; diff de formatage assumé.

3. **Branchement au gate**
   - Dans `check.sh`, bloc frontend : ajouter `npm run lint` avant le build et
     les tests (échec du gate si lint/format non conforme).
   - Vérification : `./check.sh` au vert (ruff/format/mypy, lint Biome, build
     Vite, Vitest, pytest).

### Exclus (hors périmètre)

- Formatage/lint CSS, JSON, HTML (`styles.css` aux règles compactes serait
  churné ; à réévaluer plus tard) et `package-lock.json`.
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

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Formater/linter le CSS (`styles.css`) | écarté pour ce PRD | réécriture massive des règles compactes ; à réévaluer après usage |
| Formater `package-lock.json` / JSON | écarté | hors périmètre |
| Intégration éditeur VS Code + hook pre-commit | écarté | confort local, hors gate |
| Règles Biome personnalisées (`noRestrictedImports`, etc.) | écarté | recommended + hooks React suffisent au départ |

## 5. Points ouverts

### Bloquants

1. **Périmètre** — proposition : lint + format **JS/JSX uniquement**
   (`src/**/*.{js,jsx}`), CSS/JSON exclus ; `biome.json`,
   `package.json`/`package-lock.json`, `check.sh`. À confirmer.
2. **Rattrapage dans le même PRD** — proposition : reformater/corriger les
   34 fichiers JS/JSX existants dans ce PRD (grosses lignes de diff, mais
   gate vert derrière) plutôt qu'en différé. À confirmer.

### Non bloquants (défauts proposés, veto-ables)

- `lineWidth` 88, indent 2 espaces, quotes simples JS / doubles JSX,
  point-virgules, virgules finales — aligné sur le style actuel des fichiers.
- Règles : `recommended: true` + `correctness/useExhaustiveDeps` ; domaines
  React/JSX activés par défaut du langage JSX.
- Scripts : `lint` = `biome check .`, `lint:fix` = `biome check --write .` ;
  gate : `npm run lint` juste avant `npm run build` dans le bloc frontend.

### Arbitrage (tranché par l'agent, signalé)

- Config à la racine du paquet Vite (`console/web/biome.json`), pas à la racine
  du dépôt (le frontend est le seul périmètre JS).
- `@biomejs/biome` en devDependency stricte (`^2.6.12`), aucun binaire commité.
