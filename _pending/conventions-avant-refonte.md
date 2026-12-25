<!-- Archive temporaire NON NORMATIVE — CONVENTIONS.md avant refonte.
     Snapshot du commit b6aba39 (2026-12-25), conservé pour référence/rollback
     pendant la refonte des conventions. Ne pas éditer comme source de vérité :
     la version normative est CONVENTIONS.md. À supprimer à la clôture. -->

# CONVENTIONS — AI Studio

> Règles et leçons de code du projet, accumulées des échecs et réussites de
> l'implémentation. **Protocole de lecture** : `AGENTS.md` (pointeur) — lire ce
> fichier avant toute modification de code. Chaque entrée déclare son mode
> d'application :
>
> - `gate` : mécanisable (ruff / mypy / pytest) — la mémoire devient inutile ;
> - `checklist` : critère de revue, ajouté aux critères du ticket concerné ;
> - `jugement` : conscience de l'agent, lue à chaque tâche de code.
>
> Règle d'or : **une règle violée deux fois devient candidate à l'automatisation**
> (`gate`) ou à la checklist.
>
> **Provenance** : C-001 à C-011 sont reprises du legacy PolyStrata gelé (tag
> `legacy-final`, cf. `docs/LEGACY.md`) et adaptées au reboot AI Studio : les
> références aux PRD/ETUDE historiques (`PRD-007`, `PRD-014`, `ETUDE-004`…)
> désignent les dossiers du legacy.

## Format d'une entrée

```text
## C-NNN — Titre
- Date / Origine : AAAA-MM-DD — <ticket/commit d'où vient la règle>
- Règle : <énoncé court et impératif>
- Pourquoi : <panne ou réussite observée, factuelle>
- Application : gate | checklist | jugement
- Statut : active | migrée vers <gate/checklist> | dépréciée
```

## C-001 — Vérifier la forme réelle avant de décider

- Date / Origine : 2026-12-13 — TICKET-03 (bug d'endpoint `/model`).
- Règle : avant toute décision touchant une API ou un appelant partagé, vérifier la
  forme réelle (réponse serveur observée, code amont, capture utilisateur) et
  inventorier tous les appelants ; ne jamais supposer la forme d'une réponse ni
  modifier sans mesure d'impact. Si la forme réelle est **non observable**
  (serveur injoignable, accès refusé), le déclarer et rendre la main (escalade,
  cf. C-003) : ne jamais combler le trou par supposition.
- Pourquoi : `/v1/models` supposé lister tous les modèles ne renvoyait que le
  modèle chargé ; la capture utilisateur montrait déjà le symptôme (un seul modèle
  listé) et avait été balayée sans vérification.
- Application : jugement
- Statut : active

## C-002 — Sorties UI sans largeur forcée

- Date / Origine : 2026-12-13 — TICKET-03 (retour utilisateur sur `/model`).
- Règle : ne pas aligner des colonnes via padding à largeur fixe (`:<34`) : sur
  terminal étroit le contenu passe à la ligne. Statuts et labels en fin de ligne ;
  vérifier le rendu à largeur réduite (≤ 80 colonnes) avant de valider.
- Pourquoi : le statut `loaded` collé en colonne fixe passait à la ligne sur le
  terminal de l'utilisateur.
- Application : checklist
- Statut : active

## C-003 — Une requête, une action ; feu vert à périmètre déterminé (mode autonome sur consigne explicite)

- Date / Origine : 2026-12-13 — après une demande « explore les logs du serveur »,
  l'agent a implémenté TICKET-04 sans feu vert.
- Règle : l'agent agit dans le périmètre autorisé et **ne l'étend jamais par
  inférence**. Trois notions distinctes, à ne pas confondre :
  1. **Feu vert** — acquiescement clair portant sur une **proposition précise** ;
     son périmètre est exactement celui de la proposition consentie. Un impératif
     **orphelin** (« continue », « ok », « bien » sans proposition correspondante)
     n'est pas un feu vert : reconnaître, proposer en décrivant le périmètre,
     attendre. Si l'acquiescement **conditionne, nuance, ou ne couvre qu'une
     partie** de la proposition, le feu vert s'arrête là où l'accord explicite
     s'arrête.
  2. **Mode autonomie** — enchaîner seul les tickets d'un PRD sans point d'étape
     intermédiaire. Mode **distinct**, déclenché **uniquement** par une consigne
     explicite nommant le mode ou l'enchaînement (« travaille en autonomie »,
     « enchaîne les tickets et rapporte à la fin », « mode autonome activé ») ;
     il n'est **jamais inféré** d'un feu vert sur la tâche. Un acquiescement
     générique (« vas-y », « ok, c'est bon pour moi », « proposition acceptée »)
     ne le déclenche **pas** : il se rattache par priorité aux propositions et
     choix de l'agent ; à défaut de consigne claire, demander des précisions et
     attendre. **Dans le doute, ne pas enchaîner.** Une fois le mode autonomie
     accordé : dépendances respectées (ticket B après ticket A), gates au vert
     par ticket, commit si vert, `STATUS.md` à jour ; arrêt à la consommation du
     **dernier ticket**, rapport des modifications, remise de la main pour retour
     final (test IRL, lecture des docs).
  3. **Merge** — vers `main`, **toujours** l'accord explicite de l'utilisateur,
     quel que soit le mode, même PRD complet et tickets validés.
- Pourquoi : un ticket non sollicité brouille la revue et casse la garantie
  « un ticket = un commit = une action validée » ; étendre un périmètre par
  inférence (croire qu'un « vas-y » autorise plus que ce qui a été consenti)
  reproduit le même risque sous une autre forme. À l'inverse, le mode autonomie
  explicite évite de brider l'agent quand l'utilisateur le souhaite.
- Refinement : 2026-12-14 — PRD-007 : l'utilisateur explicite le mode autonome
  par tickets (stop + rapport en fin de PRD ; merge interdit sans accord
  explicite).
- Refinement : 2026-12-16 — PRD-014 : le feu vert porte un périmètre déterminé
  (jamais étendu par inférence) ; le mode autonomie exige une consigne explicite
  le nommant — un acquiescement générique ne le déclenche pas.
- Conditions d'arrêt du mode autonome : l'agent enchaîne tant que le travail
  reste dans le cadre pré-agré du PRD ; il **s'arrête et demande** si :
  (a) un changement de comportement devient nécessaire (même minime) ;
  (b) un test échoue pour une raison non mécanique, ou l'oracle doit changer
  au-delà d'une redirection mécanique de cible ;
  (c) le périmètre grossit hors PRD ;
  (d) un jugement hors des règles pré-agréées est requis (nouvelle arête entre
  modules, nouvelle couture publique, etc.).
  Pas de checkpoint mi-PRD fixe : l'escalade est **événementielle, pas
  comptable** — les diffs de commits et les notes de ticket constituent déjà
  la trace d'audit.
- Application : jugement
- Statut : active

## C-004 — Tâche ardue : analyse, plan validé, puis code

- Date / Origine : 2026-12-13 — TICKET-09 (Ctrl-C) : l'agent a codé d'abord,
  puis empilé quatre méthodologies de test successives et invalides au lieu
  d'analyser l'échec ; retour utilisateur : ce style convient aux fix simples,
  pas aux tâches ardues.
- Règle : face à un critère d'acceptation touchant une sémantique système non
  triviale (signaux, concurrence, streams, comportement serveur), enchaîner
  dans cet ordre : (1) reformuler problème + contraintes ; (2) collecter les
  faits (code, docs internes, docs web) ; (3) énumérer les options avec
  bénéfices/risques ; (4) proposer un plan détaillé et le faire valider
  **avant** d'écrire du code ; (5) concevoir la vérification dès le départ,
  validité de la méthodologie incluse. Après un échec de vérification :
  s'arrêter, analyser la cause, choisir — jamais empiler des essais succédanés.
- Pourquoi : sur T09, les jobs d'arrière-plan d'un shell non interactif
  héritent de `SIGINT = SIG_IGN` (que CPython conserve au démarrage) : toutes
  les tentatives de test étaient invalides par construction ; l'agent aurait
  dû analyser cette sémantique **avant** de tenter le moindre kill.
- Articulation avec le mode autonome (C-003) : en mode autonome, la validation
  du plan est portée par le PRD et les tickets validés (section « Plan
  d'attaque » du template de ticket) ; si un ticket ardu se présente sans plan
  validé en son sein, s'arrêter et demander (cf. conditions d'arrêt de C-003).
- Application : jugement
- Statut : active

## C-005 — Affichage des options REPL : gabarits existants

- Date / Origine : 2026-12-13 — TICKET-16 : `/think` seul inventait un format
  d'affichage propre (`  /think : affichage on · …`), étranger au gabarit des
  options existantes ; remarque utilisateur sur la cohérence visuelle/sémantique.
- Règle : toute commande REPL qui gère une option réutilise les gabarits en
  place : état/usage = ligne jaune `Usage : <cmd> … (actuel : …)` (cf. `/verbose`) ;
  confirmation = `[green]✓[/] <chose> activé(e)/désactivé(e)` ; aucun format
  libre inventé. Avant d'ajouter une option, inventorier comment les options
  existantes (`/verbose`, `/set`, `/model`) affichent état et confirmations.
- Pourquoi : la sortie de `/think` seul ne ressemblait à aucune autre option du
  REPL (ni couleur, ni structure) ; l'utilisateur a dû signaler l'incohérence.
- Note : 2026-12-14 — les formats cités sont un instantané daté ; la source de
  vérité est le code des options existantes, à inventorier avant tout ajout.
- Application : checklist (critère de revue des tickets touchant le REPL)
- Statut : active

## C-006 — Vision globale avant fix local

- Date / Origine : 2026-12-14 — observation utilisateur (sessions antérieures à
  PRD-007) : sur des tâches complexes ou mal cernées, l'agent produit une
  « fixette » — attention réduite à l'objectif littéral, empilement de
  modifications à l'arrache, perte de la vision globale ; un recadrage
  utilisateur (analyse, planification, mesures de risques) rétablit une
  résolution propre.
- Règle : sur toute tâche non triviale (complexe, mal cernée, ou transversale à
  plusieurs modules), avant d'écrire du code : (1) relire la section pertinente
  de `CONVENTIONS.md` et inventorier les patrons existants du module touché ;
  (2) consigner dans les notes du ticket le contexte global (pourquoi, périmètre
  réel, patrons et conventions applicables, risques) ; (3) préférer les gabarits
  existants aux inventions ; (4) si la modification déborde le périmètre déclaré
  du ticket, s'arrêter : reformuler le périmètre ou demander. Une « fixette » —
  changement minimal qui fait disparaître le symptôme en dégradant la cohérence
  du reste — est **interdite**.
- Déclencheurs d'arrêt et de recentrage (stop + analyse/plan, cf. C-004) :
  invention d'un format ou d'un patron sans inventaire préalable ; débordement de
  périmètre ; troisième occurrence d'une même classe de modification ; sentiment
  que « c'est un hack, on y reviendra » ; modification incohérente avec
  l'architecture ou les conventions malgré des tests verts. Ces déclencheurs
  sont repris en critères de revue des tickets non triviaux.
- Pourquoi : une failure d'attention ne se détecte pas de l'intérieur — la règle
  repose donc sur des déclencheurs mécaniques vérifiables et un forcing function
  écrit (notes du ticket), pas sur la seule vigilance ; l'interruption
  utilisateur ne marchait que parce qu'elle réinjectait le cadre **avant** le
  code.
- Application : checklist (déclencheurs) + jugement
- Statut : active

## C-007 — Connaissance (brain) vs décision (PRD)

- Date / Origine : 2026-12-15 — analyse Tavily (initiative « accès web de
  l'agent ») : l'agent a consigné les 8 arbitrages pré-PRD dans une note du
  brain ; remarque utilisateur : « le brain est notre base de connaissance,
  pas notre base décisionnelle ».
- Règle : `brain/` ne contient que de la **connaissance** (faits, concepts,
  analyses, leçons — savoir réutilisable en soi). Les **décisions** (choices,
  arbitrages, périmètre tranché) vivent dans le **PRD** de l'initiative
  concernée. Entre l'idéation et le lancement (pas encore de PRD), les
  décisions préales sont consignées, en résumé, dans l'entrée du
  `BACKLOG.md` ; **au lancement**, elles sont transcrites dans le PRD et la
  note brain est amincie (un renvoi vers le PRD subsiste). Ne jamais faire
  d'une note brain la base décisionnelle d'une initiative.
- Pourquoi : les décisions sont liées à un périmètre, à des tickets et à une
  version — elles périment avec l'initiative ; la connaissance, elle, doit
  survivre et se réutiliser. Les mélanger dégrade les deux : un wiki qui
  contient des décisions devient un journal de PRD illisible, un PRD qui
  délègue ses décisions au wiki devient introuvable.
- Application : jugement (+ checklist : à la rédaction d'un PRD, vérifier que
  ses décisions y vivent ; à l'ingest brain, vérifier qu'aucune décision
  d'initiative n'y est dépôtée)
- Statut : active

## C-008 — Classement des PRD par périmètre (`docs/prds/{core,katia,thering,process}/`)

- Date / Origine : 2026-12-15 — discussion « où stocker les PRD d'outillage/harness »
  (ex. futur skill relecteur de brain) ; QA du brain (fiches post-ingest).
  Adaptée au reboot AI Studio (2026-12-25, ETUDE-009 §5.5).
- Révision : 2026-12-25 — segmentation `docs/prds/{core,katia,thering,process}/`,
  suppression de `docs/process/`, études laissées à plat (décision utilisateur).
- Règle : tout PRD vit dans **`docs/prds/<périmètre>/PRD-NNN-<slug>/`**, avec
  `périmètre` ∈ `core` | `katia` | `thering` | `process` :
  - `core/` — socle partagé (`ai_studio.core`) et sujets **transverses /
    multi-apps** (doute ou plusieurs apps → `core/`) ;
  - `katia/` — évolutions spécifiques de KatIA ;
  - `thering/` — évolutions spécifiques de TheRing (runtime, harness, scénarios,
    **Console incluse**) ;
  - `process/` — **méthode et outillage transverse** (brain, skills, conventions,
    templates, hook, gate, `AGENTS.md`, `STATUS.md`, organisation du travail) —
    jamais du TheRing applicatif.
  **Un seul axe de classement : le périmètre** ; la **nature**
  (`feat`/`tech`/`docs`/`process`) est une métadonnée de l'en-tête du PRD, pas un
  dossier. Un PRD = un seul dossier (jamais dupliqué). **Numérotation globale
  partagée** : un seul compteur `PRD-NNN` sur les 4 sous-dossiers (prochain numéro
  = max global + 1 ; non réutilisable) — le dossier porte le périmètre, pas un
  préfixe. `docs/process/` n'existe plus. Les **études** (`docs/etudes/`) restent
  **à plat** avec leur compteur propre `ETUDE-NNN` : chaque étude définit son
  propre périmètre, potentiellement transverse et débouchant sur plusieurs PRD.
  Templates : `docs/prds/templates/PRD.md` et `TICKET.md` (les templates vivent
  là où ils sont consommés : `docs/prds/templates/`, `docs/etudes/templates/` —
  pas de `docs/templates/` générique). Les PRD historiques (legacy)
  restent dans le legacy (cf. `docs/LEGACY.md`).
- Pourquoi : mélanger PRD produit et PRD d'outillage brouille la lecture du
  produit ; à l'inverse, classer TheRing/Console en « process » (legacy)
  contredisait leur statut d'apps produit (ETUDE-009 §1.1). La segmentation par
  périmètre (miroir de `src/ai_studio/{core,katia,thering}` + `process`) donne
  une lecture par app sans perdre le transverse (`core/`), avec un arbre unique
  et une numérotation partagée = lisibilité sans collision ni rupture. Les études
  ne sont pas segmentées : leur périmètre propre peut être transverse et nourrir
  plusieurs PRD de dossiers différents.
- Application : checklist (à tout lancement d'initiative : choisir le périmètre →
  sous-dossier de `docs/prds/` ; vérifier que le numéro = max global + 1)
- Statut : active

## C-009 — Mise à jour de `STATUS.md` inconditionnelle à chaque jalon

- Date / Origine : 2026-12-15 — observation utilisateur récurrente : la mise à jour de
  `STATUS.md` (« point de reprise unique ») est souvent zappée alors qu'elle est
  inconditionnelle ; en séance, elle a encore dû être demandée explicitement, et la
  « Prochaine action » était périmée (direction filesystem actée mais « aucune décision
  tranchée » encore écrit).
- Règle : `STATUS.md` est mis à jour **avant de clore tout jalon** (ticket validé, PRD
  mergé, release coupée, décision codifiée, étude/étude close) — pas en suite
  optionnelle. Un jalon n'est pas « terminé » tant que `STATUS.md` est périmé. **Principe de
  minceur** : `STATUS.md` ne conserve que *ce qui vient d'être fait* (« État courant »)
  et *ce qui est prévu ensuite* (« Prochaine action » — qui peut valoir « RIEN » et
  renvoyer au vivier `BACKLOG.md`) ; l'historique (journal des décisions, suivi des PRD)
  vit dans `git log`, `CHANGELOG.md` et les dossiers PRD (cf. C-007). Généralise C-003
  (le mode autonome met déjà `STATUS.md` à jour) à **tous** les modes.
- Pourquoi : `STATUS.md` est le point de reprise unique ; un STATUS périmé égare la
  reprise (l'agent ou l'utilisateur repart d'un état faux). La règle existait (« Comment
  reprendre » §3) mais manquait du poids d'une convention — d'où le saut. Règle d'or :
  violée plus de deux fois → érigée en checklist (présente entrée) ; l'automatisation
  (rappel pré-commit) reste candidate si les oublis persistent.
- Application : checklist (à chaque jalon : vérifier que `STATUS.md` est à jour avant de
  clore) + jugement
- Statut : active

## C-010 — Glossaire : source unique du vocabulaire

- Date / Origine : 2026-12-17 — ETUDE-004 (discussion de design avec le
  demandeur) : frictions fréquentes dans les échanges faute de vocabulaire normé
  (ex. le « responder » d'ETUDE-003 était un faux nom pour le rôle de superviseur).
- Règle : le vocabulaire du projet vit dans `GLOSSARY.md` (racine) — **source unique
  du sens des mots**, normatif (terme canonique + définition + variantes à éviter),
  rangé par catégorie d'usage. **Tout terme forgé** dans un PRD, une étude ou une
  discussion de design y est **ajouté** (ou y est signalé s'il contredit une entrée
  existante). Ne pas y déposer de **règles** (→ `CONVENTIONS.md`) ni de
  **connaissance** (→ `brain/`) — respecter les frontières d'entrées.
- Pourquoi : un vocabulaire partagé clarifie les échanges et les tests ; sans
  normalisation, les synonymes glissent d'un sens à l'autre et brouillent la
  conception comme les runs.
- Application : jugement (à tout terme nouveau : consulter `GLOSSARY.md`, puis
  l'enrichir) ; en cas de doute sur un terme, le glossaire fait foi.
- Statut : active

## C-011 — Branche `feat/*` : réservée aux modifications importantes

- Date / Origine : 2026-12-23 — échange demandeur après le correctif UI
  `d1522a4` (select « test » de Piloter : portail, popup élargie, libellé
  homogène), commité directement sur `main`.
- Règle : une **broutille** validée en cours de session (petit correctif UI
  cosmétique ou libellé, sans impact fonctionnel ni core, sans PRD) se commit
  **directement sur `main`** — pas de branche dédiée. Une branche `feat/*` reste
  justifiée dès que la modification touche l'**UI de fond** (composant, flux,
  comportement) ou le **core**. En cas de doute sur la frontière, demander.
- Pourquoi : une branche + merge `--no-ff` pour une retouche de quelques lignes
  alourdit l'historique sans bénéfice ; la règle « toujours `feat/*` » était trop
  absolue.
- Application : jugement
- Statut : active

## C-012 — Références `PRD-NNN`/`ETUDE-NNN` non qualifiées dans le code : legacy

- Date / Origine : 2026-12-25 — introspection post-portage : 99 références
  legacy (`PRD-015`, `ETUDE-004`…) dans les docstrings de `src/`, alors que la
  numérotation AI Studio redémarrera à `PRD-001`.
- Règle : dans un commentaire ou docstring de code, une référence
  `PRD-NNN`/`ETUDE-NNN` **non qualifiée désigne le legacy** (cf.
  `docs/LEGACY.md`). Pour désigner une initiative AI Studio, la qualifier
  (« PRD-002 AI Studio ») ou citer le chemin `docs/prds/…`. Les références
  legacy existantes ne sont pas renommées (churn sans bénéfice ; valeur
  historique conservée).
- Pourquoi : la numérotation AI Studio réutilisera des numéros déjà employés
  dans le legacy ; sans règle d'interprétation, « PRD-015 » dans
  `thering/testfile.py` deviendra ambigu dès le prochain PRD-015.
- Application : jugement
- Statut : active
