# TICKET-03 — Documentation des secrets `.env` et préparation `v0.2.1`

- PRD : `PRD-012-chargement-env-robuste`
- App / périmètre : process/docs (transverse)
- Statut : validé
- Dépend de : TICKET-02
- Dernière maj : 2026-12-26

## Objectif (atomique)

La documentation décrit le chargement robuste des secrets `.env` (ordre de
recherche, chemins Linux/Windows, `.env.example`, `AI_STUDIO_ENV_FILE`,
permissions) et le `CHANGELOG.md` porte l'entrée de correction `[Unreleased]`
pour la release `v0.2.1`.

## Périmètre

- `README.md` :
  - section « Secrets (`.env`, racine du dépôt, ignoré par Git) » mise à jour :
    emplacement standard `~/.config/ai-studio/.env` (Windows
    `%USERPROFILE%\.config\ai-studio\.env`), recherche `cwd` + parents
    conservée pour le dev/projet, précédence (env processus >
    `AI_STUDIO_ENV_FILE` > `.env` cwd le plus proche > `.env` config
    utilisateur), `AI_STUDIO_ENV_FILE` (invalide → avertissement non bloquant) ;
  - premier lancement : `.env.example` créé dans le dossier de config (jamais
    `.env`) → `cp .env.example .env` ; recommandation `chmod 600` ;
  - parcours installation vierge sans dépôt (venv, wheel `pip`, settings
    `~/.config/ai-studio/settings.toml`, `.env` de config, lancement depuis
    n'importe quel dossier) ;
  - distinction settings (obligatoire) vs `.env` (secrets optionnels).
- `docs/CONFIG.md` : mêmes règles côté référence de configuration (ordre de
  recherche, chemins Linux/Windows, variables des providers via `api_key_env`,
  exemple minimal `.env`, `AI_STUDIO_ENV_FILE`).
- `CHANGELOG.md` : entrée sous `## [Unreleased]` → `### Corrigé` (bug wheel
  installée : `.env` cherché depuis `site-packages` au lieu du cwd ; chargement
  centralisé, `.env` de config utilisateur, `.env.example`, avertissement
  `AI_STUDIO_ENV_FILE`). La section `[0.2.1]` et le bump `pyproject.toml`
  seront faits au commit de release après merge (hors ticket).
- Pas de `docs/releases/v0.2.1.md` : releases suivantes → notes auto-générées
  depuis les commits (convention PRD-011).

Hors périmètre : code `core/env.py`/migration (TICKET-01/02), réécriture de
`docs/ARCHITECTURE.md`, publication de la release (après merge, accord
explicite).

## Critères d'acceptation

- [ ] `README.md` et `docs/CONFIG.md` décrivent l'ordre de recherche, les
      chemins Linux/Windows, `.env.example`, `AI_STUDIO_ENV_FILE` et la
      précédence conformément au comportement livré.
- [ ] Parcours installation vierge (sans dépôt) documenté avec `pip` + chemins
      de config.
- [ ] `CHANGELOG.md` contient l'entrée `### Corrigé` sous `[Unreleased]` ;
      recommandation `chmod 600` mentionnée (non bloquante).
- [ ] `./check.sh` au vert ; commit référencé `[PRD-012/TICKET-03]`.

## Plan d'attaque

1. Relire le comportement implémenté (TICKET-01/02) pour documenter exactement
   l'ordre/précédence.
2. Mettre à jour `README.md` (Secrets + installation vierge) et
   `docs/CONFIG.md` ; ajouter l'entrée `CHANGELOG`.
3. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-012 §5 validé : permissions `.env` documentées seulement (`chmod 600`
recommandé, aucun contrôle automatique) ; `.env` de config utilisateur
canonique + `cwd` conservé ; `.env.example` au premier lancement ; release
`v0.2.1` (PATCH) avec notes auto depuis les commits.

- Implémenté le 2026-12-26 : `README.md` (installation vierge sans dépôt,
  section Secrets réécrite : ordre de recherche/précédence, chemins
  Linux/Windows, `.env.example` + `cp`, `AI_STUDIO_ENV_FILE`, `chmod 600`
  recommandé, chemins par défaut) ; `docs/CONFIG.md` (en-tête + §2 Secrets
  refondus, même spécification) ; `CHANGELOG.md` entrée `### Corrigé` sous
  `[Unreleased]` (PRD-012). Pas de `docs/releases/v0.2.1.md` (notes auto).
  `./check.sh` vert (957 passed, 2 skipped).
