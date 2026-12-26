# CONVENTIONS — AI Studio

> **Règles et leçons de code du projet — document normatif**, à lire avant toute
> modification de code (`AGENTS.md`).
>
> **Ce qui vit ailleurs** : procédures et cycle de vie des PRD/tickets/études
> (`docs/prds/README.md`, `docs/prds/templates/`, `docs/etudes/README.md`) ;
> legacy gelé (`docs/LEGACY.md`). Ce fichier ne porte que les règles transverses.
>
> **Modes d'application** :
> - `gate` : mécanisé (ruff / format / mypy / pytest) — la mémoire est inutile ;
> - `checklist` : critère de revue, vérifié au point indiqué par la règle ;
> - `jugement` : conscience de l'agent, appliquée selon le déclencheur de la règle.
>
> **Triage des décisions** (quand une règle ne tranche pas — doute, question) :
> - **bloquant** — la réponse change le périmètre, l'architecture, le comportement,
>   ou engage un choix coûteux/irréversible → poser une question fermée (options
>   + proposition de l'agent), s'arrêter, attendre (C-003) ;
> - **non bloquant** — un défaut raisonnable existe → avancer avec ce défaut
>   **documenté et surfacé** (veto-able), sans bloquer ;
> - **arbitrage** — choix réversible et peu coûteux → trancher et le signaler.
>
> **Règle d'or** : une règle violée deux fois devient candidate à l'automatisation
> (`gate`) ou à la checklist.
>
> **Provenance** : C-001 à C-011 reprises du legacy PolyStrata gelé (tag
> `legacy-final`, `docs/LEGACY.md`) et adaptées ; C-012 et C-013 sont propres à
> AI Studio. Dans le code, une référence `PRD-NNN`/`ETUDE-NNN` non qualifiée
> désigne le legacy (C-012).

**Format d'une entrée** : `Application`, `Déclencheur`, `Règle` (impérative et
bornée), `Bornes` (quand elle ne s'applique pas / quoi faire à la place),
`Vérification` (comment on constate qu'elle est respectée), `Origine` (date +
ticket/commit). Le « pourquoi » tient en une ligne, seulement s'il éclaire le
jugement ; l'historique des refinements vit dans git.

## C-001 — Vérifier la forme réelle avant de décider

- Application : jugement
- Déclencheur : toute décision touchant une API, un appelant partagé ou une forme
  de données.
- Règle : vérifier la forme réelle (réponse serveur observée, code amont, capture
  utilisateur) et inventorier tous les appelants avant de décider ou de modifier.
  Forme réelle non observable (serveur injoignable, accès refusé) : le déclarer et
  rendre la main (escalade, C-003) ; ne jamais combler le trou par supposition.
- Bornes : un fait déjà établi par le dépôt ou relu à la source n'exige pas de
  nouvelle mesure ; en cas de doute sur l'observabilité, déclarer.
- Vérification : les notes du ticket/PRD citent la forme observée et l'inventaire
  des appelants.
- Origine : 2026-12-13 — TICKET-03 (bug d'endpoint `/model`).

## C-002 — Sorties UI sans largeur forcée

- Application : checklist (revue de toute sortie UI/CLI)
- Déclencheur : toute sortie UI ou terminal avec colonnes ou alignements.
- Règle : ne pas aligner des colonnes par padding à largeur fixe (`:<34`) ; placer
  statuts et labels en fin de ligne ; vérifier le rendu à largeur réduite
  (≤ 80 colonnes) avant validation.
- Bornes : les gabarits ou tableaux existants qui gèrent déjà la largeur (CSS
  `flex-wrap`, `<table>`) ne sont pas concernés.
- Vérification : rendu contrôlé à ≤ 80 colonnes.
- Origine : 2026-12-13 — TICKET-03 (retour utilisateur).

## C-003 — Une requête, une action ; feu vert à périmètre déterminé (mode autonome sur consigne explicite)

- Application : jugement
- Déclencheur : toute demande d'action ou d'extension de périmètre.
- Règle : l'agent agit dans le périmètre autorisé et ne l'étend jamais par
  inférence. Trois notions distinctes :
  1. **Feu vert** — acquiescement clair portant sur une **proposition précise** ;
     son périmètre est exactement celui de la proposition consentie. Un impératif
     orphelin (« continue », « ok », « bien » sans proposition) n'est pas un feu
     vert : reconnaître, proposer en décrivant le périmètre, attendre. Si
     l'acquiescement conditionne, nuance ou ne couvre qu'une partie de la
     proposition, le feu vert s'arrête là où l'accord explicite s'arrête.
  2. **Mode autonomie** — enchaîner seul les tickets d'un PRD sans point d'étape
     intermédiaire ; déclenché **uniquement** par une consigne explicite nommant
     le mode ou l'enchaînement (« travaille en autonomie », « enchaîne les
     tickets et rapporte à la fin », « mode autonome activé ») ; jamais inféré
     d'un feu vert ni d'un acquiescement générique (« vas-y », « ok »). Dans le
     doute, ne pas enchaîner. Une fois accordé : dépendances respectées, gates
     au vert par ticket, commit si vert, `STATUS.md` à jour ; arrêt à la
     consommation du dernier ticket, rapport, remise de la main.
  3. **Merge** — vers `main`, **toujours** l'accord explicite de l'utilisateur,
     quel que soit le mode, même PRD complet et tickets validés.
- Arrêt du mode autonome (escalade événementielle, pas comptable) : l'agent
  s'arrête et demande si (a) un changement de comportement, même minime, devient
  nécessaire ; (b) un test échoue pour une raison non mécanique ou l'oracle doit
  changer au-delà d'une redirection mécanique ; (c) le périmètre grossit hors
  PRD ; (d) un jugement hors des règles pré-agréées est requis (nouvelle arête
  entre modules, nouvelle couture publique, etc.).
- Bornes : les diffs de commits et les notes de ticket constituent la trace
  d'audit ; pas de checkpoint mi-PRD fixe (un ticket = un commit = une action
  validée).
- Vérification : relecture des demandes vs actions entreprises.
- Origine : 2026-12-13 — legacy (PRD-007/PRD-014) ; refinements 2026-12-14 et
  2026-12-16.

## C-004 — Tâche ardue : analyse, plan validé, puis code

- Application : jugement (checklist pour les tâches non triviales, C-006)
- Déclencheur : critère d'acceptation touchant une sémantique système non triviale
  (signaux, concurrence, streams, comportement serveur) ou tâche non triviale.
- Règle : enchaîner (1) reformuler problème + contraintes ; (2) collecter les
  faits (code, docs internes, docs web) ; (3) énumérer les options avec
  bénéfices/risques ; (4) proposer un plan détaillé et le faire valider **avant**
  d'écrire du code ; (5) concevoir la vérification dès le départ, validité de la
  méthodologie incluse. Après un échec de vérification : s'arrêter, analyser la
  cause, choisir — jamais empiler des essais succédanés.
- Bornes / mode autonome : la validation du plan est portée par le PRD et les
  tickets validés (section « Plan d'attaque » du ticket) ; si un ticket ardu se
  présente sans plan validé en son sein, s'arrêter et demander.
- Vérification : plan consigné avant le code (notes du ticket/PRD).
- Origine : 2026-12-13 — TICKET-09 (Ctrl-C).

## C-005 — Affichage des options REPL : gabarits existants

- Application : checklist (critère de revue des tickets touchant le REPL)
- Déclencheur : toute commande REPL qui gère une option (état, usage,
  confirmation).
- Règle : réutiliser les gabarits en place — état/usage = ligne jaune
  `Usage : <cmd> … (actuel : …)` (cf. `/verbose`) ; confirmation =
  `[green]✓[/] <chose> activé(e)/désactivé(e)` ; aucun format libre inventé.
  Inventorier d'abord comment les options existantes (`/verbose`, `/set`,
  `/model`) affichent état et confirmations.
- Bornes : la source de vérité est le code des options existantes (instantané
  daté) ; si aucun gabarit ne couvre le cas, proposer (triage, en-tête).
- Vérification : revue du ticket.
- Origine : 2026-12-13 — TICKET-16 (`/think`).

## C-006 — Vision globale avant fix local

- Application : checklist (déclencheurs) + jugement
- Déclencheur : tâche non triviale (complexe, mal cernée, transverse à plusieurs
  modules).
- Règle : avant d'écrire du code — (1) relire la section pertinente de
  `CONVENTIONS.md` et inventorier les patrons existants du module ; (2)
  consigner dans les notes du ticket le contexte global (pourquoi, périmètre
  réel, patrons et conventions applicables, risques) ; (3) préférer les gabarits
  existants aux inventions ; (4) si la modification déborde le périmètre déclaré,
  s'arrêter : reformuler ou demander. Une « fixette » — changement minimal qui
  fait disparaître le symptôme en dégradant la cohérence — est **interdite**.
- Déclencheurs d'arrêt / recentrage (stop + analyse/plan, C-004) : invention d'un
  format ou d'un patron sans inventaire préalable ; débordement de périmètre ;
  troisième occurrence d'une même classe de modification ; sentiment que « c'est
  un hack, on y reviendra » ; incohérence avec l'architecture ou les conventions
  malgré des tests verts.
- Bornes : correctif trivial et local (C-011) → proportionner l'effort.
- Vérification : déclencheurs et contexte consignés dans les notes du ticket.
- Origine : 2026-12-14 — sessions PRD-007.

## C-007 — Connaissance (brain) vs décision (PRD)

- Application : jugement (+ checklist : rédaction d'un PRD, ingestion brain)
- Déclencheur : écriture dans `brain/` ou rédaction/mise à jour d'un PRD.
- Règle : `brain/` ne contient que de la **connaissance** (faits, concepts,
  analyses, leçons réutilisables). Les **décisions** (choix, arbitrages,
  périmètre tranché) vivent dans le **PRD** de l'initiative. Entre idéation et
  lancement, les décisions préales sont résumées dans l'entrée du `BACKLOG.md` ;
  au lancement, elles sont transcrites dans le PRD et la note brain amincie (un
  renvoi vers le PRD subsiste). Ne jamais faire du brain une base décisionnelle.
- Bornes : une connaissance réutilisable reste au brain même si elle a éclairé
  une décision.
- Vérification : au lancement d'un PRD, vérifier que ses décisions y vivent ; à
  l'ingestion, qu'aucune décision d'initiative n'est déposée au brain.
- Origine : 2026-12-15 — analyse Tavily.

## C-008 — Classement des PRD par périmètre (`docs/prds/{core,katia,thering,process}/`)

- Application : checklist (à tout lancement d'initiative)
- Déclencheur : lancement ou classement d'un PRD ou d'une étude.
- Règle : tout PRD vit dans `docs/prds/<périmètre>/PRD-NNN-<slug>/`, avec
  `périmètre` ∈ `core` (socle partagé, transverse/multi-apps ; doute → `core/`),
  `katia` (spécifique KatIA), `thering` (spécifique TheRing, **Console incluse**),
  `process` (méthode et outillage transverse — jamais du TheRing applicatif). Un
  seul axe de classement : le périmètre ; la **nature** (`feat`/`tech`/`docs`/
  `process`) est une métadonnée de l'en-tête. Un PRD = un seul dossier (jamais
  dupliqué). **Numérotation globale partagée `PRD-NNN`** sur les 4 sous-dossiers
  (prochain numéro = max global + 1, jamais réutilisé) ; le dossier porte le
  périmètre, pas un préfixe de numéro. `docs/process/` n'existe plus. Les
  **études** vivent **à plat** dans `docs/etudes/` avec leur compteur propre
  `ETUDE-NNN` (une étude peut être transverse et nourrir plusieurs PRD). Les
  templates vivent là où ils sont consommés : `docs/prds/templates/`,
  `docs/etudes/templates/` (pas de `docs/templates/` générique). Les PRD
  historiques restent dans le legacy (`docs/LEGACY.md`).
- Bornes : les études ne sont pas segmentées par périmètre.
- Vérification : chemin et numéro conformes à la création de l'initiative.
- Origine : 2026-12-15 — QA brain ; révision 2026-12-25 (segmentation par
  périmètre).

## C-009 — Mise à jour de `STATUS.md` inconditionnelle à chaque jalon

- Application : checklist + jugement
- Déclencheur : avant de clore tout jalon (ticket validé, PRD mergé, release
  coupée, décision codifiée, étude close).
- Règle : mettre `STATUS.md` à jour **avant** de clore ; un jalon n'est pas
  terminé tant que `STATUS.md` est périmé. **Principe de minceur** : `STATUS.md`
  ne conserve que ce qui vient d'être fait (« État courant ») et ce qui est prévu
  ensuite (« Prochaine action », qui peut valoir « RIEN » et renvoyer au vivier
  `BACKLOG.md`) ; l'historique vit dans `git log`, `CHANGELOG.md` et les dossiers
  PRD (C-007). **Mettre à jour = remplacer/synthétiser, jamais empiler** : un PRD
  clos, le détail d'un ticket ou une suite de commits ne se recopie pas dans
  `STATUS.md` ; seuls le dernier jalon marquant et l'état courant y figurent.
- Bornes : un jalon sans changement d'état (ex. simple relecture) n'exige pas de
  mise à jour.
- Vérification : test `tests/test_garde_fous.py::test_status_minceur` (≤ 80 lignes)
  + relecture du diff `STATUS.md` avant le commit de clôture.
- Origine : 2026-12-15 — oubli récurrent constaté en séance ; refinement
  2026-12-26 — gonflement récurrent constaté (190 lignes, historique recopié).

## C-010 — Glossaire : source unique du vocabulaire

- Application : jugement
- Déclencheur : tout terme forgé (PRD, étude, discussion) ou doute sur un terme.
- Règle : le vocabulaire du projet vit dans `GLOSSARY.md` (terme canonique +
  définition + variantes à éviter, rangé par catégorie) ; c'est la source unique
  du sens des mots. Tout terme forgé y est **ajouté** (ou signalé s'il contredit
  une entrée existante). Ne pas y déposer de **règles** (`CONVENTIONS.md`) ni de
  **connaissance** (`brain/`).
- Bornes : en cas de doute sur un terme, le glossaire fait foi.
- Vérification : revue du PRD/étude (terme nouveau → entrée glossaire).
- Origine : 2026-12-17 — ETUDE-004 legacy (discussion design « responder »).

## C-011 — Branche `feat/*` : réservée aux modifications importantes

- Application : jugement
- Déclencheur : choix de la branche avant une modification.
- Règle : une **broutille** validée en cours de session (petit correctif UI
  cosmétique ou libellé, sans impact fonctionnel ni core, sans PRD) se commit
  **directement sur `main`**. Une branche `feat/*` est justifiée dès que la
  modification touche l'**UI de fond** (composant, flux, comportement) ou le
  **core**.
- Bornes : en cas de doute sur la frontière, demander (triage, en-tête).
- Vérification : revue du commit/branche.
- Origine : 2026-12-23 — correctif UI `d1522a4`.

## C-012 — Références `PRD-NNN`/`ETUDE-NNN` non qualifiées dans le code : legacy

- Application : jugement
- Déclencheur : commentaire ou docstring de code contenant `PRD-NNN`/`ETUDE-NNN`.
- Règle : une référence **non qualifiée** désigne le legacy (`docs/LEGACY.md`).
  Pour désigner une initiative AI Studio, la qualifier (« PRD-002 AI Studio ») ou
  citer le chemin `docs/prds/…`. Les références legacy existantes ne sont pas
  renommées (valeur historique conservée).
- Bornes : les documents (PRD, études, `STATUS.md`) ne sont pas concernés : ils
  parlent d'AI Studio par défaut.
- Vérification : revue de code.
- Origine : 2026-12-25 — introspection post-portage (99 références legacy).

## C-013 — Un PRD brouillon ne porte pas de tickets

- Application : gate + checklist
- Déclencheur : création ou modification d'un PRD (`PRD.md`) ou de ses tickets.
- Règle : rédiger le PRD à l'état `brouillon` (analyse, besoins, questions et
  décisions consignées au §5 — procédure `docs/prds/README.md`) et le faire
  valider par le demandeur (état `validé`) **avant** de créer le moindre ticket.
  « Créer un PRD » n'est pas un feu vert pour rédiger les tickets (C-003). Les
  tickets vivent sous `tickets/` uniquement pour un PRD `validé`, `en cours` ou
  `terminé` ; aucun dossier `tickets/` (ni ticket) sous un PRD `brouillon`.
- Bornes : un PRD déjà validé peut voir ses tickets révisés ou complétés dans le
  cadre de son périmètre.
- Vérification : gate mécanique — test pytest refusant des tickets sous un PRD
  dont l'état est `brouillon` (`tests/test_garde_fous.py`).
- Origine : 2026-12-25 — retour demandeur sur le lancement PRD-002 (tickets
  rédigés avant analyse/questions/validation).
