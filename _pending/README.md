# _pending/ — brouillons de design, temporaires et tracés

## Origine

Mécanisme repris du legacy PolyStrata (créé en urgence le 2026-12-15 avant une
compaction de contexte) et **transporté** dans AI Studio au reboot (2026-12-25,
ETUDE-009 §5.5 / `docs/LEGACY.md`). Les brouillons encore vivants ont été copiés
tels quels (références legacy = contexte historique).

## Pourquoi ce dossier existe (et pourquoi il n'est pas orphelin)

Chaque fichier correspond à un **chantier ouvert au vivier** (`BACKLOG.md`), qui
porte un pointeur vers le brouillon. Le lien est **bidirectionnel** :

| Brouillon ici | Chantier au vivier (`BACKLOG.md`) | Futur destination |
|---|---|---|
| `capture-feedback-session.md` | « Capture/pérénisation des marqueurs de pratiques de session » (`process`) | PRD `process` |
| `agents-paralleles-performance.md` | « Optimisation des runs multi-agents parallèles (performance locale) » (`process`) | ETUDE puis PRD `process` |

## Cycle de vie

1. **Brouillon** (ici, `_pending/`) — design détaillé, rien n'est acté (C-007).
2. **Lancement d'un PRD** (feu vert utilisateur) — le détail est **transcrit** dans
   le PRD (décisions) et/ou `brain/` (connaissance réutilisable).
3. **Nettoyage** — une fois transcrit, le brouillon peut être **supprimé** ; ce
   dossier disparaît quand plus rien ne le justifie.

**Règle** : ne pas laisser `_pending/` devenir un dossier mystère — toute entrée
ici doit être référencée par une entrée du vivier, et réciproquement.

## Snapshot temporaire (refonte des conventions)

`conventions-avant-refonte.md` — copie **non normative** de `CONVENTIONS.md`
avant sa refonte (snapshot du commit `b6aba39`, 2026-12-25), conservée pour
référence/rollback pendant la refonte. Exception temporaire à la règle
« toute entrée liée au vivier » ; à supprimer à la clôture de la refonte.
