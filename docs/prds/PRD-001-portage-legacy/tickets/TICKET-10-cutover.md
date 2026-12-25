# TICKET-10 — Cutover : documentation finale, validation IRL, tag `v0.1.0`

- PRD : PRD-001-portage-legacy
- App / périmètre : transverse
- Statut : à faire
- Dépend de : TICKET-09
- Dernière maj : 2026-12-25

## Objectif (atomique)

Clôturer le reboot : documentation finale, validation IRL utilisateur des deux apps
(+ Console), contrôle du legacy intact, tag `v0.1.0`.

## Périmètre

- Documentation finale : `README.md` (usage réel des deux apps, config, chemins),
  `CHANGELOG.md` (0.1.0 complété avec le portage), `GLOSSARY.md` (termes nouveaux,
  ex. s'il y a lieu), `STATUS.md`, `docs/CONFIG.md` (guide migration validé),
  `docs/PRD-001` clôturé.
- Contrôle de non-régression : suite de tests legacy intacte (worktree legacy
  propre au tag `legacy-final`, aucune modification) ; `docs/LEGACY.md` à jour.
- **Validation IRL utilisateur** : KatIA (one-shot/REPL borné), TheRing (dry-run +
  run borné instance isolée), Console (lancement, UI, run borné) — retour
  utilisateur consigné.
- Tag annoté **`v0.1.0`** sur `main` (après merge de `feat/portage-legacy` avec
  accord explicite — C-003) ; `CHANGELOG.md` daté.

Hors périmètre : fonctionnalités nouvelles, performance/UI backlog.

## Critères d'acceptation

- [ ] Validation IRL utilisateur acquise (consignée dans les notes).
- [ ] `./check.sh` vert sur `main` après merge ; suite legacy intacte (vérifiée).
- [ ] `CHANGELOG.md` 0.1.0 finalisé ; `STATUS.md` à jour ; PRD-001 clôturé.
- [ ] Tag annoté `v0.1.0` posé sur `main`.
- [ ] Commit référencé `[PRD-001/TICKET-10]`.

## Notes / décisions

- Le tag `v0.1.0` et le merge vers `main` exigent l'accord explicite de
  l'utilisateur (C-003).
- Journal de reprise à remplir.
