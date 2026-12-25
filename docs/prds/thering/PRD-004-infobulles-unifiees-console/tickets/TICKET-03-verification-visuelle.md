# TICKET-03 — Vérification visuelle, gate et clôture

- PRD : PRD-004-infobulles-unifiees-console
- App / périmètre : TheRing / Console (frontend)
- Statut : à faire
- Dépend de : TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Vérifier visuellement les infobulles unifiées avec `console-ui-check` (rendu
thème, non-rognage aux bords, 100/133/166 %), passer le gate final et clore.

## Périmètre

- Vérification visuelle `console-ui-check` : recettes `smoke`, `history`
  (cas 3 agents en `défaut` — défaut historique de rognage), `provider-menu` ;
  captures avant/après et mesures aux largeurs/zooms 100/133/166 % et
  résolutions usuelles.
- Vérifier : infobulles stylées par le thème, jamais rognées au bord droit,
  position clampée, focus clavier + Échap fonctionnels (vérif IRL), plus aucun
  `title` natif.
- Gate final `./check.sh`, validation IRL du demandeur, journal de clôture dans
  le PRD, `STATUS.md` à jour.

Hors périmètre : nouveaux correctifs fonctionnels hors défauts constatés ;
ajout d'une recette automatisée au skill (écarté au PRD §4).

## Critères d'acceptation

- [ ] Captures/checks `console-ui-check` consignés (recettes `smoke`/`history`/
      `provider-menu`, largeurs/zooms).
- [ ] Défaut de rognage disparu ; rendu conforme au thème ; focus/Échap OK.
- [ ] `./check.sh` au vert ; validation IRL ; PRD clôturé (`terminé`) et
      `STATUS.md` à jour ; commit référencé `[PRD-004/TICKET-03]`.

## Plan d'attaque

- Lancer le skill sur la Console isolée avec fixtures pour les 3 recettes ;
  comparer au défaut PRD-002 (bordure droite rognée, cas 3 agents `défaut`).
- Vérifier le thème en modifiant temporairement ? Non : constater la
  consommation des variables dans le CSS rendu (computed styles) et la
  cohérence visuelle avec `.select-popup`.
- Rédiger le journal de clôture (mesures, validation IRL, gate).

## Notes / décisions

- Skill : `.agents/skills/console-ui-check/SKILL.md` ; Playwright/Firefox
  global requis.
