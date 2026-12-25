# PRD-008 — Hero en écran d'accueil hors onglets (Console TheRing)

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/thering/PRD-008-hero-ecran-accueil/` (périmètre
> `thering`, nature `feat`). Point de reprise global : `STATUS.md`.
> État : **en cours** (2026-12-25) — 4/4 tickets techniques (T01–T03 validés,
> T04 vérifications/gate verts) ; **validation IRL du demandeur attendue**
> (C-003, aucun merge sans accord explicite).

## 1. Contexte et objectif

Dans la Console TheRing, le Hero (« Bienvenue dans TheRing ») vit aujourd'hui
**à l'intérieur de l'onglet Test** (`heroMode = testView && !selected && !launching`).
Il réapparaît donc dès qu'on revient sur l'onglet Test sans run sélectionné, et
cohabite avec la barre d'outils (onglets + bouton `Lancer` redondant avec celui
du Hero). Le demandeur souhaite :

- que le Hero devienne un **écran d'accueil hors onglets**, affiché uniquement
  au chargement initial de la page (ou rechargement), sans les onglets ni le
  bouton `Lancer` redondant de la toolbar ;
- que le Hero propose, sous son bouton `Lancer`, un **lien discret
  « Afficher le test »** ouvrant l'onglet Test sur la fiche du test sélectionné
  **sans lancer de run**.

Objectif vérifiable : au premier rendu, la zone principale affiche le Hero seul
(sans `.toolbar` ni onglets) ; le clic sur « Afficher le test » ouvre l'onglet
Test sur la fiche du test sélectionné, sans appel `POST /api/runs` ; naviguer
entre les onglets ne réaffiche plus le Hero, **sauf clic sur Test sans test
sélectionné** (retour au Hero) ; un rechargement avec un run actif ouvre
directement l'onglet Console sur ce run ; le header affiche toujours `TheRing`
(avec sous-titre contextuel) sur toutes les pages.

## 2. Périmètre

### Inclus

1. **Écran d'accueil initial** — au montage de `App` (chargement/rechargement)
   sans run actif, le Hero est affiché dans la zone principale, **hors système
   d'onglets** : la `.toolbar` (onglets + Reload/Arrêter/Lancer) est masquée
   tant que l'écran d'accueil est affiché ; le header (titre + provider) et la
   sidebar (Modèle, Run, bottom bar Historique) sont conservés.
   **Si un run est actif au chargement/rechargement** : pas d'écran d'accueil —
   sélection automatique du run actif et affichage de l'onglet **Console**
   (rattachement au flux live), cohérent avec l'impossibilité de lancer un
   autre test pendant un run actif.
2. **Sortie de l'accueil** — l'écran d'accueil disparaît à la première action
   qui quitte l'accueil :
   - clic sur le lien **« Afficher le test »** → ouvre l'onglet `Test` sur la
     fiche du test sélectionné (`ScenarioDetail` + ligne de sélection), sans
     lancer de run ;
   - clic sur **Lancer** → flux existant de lancement (`LaunchingPanel`, puis
     sélection du run créé / onglet Console) ;
   - navigation vers **Historique** (bottom bar sidebar) ou sélection d'un run
     existant → affiche la vue correspondante avec la toolbar/les onglets.
   Ensuite, naviguer entre les onglets ne réaffiche **jamais** le Hero, **sauf**
   un clic sur l'onglet **Test alors qu'aucun test n'est sélectionné**
   (`!form.test_id`) → retour au Hero (sans toolbar) ; un rechargement de page
   réaffiche aussi l'accueil (ou Console si run actif).
3. **Lien « Afficher le test »** — placé **sous le bouton Lancer**, plus discret
   que celui-ci (lien texte sans fond ni bordure, couleur atténuée, hover/focus
   accent, underline discret). Toujours présent sous le bouton ; **désactivé**
   tant qu'aucun test n'est sélectionné (même condition d'activation que
   `Lancer`). Le clic ne déclenche aucun lancement (`POST /api/runs` non
   appelé).
4. **Pas de régression** — le contenu et les réglages du Hero restent inchangés
   (sélecteur de test, réveil, dry-run, durée dry-run, Lancer), hors titre
   demandé (`TheRing` + sous-titre fun « LÂCHEZ VOS AGENTS IA DANS L'ARÈNE »
   muted/light/letter-spacing élargi + ligne d'accent colorée sous le sous-titre) ; le
   comportement ≤ 900 px, la sidebar repliable/persistée et le thème restent
   inchangés ; la toolbar réapparaît avec ses onglets dès que l'accueil est
   quitté.
5. **Header unique sur toutes les pages** — le titre `<h1>` affiche toujours
   `TheRing` ; le sous-titre (`div.dim`) reste contextuel (fiche Test : id du
   test ; Console/Scène/Timeline/Forum : sous-titre du run + id run ;
   Historique : nombre de runs), avec fallback `Console` quand il est vide
   (Hero sans test sélectionné, vue sans run). Plus aucun titre de page
   (`Historique des runs`, nom du scénario, titre du run) en `<h1>`. Le badge
   provider/modèle est aligné en haut à droite du header et intègre le
   sélecteur de modèle dans son propre bouton-pilule (chevron intégré, plus de
   bouton séparé à côté).
6. **Résumé au survol des entrées du sélecteur de test** — dans le sélecteur
   de test (Hero et fiche Test), le survol d'une entrée affiche le tooltip
   unifié contenant le résumé du test (`question` fournie par
   `/api/scenarios`), sans `title` natif ; texte multiligne (pas d'ellipsis),
   largeur plafonnée à 320 px.

### Exclus (hors périmètre)

- Aucune route/URL dédiée ni persistance de l'écran d'accueil (état React
  initial uniquement : chargement/rechargement).
- Aucune modification du contenu textuel du Hero ni des réglages de lancement.
- Aucune option d'onglet de destination au lancement (reste au vivier
  `BACKLOG.md`).
- Aucun changement backend / API / runtime.

## 3. Contraintes techniques

- React/Vite/Vitest dans `src/ai_studio/thering/console/web/src` ; styles dans
  `styles.css` avec les variables CSS existantes ; pas de dépendance nouvelle.
- Accessibilité : le lien est un contrôle clavier (`button` stylé en lien ou
  `a` sans navigation), état désactivé annoncé, `focus-visible` visible ; le
  Hero reste une `section` labellisée.
- Sélecteurs stables préservés (`.hero`, `.toolbar`, `.tab-content`,
  `.scenario-detail`, `.sidebar-bottom-bar`, etc.) pour les tests et les
  recettes `console-ui-check`.
- Tests : `Hero.test.jsx` (lien présent/désactivé/actif, clic sans lancement),
  `App.test.jsx` (accueil sans toolbar au montage, lien → fiche Test sans
  `POST /api/runs`, Lancer → flux existant, onglets ne réaffichent pas le Hero,
  Historique quitte l'accueil, rechargement réaffiche le Hero, cas run actif).
- Vérification visuelle via le skill `console-ui-check` (recette `smoke` +
  recette ponctuelle accueil/lien, captures 1440/1024/900) ; `./check.sh` vert
  (ruff, format, mypy `--strict`, Biome, build Vite, Vitest, pytest).

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Option « onglet de destination au lancement d'un test » | reste au vivier `BACKLOG.md` | Hors PRD-008 ; à réévaluer après usage. |
| Mémoriser le choix « ne plus afficher l'accueil » (`localStorage`) | non retenu | Le demandeur veut l'accueil à chaque chargement/rechargement ; `uiPrefs` reste extensible si besoin ultérieur. |

## 5. Points tranchés (validation du 2026-12-25)

1. **Run actif au chargement/rechargement** — *tranché* : pas de Hero ; on
   revient sur l'onglet **Console** du run actif (sélection automatique +
   rattachement live), puisque l'on ne peut pas lancer un autre test avec un
   run en cours.
2. **Libellé et état du lien** — *tranché* : « Afficher le test », toujours
   visible sous `Lancer`, désactivé sans test sélectionné, style lien texte
   discret (sans fond ni bordure, `--muted`, hover/focus `--accent`).
3. **Test sans test sélectionné** — *tranché* : cliquer sur l'onglet `Test`
   alors qu'aucun test n'est sélectionné (`!form.test_id`) **retourne au Hero**
   (toolbar masquée) ; sinon l'onglet Test affiche la fiche du test.
   L'Historique depuis l'accueil quitte l'accueil et affiche la toolbar.
4. **Header** — *tranché* : le header affiche toujours `TheRing` comme titre
   sur toutes les pages, avec le sous-titre contextuel (fallback `Console`).
   *Correction IRL (2026-12-25)* : badge provider/modèle aligné en haut à
   droite du header, sélecteur de modèle (chevron) intégré dans le badge
   (bouton-pilule unique).
5. **Transition après clic sur Lancer** — *tranché* : l'accueil disparaît
   immédiatement, `LaunchingPanel` s'affiche dans l'onglet Test avec la toolbar
   (onglets + spinner `Lancer`), puis le run créé ouvre l'onglet Console comme
   aujourd'hui.
