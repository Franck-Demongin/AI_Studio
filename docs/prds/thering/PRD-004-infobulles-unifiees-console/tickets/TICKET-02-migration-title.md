# TICKET-02 — Migration des 35 `title` natifs vers `Tooltip`

- PRD : PRD-004-infobulles-unifiees-console
- App / périmètre : TheRing / Console (frontend)
- Statut : validé
- Dépend de : TICKET-01
- Dernière maj : 2026-12-25

## Objectif (atomique)

Remplacer tous les `title` natifs d'infobulles de la Console (35 usages,
12 fichiers) par le composant `Tooltip`, sans régression de texte ni de
déclencheur.

## Périmètre

- Fichiers concernés : `RunHistory.jsx`, `AgentPanel.jsx`, `ConsoleRecap.jsx`,
  `Scene2D.jsx`, `Select.jsx`, `RunSummaryCard.jsx`, `AgentHistoryModal.jsx`,
  `ScenarioDetail.jsx`, `ProviderMenu.jsx`, `SidebarBottomBar.jsx`,
  `ModelSettings.jsx`, `App.jsx` (inventaire 2026-12-25, à revérifier avant
  migration).
- Conserver contenu et déclencheur ; contenu vide/absent → pas d'infobulle.
- `Select` : prop `title` routé via `Tooltip` (ou migré chez l'appelant) sans
  casser la popup listbox.
- Cibles `disabled` : trigger survolable via parent/wrapper minimal si requis.
- Adapter les tests de composants impactés ; vérifier qu'aucun `title=` d'infobulle
  ne subsiste dans `console/web/src` hors tests.

Hors périmètre : nouveau composant/API (T01), vérification visuelle (T03),
libellés/textes.

## Critères d'acceptation

- [ ] `grep title=` ne trouve plus d'infobulle native dans
      `console/web/src` hors tests.
- [ ] Textes et déclencheurs identiques pour chaque usage ; cas `undefined`/vide
      sans infobulle ; popup `Select` intacte.
- [ ] Tests Vitest verts ; `./check.sh` au vert ; commit référencé
      `[PRD-004/TICKET-02]` ; `STATUS.md` à jour (C-009).

## Plan d'attaque

- Partir de l'inventaire `grep -rn "title=" ...` (35 usages) ; traiter fichier
  par fichier, en vérifiant les usages passés en prop (`ProviderMenu`,
  `Select`, `ModelSettings`, `App`).
- Pour chaque `title` sur un élément déjà focusable (bouton, lien), `Tooltip`
  clone n'ajoute pas de nœud ; pour un conteneur non focusable, vérifier le
  déclencheur attendu et ne déclencher que là où le `title` s'appliquait.
- Relancer les tests existants après chaque fichier ; contrôle visuel rapide en
  fin de ticket non requis (T03).

## Notes / décisions

- PRD §2.2 et §5 : migration complète en une fois validée par le demandeur.
- Vérifier aussi les `title` posés dynamiquement dans les props passées entre
  composants (ex. `title={...}` sur `Select`, `AgentPanel`).
- **Journal (2026-12-25)** : inventaire exact avant migration **35 occurrences
  `title=` dans 12 fichiers** (le PRD indiquait 33 ; comptage `git grep` sur
  `adf068f`). Migration vers `<Tooltip content>` terminée ; le prop `title` de
  `Select` est renommé **`tooltip`** (appelants `RunHistory`, `ModelSettings`)
  pour retirer toute confusion avec l'attribut natif ; `.pill-info` ajouté
  dans `styles.css` pour isoler l'infobulle provider/modèle de la pastille
  serveur. Doublon du titre de carte Scène 2D (article + `scene-identity`)
  supprimé : déclencheur conservé sur l'article (portée d'origine la plus
  large) ; `Tooltip` applique un singleton global (une seule infobulle ouverte)
  et n'ouvre au focus que si `event.target === event.currentTarget` (évite
  l'ouverture des ancêtres sur focus d'un descendant). Vérifié :
  `grep title=` → aucun hors tests ; tests adaptés (infobulles lues via focus +
  `role="tooltip"`, plus d'assertion sur `title` natif) ; **99 Vitest verts**.

