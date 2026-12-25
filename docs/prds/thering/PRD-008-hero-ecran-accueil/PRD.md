# PRD-008 — Hero en écran d'accueil hors onglets (Console TheRing)

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/thering/PRD-008-hero-ecran-accueil/` (périmètre
> `thering`, nature `feat`). Point de reprise global : `STATUS.md`.
> État : **brouillon** (2026-12-25) — en attente de validation du demandeur
> (C-013 : pas de dossier `tickets/` avant validation).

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
entre les onglets ne réaffiche plus le Hero ; un rechargement le réaffiche.

## 2. Périmètre

### Inclus

1. **Écran d'accueil initial** — au montage de `App` (chargement/rechargement),
   le Hero est affiché dans la zone principale, **hors système d'onglets** :
   la `.toolbar` (onglets + Reload/Arrêter/Lancer) est masquée tant que
   l'écran d'accueil est affiché ; le header (titre + provider) et la sidebar
   (Modèle, Run, bottom bar Historique) sont conservés.
2. **Sortie de l'accueil** — l'écran d'accueil disparaît définitivement de la
   session à la première action qui quitte l'accueil :
   - clic sur le lien **« Afficher le test »** → ouvre l'onglet `Test` sur la
     fiche du test sélectionné (`ScenarioDetail` + ligne de sélection), sans
     lancer de run ;
   - clic sur **Lancer** → flux existant de lancement (`LaunchingPanel`, puis
     sélection du run créé / onglet Console) ;
   - navigation vers **Historique** (bottom bar sidebar) ou sélection d'un run
     existant → affiche la vue correspondante avec la toolbar/les onglets.
   Ensuite, naviguer entre les onglets ne réaffiche **jamais** le Hero ; seul un
   rechargement de page le réaffiche.
3. **Lien « Afficher le test »** — placé **sous le bouton Lancer**, plus discret
   que celui-ci (lien texte sans fond ni bordure, couleur atténuée, hover/focus
   accent). Toujours présent sous le bouton ; **désactivé** tant qu'aucun test
   n'est sélectionné (même condition d'activation que `Lancer`). Le clic ne
   déclenche aucun lancement (`POST /api/runs` non appelé).
4. **Pas de régression** — le contenu et les réglages du Hero restent inchangés
   (sélecteur de test, réveil, dry-run, durée dry-run, Lancer) ; le
   comportement ≤ 900 px, la sidebar repliable/persistée et le thème restent
   inchangés ; la toolbar réapparaît avec ses onglets dès que l'accueil est
   quitté.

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

## 5. Points ouverts

1. **Accueil si un run est actif au chargement/rechargement** — *non bloquant*.
   Proposition : le Hero reste affiché comme écran d'accueil initial ; le bouton
   `Lancer` est verrouillé (`running`), le run actif reste accessible via
   l'Historique (bottom bar) et la carte Run de la sidebar ; quitter l'accueil
   affiche la toolbar. Alternative : basculer directement sur Console. Défaut
   retenu : Hero affiché.
2. **Libellé et état du lien** — *non bloquant*. Proposition : libellé
   « Afficher le test », toujours visible sous `Lancer`, désactivé sans test
   sélectionné, style lien texte discret (sans fond ni bordure, `--muted`,
   hover/focus `--accent`). Alternatives : masquer le lien tant qu'aucun test
   n'est choisi, ou libellé « Voir le test ». Défaut retenu : « Afficher le
   test », visible et désactivé.
3. **Historique depuis l'accueil** — *arbitrage*. Le clic sur l'icône Historique
   de la bottom bar quitte l'accueil, affiche l'Historique et fait réapparaître
   la toolbar/les onglets (le Hero ne revient pas dans la session). Défaut
   retenu : comportement naturel décrit ci-dessus.
4. **Header pendant l'accueil** — *non bloquant*. Le header reste visible avec
   son titre actuel (nom du test sélectionné s'il y en a un, sinon `Test`) et le
   menu provider ; pas de nouveau titre d'accueil. Défaut retenu : inchangé.
5. **Transition après clic sur Lancer** — *non bloquant*. L'accueil disparaît
   immédiatement, `LaunchingPanel` s'affiche dans l'onglet Test avec la toolbar
   (onglets + spinner `Lancer`), puis le run créé ouvre l'onglet Console comme
   aujourd'hui. Défaut retenu : comportement existant.
