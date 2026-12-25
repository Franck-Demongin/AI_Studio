# TICKET-01 — Installer Biome, config racine et scripts npm

- PRD : PRD-005-lint-format-js-biome
- App / périmètre : process / outillage transverse (Console + skills)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Installer `@biomejs/biome` en devDependency de la Console, créer `biome.json`
racine (périmètre JS/JSX Console + scripts `.cjs` des skills) et exposer les
scripts npm `lint`/`lint:fix`.

## Périmètre

- `src/ai_studio/thering/console/web/package.json` + `package-lock.json` :
  `@biomejs/biome` ^2.6.12 en devDependency ; scripts `lint` et `lint:fix`
  (config racine via `--config-path`, cibles `src`, `vite.config.js`,
  `.agents/skills`).
- `biome.json` à la racine du dépôt : `files.includes` = sources JS/JSX de la
  Console + `vite.config.js` + `.agents/skills/**/*.{js,cjs}` ; formatter
  (2 espaces, 88, quotes simples JS / doubles JSX, point-virgules, virgules
  finales), linter (`preset: recommended` + `useExhaustiveDeps`), `vcs`
  `useIgnoreFile: true`.
- Vérifier que `npm run lint` s'exécute et liste les diagnostics de l'existant
  (les corrections sont T02).

Hors périmètre : correction des fichiers existants (T02), branchement au gate
(T03), CSS/JSON.

## Critères d'acceptation

- [ ] `npm install -D @biomejs/biome` effectué ; `package-lock.json` à jour.
- [ ] `biome.json` racine sans avertissement de dépréciation ; 42 fichiers
      couverts (34 JS/JSX web + `vite.config.js` + 6 `.cjs` skills).
- [ ] `npm run lint` exécute `biome check` sur le périmètre (échoue tant que
      T02 n'est pas fait, comportement attendu).
- [ ] `./check.sh` au vert (le gate n'appelle pas encore Biome) ; commit
      référencé `[PRD-005/TICKET-01]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- `npm install -D @biomejs/biome@^2.6.12` dans `console/web`.
- Écrire `biome.json` racine (schéma pointant le paquet installé) ; vérifier
  `biome check .` depuis la racine et le `--config-path` depuis `web`.
- Ajouter scripts npm ; tester `npm run lint` (doit rapporter l'existant).

## Notes / décisions

- Décision PRD §5 : config racine (couvre les skills), Biome v2 `preset:
  recommended`, périmètre JS/JSX + `.cjs` skills.
- **Journal (2026-12-25)** : `npm install -D @biomejs/biome@^2.6.12`
  (`package-lock.json` à jour). `biome.json` racine créé : `files.includes` =
  `web/src/**/*.{js,jsx}`, `web/vite.config.js`, `.agents/skills/**/*.{js,cjs}`
  (42 fichiers vérifiés) ; formatter 2 espaces/88/quotes simples JS + doubles
  JSX/semicolons/trailing commas ; linter `preset: recommended` (+
  `useExhaustiveDeps` actif, détecté par diagnostic) ; `vcs` git avec
  `useIgnoreFile`. **Écueil** : `--config-path` depuis `console/web` fait
  chercher `.gitignore` dans `web/` (erreur config) → scripts npm `lint`/
  `lint:fix` font `cd ../../../../..` (racine) puis appellent le binaire
  `console/web/node_modules/.bin/biome check .`. `npm run lint` s'exécute et
  rapporte les diagnostics de l'existant (75 erreurs, 14 warnings, 4 infos),
  attendu avant T02.
