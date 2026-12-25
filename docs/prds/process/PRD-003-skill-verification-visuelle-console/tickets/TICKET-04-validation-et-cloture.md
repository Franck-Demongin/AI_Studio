# TICKET-04 — Validation IRL et clôture de PRD-003

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-03, TICKET-05, TICKET-06
- Dernière maj : 2026-12-25

## Objectif (atomique)

Valider IRL le skill `console-ui-check` et clôturer PRD-003 (PRD terminé,
`STATUS.md`/`CHANGELOG.md`, gate vert, merge sur accord explicite).

## Périmètre

- Validation IRL utilisateur : exécuter l'outil (commande documentée ou
  `/skill:console-ui-check`) sur la Console, vérifier la sortie directe, les
  captures et le cas d'échec ; consigner retours/date/points vérifiés dans ce
  ticket.
- Mise à jour `PRD.md` : état `terminé`, journal de clôture (mesures/constats,
  limites connues, renvois backlog).
- Mise à jour `STATUS.md` (C-009), `CHANGELOG.md`, `docs/prds/README.md`.
- Gate final `./check.sh` ; commit `[PRD-003/TICKET-04]`.
- Aucun merge vers `main` sans accord explicite de l'utilisateur (C-003).

Hors périmètre : nouvelles recettes/fonctionnalités (couvertes par T05/T06),
renommage des skills existants (vivier `BACKLOG.md`), ajout CI/Playwright au
dépôt.

## Critères d'acceptation

- [x] Validation IRL consignée (session Pi vierge : invocation du skill
      `console-ui-check` + capture du pop-up provider/modèle via le skill/
      recette `provider-menu`, date, points vérifiés, retours).
- [x] `PRD.md` en état `terminé` ; tickets T01–T03, T05–T06 validés ;
      `STATUS.md`, `CHANGELOG.md` et `docs/prds/README.md` à jour.
- [x] `./check.sh` au vert ; commit référencé `[PRD-003/TICKET-04]`.
- [x] Aucun merge vers `main` sans accord explicite de l'utilisateur (C-003).

## Plan d'attaque

1. Faire valider l'outil par l'utilisateur (recette réelle + relecture de la
   sortie stdout/captures).
2. Appliquer les retours éventuels sur la branche avant clôture.
3. Mettre à jour PRD/tickets/STATUS/CHANGELOG/README, lancer `./check.sh`,
   committer, puis demander l'accord de merge.

## Notes / décisions

- PRD-003 est aussi un test de la procédure corrigée (cadrage → PRD brouillon →
  validation → tickets → gates → clôture) et de la convention de nommage des
  skills (anglais explicite kebab-case).
- **Journal (2026-12-25)** : validation des **scripts** par l'agent — `history`
  largeurs par défaut **PASS 7 largeurs / 28 checks** ; `smoke` PASS ; cas
  d'échec FAIL + code 1 (recette temporaire inversée, URL injoignable,
  Playwright absent via override) ; cleanup vérifié (aucun processus/port/
  fixtures temporaires, dossiers utilisateur intacts). Capture ponctuelle du
  pop-up ProviderMenu sur la Console locale `:8000` par script Playwright **ad
  hoc** (hors skill) : `/tmp/provider-menu-1440.png`,
  `/tmp/provider-menu-ollama-1440.png`.
- **Correction de clôture (2026-12-25)** : la clôture initiale (`bb14130`) a été
  remise en attente — le skill n'a pas été découvert/invoqué par Pi dans la
  session courante (démarrée avant sa création). T04 reste `à faire` : une
  nouvelle session Pi doit invoquer le skill (implicite via description ou
  explicite `/skill:console-ui-check`) et refaire la capture du pop-up via le
  skill. Aucun merge tant que ce n'est pas confirmé (C-003).
- **Amendement (2026-12-25)** : ajout de T05 (captures génériques ciblées +
  `--device-scale-factor`) et T06 (recette `provider-menu` + docs) ; T04 dépend
  désormais aussi de T05/T06 et vérifie la capture du pop-up via le skill.
- **Journal IRL (2026-12-25, session Pi vierge)** : skill `console-ui-check`
  découvert et invoqué dans une nouvelle session ; validation IRL du demandeur
  acquise (« ce dernier termine la série de vérifications IRL »). Points
  vérifiés en session :
  - échec propre si Playwright manque (`PLAYWRIGHT_GLOBAL_ROOT=/tmp/nonexistent`,
    recette `smoke --no-build`) → message explicite (installation globale npm,
    `playwright install firefox`, surcharges) + `Cannot find module` et code de
    sortie `1`, aucun processus/fixture résiduel ;
  - `provider-menu-live --real-config` sur providers/modèles réels (aucun mock,
    GET uniquement, zéro mutation d'API) → PASS, captures viewport + pop-up
    (`/tmp/console-ui-probe/provider-menu-live-1440/`) ;
  - `history --real-config` sur runs réels (lecture seule, copie bac à sable) ;
  - `history-run-tabs --real-config --widths 1440 --height 900
    --device-scale-factor 2` → premier `TEST-015` de l'Historique (ligne 11/16,
    run `20261225-1344_017304`) ouvert, onglets Console et Scène capturés
    (`/tmp/console-ui-probe/test-015-tabs/history-run-tabs-1440-{console,scene}.png`),
    `run_opened` et `no_console_errors` PASS, code `0`.
- **Compléments livrés pendant la validation IRL (2026-12-25)** :
  `--real-config` (copie lecture seule de `settings.toml` + runs utilisateur
  dans le bac à sable), recettes `provider-menu-live` et `history-run-tabs`
  (`UI_CHECK_TEST_ID`, défaut `TEST-015`), hook optionnel `prepare` par capture
  dans le probe (changement d'onglet + attente de transition avant prise de
  vue), documentés dans `SKILL.md`.
- **Clôture (2026-12-25)** : T01–T06 validés, PRD-003 `terminé` ; gate
  `./check.sh` vert ; branche `feat/skill-console-ui-check` **mergée sur `main`**
  après accord explicite du demandeur (C-003) — merge commit `3cea0b1`.
