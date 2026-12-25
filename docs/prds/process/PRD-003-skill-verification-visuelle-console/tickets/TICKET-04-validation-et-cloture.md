# TICKET-04 — Validation IRL et clôture de PRD-003

- PRD : prd-003-skill-verification-visuelle-console
- App / périmètre : transverse (skill process `console-ui-check`)
- Statut : validé
- Dépend de : TICKET-03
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

Hors périmètre : nouvelles recettes/fonctionnalités, renommage des skills
existants (vivier `BACKLOG.md`), ajout CI/Playwright au dépôt.

## Critères d'acceptation

- [x] Validation IRL consignée (date, points vérifiés, retours) — validée par
      l'agent sur délégation explicite du demandeur (2026-12-25).
- [x] `PRD.md` en état `terminé` ; tickets T01–T03 validés ; `STATUS.md`,
      `CHANGELOG.md` et `docs/prds/README.md` à jour.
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
- **Journal (2026-12-25)** : validation IRL déléguée à l'agent par le demandeur
  (« C'est pas moi qui vais tester ! c'est toi »). Exécutions réelles :
  `history` largeurs par défaut (build par défaut) **PASS 7 largeurs / 28
  checks** ; `smoke` PASS ; cas d'échec FAIL + code 1 (recette temporaire
  inversée, URL injoignable, Playwright absent via override) ; cleanup vérifié
  (aucun processus/port/fixtures temporaires, dossiers utilisateur intacts).
  Capture ponctuelle du pop-up ProviderMenu sur la Console locale `:8000`
  (lecture seule) : 3 providers, 29 modèles ollama après changement de
  provider, zéro erreur console — `/tmp/provider-menu-1440.png` et
  `/tmp/provider-menu-ollama-1440.png` ; recette permanente renvoyée au backlog
  §4. Gate final vert ; merge sur `main` en attente d'accord explicite (C-003).
