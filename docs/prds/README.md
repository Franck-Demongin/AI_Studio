# docs/prds/ — PRD classés par périmètre

PRD et tickets de toutes les initiatives du projet, rangés dans **4 sous-dossiers
de périmètre** (C-008) :

| Périmètre | Contenu | Exemples |
| --- | --- | --- |
| `core/` | Socle partagé (`ai_studio.core`) et sujets **transverses / multi-apps** | contrats, providers, tools & sandbox, sécurité, packaging, garde-fous, portage |
| `katia/` | Évolutions **spécifiques de KatIA** (chatbot, CLI/REPL, future webapp) | UI web KatIA, commandes REPL |
| `thering/` | Évolutions **spécifiques de TheRing** : runtime, harness, scénarios, **Console** (UI de TheRing) | scénario, dashboard, Console Scène 2D, Historique |
| `process/` | **Méthode et outillage transverse** : skills, `AGENTS.md`, `STATUS.md`, `brain/`, conventions, templates, hook, gate, organisation du travail | capture des marqueurs, rituel QA, refonte d'un skill |

## Règles de classement

- **Un seul axe : le périmètre** (`core` | `katia` | `thering` | `process`).
  La **nature** (`feat`/`tech`/`docs`/`process`) reste une **métadonnée dans
  l'en-tête du PRD** — pas de sous-dossiers par nature.
- **Multi-apps, socle ou doute → `core/`**. Un PRD = **un seul dossier** (jamais
  dupliqué dans plusieurs périmètres).
- **Console → `thering/`** (la Console est l'UI de TheRing, `ai_studio.thering.console`).
- **`process/` = méthode et outillage transverse**, jamais du TheRing applicatif
  (cf. `GLOSSARY.md` : « Process » ≠ TheRing/Console).
- **Numérotation globale partagée `PRD-NNN`** sur les 4 sous-dossiers : prochain
  numéro = max global + 1, jamais réutilisé (C-008). Le dossier porte le
  périmètre, pas un préfixe de numéro.
- **Études** (`docs/etudes/`) : restent **à plat**, avec leur compteur propre
  `ETUDE-NNN` (une étude définit son propre périmètre, potentiellement transverse
  et débouchant sur plusieurs PRD).

## Procédure de lancement

1. Vérifier le prochain `PRD-NNN` libre : max des dossiers des **4 sous-dossiers**
   de `docs/prds/` + 1 (numéros non réutilisables — compteur global, C-008).
2. Choisir le **périmètre** (`core` | `katia` | `thering` | `process`) selon les
   règles ci-dessus et créer le dossier
   `docs/prds/<périmètre>/PRD-NNN-<slug>/` depuis `docs/prds/templates/PRD.md`
   (+ `tickets/TICKET-NN-<slug>.md`).
3. Retirer l'entrée correspondante du vivier `BACKLOG.md`.
4. Mettre à jour `STATUS.md` (C-009).

**Templates** : `docs/prds/templates/PRD.md` et `docs/prds/templates/TICKET.md`
(consommés ici ; les études ont les leurs dans `docs/etudes/templates/`).

## Initiatives

- **`core/`**
  - **PRD-001-portage-legacy** — Portage du legacy PolyStrata vers AI Studio
    (nature `tech`) : core, KatIA, TheRing, Console, cutover — 10 tickets T01–T10.
    Clos le 2026-12-25.
- **`katia/`** — _aucune initiative au 2026-12-25._
- **`thering/`** — _aucune initiative au 2026-12-25._
- **`process/`** — _aucune initiative au 2026-12-25._
