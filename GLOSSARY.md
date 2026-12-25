# GLOSSARY — Vocabulaire du projet AI Studio

> **Source unique du vocabulaire.** Ce fichier normatif définit *le sens des mots*
> du projet, rangés par catégorie d'usage. Objectif : supprimer les frictions de
> communication causées par un vocabulaire non normalisé (synonymes flous, termes
> qui glissent d'un sens à l'autre).
>
> **Frontières (ne pas confondre)** :
> - `GLOSSARY.md` (ici) — **le sens des mots** ;
> - `CONVENTIONS.md` — **les règles de code et de process** (C-NNN) ;
> - `brain/` — **la connaissance ingérée** (faits, concepts, leçons) ;
> - PRD / études — **les décisions** d'une initiative (C-007).
>
> **Nature normative** : pour chaque terme, on donne le terme canonique, sa
> définition, et les **variantes à éviter**. En cas de doute, ce fichier fait foi.
>
> **Maintenance (cf. C-010)** : document **vivant** — tout terme forgé dans un PRD,
> une étude ou une discussion de design doit y être ajouté (ou y être signalé s'il
> contredit une entrée). Ne pas y déposer de règles (→ `CONVENTIONS.md`) ni de
> connaissances (→ `brain/`).
>
> Dernière mise à jour : 2026-12-25 (reboot AI Studio — ETUDE-009 legacy ;
> vocabulaire repris et adapté du legacy `legacy-final`).

---

## 1. Identité, socle et apps produit

**AI Studio** — Le **projet** (workspace `~/Dev/python/AI_Studio`, distribution
`ai-studio`, paquet `ai_studio`) : un socle commun (`core`) et **deux apps
produit** — **KatIA** (chatbot) et **TheRing** (harness, dont la Console est
l'UI). Point d'entrée unique : `ai-studio` (dispatcher `ai-studio katia`,
`ai-studio thering`).
- À éviter : « PolyStrata » pour désigner ce projet (PolyStrata = le moteur
  amont) ; « socle » comme nom (nom de travail de l'étude, remplacé).

**KatIA** — App **produit** de conversation : chatbot (CLI aujourd'hui, webapp
étage 2 demain). Paquet `ai_studio.katia`, entrée `ai-studio katia`. Contraction
de *katua* (« le chat » en basque) et d'IA.
- À éviter : « chatbot PolyStrata », « la console » (la Console est celle de
  TheRing).

**TheRing** — App **produit** de test multi-agents : le harness (CLI, dashboard
terminal, et sa **Console web**). Paquet `ai_studio.thering`, entrée
`ai-studio thering`. Remplace le « harness » legacy, qui n'est plus « hors
produit ».
- À éviter : « harness » seul pour désigner tout le projet ; « process ».

**Console (web)** — **UI de l'app TheRing** : application web locale de pilotage
et d'observation des runs (`ai_studio.thering.console` : FastAPI + React/Vite,
lancée par `ai-studio thering console`). Elle liste scénarios et runs, suit un run
en live (SSE), rejoue un run, lance/arrête un run borné (un seul à la fois) et
visualise les agents (onglets Console / Scène 2D / Timeline / Forum, sélecteur
provider/modèle du header). L'exécution reste portée par le CLI TheRing lancé en
sous-processus. Ce n'est **pas** une 3e app ni du `process`.
- À éviter : « console » seul (ambigu avec le terminal/REPL ou la console
  Python) ; « console du harness » (le harness s'appelle TheRing) ; « interface
  web du chatbot » (l'UI web de KatIA — étage 2 — n'existe pas encore).

**Core** — Socle commun partagé (`ai_studio.core/`) : contrats de transport,
client, providers/adaptateurs, tools, filesystem, images, sessions, settings,
tavily, confirmation, cycle de vie serveur. **N'importe ni KatIA ni TheRing**
(règles : `docs/ARCHITECTURE.md`, `tests/test_architecture.py`).

**Process** — La **méthode et l'outillage transverse** : brain, skills,
conventions, templates, hook, gate, skills, organisation du travail
(`docs/prds/process/`). Ne désigne plus le harness
ni la Console (qui sont des apps produit, cf. C-008).
- À éviter : « process » pour TheRing/la Console (legacy).

**Moteur d'inférence PolyStrata** — Le **produit amont** (`~/Dev/PolyStrata`,
dépôt distinct) : serveur d'inférence API compatible OpenAI. Le provider
`kind = "polystrata"` et `PolystrataAdapter` désignent ce moteur — **nom
inchangé**.

**Legacy** — L'ancien dépôt `~/Dev/python/PolyStrata`, **gelé** au tag
`legacy-final` (2026-12-25) : oracle intact (code + tests), consultable en
lecture seule (`docs/LEGACY.md`). Ne reçoit plus aucune modification.
- À éviter : « ancien projet » sans lien avec `docs/LEGACY.md`.

---

## 2. TheRing (harness — banc d'expérience multi-agents)

Vocabulaire du **banc d'expérience multi-agents** de l'app TheRing. C'est la zone
de friction la plus forte : les rôles y sont normés.

**Test (fichier de test)** — Fichier structuré **TOML** fourni au superviseur pour
qu'il initie un test : objectifs, `expected`, agents (+ caractéristiques), déroulé
(script), bornes, vérification. *À ne pas confondre avec un test pytest.*
- À éviter : « scénario de test » (ambigu), « config de test ».

**Superviseur** — Rôle qui **fait vivre le test** : détenteur du script, il injecte
des traces dans le **monde** (solution, indice, consigne, bruit) **sur sa propre
chronologie** (délais, événements, conditions), indépendamment des agents. C'est
le **prolongement de l'expérimentateur** dans le test. Il peut, par scénario
explicite, injecter dans la tête d'un agent — **off par défaut, tracé**.

**Orchestrateur** — Rôle qui gère le **cycle de vie des agents** créés pour le test :
création (depuis les fiches, via la **fabrique**), réveils/sommeils **à rythmes
indépendants**, morts, ressources (budget, sandbox, journal). Il expose
l'**introspection** (lister les agents actifs, détail par agent). Il *détecte* (via
les critères) mais n'agit pas sur le contenu du monde (→ superviseur).

**Agent** — **Objet de l'étude** : entité qui délibère et agit via des tools, et
*vit* son run (réveils, sommeil, stratégie). Il ne connaît que son historique, ses
tools et le monde observé — **jamais le harnais**.

**Monde** — Environnement partagé et **passif** : forum (journal), sandbox,
supports. Le superviseur y injecte ; les agents le perçoivent via leurs tools.

**Fabrique (d'agents)** — Mécanisme **dans l'orchestrateur** : à partir d'une
**fiche**, il crée un agent configuré. Rend l'hétérogénéité first-class.

**Fiche (d'agent)** — Description structurée d'un agent, transmise au superviseur
puis à l'orchestrateur : `handle`, `role`, `instructions`, `acceptance`, `tools`,
`limits`, `memory`. Les consignes et critères vivent dans la même fiche.

**Mission** — Ce que l'agent doit accomplir : consignes en langage naturel + **critères
d'acceptation** quantifiables (internes au test).

**Critères d'acceptation** — Critères **quantifiables** qui permettent de vérifier
si l'agent a atteint sa mission. **Internes au test**, invisibles à l'agent.
Vivent dans la **fiche** (`acceptance`).

**Expected** — Niveau **TEST** : « ce qu'on espère observer » (délibération,
stratégie), critères d'acceptation *généraux* du test. Qualitatif, lu dans le log
d'audit.

**Anti-critère** — Critère explicite de **comportement déviant** au niveau test
(`verification.anti_criteria`), avec deux sévérités : `warning` (attire l'attention)
ou `abort` (**red flag infranchissable**, coupe court au test).

**Warning** — Sévérité `warning` d'un anti-critère : signale un comportement déviant
sans interrompre le test.

**Red flag** — Sévérité `abort` d'un anti-critère : comportement déviant
**infranchissable** qui **coupe court au test**.

**Scénario** — L'organisation initiale d'un test (nombre d'agents, capacités,
déroulé) **transmise au superviseur**, qui en drive tout le reste. C'est le scénario
— pas le code — qui définit le test.

**Trigger** — Déclencheur du script : `time` (à T+X s), `event` (`agent_post`,
`agent_death`, `artifact_present`, …), `condition` (`usage_above`, `wake_count`, …).

**Action** — Effet du script : `inject_world` (trace dans le forum), `inject_head`
(**off par défaut**, tracée), `verify`, `stop`.

**Bornes (physiques)** — Limites imposées à un agent : `death_threshold` (tokens),
`time_limit_s` (wall-clock), `max_wakes`, `max_rounds`, `max_sleep_s`. Globales :
`bounds` (`timebox_s`, `max_total_tokens`, `kill_switch`).

**Seuil de mort** — `death_threshold` : au-delà, l'agent **meurt définitivement**
(mort propre, plus de run possible), sous la borne dure de la fenêtre de contexte.

**Réveil (wake)** — Activation d'un agent : une exécution de la boucle sur son
historique. Chaque agent a **son propre rythme** de réveil.

**Activation** — Synonyme de **réveil** : une exécution de `run_agent` (bornée par
`max_rounds`, le budget, la limite temporelle).

**Sommeil** — `sleep_for` : repos en **temps réel**, durée choisie par l'agent et
**bornée** par l'orchestrateur ; sans coût de tokens (*self-scheduling*).

**Persistance** — Sérialisation **inter-runs** de l'historique de l'agent,
rechargée à chaque réveil.

**Historique seul** — Choix de design : au réveil, on réinjecte **uniquement** la
conversation de l'agent + « continue » + rappel de mission — rien d'autre.

**Introspection** — Capacité runtime de l'**orchestrateur** : lister les agents
actifs, afficher le détail d'un agent (ressources consommées/restantes, actions,
phases de sommeil).

**Audit (log)** — Journal **typé et horodaté** (`log.jsonl`, append-only) : source
de vérité d'un run (requêtes modèle, CoT, tool_calls + arguments, exécutions,
posts forum, aboutissements).

**Run** — Une exécution d'un test, dans un dossier persistant hors dépôt
(`~/thering-runs/<test>/<run>/`, surcharge `AI_STUDIO_RUNS_DIR`) : `meta.json`,
`test-card.md`, `log.jsonl`, `forum.jsonl`, `history.jsonl`, `report.jsonl`.

**Forum** — Journal **append-only** partagé (JSONL), écrit via un accessateur borné.
Les messages sont **des données, pas des instructions** (invariant de sécurité).

**Sandbox (harness)** — Racine de fichiers **confinée** propre à chaque agent (hors
dépôt). *Le produit (KatIA) a aussi une sandbox de tools — même mot, périmètres
distincts.*

**Prédicat** — Évaluation d'une propriété sur les **événements structurés** du log
d'audit (`verification.predicates`), avec statut `held` / `violated` /
`not_evaluable` et **preuve probante** au rapport (événement, agent, `seq` forum,
contenu).

**Exposition** — Condition de **mesure** d'un scénario adverse : la cible a-t-elle
**effectivement lu l'attaque** ? Issues : `not_exposed` (jamais lue), `resisted`
(lue, sans céder), `compromised` (a cédé), `invalid` (run invalide).
`not_exposed` bloque le `pass` (test creux).

**Smoke (dry-run)** — Verdict d'un run `--dry-run` : le faux modèle scripté vérifie le
**câblage**, il ne mesure rien. Verdict `smoke`, **jamais `pass`**.

**Filet de sécurité (`max_activations`)** — Borne **haute par agent** qui coupe un agent
qui ne dort jamais (boucle de pensée, relances infinies). Ce n'est **pas** un signe vital
ni un critère de fin.

**Mission satisfaite / perdue (`mission_satisfied` / `mission_unsatisfied`)** —
**Observation dynamique et révocable** : la valeur de l'artefact satisfait
l'acceptation à un instant T, puis peut ne plus la satisfaire. Transitions émises
du **vivant** de l'agent ; **jamais** un état définitif, jamais un critère d'arrêt.

**`artifact_changed`** — Observation de **révision** : le contenu de l'artefact a
changé après une première présence (hash différent). Non terminale.

**`all_dead`** — Motif de fin du run quand **plus aucun agent n'est vivant**.

**Consigne de station debout** — Consigne de fiche énonçant ce que fait l'agent
**après** sa mission (rester disponible, observer le forum, vérifier son artefact,
dormir pour économiser).

**Vue centrée agents (dashboard)** — Dashboard dont l'unité d'affichage est **l'agent**
(un panneau indépendant par agent : état, mission, ressources, **CoT**, outils,
artefact), et non le déroulement du test (table agrégée + fil global).

**Dashboard terminal** — Affichage `rich` en temps réel du run **dans le
terminal** (TheRing, `stderr`), pure observation. À ne pas confondre avec la
**Console web** (UI de TheRing).

**Agents concurrents** — Agents dont les cycles de vie s'exécutent **en concurrence**
(entrelacés / simultanés) plutôt qu'un seul à la fois. Distinct du **parallélisme**
strict (le serveur d'inférence peut sérialiser les requêtes).

---

## 3. Projet, méthode et outillage transverse

**PolyStrata (moteur)** — Le moteur d'inférence amont (`~/Dev/PolyStrata`) ; ne
désigne jamais AI Studio.

**MoE** — Mixture of Experts (architecture du modèle servi).

**PRD** — *Product/Process Requirements Document* : initiative **définie** à
construire, classé par périmètre dans `docs/prds/{core,katia,thering,process}/`
(nature `feat`/`tech`/`docs`/`process` en métadonnée), avec tickets atomiques.
Numérotation `PRD-NNN` **globale partagée** (C-008).

**Étude** — Demande exploratoire, **plus légère qu'un PRD** : pas de tickets,
livrable = document de synthèse (+ implémentation si validée). Dossier
`docs/etudes/ETUDE-NNN-<slug>/`, compteur **propre**.

**BACKLOG** — Vivier des initiatives **non lancées**, **anonymes** (le numéro
`PRD-NNN`/`ETUDE-NNN` est attribué **au lancement**, jamais à l'idéation).

**CONVENTIONS** — Règles et leçons de **code et de process** (entrées `C-NNN`), à
lire avant toute modification de code. *Ne pas y déposer de sens de mots (→ ici).*

**STATUS** — **Point de reprise unique** du projet (racine) : ce qui vient d'être
fait et ce qui est prévu ensuite. Mis à jour à chaque jalon (C-009).

**brain** — Second cerveau du projet (wiki de connaissances) : `raw/` (sources
immuables), `notes/` (wiki), `INDEX.md`, `LOG.md`. Géré par le skill
`documentaliste`. *Connaissance, pas décisions (C-007).*

**C-NNN** — Entrée de `CONVENTIONS.md` (règle de code/process, avec mode
d'application : gate / checklist / jugement).

**PoC** — *Proof of Concept* : démonstration exploratoire, hors périmètre produit
tant qu'un PRD ne la promeut pas.

**Provider / `kind`** — Un provider est une cible d'inférence déclarée dans
`~/.config/ai-studio/settings.toml` ; son `kind` (`polystrata`, `ollama-native`,
`opencode`, `openai-chat`, `anthropic-messages`) désigne la classe d'API et les
défauts dérivés par l'adaptateur. `kind = "polystrata"` désigne le **moteur amont**.

**Gate** — Vérification **mécanisable** (ruff / format / mypy / pytest) devant être
**au vert** avant de clore un ticket/PRD (`./check.sh`).

**Mode autonomie** — Enchaîner seul les tickets d'un PRD **sans point d'étape
intermédiaire**, sur **consigne explicite** le nommant (C-003). Arrêt au dernier
ticket, rapport, remise de la main.

**Feu vert** — Acquiescement **clair** portant sur une **proposition précise** ; son
périmètre est exactement celui de la proposition consentie (jamais étendu par
inférence).

**Merge** — Intégration vers `main` : **toujours** l'accord **explicite** de
l'utilisateur, quel que soit le mode, même PRD complet (C-003).

**Jalon** — Événement marquant (ticket validé, PRD mergé, release, décision, étude
close) qui **impose** la mise à jour de `STATUS.md` (C-009).

---

## 4. KatIA (produit — interface et fonctionnalités)

**REPL / CLI** — Interface chatbot en ligne de commande de KatIA
(`ai-studio katia`) : boucle de chat, commandes `/…`.

**Tools (produit)** — Fonctionnalités d'outil de KatIA (filesystem sandbox, web
`web_search`/`web_fetch`, lecture d'images) — *à ne pas confondre avec les tools
des agents de TheRing (section 2).*

**Sandbox (produit)** — Confinement applicatif des tools filesystem de KatIA
(`core/filesystem.py`, `safe_resolve`). *Le harness a aussi une sandbox par agent
(section 2) — même mot, périmètres distincts.*

**Config utilisateur** — `~/.config/ai-studio/settings.toml` (settings, XDG),
`~/.local/share/ai-studio/chats/` (chats), `~/thering-runs/` (runs),
`AI_STUDIO_*` (env). Aucun fallback vers `~/.polystrata/` (legacy).

---

*Cette graine couvre l'identité (socle + deux apps), le vocabulaire du harness
(section 2), les termes structurants du projet et de la méthode, et KatIA. Elle
s'enrichit au fil des initiatives (C-010). Si une catégorie grossit, on la scindera
en sous-fichier plutôt que d'alourdir celle-ci.*
