# TICKET-02 — Rattrapage JS/JSX, amendement des scripts/skills

- PRD : PRD-005-lint-format-js-biome
- App / périmètre : process / outillage transverse (Console + skills)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Rendre `npm run lint` vert sur la Console et les scripts/skills de vérification
JS, sans changement de comportement, et amender `SKILL.md` du skill
`console-ui-check`.

## Périmètre

- Console : 34 fichiers `console/web/src/**/*.{js,jsx}` + `vite.config.js` —
  `biome check --write` (formatage + auto-fixes) puis corrections manuelles des
  diagnostics restants (hooks `useExhaustiveDependencies`, a11y, clés de listes,
  etc.) sans changer le comportement.
- Skills : `.agents/skills/console-ui-check/scripts/probe.cjs` + 5 recettes
  `.cjs` — formatage, imports `node:`, variables inutilisées, chaînes
  optionnelles ; amendement de `.agents/skills/console-ui-check/SKILL.md`
  (conformité Biome, `npm run lint` couvre les scripts/recettes, modèle de
  recette conforme).
- Vérifier `npm test`, `npm run build`, une recette `console-ui-check` (`smoke`)
  restent fonctionnels.

Hors périmètre : gate `check.sh` (T03), CSS/JSON, refactor fonctionnel.

## Critères d'acceptation

- [ ] `npm run lint` passe sans erreur ni avertissement sur le périmètre.
- [ ] Aucun comportement modifié : 102 Vitest verts, build Vite OK, recette
      `smoke` OK.
- [ ] `SKILL.md` amendé (scripts/recettes couverts par Biome, modèle conforme).
- [ ] `./check.sh` au vert ; commit référencé `[PRD-005/TICKET-02]` ;
      `STATUS.md` à jour (C-009).

## Plan d'attaque

- Lancer `npm run lint:fix` puis examiner les diagnostics restants
  (`--max-diagnostics=300`).
- Corriger par petits lots : skill scripts, puis sources web ; privilégier les
  corrections de fond quand elles sont sûres (imports `node:`, variables
  inutilisées, `hasOwnProperty` → `Object.hasOwn`), et les suppressions locales
  justifiées uniquement pour les règles a11y/réactivité qui exigeraient un
  refactor hors périmètre (documenter chaque suppression).
- Rejouer `npm run lint`, Vitest, build, puis recette `smoke`.

## Notes / décisions

- Diagnostics initiaux : 75 erreurs, 14 avertissements, 4 infos (42 fichiers)
  sur 32 fichiers modifiés.
- Amendement skills demandé par le demandeur (2026-12-25).
- **Journal (2026-12-25)** : `npm run lint:fix` puis corrections manuelles ;
  `npm run lint` **0 diagnostic** sur 42 fichiers. Corrections notables :
  skills `probe.cjs` (`require('node:fs'|'node:path'|'node:child_process')`,
  chaînes optionnelles), recettes `catch {}` ; `icons.js` imports inutilisés
  retirés ; `App.jsx` `type="button"` + `fieldset.toolbar-lifecycle` ;
  `AgentHistoryModal` `fieldset`/`div` sémantiques, `autoFocus` et backdrop
  justifiés (`biome-ignore`), `aria-label`/`role` ; `ProviderMenu` `role="img"`
  (dot/cap) + `role="status"` (pastille) ; `Select` séparateur `<hr>` +
  `key={option.value}` ; `Tooltip` `biome-ignore` sur recalcul de position et
  lignes ; `useExhaustiveDependencies`/`noArrayIndexKey` soit corrigés soit
  justifiés (`biome-ignore` avec raison). `SKILL.md` amendé (scripts couverts
  par Biome, commandes `lint`/`lint:fix`, modèle de recette conforme).
  Vérifications : 102 Vitest verts, build Vite OK, recette `smoke`
  `console-ui-check` PASS.
