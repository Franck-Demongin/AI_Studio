# TICKET-03 — Frontend : tableau, bandeau et libellés de l'Historique

- PRD : PRD-002-refonte-historique-console
- App / périmètre : TheRing / Console (frontend)
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-25

## Objectif (atomique)

Refondre `RunHistory.jsx` : colonnes exactes (provider/modèle principal ellipsé,
`Quand` issu de `started_at`, ordre chronologique de l'API), bandeau de filtres sur
une ligne aux largeurs usuelles, libellés cohérents et actions.

## Périmètre

- `RunHistory.jsx` : afficher provider/modèle principal du run (`provider`/`model`
  de `/api/runs`) avec ellipsis ; plusieurs couples → principal + `+N`/`N modèles`
  + infobulle détail par agent (`inference.agents`) ; fallback « — » ; `Quand`
  depuis `started_at` (format court `JJ/MM HH:MM`, locale) avec fallback nom de
  dossier ; compteur et libellés français ; badges d'état/verdict alignés sur
  l'existant ; actions `Ouvrir`/`Live` (run actif sans rapport)/`Arrêter` (run
  actif) + `Rafraîchir` global ; compteur `run(s)`.
- `lib.js` : `runDate` (ou helper dédié) privilégie `started_at` avant la regex du
  nom de dossier.
- `styles.css` : corriger le bandeau (cause 1 `.ghost { width: 100%;
  margin-bottom: 8px }` appliqué au bouton `Rafraîchir` → largeur auto/sans marge
  dans la toolbar ; cause 2 `.history-filters` `flex-wrap` + `.select { flex: 0 1
  230px }` → `nowrap` toolbar/filtres aux largeurs usuelles, selects
  compressibles) ; une ligne de 1600 à 1024 px, wrap assumé sous ~900 px ;
  ellipsis colonne provider/modèle.
- Tests Vitest (`RunHistory.test.jsx`) : provider/modèle réel affiché/ellipsé +
  fallback « — » ; `Quand` depuis `started_at` ; ordre reçu de l'API ; filtres
  test/mode/verdict + compteur ; actions Ouvrir/Live/Arrêter et états vides ;
  libellés.
- Vérification Playwright/Firefox : bandeau sur une ligne à 1600/1440/1280/1157/
  1024 px ; wrap propre à 900/800 px.

Hors périmètre : API (T01), navigation/bottom bar (T02), replay/restauration (T04).

## Critères d'acceptation

- [ ] Colonne provider/modèle : principal du run + ellipsis, `+N`/infobulle si
      multi, « — » si absent ; tests dédiés.
- [ ] `Quand` dérivé de `started_at` (fallback nom de dossier).
- [ ] Bandeau sur une seule ligne ≥ 1024 px (mesure Playwright), wrap sous
      ~900 px ; 3 filtres + compteur + Rafraîchir.
- [ ] Actions et libellés conformes (D7/D8) ; tests Vitest verts ; `./check.sh`
      au vert ; commit référencé `[PRD-002/TICKET-03]`.
- [ ] `STATUS.md` mis à jour (C-009).

## Plan d'attaque

- `RunHistory.jsx` reçoit déjà `runs` depuis `/api/runs` (T01 ajoute
  `provider`/`model`/`inference`).
- Pour l'infobulle multi-modèles : construire la liste `handle: provider/model`
  depuis `run.inference?.agents` ; afficher le couple principal
  (`run.provider`/`run.model`) + `+N` si d'autres couples.
- CSS : cibler `.history-toolbar > button.ghost` (ne pas casser les autres
  `.ghost` de la sidebar) ; tester avec Playwright aux largeurs de référence
  (cf. PRD §2.5).
- Vérifier que `runDate` reste compatible avec les tests App/RunHistory existants.

## Notes / décisions

- Mesures Playwright 2026-12-25 à l'appui (PRD §1) : avant correctif, 3 lignes
  même à 1600 px ; causes `.ghost` + filtres.
- Décisions D1a/D4/D5/D6/D7/D8 (PRD §5).
- **Journal (2026-12-25)** : `runInferenceSummary` et `runDate` (priorité
  `started_at`, format `JJ/MM HH:MM` local) dans `lib.js` ; colonne
  `Provider / modèle` (principal ellipsé, `+N` + infobulle par agent avec
  `requested_model`/`thinking`, fallback « — ») ; bandeau corrigé
  (`.history-toolbar > button.ghost` largeur auto/sans marge, toolbar/filtres
  `nowrap` + selects compressibles `min-width: 110px`, wrap ≤ 900 px) ; header
  `run(s)` harmonisé. Vitest ajoutés (provider/modèle multi + infobulle, date
  `started_at`, fallback). Playwright/Firefox : **1 ligne visuelle** de 1600 à
  1024 px (toolbar 34 px), wrap 3 lignes à 900 et 4 à 800 sans débordement ;
  capture 1440 px OK. Gate : `./check.sh` vert (913 pytest / 1 skipped,
  87 Vitest, ruff/format/mypy ✓).
- **Retouche IRL (2026-12-25)** : bouton `Rafraîchir` en pastille visible
  (`inline-flex`, `gap: 6px`, hauteur 34 px = selects, `background: var(--panel)`
  + bordure) — centre aligné sur les filtres (151,95 px) et icône centrée ;
  `.history { padding-right: 6px }` pour aérer le contenu quand la scrollbar
  apparaît (table à 6 px du bord contenu). Vérifié Playwright 1440×900,
  1440×600, 1024×600 ; gate `./check.sh` vert.
- **Retouche IRL (2026-12-25, scroll)** : le scroll vertical est désormais limité
  au tableau (`history-table-wrap`, `overflow: auto`) ; filtres, bandeau et
  en-tête de tableau (`th` sticky) restent fixes sur un scroll long. La vue
  Historique utilise `.history-pane` (`overflow: hidden`, hauteur 100 %,
  `.history-table-wrap` `flex: 0 1 auto; min-height: 0`). Vérifié Playwright
  1440×900 / 1440×600 / 1024×600 : scroll interne du tableau (≈ 111–419 px),
  `tab-content` ne défile plus, `th` reste à 182 px et la toolbar à 135–169 px
  après scroll ; capture 600 px OK.
- **Retouche IRL (2026-12-25, actions)** : `Arrêter` devient une icône seule
  (`aria-label`/`title` « Arrêter », 26×26, classe `history-action-icon`) ;
  cellule Actions contrainte (`white-space: nowrap; width: 1%`) et
  `.history-actions` en `nowrap` → `Ouvrir` + `Live` + `Arrêter` tiennent sur
  une ligne (vérifié Playwright avec run actif mocké, 1440 et 1024 px : 3
  boutons même ligne, cellule 200 px = contenu). Gate `./check.sh` vert.
- **Retouche IRL (2026-12-25, run en cours)** : pour un run en cours (`running`),
  seuls `Live` + icône `Arrêter` sont proposés (`Ouvrir` masqué) ; `Ouvrir`
  (replay) reste pour les runs non en cours. Vérifié Playwright (runs mockés) :
  ligne « en cours » → `Live`, `Arrêter` (même y) ; ligne terminée → `Ouvrir`.
  Vitest mis à jour (`RunHistory`, `App`). Gate `./check.sh` vert.
- **Retouche IRL (2026-12-25, date/mode + pop-up)** : `Quand` et puce `Mode`
  insécables (`white-space: nowrap` — un seul rect de texte même en 1024 px),
  badge `Mode` aligné à gauche (`text-align: left`, offset 10 px = padding
  cellule, `dry-run` sur une ligne) ; infobulle provider/modèle (et libellé
  d'inférence) : `défaut` quand l'agent ne précise ni provider ni modèle
  (agents absents de `inference.agents` inclus dans l'infobulle via
  `run.agents`) ; `ScenarioDetail` affiche aussi `défaut` (minuscule) par
  défaut. Vérifié Playwright 1440/1024 (date 1 ligne, chip 1 ligne, title
  `orphelin: défaut`) ; Vitest 92 ; gate `./check.sh` vert.
- **Retouche IRL (2026-12-25, infobulle Agents + en-tête)** : l'infobulle de
  la colonne `Agents` liste `handle: provider/modèle` (ou `handle: défaut` si
  la fiche de l'agent ne mentionne ni provider ni modèle — specs exposées par
  `/api/scenarios` avec `test_file_sha256`, comparées au
  `test_file_sha256` du run exposé par `/api/runs` ; fallback meta si hash
  divergent/absent) ; en-tête `Verdict / état` → `Verdict` (1 ligne, 34 px).
  Vérifié Playwright : TEST-001 → `alpha: défaut` (fiche sans provider/modèle),
  en-tête `Verdict` sur 1 ligne ; Vitest 93, pytest 21 console ; gate
  `./check.sh` vert.
- **Retouche IRL (2026-12-25, infobulle provider)** : l'infobulle de la colonne
  `Provider / modèle` (et celle de la sidebar Run) utilise désormais le même
  détail « uniquement agents » que la colonne `Agents` (provider/modèle de la
  fiche ou `défaut`, sans thinking) — vérifié Playwright sur TEST-001 : les deux
  infobulles affichent `alpha: défaut`. Gate `./check.sh` vert.
- **Correction (2026-12-25, infobulle Provider/modèle)** : la retouche précédente
  avait par erreur remplacé l'infobulle `Provider / modèle` par celle des
  `Agents` (fiche → `alpha: défaut`), en perdant le provider/modèle résolu, le
  `requested_model` et le `thinking` archivés (contradiction avec la cellule
  affichée). Restauré : l'infobulle `Provider / modèle` (et celle de la sidebar
  Run) affiche le couple principal + le détail par agent issu de
  `meta.inference` (avec thinking) ; l'infobulle `Agents` reste seule porteuse
  de la règle fiche → `défaut`. Vérifié Playwright : TEST-001 → Agents
  `alpha: défaut`, Provider `polystrata/qwen4-…` + `alpha: … · thinking high`.
  Gate `./check.sh` vert.
- **Correction (2026-12-25, colonne Provider / modèle)** : la colonne ne
  représente que le provider/modèle sélectionné au niveau de l'app au moment
  du run (`meta.provider`/`meta.model`) — retrait du `+N` et de toute info
  agents de la cellule/des infobulles ; la sidebar Run affiche aussi uniquement
  ce couple. Les infos par agent restent portées par la colonne `Agents`
  (`handle: provider/modèle` ou `défaut` selon la fiche) et les vues Console.
  Vérifié Playwright : cellule et infobulle `Provider / modèle` =
  `polystrata/qwen4-35b-a3b-ud-iq4_xs` seul, pas de `+N`, Agents =
  `alpha: défaut`. Gate `./check.sh` vert.
- **Retouche IRL (2026-12-25, bordure d'infobulle)** : l'infobulle native
  (`title`) des cellules `Provider / modèle` et `Agents` est remplacée par un
  composant `Tooltip.jsx` maison (portail `document.body`, position fixe clampée
  au viewport, bordure complète sur les 4 côtés, fermeture au scroll/resize et
  Échap, `role=tooltip` + focus clavier). Corrige la bordure droite manquante de
  l'infobulle native avec 3 agents en `défaut` (`alice/bob/carol: défaut`).
  Vérifié Playwright : bordure 1 px sur les 4 côtés, boîte entièrement dans le
  viewport, capture avec 3 agents en défaut ; Vitest 93 ; gate `./check.sh`
  vert.
