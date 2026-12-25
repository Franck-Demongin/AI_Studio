# BACKLOG — Initiatives anonymes

> Vivier d'initiatives qui pourraient devenir un PRD **ou une étude**. **La
> numérotation `PRD-NNN` est attribuée au lancement, jamais à l'idéation**
> (politique validée dans le legacy, PRD-006).
>
> Distinction des deux backlogs du projet :
> - `BACKLOG.md` (ce fichier) — initiatives anonymes en attente d'un PRD **ou d'une étude** ;
> - `PRD §4 Backlog` (dans chaque PRD) — propositions écartées dans le cadre de
>   cette initiative, à réévaluer après usage.
>
> `STATUS.md` reste le point de reprise unique ; ce fichier n'est pas un état.
> **Provenance** : entrées transportées du vivier legacy (gelé, `docs/LEGACY.md`)
> lors du reboot (ETUDE-009 §5.5, 2026-12-25) — références legacy retirées ou
> actualisées.

## Format d'une entrée

```markdown
### <Titre> — <nature> — <date d'ajout>

2 à 3 lignes : quoi, pourquoi, contexte (décisions déjà tranchées, dépendances).
```

Natures : `feat` (fonctionnalité) | `process` (méthode, outillage transverse) |
`tech` (dette technique, refactor) | `docs` (documentation).

**Suite possible** (à évaluer avec le demandeur à la saisie) : un **PRD** direct
(cas courant : dev de l'app), ou une **étude** préalable (`docs/etudes/`, cf.
`docs/etudes/README.md`) si l'idée est trop vaste ou complexe pour être
implémentée telle quelle. Noter la suite suggérée au corps de l'entrée.

## Procédure de lancement

> Procédure pour un **PRD**. Le lancement d'une **étude** suit
> `docs/etudes/README.md` (compteur `ETUDE-NNN` propre, distinct du `PRD-NNN`).

1. **Cadrage préalable** : analyse, besoins, questions/décisions avec le
   demandeur (cf. `docs/prds/README.md` et le triage en en-tête de
   `CONVENTIONS.md`) — une demande vague ou exploratoire peut passer par une
   **étude** (`docs/etudes/README.md`).
2. Vérifier le prochain `PRD-NNN` libre : max des dossiers des **4 sous-dossiers**
   `core/`, `katia/`, `thering/`, `process/` de `docs/prds/` + 1 (les numéros ne
   se réutilisent pas — numérotation globale partagée, cf. C-008).
3. Choisir le **périmètre** (C-008, `docs/prds/README.md`) et créer le dossier
   depuis `docs/prds/templates/PRD.md`, **état `brouillon`, sans `tickets/`**
   (C-013) : `docs/prds/core|katia|thering|process/PRD-NNN-<slug>/` — `core/`
   pour le socle partagé et le transverse/multi-apps (doute → `core/`), `katia/`
   et `thering/` (Console incluse) pour les apps, `process/` pour la méthode et
   l'outillage transverse (y compris skills, `AGENTS.md`, `STATUS.md`). La nature
   (`feat`/`tech`/`docs`/`process`) reste une métadonnée du PRD, pas un dossier.
   Retirer l'entrée de ce fichier et mettre `STATUS.md` à jour (C-009).
4. Après **validation du PRD** par le demandeur (état `validé`, C-003), créer les
   tickets `tickets/TICKET-NN-<slug>.md` depuis `docs/prds/templates/TICKET.md`
   (C-013).

## Entrées

### Réorganisation de l'UI Console — tab Test point d'entrée, sidebar allégée — feat — 2026-12-25

**PRIORITAIRE** (demande explicite du demandeur). Refonte de parcours/UI sans
changement de fond : revue de la sidebar et redéfinition du tab **Test** comme
point d'entrée du site.

- **Tab Test = point d'entrée** : au lancement de l'app, affichage par défaut du
  tab Test, vide, avec un **Hero** qui résume en 2–3 phrases l'objectif de
  TheRing, le sélecteur de test, les réglages (ceux de « Piloter » : réveil,
  dry-run, durée dry-run…) et un bouton d'action « **Lancer** ».
- **Sidebar** : la carte « Piloter » devient superflue → la **mettre en
  commentaire (sans la retirer du code)** le temps des tests ; revoir la
  sidebar en conséquence.
- **Après lancement** : affichage du détail du test comme actuellement ; les
  options de sélection du test passent sur une ligne placée entre le titre du
  test courant et le contenu du test : sélecteur de tests + **bouton option**
  ouvrant une pop-up avec les options « réveil », « dry-run » et « durée
  dry-run » (si dry-run actif).
- **Run en cours** : les champs de sélection et de réglage d'un test sont
  inactifs.
- **Onglets** : les options à droite des tabs sont retirées et remplacées par un
  bouton/badge avec **switch Lancer/Arrêter**.
- **Ligne d'infos commune** (tabs Console, Scène, Timeline, Forum) : titre du
  test, badge d'état (en cours/terminé), badge de mode (live/dry-run), badge de
  verdict (quand terminé) avec la cause. En **Console**, cette ligne s'enrichit
  du paragraphe sur l'objectif du test en cours (comme actuellement), **sans
  tooltip superflu sur le titre ou la description**.
- **Exclus** : changements de fond/API, refonte du design system global.
**Suite suggérée** : PRD `thering` (Console) court + vérification visuelle
`console-ui-check` ; branche `feat/*`.

### UI Web de KatIA (étage 2) — feat — 2026-12-13

Interface web du chatbot KatIA (étage 2 du périmètre produit). Réutilisera les
couches client / streaming / sessions du `core` sans le CLI. Prévue par la
structure cible (`ai_studio/katia/web/`, réservé au reboot, non implémenté).

### Capture/pérénisation des marqueurs de pratiques de session — process — 2026-12-15

Rien ne retient aujourd'hui la « nature de nos échanges » (louanges/corrections =
marqueurs de bonnes/mauvaises pratiques) : le signal brut et la réflexion de fin
de session s'évaporent au reset. Piste : réflexion de fin de session **courte et
curée** (capturez peu, curation délibérée, promotion éparse vers `CONVENTIONS.md`
C-NNN / brain `experience`) ; éviter l'auto-évaluation (« joueur-entraîneur ») et
le bruit. Déclenchement possible via un hook Pi (`session_shutdown`/`turn_end`).
**Marqueur capturé (2026-12-15)** : test de robustesse de la reprise à froid —
l'agent, contexte neuf, a reconstitué l'état du projet (`STATUS.md` →
`BACKLOG.md` → `git log`) sans demande de clarification ; le workflow « STATUS
mince + C-009 + vivier tracé » est validé comme bonne pratique (candidat C-NNN).
**Marqueur capturé (2026-12-16)** — inférence de périmètre en mode autonomie :
sur PRD-014 legacy, l'agent a enchaîné les tickets en « autonomie totale »
auto-déclarée, sur la foi d'un « vas-y » — d'où C-003 révisée (le feu vert porte
un périmètre déterminé ; le mode autonomie exige une consigne explicite le
nommant). Marqueur de **correction** (règle ambiguë → règle explicite),
pérennisé dans C-003.
**Détail** : `_pending/capture-feedback-session.md` (brouillon, fil ouvert, à
transcrire au PRD au lancement).

### Périmètre des actions d'écriture (mkdir / suppression / renommage) — feat — 2026-12-16

Les tools d'écriture (PRD-013 legacy) créent/modifient mais ne suppriment ni ne
renomment, et il n'y a pas de `mkdir` dédié (un dossier vide n'est pas persistant
— création des parents implicite). Débat de conception : ajouter `mkdir` ?
`delete_file`/`rmdir` avec le workflow HITL (hash + diff inversé) ? clarifier le
périmètre (créer/modifier/supprimer/renommer). **Priorité basse** — débat de
périmètre, pas un bug. Contexte : test IRL sandbox 2026-12-16.

### Mode dry-run pour write_file — feat — 2026-12-16

Exposer un mode « dry-run » : montrer le diff **sans** demander la validation, pour
l'inspection avant engagement et les tests de bornes. À trancher : comment l'exposer
(toggle, argument du tool, commande REPL ?). Contexte : test IRL sandbox 2026-12-16.

### Journalisation des refus sandbox — feat — 2026-12-16

Logger côté équipe les refus (chemin, motif) pour l'audit, la revue sécurité
(détection de sondes/évasions) et le debug ; pourrait alimenter le vivier
automatiquement. À trancher : format, destination, rétention. Contexte : test IRL
sandbox 2026-12-16.

### Outils shell (sandbox + HITL commandes) — feat — 2026-12-16

Prolongement naturel des tools filesystem. **Enjeu central** : un shell contourne la
police de chemins des tools (il passe par le système, pas par `safe_resolve`) — il
faut un sandboxing au niveau OS + un HITL sur les commandes (quelles auto-autorisées,
lesquelles confirmées). Sondes à prévoir : redirections, variables d'environnement
piégées, shells imbriqués, chemins exotiques. Mérite son propre PRD. Contexte : test
IRL sandbox 2026-12-16.

### Rituel « ping-pong » QA (scénarios IRL du chatbot + auto-observation) — process — 2026-12-16

QA itératif : l'utilisateur conçoit des **scénarios à intention** (risque ciblé :
traversée, évasion par symlink, refus HITL, limites de bornes…), le **chatbot les
exécute en sandbox et consigne ses observations**, puis on **filtre/vérifie** ces
retours — entrée de travail, **pas source de vérité** — et on les **fructifie**
(fix / entrée BACKLOG / test). Rôles : utilisateur designer/juge, chatbot
exécutant/observateur, agent relecteur/correcteur. **Validé en fait 2026-12-16** :
l'exécution IRL du chatbot a repéré la fuite de chemin (revue statique manquée →
fix) + 4 initiatives au vivier. **Stade balbutiant** — réitérer/capturer avant
formalisation (`CONVENTIONS.md` C-NNN ou `docs/prds/process/`) ; le retour du chatbot
suit les mêmes règles que nos procédures : confronter les hypothèses au concret.

### Boucle d'agent autonome — orchestrateur multi-agents ? — feat — 2026-12-16

Question produit née du PoC forum (hors périmètre produit tant qu'un PRD ne la
promeut pas) : AI Studio / TheRing devrait-il porter une boucle d'agent autonome
/ de l'orchestration multi-agents ? Le PoC apporte la base fonctionnelle (boucle
d'agent, forum JSONL append-only, budget dur, sandbox par agent), désormais
absorbée dans TheRing (`thering/runtime/`). **Suite suggérée** : PRD après étude
préalable (agents réellement autonomes : réveil/persistance, conscience des
ressources, épuisement = mort — cf. ETUDE-003 legacy).

### Optimisation des runs multi-agents parallèles (performance locale) — process — 2026-12-24

Constat IRL (TEST-014, 10 agents, 2026-12-24, legacy) : le run local `polystrata`
reste très lent (~9–10 min, 394–584 k tokens) même avec `parallel`/`max_concurrent`
réglés (4/3), alors qu'Ollama cloud et OpenCode Go terminent en 2–4 min. Les
premiers logs montrent un coût dominé par le **prefill** (93 % de tokens de
prompt, contexte non borné `max_history = 0`), des latences files d'attente
incluses et une observabilité insuffisante (pas de séparation attente/service ni
de métriques serveur). Notes de débroussaillage et hypothèses :
`_pending/agents-paralleles-performance.md`.
**Suite suggérée** : étude (mesure contrôlée à froid, instrumentation, leviers
harness/contexte/serveur) puis PRD.

### Console — Scène 2D : états/badges et robustesse au zoom/résolution — feat — 2026-12-24

Retours IRL (2026-12-24, legacy) sur l'onglet Scène de la Console : état
« actif/inactif » des cartes agent mis à jour de façon étrange, badges d'état pas
toujours synchronisés, et défauts d'affichage selon le zoom/résolution du
navigateur (testé à 166 % par défaut, 133 % et 100 %). L'onglet Console semble
cohérent (à vérifier plus en détail).
**Suite suggérée** : PRD court de finitions UI, avec tests de rendu aux
résolutions/zooms concernés.

### Renommage des skills existants en anglais explicite (`documentaliste`, `relecteur`) — process — 2026-12-25

Convention actée au cadrage PRD-003 (2026-12-25) : les futurs skills portent un
nom anglais explicite en kebab-case (ex. `console-ui-check`), la description
restant en français. Les deux skills existants gardent leurs noms français
hérités (`documentaliste`, `relecteur`), jugés peu explicites hors contexte.
À traiter : renommer les dossiers et le frontmatter `name`, et toutes les
références (`AGENTS.md`, `brain/`, `docs/`, hooks/gates éventuels, invocations
`/skill:...`), sans casser le brain ni les conventions.
**Suite suggérée** : PRD `process` court (ou ticket de housekeeping dédié), hors
PRD-003.
