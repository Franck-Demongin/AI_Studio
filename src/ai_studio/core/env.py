"""Chargement central des secrets ``.env`` (PRD-012 AI Studio).

Centralise la découverte et le chargement des fichiers ``.env`` de façon
déterministe et **indépendante du lieu d'installation du module** (le paquet
peut vivre dans un venv/``site-packages`` : on ne cherche jamais autour de
``__file__``) :

- précédence (du plus fort au plus faible) : variables déjà présentes dans le
  processus (jamais écrasées) > ``AI_STUDIO_ENV_FILE`` (s'il est défini et
  lisible ; sinon ignoré avec un avertissement unique par processus) >
  ``.env`` trouvé en remontant depuis le ``cwd`` (le plus proche gagne) >
  ``.env`` du dossier de config utilisateur (``~/.config/ai-studio/.env``,
  ``$XDG_CONFIG_HOME`` honoré, Windows ``%USERPROFILE%\\.config\\ai-studio``) ;
- création best-effort d'un ``.env.example`` au premier lancement (jamais de
  ``.env``, jamais d'écrasement), avec les variables ``api_key_env`` des
  providers lues dans ``settings.toml`` si lisible.

Aucune valeur de secret n'est jamais journalisée ni affichée.
"""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

from dotenv import dotenv_values

from ai_studio.core.settings import settings_path

_ENV_FILENAME = ".env"
_EXAMPLE_FILENAME = ".env.example"

#: Variable d'environnement pointant un fichier ``.env`` explicite (prioritaire
#: sur les fichiers découverts ; ignorée avec avertissement si invalide).
EXPLICIT_ENV_VAR = "AI_STUDIO_ENV_FILE"

#: Avertissement ``AI_STUDIO_ENV_FILE`` invalide déjà émis (une fois/processus).
_explicit_warning_emitted = False


def _config_dir() -> Path:
    """Dossier de configuration utilisateur (même dossier que ``settings.toml``).

    Returns:
        ``$XDG_CONFIG_HOME/ai-studio`` ou ``~/.config/ai-studio`` (Windows :
        ``%USERPROFILE%\\.config\\ai-studio``).
    """
    return settings_path().parent


def _collect_env_files() -> tuple[list[Path], bool]:
    """Fichiers ``.env`` à charger, du plus faible au plus fort, + alerte explicite.

    Returns:
        Tuple ``(fichiers, explicite_invalide)`` : fichiers ordonnés du plus
        faible au plus fort (config utilisateur, parents du cwd du plus loin au
        plus proche, puis ``AI_STUDIO_ENV_FILE``) ; ``explicite_invalide`` vrai
        si ``AI_STUDIO_ENV_FILE`` est défini mais absent/illisible.
    """
    fichiers: list[Path] = []
    config_env = _config_dir() / _ENV_FILENAME
    if config_env.is_file():
        fichiers.append(config_env)

    cwd = Path.cwd()
    chaine: list[Path] = []
    for dossier in (cwd, *cwd.parents):
        candidat = dossier / _ENV_FILENAME
        if candidat.is_file():
            chaine.append(candidat)
    fichiers.extend(reversed(chaine))  # racine → cwd (le plus proche gagne)

    explicite_invalide = False
    brut = os.environ.get(EXPLICIT_ENV_VAR, "").strip()
    if brut:
        explicite = Path(brut).expanduser()
        if explicite.is_file():
            fichiers.append(explicite)
        else:
            explicite_invalide = True
    return fichiers, explicite_invalide


def _warn_explicit_invalid() -> None:
    """Émet une fois par processus l'avertissement ``AI_STUDIO_ENV_FILE``."""
    global _explicit_warning_emitted
    if _explicit_warning_emitted:
        return
    _explicit_warning_emitted = True
    print(
        f"Avertissement : {EXPLICIT_ENV_VAR} pointe vers un fichier absent ou "
        "illisible — ignoré.",
        file=sys.stderr,
    )


def charger_env() -> None:
    """Charge les secrets ``.env`` dans ``os.environ`` sans jamais l'écraser.

    Idempotent. Précédence entre fichiers : ``AI_STUDIO_ENV_FILE`` >
    ``.env`` du ``cwd`` le plus proche > ``.env`` du dossier de config
    utilisateur ; les variables déjà présentes dans le processus gagnent
    toujours. Encodage UTF-8 explicite (fins de ligne CRLF gérées).
    """
    fichiers, explicite_invalide = _collect_env_files()
    if explicite_invalide:
        _warn_explicit_invalid()

    fusion: dict[str, str] = {}
    for chemin in fichiers:
        try:
            valeurs = dotenv_values(chemin, encoding="utf-8")
        except (OSError, ValueError):
            continue
        for cle, valeur in valeurs.items():
            if valeur is not None:
                fusion[cle] = valeur

    presents = set(os.environ)
    for cle, valeur in fusion.items():
        if cle not in presents:
            os.environ[cle] = valeur


def _providers_env_names(settings_file: Path) -> dict[str, list[str]]:
    """Variables ``api_key_env`` déclarées dans ``settings.toml`` (lecture tolérante).

    Args:
        settings_file: chemin du fichier de settings utilisateur.

    Returns:
        Mapping ``variable_env -> [provider_id, ...]`` (vide si settings
        absent/illisible ou sans provider concerné).
    """
    try:
        data = tomllib.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    providers = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(providers, dict):
        return {}
    resultat: dict[str, list[str]] = {}
    for provider_id, spec in providers.items():
        if provider_id == "default" or not isinstance(spec, dict):
            continue
        env_name = spec.get("api_key_env")
        if isinstance(env_name, str) and env_name.strip():
            resultat.setdefault(env_name.strip(), []).append(str(provider_id))
    return resultat


def _example_content(settings_file: Path) -> str:
    """Construit le contenu commenté de ``.env.example``.

    Args:
        settings_file: chemin du fichier de settings utilisateur.

    Returns:
        Contenu texte du modèle (aucune valeur de secret).
    """
    lignes = [
        "# Exemple de secrets AI Studio — copier vers .env puis renseigner.",
        "#   cp .env.example .env",
        "#   chmod 600 .env  (recommandé sous Linux/macOS)",
        "# Ne jamais committer vos vraies clés.",
        "",
        "# Web (Tavily)",
        "TAVILY_API_KEY=",
    ]
    for env_name, providers in sorted(_providers_env_names(settings_file).items()):
        if env_name == "TAVILY_API_KEY":
            continue
        lignes.extend(
            [
                "",
                f"# Provider {', '.join(providers)}",
                f"{env_name}=",
            ]
        )
    return "\n".join(lignes) + "\n"


def assurer_env_example() -> Path | None:
    """Crée ``.env.example`` au premier lancement (best-effort, jamais écrasé).

    Crée ``<config>/ai-studio/.env.example`` uniquement si ni ``.env`` ni
    ``.env.example`` n'existent ; ne crée jamais de ``.env``. Toute erreur
    d'écriture est ignorée (l'application continue sans échec).

    Returns:
        Chemin du fichier créé, ou ``None`` s'il existait déjà / n'a pas pu
        être créé.
    """
    config_dir = _config_dir()
    env_path = config_dir / _ENV_FILENAME
    example_path = config_dir / _EXAMPLE_FILENAME
    if env_path.exists() or example_path.exists():
        return None
    try:
        config_dir.mkdir(parents=True, exist_ok=True)
        example_path.write_text(
            _example_content(settings_path()), encoding="utf-8", newline="\n"
        )
    except OSError:
        return None
    return example_path
