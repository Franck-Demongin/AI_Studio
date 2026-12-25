# TICKET-03 — Vérification visuelle, gate et clôture

- PRD : PRD-004-infobulles-unifiees-console
- App / périmètre : TheRing / Console (frontend)
- Statut : en cours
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
- **Journal (2026-12-25)** : vérification visuelle exécutée sur Console isolée
  (fixtures), largeurs 1440/1024/900 px (plages 100/133/166 %), sortie
  `/tmp/console-ui-prd004/` :
  - `smoke` (1440/1024/900) : PASS 9 checks, 0 erreur console ;
  - `history` (1440/1024/900) : PASS 12 checks (bandeau 1 ligne ≥ 1024,
    bottom bar sticky, scroll tableau, 0 erreur console) ;
  - `provider-menu` (1440/1024) : PASS 14 checks (popup 2 colonnes, capacités,
    0 mutation API) ;
  - recette ponctuelle temporaire `tooltip-check` (non conservée dans le dépôt,
    supprimée après exécution) : PASS 27 checks — `no_native_title_attr` (0
    attribut `title`), portail `BODY`/`position: fixed`/`z-index: 300`,
    `role="tooltip"`, infobulle dans le viewport, thème exact (`bg=rgb(21,27,48)`,
    `color=rgb(230,235,255)`, `border=rgb(42,51,82)`), clamp bord droit
    (`r=1429/1013/889` pour `vw=1440/1024/900`, marge 8), focus clavier +
    `aria-describedby` = id de l'infobulle, Échap ferme, pastille header
    (contenu `Serveur : … · modèle par défaut : …`).
  - Captures : `tooltip-check-{1440,1024,900}-{agents,stop}.png`,
    `history-{...}.png`, `provider-menu-{...}-{viewport,popup}.png`,
    `smoke-{...}.png` dans `/tmp/console-ui-prd004/`.
  - Défaut historique de rognage au bord droit (infobulle `title` native) :
    disparu (portail + clamp).
  - **Reste à faire** : validation IRL utilisateur (attente session demandeur),
    puis journal de clôture, `PRD.md` état `terminé`, `STATUS.md`/`CHANGELOG.md`
    et accord merge explicite (C-003).
