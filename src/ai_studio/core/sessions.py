"""Brique sessions : persistance des conversations (``/save``, ``/load``).

Listing, chargement et sauvegarde des sessions au format JSON dans le répertoire
des chats (``$XDG_DATA_HOME/ai-studio/chats/`` par défaut, cf.
:func:`ai_studio.core.settings.chats_dir`).

Dépendances internes autorisées : :mod:`ai_studio.core.contracts`
(:class:`ChatError`, :class:`ChatSession`, :class:`ChatMessage`) et
:mod:`ai_studio.core.settings` (:data:`THINKING_VALUES`, valeurs canoniques du
thinking).
"""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ai_studio.core.contracts import ChatError, ChatMessage, ChatSession
from ai_studio.core.settings import THINKING_VALUES, chats_dir

#: Répertoire de destination des conversations sauvegardées (``/save``).
DEFAULT_CHATS_DIR = chats_dir()

#: Format horodaté des noms de conversation par défaut.
CHAT_NAME_FMT = "%Y-%m-%d_%H%M%S"


@dataclass(frozen=True)
class SavedChatInfo:
    """Résumé d'une conversation sauvegardée (listing de ``/load``).

    Attributes:
        name: Nom de fichier sans l'extension ``.json``.
        saved_at: Horodatage ISO lu dans le fichier ; ``None`` si illisible.
    """

    name: str
    saved_at: str | None


def list_sessions(directory: str | Path | None = None) -> list[SavedChatInfo]:
    """Liste les conversations sauvegardées (nom + date), plus récentes d'abord.

    Args:
        directory: Répertoire à parcourir ; défaut :data:`DEFAULT_CHATS_DIR`.

    Returns:
        Listes de :class:`SavedChatInfo` triées par date décroissante (les
        fichiers illisibles en fin de liste, date inconnue) ; liste vide si le
        répertoire n'existe pas.
    """
    base = DEFAULT_CHATS_DIR if directory is None else Path(directory)
    if not base.is_dir():
        return []
    infos: list[SavedChatInfo] = []
    for path in sorted(base.glob("*.json")):
        saved_at: str | None = None
        try:
            data: object = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict):
            raw = data.get("saved_at")
            if isinstance(raw, str):
                saved_at = raw
        infos.append(SavedChatInfo(name=path.stem, saved_at=saved_at))
    infos.sort(key=lambda info: (info.saved_at or "", info.name), reverse=True)
    return infos


def load_session(
    session: ChatSession, name: str, directory: str | Path | None = None
) -> None:
    """Restaure une conversation sauvegardée dans la session courante.

    Restaure les messages (y compris les tours tools — assistant avec
    ``tool_calls``, messages ``tool`` avec ``tool_call_id`` ; les fichiers
    pré-tools se chargent inchangés) puis les paramètres présents dans le
    fichier (modèle, prompt système, fenêtre d'historique, température,
    plafond de tokens, effort de raisonnement, timeout) ; les clés absentes
    conservent les valeurs courantes. Le jeton n'est jamais lu. En cas
    d'erreur, la session est inchangée : le fichier est intégralement validé
    avant toute mutation.

    Args:
        session: Session à muter en cas de succès.
        name: Nom de conversation (extension ``.json`` facultative).
        directory: Répertoire de recherche ; défaut :data:`DEFAULT_CHATS_DIR`.

    Raises:
        ChatError: Nom invalide, fichier introuvable, JSON invalide ou format
            de conversation invalide.
    """
    filename = _chat_filename(name)
    base = DEFAULT_CHATS_DIR if directory is None else Path(directory)
    path = base / filename
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ChatError(f"conversation introuvable : {name!r}.") from exc
    except OSError as exc:
        raise ChatError(f"lecture impossible ({path}) : {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ChatError(f"JSON invalide ({path}) : {exc}") from exc
    if not isinstance(data, dict):
        raise ChatError(f"format invalide ({path}) : objet JSON attendu.")
    messages_raw = data.get("messages")
    if not isinstance(messages_raw, list) or not messages_raw:
        raise ChatError(
            f"format invalide ({path}) : « messages » attendu (liste non vide)."
        )
    messages: list[ChatMessage] = []
    for item in messages_raw:
        if not isinstance(item, dict):
            raise ChatError(f"format invalide ({path}) : message non-objet.")
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant", "system", "tool") or not isinstance(
            content, str
        ):
            raise ChatError(
                f"format invalide ({path}) : rôle ou contenu de message invalide."
            )
        tool_calls = _load_tool_calls(item, path)
        tool_call_id: str | None = None
        if role == "tool":
            candidate = item.get("tool_call_id")
            if not isinstance(candidate, str) or not candidate:
                raise ChatError(
                    f"format invalide ({path}) : message « tool » sans tool_call_id."
                )
            tool_call_id = candidate
        messages.append(
            ChatMessage(role, content, tool_calls=tool_calls, tool_call_id=tool_call_id)
        )
    params = data.get("params")
    if not isinstance(params, dict):
        raise ChatError(f"format invalide ({path}) : « params » attendu (objet).")

    model = params.get("model", session.model)
    if not isinstance(model, str) or not model:
        raise ChatError(f"paramètre invalide ({path}) : « model ».")
    system_prompt = params.get("system_prompt", session.system_prompt)
    if system_prompt is not None and not isinstance(system_prompt, str):
        raise ChatError(f"paramètre invalide ({path}) : « system_prompt ».")
    max_history = params.get("max_history", session.max_history)
    if (
        not isinstance(max_history, int)
        or isinstance(max_history, bool)
        or max_history < 0
    ):
        raise ChatError(f"paramètre invalide ({path}) : « max_history ».")
    temperature = params.get("temperature", session.temperature)
    if temperature is not None and (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not math.isfinite(temperature)
        or not 0 <= temperature <= 2
    ):
        raise ChatError(f"paramètre invalide ({path}) : « temperature ».")
    max_tokens = params.get("max_tokens", session.max_tokens)
    if max_tokens is not None and (
        not isinstance(max_tokens, int)
        or isinstance(max_tokens, bool)
        or max_tokens <= 0
    ):
        raise ChatError(f"paramètre invalide ({path}) : « max_tokens ».")
    thinking = params.get("thinking", session.thinking)
    if thinking is not None and (
        not isinstance(thinking, str) or thinking not in THINKING_VALUES
    ):
        raise ChatError(f"paramètre invalide ({path}) : « thinking ».")
    timeout_s = params.get("timeout_s", session.timeout)
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or not math.isfinite(timeout_s)
        or timeout_s <= 0
    ):
        raise ChatError(f"paramètre invalide ({path}) : « timeout_s ».")

    session.history = messages
    session.model = model
    session.system_prompt = system_prompt
    session.max_history = max_history
    session.temperature = float(temperature) if temperature is not None else None
    session.max_tokens = max_tokens
    session.thinking = thinking
    session.timeout = float(timeout_s)
    session._trim_history()


def _load_tool_calls(item: dict[str, Any], path: Path) -> list[dict[str, Any]] | None:
    """Valide le champ optionnel ``tool_calls`` d'un message sauvegardé.

    Chaque appel doit porter ``id``, ``function.name`` et ``function.arguments``
    en chaînes (forme OpenAI produite par :meth:`ChatMessage.to_payload`).

    Args:
        item: Message JSON lu dans le fichier de conversation.
        path: Chemin du fichier (messages d'erreur).

    Returns:
        La liste d'appels d'outils, ou ``None`` si le champ est absent ou vide.

    Raises:
        ChatError: Champ présent mais invalide.
    """
    raw = item.get("tool_calls")
    if raw is None:
        return None
    if not isinstance(raw, list):
        raise ChatError(f"format invalide ({path}) : « tool_calls » attendu (liste).")
    calls: list[dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ChatError(f"format invalide ({path}) : tool_call non-objet.")
        call_id = entry.get("id")
        function = entry.get("function")
        if not isinstance(call_id, str) or not isinstance(function, dict):
            raise ChatError(
                f"format invalide ({path}) : tool_call sans id ou function."
            )
        name = function.get("name")
        arguments = function.get("arguments")
        if not isinstance(name, str) or not isinstance(arguments, str):
            raise ChatError(
                f"format invalide ({path}) : tool_call sans name ou arguments."
            )
        calls.append(entry)
    return calls or None


def _chat_filename(name: str | None) -> str:
    """Valide un nom de conversation et renvoie le nom de fichier final.

    Args:
        name: Nom saisi (extension ``.json`` facultative) ou ``None`` pour un
            nom horodaté par défaut.

    Returns:
        Nom de fichier se terminant par ``.json``.

    Raises:
        ChatError: Nom vide, séparateur de chemin ou ``.``/``..``.
    """
    if name is None:
        return f"{datetime.now().strftime(CHAT_NAME_FMT)}.json"
    cleaned = name.strip()
    if not cleaned or cleaned in {".", ".."} or "/" in cleaned or "\\" in cleaned:
        raise ChatError(f"nom de conversation invalide : {name!r}.")
    return cleaned if cleaned.endswith(".json") else f"{cleaned}.json"


def chat_path(name: str, directory: str | Path | None = None) -> Path:
    """Renvoie le chemin du fichier d'une conversation, nom validé.

    Utile pour vérifier l'existence d'une sauvegarde sans la charger
    (résolution de ``/load``). Le nom passe par la même validation que
    :func:`save_session`.

    Args:
        name: Nom de conversation (extension ``.json`` facultative).
        directory: Répertoire de recherche ; défaut :data:`DEFAULT_CHATS_DIR`.

    Returns:
        Chemin attendu du fichier de conversation.

    Raises:
        ChatError: Nom de conversation invalide.
    """
    base = DEFAULT_CHATS_DIR if directory is None else Path(directory)
    return base / _chat_filename(name)


def save_session(
    session: ChatSession,
    directory: str | Path | None = None,
    name: str | None = None,
) -> Path:
    """Persiste la conversation courante en JSON (lisible, ``indent=2``).

    Sérialise l'historique des messages (y compris les tours tools : champs
    ``tool_calls`` / ``tool_call_id`` additifs) et les paramètres de session
    (modèle, prompt système, fenêtre d'historique, température, plafond de
    tokens, thinking canonique, timeout). Le jeton d'authentification n'est
    jamais sérialisé. Le répertoire de destination est créé s'il absent.

    Args:
        session: Session de chat à persister.
        directory: Répertoire de destination ; défaut :data:`DEFAULT_CHATS_DIR`.
        name: Nom de fichier (extension ``.json`` facultative) ; défaut :
            horodaté :data:`CHAT_NAME_FMT`.

    Returns:
        Chemin du fichier écrit.

    Raises:
        ChatError: Historique vide, nom invalide, répertoire non inscriptible
            ou écriture impossible.
    """
    if not session.history:
        raise ChatError("aucune conversation à sauvegarder.")
    base = DEFAULT_CHATS_DIR if directory is None else Path(directory)
    filename = _chat_filename(name)
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ChatError(f"répertoire non inscriptible ({base}) : {exc}") from exc
    path = base / filename
    payload: dict[str, Any] = {
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "params": {
            "model": session.model,
            "system_prompt": session.system_prompt,
            "max_history": session.max_history,
            "temperature": session.temperature,
            "max_tokens": session.max_tokens,
            "thinking": session.thinking,
            "timeout_s": session.timeout,
        },
        "messages": [message.to_payload() for message in session.history],
    }
    try:
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError as exc:
        raise ChatError(f"écriture impossible ({path}) : {exc}") from exc
    return path
