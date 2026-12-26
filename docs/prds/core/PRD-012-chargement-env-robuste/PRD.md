# PRD-012 — Chargement robuste des secrets `.env` (installé, dev, Windows)

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/core/PRD-012-chargement-env-robuste/` (périmètre
> `core`, nature `tech`). Point de reprise global : `STATUS.md`.
> État : **terminé** (2026-12-26 — 3/3 tickets validés, gate `./check.sh` vert ;
> **mergé sur `main`** (merge `40b0068`, branche `feat/env-robuste`) ; release
> `v0.2.1` publiée — **validation IRL Linux concluante** le 2026-12-26 : install
> `pip` wheel, `.env.example` créé dans `~/.config/ai-studio/`, `.env` de config
> trouvé depuis n'importe quel cwd, plus besoin d'exporter les variables ;
> validation IRL Windows restant à faire).

## 1. Contexte et objectif

**Bug découvert en validation IRL de la wheel `v0.2.0`** (2026-12-26) : sur
une installation par wheel (`pip install`, venv `/tmp/ai-studio-venv`), lancée
depuis le workspace contenant `.env`, l'app affiche « Tavily non configuré
(`TAVILY_API_KEY` absente du `.env`) » alors que `.env` existe et contient
`TAVILY_API_KEY` (vérifié : `bool(load_api_key())` est vrai depuis un
`python -c`, mais faux depuis le console script `ai-studio`). Contournement
validé par le demandeur : `set -a; source .env; set +a` avant lancement → OK.

**Cause vérifiée** : `python-dotenv` recherche `.env` en remontant depuis le
**fichier du module appelant** (`find_dotenv(usecwd=False)` par défaut) :
- en dev (install éditable), le module est dans le dépôt
  (`src/ai_studio/core/tavily.py`) → la remontée trouve `.env` du dépôt ;
- en wheel installée, le module est dans
  `/tmp/ai-studio-venv/lib/python3.13/site-packages/ai_studio/...` → la
  remontée explore `site-packages/`/venv et ne voit jamais le `.env` du `cwd`.

Cinq appels `load_dotenv()` sans argument sont concernés :
`core/tavily.py`, `core/providers.py`,
`thering/console/api/config.py`, `thering/console/api/providers_api.py`,
`thering/console/api/inference.py` — les clés providers stockées uniquement
dans `.env` sont exposées au même défaut.

**Objectif unique et vérifiable** : le chargement des secrets `.env` est
**centralisé, déterministe et indépendant du lieu d'installation du module**
(venv/site-packages ou dépôt), identique en dev et en wheel installée,
compatible **Windows**, avec un emplacement utilisateur standard
(`~/.config/ai-studio/.env`), une recherche `cwd` conservée pour le
développement/projets, et un `.env.example` créé au premier lancement ; le tout
livré en **`v0.2.1`** (PATCH).

## 2. Périmètre

### Inclus

1. **Module central `core/env.py`** (nouveau, stdlib + `python-dotenv` seulement)
   - API `charger_env()` (nom exact au ticket), idempotente, appelable aux
     points d'entrée et dans les chargeurs existants sans effet de bord
     inattendu ; aucune dépendance au chemin `__file__` du module.
   - **Ordre de recherche / précédence** (du plus fort au plus faible) :
     1. variables déjà présentes dans le processus (`os.environ`, export
        shell/CI) — **jamais écrasées** ;
     2. `AI_STUDIO_ENV_FILE` (si défini et lisible) ;
     3. `.env` trouvé en remontant depuis le **`cwd`** (le plus proche gagne) ;
     4. `.env` du **dossier de config utilisateur** :
        `$XDG_CONFIG_HOME/ai-studio/.env` si défini, sinon
        `~/.config/ai-studio/.env` (Windows : `%USERPROFILE%\.config\ai-studio\.env`,
        même dossier que `settings.toml`) ;
     5. aucune source → pas d'erreur, secrets simplement absents.
   - **Ne jamais** chercher dans le venv, `site-packages` ou le dossier du
     paquet.
   - `AI_STUDIO_ENV_FILE` défini mais **absent/illisible** → **ignoré avec
     avertissement** (stderr/log, une fois), **non bloquant** (décision
     demandeur).
   - Lecture UTF-8 explicite (CRLF Windows géré), chemins via `pathlib`,
     aucune valeur de secret loggée.
2. **Migration des 5 appelants** vers le helper central (plus aucun
   `load_dotenv()` direct dans le code) :
   `core/tavily.py`, `core/providers.py`,
   `thering/console/api/config.py`, `thering/console/api/providers_api.py`,
   `thering/console/api/inference.py`.
   - Câblage aux points d'entrée : dispatcher `ai-studio` (CLI KatIA/TheRing) et
     démarrage de la Console API, en plus des appels lazy existants (idempotents).
3. **`.env.example` au premier lancement** (décision demandeur)
   - Créé dans le dossier de config utilisateur :
     `~/.config/ai-studio/.env.example` (Windows :
     `%USERPROFILE%\.config\ai-studio\.env.example`).
   - Créé **une seule fois** si **ni `.env` ni `.env.example`** n'existent ;
     jamais d'écrasement ; **jamais** de création automatique du `.env`
     lui-même (l'utilisateur fait `cp .env.example .env`).
   - **Best-effort** : échec d'écriture (droits, disque) → l'app continue sans
     erreur.
   - Contenu : variables vides/commentées — `TAVILY_API_KEY=` + les variables
     `api_key_env` déclarées dans `settings.toml` si lisible (ex.
     `OPENCODE_API_KEY=`) avec commentaire et mode d'emploi (`cp … .env`).
4. **Compatibilité Windows**
   - Chemins via `pathlib`/`Path.home()` (`USERPROFILE`), `XDG_CONFIG_HOME`
     honoré comme `core/settings.py` ; aucune hypothèse POSIX ; CRLF géré ;
     `AI_STUDIO_ENV_FILE` accepte un chemin Windows.
   - Tests exécutables sur Linux et validés par la CI `windows-latest` existante
     (PRD-011) au prochain tag.
5. **Tests**
   - Unitaires `core/env.py` : `.env` dans le cwd, dans un parent, dans le
     dossier de config ; précédence entre sources ; env processus prioritaire ;
     `AI_STUDIO_ENV_FILE` valide/invalide (warning non bloquant) ; absence de
     `.env` (pas de crash) ; chemins Windows simulés (`USERPROFILE`,
     `XDG_CONFIG_HOME`) ; UTF-8/CRLF ; aucune valeur loggée.
   - `.env.example` : création au premier lancement, pas de recréation/écrasement,
     pas de `.env` créé, `api_key_env` lus depuis settings, best-effort.
   - Non-régression non interactive : un lancement type script/console depuis un
     `cwd` contenant `.env` (sans dépendre du `.env` du dépôt) charge la clé.
   - Tests d'intégration des 5 appelants (Tavily + token provider + Console API).
6. **Documentation**
   - `README.md` / `docs/CONFIG.md` : ordre de recherche, chemins Linux/Windows,
     `.env.example` (`cp .env.example .env`), `AI_STUDIO_ENV_FILE`, distinction
     settings (obligatoire) vs `.env` (secrets optionnels), recommandation
     `chmod 600 ~/.config/ai-studio/.env` (non bloquant).
   - `CHANGELOG.md` section `[0.2.1]` ; release patch `v0.2.1` après merge
     (workflow PRD-011 → notes auto depuis les commits).

### Exclus (hors périmètre)

- Changer le schéma de `settings.toml` ou le mécanisme providers (inchangé).
- `platformdirs`/AppData : chemins conservés (`USERPROFILE`/`.config`, décision
  ETUDE-001 §5 n°3).
- Création automatique d'un `.env` (vide ou pré-rempli) ou génération de
  secrets ; chiffrement/coffre (`keyring`) : hors v1 (backlog éventuel).
- Vérification/avertissement automatique des permissions de `.env` (documenté
  seulement).
- Chargement d'un `.env` système global ou d'un `.env` par provider ; variables
  shell interpolées complexes.
- Modifier le comportement de secrets déjà présents dans le processus.
- CI sur branches de dev (politique PRD-011 : tag `v*` uniquement).

## 3. Contraintes techniques

- **Architecture** : `core/env.py` peut importer `core.settings` (même couche)
  et `python-dotenv` ; aucune dépendance nouvelle ; `core` n'importe ni
  `katia` ni `thering` ; tests respectant `tests/test_architecture.py`.
- **Qualité** : ruff + format (88), `mypy --strict`, docstrings Google,
  annotations complètes, tests par module, pas de code mort/TODO non daté ;
  gate `./check.sh` vert.
- **Sécurité** : aucune valeur de secret dans les messages/logs/avertissements
  (noms de variables seulement) ; priorité absolue des variables du processus ;
  pas de recherche dans le venv/paquet.
- **Compatibilité** : Python ≥ 3.13 ; Linux + Windows (gate CI `windows-latest`
  au tag) ; encodage UTF-8 explicite.
- **Versionning** : release **`v0.2.1`** (PATCH — correction), tag annoté sur
  `main` après merge et validation ; pas de branche de dev poussée sur le remote
  (seuls `main` + tags).

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Coffre secrets OS (`keyring`/Credential Manager) | hors PRD — backlog possible | `.env` reste le chemin v1 |
| Avertissement/warning sur permissions `.env` trop ouvertes | hors v1 | documenter `chmod 600` suffit |
| Commande `ai-studio init` (crée settings + `.env.example`) | hors PRD — backlog | le premier lancement crée déjà `.env.example` |
| Fichier `.env` par provider ou profil | rejeté v1 | hors besoin |
| Recherche `.env` au-dessus du `cwd` sans limite | rejeté | remontée standard jusqu'à la racine, le plus proche gagne |
| Interpolation shell/expansion avancée dans `.env` | rejeté | `python-dotenv` standard |

## 5. Points ouverts

**Décisions déjà tranchées par le demandeur (2026-12-26)** :
- `AI_STUDIO_ENV_FILE` invalide → **ignoré avec avertissement**, non bloquant ;
- `.env` du **dossier de config utilisateur** retenu comme emplacement
  canonique (standard, portable Windows, indépendant du lieu d'installation) ;
- **`.env.example` créé au premier lancement** (jamais le `.env` lui-même) ;
- version **`0.2.1`** (PATCH).

Points restant à confirmer à la validation (propositions de l'agent ; aucun
n'empêche la rédaction des tickets) :

1. **Recherche `cwd` conservée** — *non bloquant* : **Proposition** : oui, en
   surcouche du dossier de config (précédence : env processus >
   `AI_STUDIO_ENV_FILE` > `.env` du `cwd` le plus proche > `.env` de config
   utilisateur) — préserve le dev dans le dépôt et permet un override par
   projet.
2. **Moment/portée de création du `.env.example`** — *non bloquant* :
   **Proposition** : au démarrage du CLI `ai-studio` et de la Console API,
   best-effort silencieux (aucun message si échec), y compris si `settings.toml`
   est absent (dossier de config créé au besoin) ; jamais recréé si `.env` ou
   `.env.example` existe.
3. **Avertissement `AI_STUDIO_ENV_FILE`** — *non bloquant* : **Proposition** :
   message sur stderr (via avertissement applicatif) **une fois par processus**,
   sans exception ni code retour en erreur ; le nom du fichier seulement.
4. **Contenu dynamique du `.env.example`** — *non bloquant* : **Proposition** :
   `TAVILY_API_KEY=` + variables `api_key_env` des providers de `settings.toml`
   si lisible (dédupliquées, commentées avec le provider) ; repli minimal
   (`TAVILY_API_KEY=`) si settings absent/illisible.
5. **Permissions `.env`** — *non bloquant* : **Proposition** : documentation
   seule (`chmod 600 ~/.config/ai-studio/.env`), aucun contrôle automatique.
6. **Point d'appel du helper** — *arbitrage* : **Proposition** :
   `charger_env()` appelé en tête des entrées CLI/Console (chargement explicite)
   et dans les chargeurs (`load_providers_config`/`load_api_key`) de façon
   idempotente — couvre aussi les appels bibliothèque/tests.

**Validation (2026-12-26, demandeur)** : PRD **validé** ; points 1–6 confirmés
tels que proposés (recherche `cwd` conservée en surcouche ; `.env.example`
best-effort au démarrage même sans settings ; warning `AI_STUDIO_ENV_FILE` une
fois par processus ; contenu dynamique depuis settings ; permissions documentées
seulement ; helper appelé aux entrées + chargeurs, idempotent). Tickets créés :
TICKET-01 à TICKET-03 (C-013).
