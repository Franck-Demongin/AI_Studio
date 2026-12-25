# TICKET-01 — Ligne d'infos commune Console / Scène / Timeline / Forum

- PRD : PRD-006-reorganisation-ui-console
- App / périmètre : TheRing / Console
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Créer le composant partagé `RunInfoBar` (titre, badges état/mode/verdict+cause,
aspect coloré selon l'état du run) avec variante Console enrichie (résumé du
test : objectif complet sans Tooltip + métriques) et l'afficher sur Console,
Scène, Timeline et Forum en remplacement de `RunStatusStrip`/`ConsoleRecap`.

## Périmètre

- Nouveau composant `components/RunInfoBar.jsx` (styles dans `styles.css`),
  réutilisant `runStatusInfo` (`lib.js`) :
  - champs communs : titre du test (nom scénario/test, fallback `test_id`),
    badge d'état (`en cours`/`terminé`/interrompu/sans rapport...), badge de mode
    (`live`/`dry-run`), badge de verdict quand terminé **avec la cause**
    (`stopped_reason`), chrono timebox quand actif ;
  - **variante Console** (`variant="console"` ou props dédiées) : ajoute le
    **résumé du test** — paragraphe objectif complet (plus de `short(..., 120)`
    ni `Tooltip` sur titre/objectif) + métriques actuelles (agents, infér.,
    temps/tokens) ;
  - **variante compacte** (Scène/Timeline/Forum) : ligne/bloc compact des mêmes
    infos clés ;
  - **aspect du bloc selon l'état du run** (classes CSS) : pause/attente neutre,
    en cours (`running`), terminé succès (`pass`, vert), warning
    (`warning`/`not_evaluated`/`smoke`/`interrupted`, orange), erreurs/échecs
    (`fail`/`abort`/`invalid`, rouge) — reprendre les tons de `.run-status-strip`
    et `.recap-*`.
- Intégration `App.jsx` : Console (remplace `ConsoleRecap` ; `RunSummaryCard`
  reste dessous), Scène/Timeline (remplace `RunStatusStrip`), Forum (ajout).
- Supprimer/remplacer l'usage de `RunStatusStrip` et `ConsoleRecap` (fichiers et
  tests adaptés ou supprimés si absorbés).
- Tests Vitest : `RunInfoBar.test.jsx` (variantes, états pass/warning/fail/
  running/interrupted, objectif sans tooltip, cause/verdict, mode live/dry-run)
  + adaptation `App.test.jsx` et suppression/adaptation des tests des anciens
  composants.

Hors périmètre : toolbar/switch (T02), Hero (T03), fiche/ligne sélection (T04).

## Critères d'acceptation

- [ ] Ligne d'infos affichée sur les 4 onglets (Console/Scène/Timeline/Forum),
      mêmes infos clés ; Console enrichie du résumé (objectif + métriques).
- [ ] Aucun Tooltip sur le titre ou l'objectif dans Console ; aspect du bloc
      reflète l'état du run (neutre/running/pass/warning/fail).
- [ ] Tests Vitest verts ; `npm run lint` + `./check.sh` verts ; commit
      référencé `[PRD-006/TICKET-01]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Généraliser `ConsoleRecap` + `RunStatusStrip` dans un composant unique ;
  conserver `runStatusInfo` comme source d'état/variantes.
- Vérifier les libellés/classes existants (`pass`, `warning`, `fail`...) et
  réutiliser les tons CSS ; définir le ton neutre pour « pause/attente » (pas
  de donnée `paused` backend — utiliser `finished`/sans rapport + lancement).
- Remplacer les rendus dans `App.jsx`, puis nettoyer les composants/tests
  obsolètes.

## Notes / décisions

- PRD §5 point 4 tranché : Console = résumé du test ; autres = ligne compacte ;
  aspect = état du run.
- **Journal (2026-12-25)** : `RunInfoBar.jsx` créé (props meta/report/scenario/
  view/events/active/variant console|compact ; tons `running`, `paused`,
  `pass`, `fail`/`abort`/`invalid`, `warning`/`interrupted`/`not_evaluated`/
  `smoke`/`finished` ; état `en pause`/`en cours`/`terminé`, mode live/dry-run,
  verdict+cause, chrono actif ; variante console : objectif complet sans
  Tooltip + métriques agents/infér./temps/tokens). `ConsoleRecap.jsx` et
  `RunStatusStrip.jsx` (+ tests) supprimés (absorbés) ; `App.jsx` rend
  `RunInfoBar` sur Console/Scène/Timeline/Forum ; CSS `.console-recap`/
  `.run-status-strip` remplacés par `.run-info-bar*`. `RunInfoBar.test.jsx`
  (7 tests) ; 102 Vitest verts, `npm run lint` 0 diagnostic.
