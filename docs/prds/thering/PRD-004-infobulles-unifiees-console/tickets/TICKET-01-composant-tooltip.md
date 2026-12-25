# TICKET-01 — Composant `Tooltip` (portail, clamp, focus/Échap, thème)

- PRD : PRD-004-infobulles-unifiees-console
- App / périmètre : TheRing / Console (frontend)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Créer le composant `Tooltip` dédié (portail `fixed`, clamp viewport, survol/
focus/Échap, `aria-describedby`, thème via variables CSS) et ses tests Vitest.

## Périmètre

- `thering/console/web/src/components/Tooltip.jsx` :
  - API `<Tooltip content={...}><Trigger/></Tooltip>` (`content` texte ou nœud ;
    vide/absent → aucune infobulle) ; clone de l'unique enfant (fusion `ref` +
    handlers, aucun nœud DOM ajouté).
  - Survol souris (~200 ms) et focus clavier (immédiat) ; fermeture `mouseleave`/
    blur/`Échap` ; `role="tooltip"` + `aria-describedby` sur le trigger.
  - Portail `document.body`, `position: fixed`, mesure du trigger, clamp aux 4
    bords (marge 8 px), bascule au-dessus si place insuffisante ; repositionnement
    au resize/scroll.
  - Styles dans `styles.css` (patron `.select-popup`) : `--panel`, `--text`,
    `--line`, rayon 8 px, ombre douce, `max-width` ~300 px, 12 px, multiligne.
- `Tooltip.test.jsx` : ouverture/fermeture survol + focus + Échap, content vide,
  portail hors conteneur, clamp/fit, `aria-describedby`, absence de `title` natif.

Hors périmètre : migration des usages existants (T02), vérification visuelle
(T03).

## Critères d'acceptation

- [ ] Composant `Tooltip` conforme à l'API et aux comportements ci-dessus.
- [ ] Infobulle rendue hors du conteneur (portail), jamais rognée, clampée aux
      bords, stylée par les variables CSS du thème.
- [ ] Tests Vitest dédiés verts ; `./check.sh` au vert ; commit référencé
      `[PRD-004/TICKET-01]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- S'inspirer de `Select.jsx` (`createPortal`, `getBoundingClientRect`, listeners
  `resize`/`scroll` en capture) réutilisés sans en dépendre.
- Calcul de position : `top` par défaut sous le trigger ; bascule au-dessus si
  `rect.bottom + hauteur + marge > viewport` ; clamp `left`/`top` dans
  `[marge, viewport - taille - marge]`. Mesurer l'infobulle après montage
  (`useLayoutEffect`).
- Tests avec `@testing-library/react` ; mocker/mesurer `getBoundingClientRect`.

## Notes / décisions

- PRD §5 : API et défauts non bloquants validés (2026-12-25).
- Pas de `title` natif jamais posé par le composant (pas de double rendu).
- **Journal (2026-12-25)** : `Tooltip.jsx` créé (clone de l'enfant, `content`
  texte/nœud, vide → aucun rendu, délai 200 ms au survol, focus immédiat,
  fermeture `mouseleave`/blur/Échap, `role="tooltip"` + `aria-describedby`
  dynamique, portail `document.body`, clamp 4 bords + bascule au-dessus,
  repositionnement resize/scroll). Styles `.tooltip` dans `styles.css`
  (variables du thème, `z-index: 300`, `pointer-events: none`).
  `Tooltip.test.jsx` : 6 tests verts (survol/délai, focus/Échap/blur, contenu
  vide, portail sans `title`, clamp/bascule, composition des handlers).
- **Amendement (2026-12-25, retours IRL T03)** : fond `var(--bg)` plus foncé ;
  alignement souris (+ gap 8 px) au survol / trigger-left au focus clavier ;
  `min-width` 140 px, `max-width` 320 px ; lignes texte découpées par `\n` avec
  ellipsis par ligne ; tests Vitest complétés (alignement, curseur, multi-lignes).
