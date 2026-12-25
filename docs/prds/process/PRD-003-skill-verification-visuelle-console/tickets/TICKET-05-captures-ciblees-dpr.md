# TICKET-05 — Captures ciblées multiples et DPR dans le probe

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-03
- Dernière maj : 2026-12-25

## Objectif (atomique)

Ajouter au probe des primitives génériques de capture — `captures` multiples
viewpoint/élément/zone avec padding et `--device-scale-factor` — sans
spécificité écran ni DSL.

## Périmètre

- `scripts/probe.cjs` :
  - nouvelle option CLI `--device-scale-factor` (défaut `1`, validation > 0),
    transmise à `browser.newContext({ viewport, deviceScaleFactor })` ;
  - contrat de recette étendu : `captures` optionnel, tableau d'objets
    `{ name?, selector?, clip?, padding? }` (compatibilité : sans `captures`,
    capture viewport unique `<recipe>-<largeur>.png` comme avant) ;
    - `selector` : attend l'élément visible, calcule sa bounding box (coords
      page + padding, clamp >= 0) et capture la zone ;
    - `clip` : `{ x, y, width, height }` + `padding` optionnel ;
    - ni selector ni clip : capture viewport ;
    - captures multiples nommées `<recipe>-<largeur>-<name>.png`, noms
      sanitizés/dédoublonnés ;
  - les captures sont listées dans la réponse (stdout : `capture [name]: path`,
    défaut `capture: path`) et dans `--json` (`screenshots` par largeur, en
    conservant `screenshot` comme première capture) ;
  - une erreur de capture (élément introuvable, clip invalide) devient un check
    `FAIL` (`capture_<name>`) et un code de sortie 1, sans masquer la réponse.
- `scripts/run_check.py` : option `--device-scale-factor` transmise au probe ;
  aide/docstring à jour.
- `SKILL.md` : documenter le contrat `captures` et `--device-scale-factor`.

Hors périmètre : recette `provider-menu` (T06), DSL de scénarios JSON, zoom
navigateur réel, modification des recettes `smoke`/`history` (capture viewport
par défaut inchangée).

## Critères d'acceptation

- [x] `smoke` et `history` restent compatibles : même nom de capture
      `<recipe>-<largeur>.png`, même sortie lisible, gate vert.
- [x] Une recette de test (temporaire) demandant `captures` multiples
      (viewport + `selector` avec padding + `clip`) produit les fichiers attendus
      aux noms prévus, avec dimensions cohérentes.
- [x] `--device-scale-factor 2` produit une capture viewport deux fois plus large
      en pixels (dimensions PNG vérifiées) sans changer le layout CSS.
- [x] Un `selector` inexistant ou un `clip` invalide produit un `FAIL` explicite
      et un code de sortie 1.
- [x] Aucun sélecteur/écran codé en dur dans le probe ; `./check.sh` au vert ;
      commit référencé `[PRD-003/TICKET-05]`.

## Plan d'attaque

1. Factoriser la gestion des captures dans `probe.cjs` (fonction dédiée
   `captureScreenshots(page, ...)`), garder le comportement historique quand
   `captures` est absent.
2. Pour `selector`, utiliser `page.locator(selector).first()` +
   `waitFor({state:'visible'})` + bounding box (ou `evaluate` rect + scroll)
   puis `page.screenshot({ clip })` avec padding ; clamps >= 0.
3. Ajouter `--device-scale-factor` dans `probe.cjs` et `run_check.py` ;
   vérifier dimensions PNG via lecture de l'en-tête PNG (stdlib Python) ou
   `file`.
4. Tester : recette temporaire multi-captures + DPR 2 + cas d'échec, puis la
   supprimer ; vérifier `--json` (`screenshots`, `screenshot`) et la
   compatibilité `history`.

## Notes / décisions

- Amendement PRD-003 A1 validé (2026-12-25) : primitives génériques uniquement,
  pas de logique métier dans le probe.
- `padding` par défaut 0 ; `selector` + `clip` dans une même entrée → `FAIL`
  explicite (`capture_<n>`), tranché à l'implémentation.
- **Journal (2026-12-25)** : `probe.cjs` (captures génériques, DPR, JSON avec
  `screenshots`+`screenshot`, réponse humaine `capture [nom]`/
  `capture:` compatible) + option `--device-scale-factor` dans `run_check.py`
  + documentation `SKILL.md`. Vérifié : `history` 1440×900 toujours PASS avec
  `history-1440.png` ; recette temporaire multi-captures + DPR 2 → noms
  `_capture_test-1440-{viewport,bar,clip}.png`, PNG 2880×1800 (viewport DPR 2),
  614×102 (bar selector+padding), 600×400 (clip) ; recette d'échec
  (clip 0 + selector inexistant) → `FAIL capture_clipbad`/
  `FAIL capture_missing` + code 1 ; `--json` valide (`deviceScaleFactor`,
  `screenshots`, `screenshot`). Recettes temporaires supprimées.
