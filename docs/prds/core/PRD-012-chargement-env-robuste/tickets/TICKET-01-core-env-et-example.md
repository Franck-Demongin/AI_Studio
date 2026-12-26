# TICKET-01 — `core/env.py` : chargement central + `.env.example` au premier lancement

- PRD : `PRD-012-chargement-env-robuste`
- App / périmètre : Core
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

Un module central `core/env.py` charge les secrets `.env` de façon déterministe
(env processus > `AI_STUDIO_ENV_FILE` > `.env` du `cwd` le plus proche > `.env`
du dossier de config utilisateur, jamais le venv/paquet), avec avertissement
non bloquant pour `AI_STUDIO_ENV_FILE` invalide, et crée un `.env.example`
best-effort au premier lancement.

## Périmètre

- Nouveau `src/ai_studio/core/env.py` (stdlib + `python-dotenv` + éventuellement
  `core.settings` ; aucune autre dépendance interne) :
  - `charger_env()` (nom à confirmer au ticket) : idempotent, charge dans
    `os.environ` **sans jamais écraser** les variables déjà présentes ;
    recherche dans l'ordre : dossier de config utilisateur
    (`settings_path().parent` = `$XDG_CONFIG_HOME/ai-studio` ou
    `~/.config/ai-studio`, Windows `%USERPROFILE%\.config\ai-studio`) → `.env`
    du `cwd` et ses parents (du plus lointain au plus proche, le plus proche
    gagne) → `AI_STUDIO_ENV_FILE` s'il est défini et lisible ; **aucune**
    recherche relative à `__file__`/`site-packages`/venv ; UTF-8 explicite
    (CRLF géré) ; aucune valeur de secret loggée ;
  - `AI_STUDIO_ENV_FILE` défini mais absent/illisible → avertissement stderr
    **une fois par processus** (nom du fichier seulement), non bloquant, les
    autres sources restent chargées ;
  - création du `.env.example` : `~/.config/ai-studio/.env.example` (même
    dossier, `XDG_CONFIG_HOME` honoré, Windows `USERPROFILE`) si **ni `.env` ni
    `.env.example`** n'existent ; jamais d'écrasement ; jamais de création de
    `.env` ; crée le dossier au besoin ; **best-effort** (échec d'écriture
    silencieux/non fatal) ; contenu commenté avec `TAVILY_API_KEY=` + variables
    `api_key_env` des providers lues dans `settings.toml` si lisible
    (dédupliquées, commentaire par provider), repli minimal
    `TAVILY_API_KEY=` sinon, mode d'emploi `cp .env.example .env`.
- Tests `tests/core/test_env.py` :
  - chargement `.env` du `cwd`, d'un parent, du dossier de config ; précédence
    `cwd` > config ; `AI_STUDIO_ENV_FILE` valide > `cwd` ; variable déjà dans
    `os.environ` jamais écrasée ; absence de `.env` sans erreur ;
  - `AI_STUDIO_ENV_FILE` invalide : avertissement unique (capsys/stderr) et
    chargement des autres sources ;
  - pas de dépendance au chemin du module (cwd isolé + config isolée → un
    `.env` du dépôt n'est pas lu) ;
  - Windows/XDG simulés (`USERPROFILE`, `XDG_CONFIG_HOME`), CRLF/UTF-8 ;
  - `.env.example` : création si aucun fichier, contenu (Tavily + `api_key_env`
    settings / repli), pas d'écrasement, pas de `.env` créé, non-création si
    `.env` existe, best-effort sur `OSError`, jamais de valeur de secret dans
    les sorties.

Hors périmètre : migration des appelants et branchement aux entrées (TICKET-02),
documentation (TICKET-03), chiffrement/keyring, contrôle de permissions.

## Critères d'acceptation

- [ ] `core/env.py` n'utilise ni `__file__` ni le dossier du module pour
      chercher `.env` ; précédence et non-écrasement conformes.
- [ ] `AI_STUDIO_ENV_FILE` invalide : un seul avertissement par processus,
      non bloquant, aucune valeur de secret.
- [ ] `.env.example` créé/respecté selon les règles (jamais `.env`, jamais
      écrasé, best-effort).
- [ ] Tests Linux+Windows-compatibles (chemins simulés), mypy `--strict` ;
      `./check.sh` au vert ; commit référencé `[PRD-012/TICKET-01]`.

## Plan d'attaque

1. Écrire `core/env.py` : résolution des chemins (pur `pathlib`), collecte
   ordonnée des fichiers, chargement via `python-dotenv` (`override=False` dans
   l'ordre faible → fort), état « avertissement déjà émis » par processus,
   génération du template (lecture tolérante de `settings.toml` via `tomllib`).
2. Écrire les tests unitaires (`tmp_path`, `monkeypatch.chdir`/env, capsys),
   isoler les variables entre tests.
3. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-012 §5 validé : recherche `cwd` conservée en surcouche du dossier de config
(précédence env processus > `AI_STUDIO_ENV_FILE` > cwd le plus proche > config
utilisateur) ; `AI_STUDIO_ENV_FILE` invalide ignoré avec avertissement unique ;
`.env.example` créé au premier lancement, jamais `.env`, best-effort ; contenu
dynamique depuis settings (repli `TAVILY_API_KEY=`) ; permissions documentées
seulement ; version `0.2.1`.

- Implémenté le 2026-12-26 : `src/ai_studio/core/env.py` (`charger_env()` :
  fusion ordonnée config utilisateur → parents du cwd → `AI_STUDIO_ENV_FILE`,
  variables du processus jamais écrasées, `dotenv_values` UTF-8, aucune
  référence à `__file__` ; avertissement unique par processus si
  `AI_STUDIO_ENV_FILE` absent/illisible ; `assurer_env_example()` best-effort
  avec variables `api_key_env` lues dans `settings.toml`, repli
  `TAVILY_API_KEY=`). Tests `tests/core/test_env.py` (15) : cwd/parent/config,
  précédences, explicite invalide (warning unique non bloquant), chemin home
  par défaut, UTF-8/CRLF, non-lecture du `.env` du dépôt, création et
  garde-fous `.env.example` (pas d'écrasement, pas de `.env`, échec écriture
  toléré, settings illisible). `./check.sh` vert (951 passed, 2 skipped).
