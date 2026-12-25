# TICKET-01 — Header unique `TheRing` + sous-titre contextuel

- PRD : `PRD-008-hero-ecran-accueil`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-25

## Objectif (atomique)

Le header de la Console affiche toujours le titre `TheRing` sur toutes les
pages, avec un sous-titre contextuel et le fallback `Console`.

## Périmètre

- `App.jsx` : `headerTitle` constant `'TheRing'` ; `headerSubtitle` conservé
  (Historique : count runs ; Test : id du test ; Console/Scène/Timeline/Forum :
  sous-titre du run + id run) avec fallback `'Console'`.
- `App.test.jsx` : assertions sur le titre `TheRing` et le sous-titre par vue
  (Hero sans sélection → `Console`, fiche Test, Console, Historique).

Hors périmètre : contenu/provider du header, style du header, titres internes
de la fiche Test / `RunInfoBar`.

## Critères d'acceptation

- [ ] `<h1>` vaut `TheRing` sur Hero, Test, Console, Scène, Timeline, Forum et
      Historique.
- [ ] Le sous-titre contextuel reste affiché, avec `Console` en fallback.
- [ ] Tests `App.test.jsx` mis à jour et verts.
- [ ] `./check.sh` au vert ; commit référencé `[PRD-008/TICKET-01]`.

## Plan d'attaque

— (ticket trivial).

## Notes / décisions

Décision §5.4 PRD-008 : titre toujours `TheRing`, sous-titre contextuel actuel
conservé, fallback `Console` quand vide.

- Implémenté le 2026-12-25 : `headerTitle = 'TheRing'`, sous-titre contextuel
  avec fallback `Console` ; test dédié `Header : titre TheRing fixe et sous-titre
  contextuel avec fallback Console` ; `./check.sh` vert (14 Vitest App,
  118 Vitest au total, 914 pytest / 1 skipped).
