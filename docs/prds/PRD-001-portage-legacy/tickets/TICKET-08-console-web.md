# TICKET-08 — Console : frontend React/Vite, build dans `src/` et `ai-studio thering console`

- PRD : PRD-001-portage-legacy
- App / périmètre : Console
- Statut : à faire
- Dépend de : TICKET-07
- Dernière maj : 2026-12-25

## Objectif (atomique)

Porter le frontend de la Console (`apps/console/web/`) dans
`thering/console/web/`, l'adapter aux nouveaux chemins, faire passer les 84 tests
Vitest + le build Vite, servir `dist/` depuis FastAPI et câbler
`ai-studio thering console`.

## Périmètre

- `thering/console/web/` : `package.json` (nom npm `thering-console`), 
  `package-lock.json` commité, `vite.config.js` (root explicite, `outDir`,
  proxy dev), `index.html`, `src/`, `public/`, tests Vitest colocalisés.
- Textes/identité : `thering-console`, référence à TheRing/AI Studio (plus
  `polystrata-console`).
- Service par FastAPI : `dist/` résolu depuis `__file__` (jamais le CWD), 503 clair
  si absent ; `ai-studio thering console [--port 8000]` → uvicorn sur
  `ai_studio.thering.console.api.main:app` ; alternative documentée
  `uv run --extra console uvicorn …`.
- Gate : `npm ci && npm run build && npm test` ; ajout au gate racine `./check.sh`
  (frontend optionnel si Node absent : échec clair ou message documenté).
- Validations : Vitest (84) verts ✓, build Vite ✓, smoke API/UI borné ✓,
  provider/modèle + bascule + run borné IRL ✓.

Hors périmètre : finitions UI (Scène 2D, Historique — backlog), modifications de
comportement.

## Critères d'acceptation

- [ ] Frontend dans `src/ai_studio/thering/console/web/` ; `package-lock.json`
      commité ; `dist/`/`node_modules/` ignorés.
- [ ] Tests Vitest verts, build Vite vert, service par l'API effectif.
- [ ] `./check.sh` vert (Python + frontend) ; `ai-studio thering console` lancé et
      smoke borné valide.
- [ ] Commit référencé `[PRD-001/TICKET-08]`.

## Notes / décisions

- Spike packaging validé en P1 (`[tool.uv.build-backend] source-include`).
- **Fallback `web/` hors `src/` interdit sans arrêt et demande** (PRD §5.3).
- Journal de reprise à remplir.
