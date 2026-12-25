# Fil en cours : capturer la nature de nos échanges (brouillon, à reprendre)

> Sujet **ouvert**, interrompu par l'urgence contexte (91 %). Discussion entre
> l'utilisateur et l'agent sur un mécanisme de capture/pérénisation des marqueurs
> de bonnes/mauvaises pratiques. **Rien n'est acté.** À reprendre après compact.

## Le constat de l'utilisateur

- On a des outils de collaboration, skills, procédures (CONVENTIONS, BACKLOG,
  STATUS, brain, docs/prds/process, PRD/tickets) et ça fonctionne bien.
- **Mais rien ne retient la nature de nos échanges** : quand l'agent fait du bon
  boulot, l'utilisateur le dit ; quand il se met à déconner, idem. Ces retours sont
  des **marqueurs de bonnes/mauvaises pratiques** qu'on analyse et pérennise
  *pendant la session*, mais qui **s'évaporent au reset de conversation**.
- Proposition : un **fichier structuré** consignant tout ça, peut-être **rempli
  automatiquement en fin de session** (un « hook » ou mécanisme offert par Pi Code).
- Question : pertinent ? surréaliste ? (nuance de l'utilisateur : ses retours sont
  parfois « plus ou moins justifiés… les humeurs humaines ».)

## L'analyse de l'agent (partiellement donnée, à compléter)

### Le vrai manque
- Le **signal brut de feedback** (louanges/corrections) + la **réflexion de fin de
  session** s'évaporent. `CONVENTIONS.md` (C-NNN) est la **destination de
  promotion** des leçons distillées ; le brain a un type `experience` (« leçon vécue
  en session »). Mais l'extraction est **manuelle/sélective** — la majorité du signal
  brut ne devient jamais C-NNN et disparaît.
- Il manque la **couche de capture + réflexion**, pas une nouvelle destination.

### Pertinent ou surréaliste ?
- **Pertinent : oui**, trou réel (signal brut + réflexion de fin de session
  inexistants en tant que tels).
- **Surréaliste : la version 100 % automatique** présente des risques :
  - **biais d'auto-évaluation** (l'agent juge sa propre performance = problème
    « joueur-entraîneur », déjà identifié pour le QA brain) ;
  - **bruit / bloat** (logger la « nature » de chaque échange = feu de paille ; sans
    curation le fichier devient illisible et ignoré — problème « mort du wiki » que
    le SCHEMA cite lui-même) ;
  - **les « humeurs humaines »** (l'utilisateur l'a dit) : capturer brute le feedback
    teinté d'humeur codifierait du bruit. Le **filtre** (marqueur réel et répétable
    vs one-shot/humeur) est du jugement, non automatable.
- **La version semi-automatique et curée est faisable et valuable** : capture bon
  marché + réflexion délibérée + promotion éparse vers C-NNN/brain.

### Principes de design (reco)
- **Capturez peu, curated délibérément, promenez parcimonieusement.** La valeur est
  dans la *curation* (signal → règle), pas dans le *logging*.
- Ne pas bâtir un gros système : le projet instrumente déjà beaucoup (risque de
  sur-ingénierie). Version légère : une **réflexion de fin de session** courte qui
  nourrit le `CONVENTIONS.md` existant.
- Le message « Non »/leçon de **cette session** est l'ancrage concret : la trop
  grande prudence de l'agent sur STATUS (« hors périmètre des modifs validées ») a
  été signalée ; la leçon (« STATUS fait partie du jalon, pas une suite optionnelle »)
  ne vit encore **que dans la conversation** — candidate à devenir un C-NNN.

## Mécanisme Pi Code (vérifié dans les docs — `docs/extensions.md`)

Pi expose des **hooks d'extension** utilisables :
- `turn_end` — « peut ajouter des entrées et demander une continuation ».
- `session_shutdown` — « déclenché avant la destruction du runtime de session » ;
  `event.reason` = `quit` | `reload` | `new` | `resume` | `fork` ; prévu pour
  « cleanup, save state ».
- `session_start`, `session_before_switch`, `session_before_fork`,
  `before_agent_start`, événements de messages (`message_start/update/end`).
- Cycle : turn_start → model request → tools → turn_end → (plus de tours ?) → agent_end ;
  startup : process → project_trust → session_start ; exit/reload/new/resume/fork →
  session_shutdown.

**Donc** : un hook (`session_shutdown` ou `turn_end`) **pourrait déclencher** une
réflexion de fin de session. Mais le hook sert au *cleanup* / à la *manipulation de
contexte* — il pourrait **amorcer** une réflexion, pas produire un déversement de
données automatique. La réflexion elle-même devrait rester **courte, curée, validée
par l'utilisateur** (pas un dump auto).

## À reprendre / trancher
- Formaliser une **réflexion de fin de session** (rituel ou déclenchée par hook) :
  « quelles bonnes/mauvaises pratiques sont apparues ? quoi péréniser ? » → alimente
  `CONVENTIONS.md` (C-NNN) / brain `experience`, le reste jeté.
- Décider : ritual manuel vs extension Pi (`session_shutdown`) vs les deux.
- Éviter le piège auto-évaluation (l'utilisateur valide la curation).
- **Premier candidat concret** : codifier la leçon STATUS-en-jalon en C-NNN.

## Marqueur capturé depuis la discussion (2026-12-15)

- **Reprise à froid validée en conditions réelles** : l'agent (contexte neuf)
a reconstitué l'état du projet via `STATUS.md` → `BACKLOG.md` → `git log`, sans
demande de clarification — test de robustesse déclenché par l'utilisateur, verdict
positif (« le workflow est bon »). Signal positif du workflow actuel ; candidat
C-NNN : « la reprise s'appuie sur le protocole STATUS/vivier, pas sur un
récapitulage ad hoc ». À reprendre comme matériau de la réflexion de fin de
session (premier exemple du signal brut à capturer).

- **Assertion de source conversationnelle = hypothèse à vérifier** (mise en
  garde utilisateur, 2026-12-15) : tout ce qui vient de `_pending/` (ou d'une
  discussion) est né d'une conversation ; ses assertions doivent être confirmées
  par des constats factuels avant transcription au PRD ou à la connaissance.
  Sources de vérité par nature de donnée : `STATUS.md` (état du projet),
  filesystem (existence), git (historique), documentation réelle (revendications
  externes), utilisateur (faits conversationnels). Exemples concrets de la même
  séance : l'affirmation « 10 notes violaient summary ≤ 120 » du fil relecteur
  ne se reproduit pas (mesuré 0/18 en caractères) ; le numéro « candidat PRD-012 »
  vérifié contre `STATUS.md` + filesystem (dossier absent). Candidat C-NNN :
  « vérifier avant de transcrire ».