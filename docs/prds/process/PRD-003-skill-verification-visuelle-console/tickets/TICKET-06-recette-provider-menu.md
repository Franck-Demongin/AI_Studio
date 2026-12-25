# TICKET-06 — Recette `provider-menu` et documentation

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-05
- Dernière maj : 2026-12-25

## Objectif (atomique)

Ajouter la recette `provider-menu` qui ouvre le pop-up de sélection
providers/modèles, agit dedans et le capture de façon ciblée, puis compléter la
documentation du skill.

## Périmètre

- `scripts/recipes/provider-menu.cjs` :
  - mocke dans la recette (via `page.route`) `/api/providers` et
    `/api/providers/<id>/models` avec des providers/modèles déterministes
    (offline, aucun POST, aucune mutation de config) ;
  - ouvre le pop-up via `.provider-menu-toggle`, attend `.provider-popup` ;
  - vérifie : pop-up visible et deux colonnes, providers listés (dont badge
    `défaut`), modèles du provider par défaut chargés, icônes de capacités
    présentes, zéro `.provider-error` ;
  - agit dedans : sélectionne un second provider, attend le rechargement des
    modèles, vérifie la liste et l'état sélectionné ;
  - déclare `captures` : viewport + pop-up ciblé
    (`{ name: 'popup', selector: '.provider-popup', padding: 8 }`), plus
    mesures (dimensions pop-up, compteurs providers/modèles) ;
  - le probe ajoute `no_console_errors` et sort 0/1.
- `SKILL.md` : ajouter `provider-menu` au contenu/commandes/recettes et ses
  limites (routes mockées, pas de POST donc pas de changement réel de config) ;
  mentionner les captures ciblées/DPR.
- `CHANGELOG.md`, `STATUS.md`, `PRD.md` (§6 journal) et tickets T05/T06 à jour ;
  `TICKET-04` reste `à faire` (confirmation IRL en session Pi vierge).

Hors périmètre : autres recettes/écrans, POST réel `/api/defaults` ou mutation
de la config, nouvelle dépendance, CI.

## Critères d'acceptation

- [x] `run_check.py --recipe provider-menu --no-build --widths 1440,1024`
      passe : stdout direct lisible, checks PASS, captures `viewport` et
      `provider-menu-<largeur>-popup.png` (recadrée sur `.provider-popup`),
      code 0.
- [x] La recette vérifie l'ouverture, les deux colonnes, les providers/modèles,
      les capacités et le **changement de provider** avec mise à jour des
      modèles ; aucune requête réseau réelle ni POST `/api/defaults`.
- [x] `--recipe provider-menu` aux largeurs par défaut (ou largeurs
      significatives) + `--device-scale-factor 2` vérifié (capture nette, mêmes
      checks).
- [x] Un cas d'échec (recette/assertion adaptée ou élément absent) produit
      `FAIL` + code 1 ; cleanup inchangé.
- [x] `SKILL.md`, `CHANGELOG.md`, `STATUS.md`, `PRD.md`, tickets à jour ;
      `./check.sh` au vert ; commit référencé `[PRD-003/TICKET-06]`.

## Plan d'attaque

1. Écrire `provider-menu.cjs` sur le contrat de recette existant (routes
   mockées enregistrées avant le clic d'ouverture, car `/api/providers` n'est
   chargé qu'à l'ouverture).
2. Vérifier l'ouverture, les modèles par défaut (provider `fixture`), le clic
   sur `remote-alt`, le rechargement des modèles et les captures ciblées (T05).
3. Tester DPR 2, cas d'échec, absence de requêtes réseau/POST (écoute
   `page.on('request')` / routes), puis mettre à jour la documentation et les
   jalons.

## Notes / décisions

- Amendement PRD-003 A2 validé (2026-12-25) : recette courte, zéro logique
  spécifique dans le probe ; réutilisation directe de `captures`/DPR de T05.
- Permet la confirmation IRL demandée : capture du pop-up via le skill sans
  script ad hoc, en session Pi vierge (T04).
- **Journal (2026-12-25)** : `recipes/provider-menu.cjs` (routes mockées,
  providers fixture/remote-alt + modèles/capacités, clic provider et attente
  des modèles, check `no_api_mutation`, captures `viewport` + `popup`
  `.provider-popup` padding 8). Vérifié : 1440/1024 **PASS 2 largeurs /
  14 checks**, captures pop-up 696×406 ; DPR 2 (`1440`) **PASS 7 checks**,
  PNG viewport 2880×1800 / popup 1392×812 ; cas d'échec (recette temporaire
  inversant un check) → FAIL + code 1, recette supprimée ; `mockedProviderCalls=3`
  (aucune requête réseau réelle, aucun POST). `SKILL.md`/`CHANGELOG.md`/
  `STATUS.md`/`PRD.md` à jour ; T04 reste ouverte (IRL session Pi vierge).
