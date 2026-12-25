# PRD-004 — Infobulles unifiées de la Console TheRing

> Exigences d'une initiative `feat` (`docs/prds/thering/`). Dossier : `PRD.md` +
> `tickets/TICKET-NN-*.md`.
> État : **terminé** (2026-12-25 — 3/3 tickets, validé IRL, **mergé sur `main`**
> (merge `24239b0`)).
> Point de reprise global : `STATUS.md` (racine du dépôt).
> Origine : vivier `BACKLOG.md` (« Console — Infobulles unifiées — feat —
> 2026-12-25 »), défaut observé en validation IRL de PRD-002.

## 1. Contexte et objectif

Les infobulles de la Console sont des attributs `title` natifs rendus par
Firefox/GTK : non stylables (CSS/JS), rendu non uniforme (bordure droite rognée
quand la largeur tombe sur un arrondi, cas observé avec 3 agents en `défaut`
dans l'Historique), pas de focus clavier ni de position clampée, et rendu hors
charte.

**Constats vérifiés** (grep `title=` dans
`src/ai_studio/thering/console/web/src`, 2026-12-25) :

- **35 usages `title=`** dans **12 fichiers** (hors tests) : `RunHistory.jsx`,
  `AgentPanel.jsx`, `ConsoleRecap.jsx`, `Scene2D.jsx`, `Select.jsx`,
  `RunSummaryCard.jsx`, `AgentHistoryModal.jsx`, `ScenarioDetail.jsx`,
  `ProviderMenu.jsx`, `SidebarBottomBar.jsx`, `ModelSettings.jsx`, `App.jsx` —
  cellules d'Historique, badges/états, boutons d'action, sidebar, scène, modales,
  pop-up providers, réglages.
- **Thème** : la Console définit sa palette dans `:root` de `styles.css`
  (`--bg`, `--panel`, `--muted`, `--text`, `--line`, `--accent`) ; aucun
  mécanisme multi-thème (pas de `data-theme`/`prefers-color-scheme`) — « intégration
  du thème » = consommer ces variables CSS pour suivre la charte et un futur
  changement de thème.
- **Précédent de portail** : `Select.jsx` rend sa popup via `createPortal`
  (`document.body`, `position: fixed`, mesure du trigger, clamp `max-width`),
  styles `.select-popup` dans `styles.css` — patron à réutiliser, pas à
  inventer (C-001/C-006).
- **Outil de vérification** : skill `console-ui-check` (Playwright/Firefox,
  recettes `smoke`, `history`, `provider-menu`), utilisable pour les captures
  avant/après.

**Objectif unique et vérifiable** : un composant `Tooltip` dédié rend toutes les
infobulles de la Console dans un portail stylé par les variables du thème
(viewport-safe, focus clavier, Échap, accessible) ; les 35 `title` natifs sont
migrés vers ce composant (plus aucun `title` natif d'infobulle dans la Console) ;
le défaut de rendu observé disparaît ; couvert par Vitest, `./check.sh` au vert,
vérifié visuellement (dont 100/133/166 %).

## 2. Périmètre

### Inclus

1. **Composant `Tooltip`** (`console/web/src/components/Tooltip.jsx` + tests)
   - API : `<Tooltip content={...}><Trigger/></Tooltip>`, `content` acceptant un
     texte simple (multiligne possible) ou un nœud ; le composant **clone son
     unique enfant** pour fusionner `ref` et les gestionnaires d'événements —
     **aucun nœud DOM supplémentaire** ajouté (grilles, tableaux, `overflow`
     inchangés).
   - Attachement au **survol souris et au focus clavier** ; **Échap** ferme ;
     fermeture au blur/`mouseleave`.
   - Rendu via **portail** dans `document.body`, `position: fixed`, **clampé**
     au viewport (4 marges, ex. 8 px) avec bascule au-dessus du trigger si la
     place manque en dessous ; jamais rogné par un conteneur `overflow: hidden`
     ni par le bord de fenêtre. **Alignement** : au survol souris, bord gauche
     relatif au curseur (+ gap 8 px) ; au focus clavier, bord gauche du trigger
     (repli au clamp droit si la place manque — décision IRL 2026-12-25).
   - Accessibilité : `role="tooltip"`, liaison `aria-describedby` sur le trigger
     (sans écraser son nom accessible), contenu non interactif (pas de focus
     piégé, pas de fermeture par clic à l'intérieur).
   - **Intégration thème** : couleurs/bordures/ombre consommées via les variables
     CSS existantes (`--bg` pour le fond — plus foncé, comme les champs de
     formulaire —, `--text`, `--line`, `--muted`, `--accent`), aucune couleur en
     dur spécifique au composant.
   - **Dimensions** : `min-width` 140 px (contenu court étendu), `max-width`
     320 px (ou `100vw - 16px`) ; chaque ligne de contenu texte est une ligne
     unique tronquée avec **ellipsis** si elle dépasse la largeur max ; les
     contenus multi-lignes (`\n`) conservent leurs lignes séparées.
   - Cibles désactivées (`disabled`) : le trigger reste survolable via son parent
     ou un wrapper minimal si nécessaire (cas traité dans la migration, sans
     changer l'API du composant).
   - Critères observables : ouverture/fermeture souris + clavier + Échap,
     position clampée aux 4 bords, portail hors conteneur, `aria-describedby`
     présent/retiré, aucun `title` natif résiduel sur le trigger.

2. **Migration des 35 `title` de la Console**
   - Remplacer tous les `title=` natifs d'infobulles inventoriés (12 fichiers)
     par `<Tooltip content={...}>` en conservant le texte et le déclencheur
     actuels ; retirer l'attribut `title` natif correspondant.
   - Cas à texte conditionnel/vide (`title={x || undefined}`) : ne rendre aucune
     infobulle si `content` est vide/absent.
   - Composant `Select` : son prop `title` existant (déjà utilisé par les
     appelants) passe par le composant unifié (ou est migré chez l'appelant) sans
     régression de la popup listbox.
   - Critère observable : `grep` ne trouve plus de `title=` d'infobulle dans
     `console/web/src` hors tests ; comportement/texte identique pour chaque usage.

3. **Tests et vérification**
   - Vitest : tests unitaires du `Tooltip` (survol, focus, Échap, blur/sortie,
     content vide, portail, clamp/fit, `aria-describedby`) + adaptation des tests
     de composants impactés.
   - Vérification visuelle `console-ui-check` (recettes `smoke`/`history`/
     `provider-menu`) : infobulles stylées, non rognées au bord droit, rendu
     conforme au thème aux largeurs/zooms 100/133/166 % et résolutions usuelles.
   - `./check.sh` au vert (ruff/format/mypy, build Vite, Vitest, pytest).

### Exclus (hors périmètre)

- Design system global, refonte des tooltips de KatIA (aucune UI web KatIA) ou
  des autres apps.
- Fonctionnalités riches : contenu interactif, boutons dans l'infobulle, suivi
  du curseur, déclenchement au clic, animation complexe.
- Mécanisme multi-thème (`data-theme`, clair/sombre, `prefers-color-scheme`) :
  seule la consommation des variables CSS existantes est requise.
- Refonte des composants hôtes ou de leurs comportements au-delà du remplacement
  des infobulles.
- Traduction des libellés / révision de la charte éditoriale des textes.

## 3. Contraintes techniques

- **Stack** : React/Vite + Vitest (`thering/console/web/src`), aucune nouvelle
  dépendance.
- **Qualité** : `./check.sh` au vert à chaque ticket (frontend buildé avant
  pytest) ; tests Vitest dédiés ; style CSS dans `styles.css` (patron
  `.select-popup`). Aucun lint/format JS dans le gate à ce jour (voir §4).
- **Architecture** : `docs/ARCHITECTURE.md` / `tests/test_architecture.py` ;
  aucun nom/chemin legacy (`docs/LEGACY.md`, C-012).
- **C-001/C-006** : inventorier la forme réelle des appelants (déjà fait :
  35 `title` / 12 fichiers) et réutiliser le patron portail/clamp de
  `Select.jsx`.
- **C-013** : aucun ticket avant validation du présent PRD.
- **Gouvernance** : un ticket = un commit `[PRD-004/TICKET-NN]`, `STATUS.md` à
  jour à chaque jalon (C-009), arrêts C-003.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Contenu interactif / boutons dans l'infobulle | écarté | complexité a11y et focus ; cas d'usage non identifiés |
| Flèche/pointeur décoratif | écarté par défaut | sobre ; à réévaluer si le besoin visuel se confirme |
| Suivi du curseur (tooltip « riche ») | écarté | non nécessaire |
| Mécanisme clair/sombre (thème basculable) | écarté | aucun thème alternatif dans la Console à ce jour |
| Migration des `title` hors Console (KatIA, autres) | écarté | pas d'UI web KatIA implémentée |
| Vérification automatisée des tooltips dans `console-ui-check` | non retenu | vérif visuelle ponctuelle suffisante ; recette dédiée possible plus tard |
| Lint/format JS de la Console (ESLint/Prettier ou Biome) | hors périmètre, vivier | `ruff` est Python-only ; le gate frontend ne fait que build + Vitest — initiative transverse séparée (BACKLOG) |

## 5. Points ouverts

### Bloquants

1. **API et intégration du composant** — proposition : composant `Tooltip`
   (`content` + unique enfant cloné, aucun wrapper DOM), portail `fixed` +
   clamp 4 marges, bascule au-dessus, survol + focus + Échap, `aria-describedby`,
   variables CSS du thème. À confirmer (structure d'API retenue).
2. **Périmètre de migration** — proposition : migrer les **35 usages `title`
   des 12 fichiers** en une seule initiative (pas de migration partielle
   laissant des `title` natifs), et faire passer le prop `title` de `Select` par
   le composant unifié. À confirmer.

### Non bloquants (défauts proposés, veto-ables)

- Délai d'apparition **~200 ms** au survol (immédiat au focus clavier),
  disparition immédiate ; pas d'animation.
- Style : fond `var(--bg)` (amendé IRL 2026-12-25 : plus foncé pour le
  contraste), texte `var(--text)`, bordure `var(--line)`, rayon 8 px, ombre
  douce, padding compact, `font-size` 12 px ; `min-width` 140 px, `max-width`
  320 px, ellipsis par ligne trop longue (amendé IRL 2026-12-25).
- Contenu texte simple + nœud accepté ; texte découpé par `\n` en lignes
  ellipsables ; nœud rendu tel quel.

### Validation (2026-12-25)

- **Points 1 et 2 confirmés** par le demandeur ; défauts non bloquants validés
  (délai ~200 ms, style `.select-popup`, contenu texte/nœud, max-width ~300 px).
- **Retours IRL (2026-12-25)** : aucun défaut fonctionnel ; prioritaire — fond
  plus foncé `var(--bg)` ; secondaires — alignement relatif à la souris au survol
  (+ gap à droite) et ancrage trigger en focus clavier, ellipsis par ligne trop
  longue, `max-width` 320 px, `min-width` 140 px. Vérifiés par mesures
  Playwright (33 checks PASS, 3 largeurs) et Vitest (102 tests).
- **Lint/format JS** : question demandeur sur `ruff.js` — `ruff` est Python-only
  (aucun lint JS dans le gate) ; piste transverse notée au vivier, hors PRD-004.

### Arbitrage (tranché par l'agent, signalé)

- Fichiers : composant `src/components/Tooltip.jsx` + `Tooltip.test.jsx` ;
  styles ajoutés dans `styles.css` (pas de fichier CSS séparé), cohérent avec le
  reste de la Console.
- Le composant ne dépend pas du skill `console-ui-check` dans le dépôt ;
  vérification visuelle via les recettes existantes.

## 6. Journal de clôture (2026-12-25)

- **T01–T03 validés** (`1e2f3b6`, `780278f`, `e67904e`, `9e42d11`) sur la
  branche `feat/infobulles-unifiees-console` : composant `Tooltip` dédié
  (portail, clamp, focus/Échap, thème via variables CSS), migration des 35
  `title` natifs (12 fichiers), puis retours IRL (fond `var(--bg)`, alignement
  relatif au curseur au survol + gap 8 px / ancrage trigger au focus clavier,
  `min-width` 140 px / `max-width` 320 px, ellipsis par ligne).
- **Vérification visuelle** : `smoke`/`history`/`provider-menu` PASS (1440/
  1024/900) + recette ponctuelle infobulles PASS 33 checks (mesures consignées
  dans TICKET-03 ; captures `/tmp/console-ui-prd004-irl/`, `/tmp/console-ui-prd004/`).
- **Validation IRL demandeur (2026-12-25)** : « c'est propre, pas de défaut
  fonctionnel », puis après ajustements « Ok, tout est valide, tu peux clore ce
  PRD » — mission remplie (plus aucun `title` natif, infobulles conformes au
  thème, viewport-safe).
- **Gate final** : `./check.sh` vert (914 pytest / 1 skipped, **102 Vitest**,
  ruff/format/mypy ✓).
- **Hors périmètre** : lint/format JS de la Console (Biome retenu au vivier
  `BACKLOG.md`).
- **Merge** : effectué sur `main` le 2026-12-25 après accord explicite (C-003) —
  merge commit `24239b0`.
