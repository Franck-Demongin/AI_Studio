"""Persistance inter-runs de la conversation de l'agent (ETUDE-003 §3.2).

Seule brique structurelle du mode autonome : sérialiser l'historique de
l'agent entre deux activations (réveils) et le recharger au suivant. Le design
« historique seul » (§5.0) fait de l'historique l'unique mémoire de l'agent —
elle croît monotoniquement, ce module en rend la persistance possible.

Format : JSONL, un message par ligne (``role``, ``content``, et
``tool_calls``/``tool_call_id`` quand présents). **Échec fermé** (:exception:
``PersistenceError``) sur fichier absent ou corrompu : un historique tronqué ou
illisible ne doit jamais être rejoué comme s'il était complet.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ai_studio.core.contracts import ChatMessage

#: Rôles admis dans un historique persisté (cf. :class:`ChatMessage`).
_ROLES = ("system", "user", "assistant", "tool")


class PersistenceError(Exception):
    """Historique absent ou corrompu — échec fermé (jamais de repli silencieux)."""


def save_history(path: Path, messages: Sequence[ChatMessage]) -> None:
    """Sérialise l'historique complet (JSONL, un message par ligne).

    Écriture intégrale (pas append) : l'historique étant monotone, réécrire le
    fichier entier à chaque activation garantit qu'aucun message tronqué ne
    survit. Les champs ``tool_calls``/``tool_call_id`` ne sont écrits que
    s'ils sont non vides (symétrique de :meth:`ChatMessage.to_payload`).

    PRD-024/T03 : écriture **atomique** — fichier temporaire dans le même dossier puis
    :func:`os.replace` (la cible n'est jamais visible tronquée ; pas de ``fsync``).

    Args:
        path: chemin du fichier JSONL (créé si absent, parents inclus).
        messages: historique complet de l'agent (ordre conservé).

    Raises:
        OSError: écriture disque impossible.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            for message in messages:
                record: dict[str, Any] = {
                    "role": message.role,
                    "content": message.content,
                }
                if message.tool_calls:
                    record["tool_calls"] = message.tool_calls
                if message.tool_call_id:
                    record["tool_call_id"] = message.tool_call_id
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def load_history(path: Path) -> list[ChatMessage]:
    """Recharge un historique persisté (échec fermé si absent ou corrompu).

    Args:
        path: chemin du fichier JSONL.

    Returns:
        Liste de :class:`ChatMessage` dans l'ordre du fichier.

    Raises:
        PersistenceError: fichier absent, ligne invalide (JSON non parsable,
            rôle inconnu, ``content`` non-chaîne, ``tool_calls`` non-liste).
    """
    path = Path(path)
    if not path.is_file():
        raise PersistenceError(f"historique absent : {path}")
    messages: list[ChatMessage] = []
    with path.open("r", encoding="utf-8") as handle:
        for numero, ligne in enumerate(handle, start=1):
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                brut = json.loads(ligne)
            except json.JSONDecodeError as exc:
                raise PersistenceError(
                    f"ligne {numero} : JSON invalide ({exc})"
                ) from exc
            if not isinstance(brut, dict):
                raise PersistenceError(f"ligne {numero} : objet JSON attendu")
            role = brut.get("role")
            content = brut.get("content")
            if role not in _ROLES:
                raise PersistenceError(f"ligne {numero} : rôle invalide {role!r}")
            if not isinstance(content, str):
                raise PersistenceError(f"ligne {numero} : content non-chaîne")
            tool_calls = brut.get("tool_calls")
            if tool_calls is not None and not isinstance(tool_calls, list):
                raise PersistenceError(f"ligne {numero} : tool_calls non-liste")
            tool_call_id = brut.get("tool_call_id")
            messages.append(
                ChatMessage(
                    role=str(role),
                    content=content,
                    tool_calls=tool_calls,
                    tool_call_id=tool_call_id
                    if isinstance(tool_call_id, str)
                    else None,
                )
            )
    return messages
