"""Brique settings : chemins de configuration utilisateur et réglages de session.

Deux rôles (cf. ``docs/CONFIG.md``) :

- **Chemins de configuration** dérivés au runtime, sans constante en dur ni
  fallback legacy : settings utilisateur ``$XDG_CONFIG_HOME/ai-studio/settings.toml``
  (défaut ``~/.config/ai-studio/settings.toml``), chats
  ``$XDG_DATA_HOME/ai-studio/chats/``, runs TheRing ``~/thering-runs``
  (``AI_STUDIO_RUNS_DIR``). Config absente → :class:`SettingsError` explicite avec
  exemple minimal ;
- **Réglages de session** (ex-``core.settings`` du legacy) : application des
  réglages de session (``/set``) et vocabulaire canonique du thinking
  (:data:`THINKING_VALUES`). La lecture des défauts serveur
  (``get_settings_defaults``) arrive avec ``core/client.py`` (T02).
"""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

from ai_studio.core.contracts import ChatError, ChatSession

#: Nom du répertoire de config/état de l'application (XDG).
APP_DIRNAME = "ai-studio"

#: Valeurs canoniques du thinking (booléen normalisé off/on ou niveaux).
THINKING_VALUES = ("off", "on", "minimal", "low", "medium", "high", "xhigh", "max")

#: Exemple minimal de settings utilisateur (message d'erreur config absente).
MINIMAL_SETTINGS_EXAMPLE = (
    '[providers]\ndefault = "ollama"\n\n'
    "[providers.ollama]\n"
    'kind = "ollama-native"\n'
    'default_model = "gemma4:e4b"'
)


class SettingsError(Exception):
    """Configuration utilisateur absente ou invalide (échec explicite)."""


def _xdg_dir(env_var: str, default_parts: tuple[str, ...]) -> Path:
    """Répertoire XDG : variable d'environnement si définie, sinon défaut home."""
    raw = os.environ.get(env_var)
    base = Path(raw).expanduser() if raw else Path.home().joinpath(*default_parts)
    return base


def settings_path() -> Path:
    """Chemin des settings utilisateur (``$XDG_CONFIG_HOME/ai-studio/settings.toml``).

    Returns:
        Chemin résolu au runtime (aucun fallback legacy).
    """
    return _xdg_dir("XDG_CONFIG_HOME", (".config",)) / APP_DIRNAME / "settings.toml"


def chats_dir() -> Path:
    """Répertoire des conversations sauvegardées (``$XDG_DATA_HOME/ai-studio/chats``).

    Returns:
        Chemin résolu au runtime (aucun fallback legacy).
    """
    return _xdg_dir("XDG_DATA_HOME", (".local", "share")) / APP_DIRNAME / "chats"


def runs_dir() -> Path:
    """Répertoire racine des runs TheRing (``AI_STUDIO_RUNS_DIR`` ou ``~/thering-runs``).

    Returns:
        Chemin résolu au runtime.
    """
    raw = os.environ.get("AI_STUDIO_RUNS_DIR")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / "thering-runs"


def require_settings_file(path: Path | None = None) -> Path:
    """Valide la présence du fichier de settings, sinon lève une erreur explicite.

    Args:
        path: chemin à vérifier ; défaut : :func:`settings_path`.

    Returns:
        Le chemin du fichier existant.

    Raises:
        SettingsError: fichier absent — message avec chemin et exemple minimal.
    """
    target = settings_path() if path is None else path
    if not target.is_file():
        raise SettingsError(
            f"settings absent ({target}) — créer le fichier de configuration "
            f"(voir docs/CONFIG.md), par exemple :\n{MINIMAL_SETTINGS_EXAMPLE}"
        )
    return target


def _parse_int(value: str, name: str, expected: str) -> int:
    """Parse un entier pour un réglage de session.

    Args:
        value: Valeur saisie, sous forme de texte.
        name: Nom du paramètre (message d'erreur).
        expected: Description du format attendu (message d'erreur).

    Returns:
        L'entier parsé.

    Raises:
        ChatError: Valeur non parsable en entier.
    """
    try:
        return int(value)
    except ValueError:
        raise ChatError(
            f"valeur invalide pour {name} : {value!r} (attendu : {expected})."
        ) from None


def _parse_float(value: str, name: str, expected: str) -> float:
    """Parse un flottant fini pour un réglage de session.

    Args:
        value: Valeur saisie, sous forme de texte.
        name: Nom du paramètre (message d'erreur).
        expected: Description du format attendu (message d'erreur).

    Returns:
        Le flottant parsé (fini).

    Raises:
        ChatError: Valeur non parsable ou non finie (``nan``, ``inf``).
    """
    try:
        parsed = float(value)
    except ValueError:
        raise ChatError(
            f"valeur invalide pour {name} : {value!r} (attendu : {expected})."
        ) from None
    if not math.isfinite(parsed):
        raise ChatError(
            f"valeur invalide pour {name} : {value!r} (attendu : {expected})."
        )
    return parsed


def get_settings_defaults(
    chat_url: str, token: str | None = None, timeout: float = 10.0
) -> dict[str, Any]:
    """Lit les défauts partagés configurés côté serveur (``GET /settings``).

    L'endpoint renvoie ``{"shared": bool, "defaults": {...}}`` ; ``defaults``
    ne contient que les clés configurées (ex. ``temperature``,
    ``reasoning_effort``). S'il est vide, les défauts effectifs viennent de la
    config du modèle et ne sont pas exposés par l'API.

    Args:
        chat_url: URL du endpoint chat/completions.
        token: Jeton Bearer optionnel.
        timeout: Délai maximum de la requête, en secondes.

    Returns:
        Le dict ``defaults`` (éventuellement vide).

    Raises:
        ChatError: Serveur injoignable, HTTP en erreur ou JSON invalide.
    """
    from ai_studio.core.client import _endpoint, _get_json

    payload = _get_json(_endpoint(chat_url, "/settings"), token, timeout)
    defaults = payload.get("defaults")
    return defaults if isinstance(defaults, dict) else {}


def apply_setting(session: ChatSession, name: str, raw: str) -> str:
    """Applique un réglage de session à la volée (``/set <paramètre> <valeur>``).

    Paramètres et bornes : ``temperature`` (0–2), ``max_tokens`` (> 0),
    ``timeout`` (secondes > 0), ``max_history`` (≥ 0). Le thinking est réglé par
    le CLI via la fabrique (valeurs canoniques du descripteur du modèle).

    Args:
        session: Session de chat à modifier.
        name: Nom du paramètre.
        raw: Valeur saisie, sous forme de texte.

    Returns:
        Message de confirmation (valeur appliquée).

    Raises:
        ChatError: Paramètre inconnu, valeur non parsable ou hors bornes — la
            session reste inchangée dans tous les cas.
    """
    key = name.strip().lower()
    value = raw.strip()
    if key == "temperature":
        parsed = _parse_float(value, key, "un nombre entre 0 et 2")
        if not 0.0 <= parsed <= 2.0:
            raise ChatError(f"temperature hors bornes : {parsed} (attendu 0–2).")
        session.temperature = parsed
        return f"temperature = {parsed}"
    if key == "max_tokens":
        parsed = _parse_int(value, key, "un entier supérieur à 0")
        if parsed <= 0:
            raise ChatError(f"max_tokens hors bornes : {parsed} (attendu > 0).")
        session.max_tokens = parsed
        return f"max_tokens = {parsed}"
    if key == "timeout":
        parsed = _parse_float(value, key, "un nombre de secondes supérieur à 0")
        if parsed <= 0:
            raise ChatError(f"timeout hors bornes : {parsed} (attendu > 0).")
        session.timeout = parsed
        return f"timeout = {parsed} s"
    if key == "max_history":
        parsed = _parse_int(value, key, "un entier supérieur ou égal à 0")
        if parsed < 0:
            raise ChatError(f"max_history hors bornes : {parsed} (attendu ≥ 0).")
        session.max_history = parsed
        return f"max_history = {parsed}"
    raise ChatError(
        f"paramètre inconnu : {name!r} "
        "(attendu : temperature, max_tokens, timeout, max_history)."
    )
