"""Tests unitaires de la brique sessions (PRD-008 / TICKET-04).

Cible : :mod:`ai_studio.core.sessions` — persistance des tours tools
(assistant avec ``tool_calls``, messages ``tool``) et rétrocompatibilité avec
les fichiers pré-tools. Sans serveur.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_studio.core.contracts import ChatError, ChatMessage, ChatSession
from ai_studio.core.sessions import load_session, save_session


def _session_with_tool_turns() -> ChatSession:
    """Session de test : un tour tools complet (appel + résultat)."""
    session = ChatSession(url="http://srv:8080/v1/chat/completions", model="m1")
    session.history = [
        ChatMessage("user", "heure à Paris ?"),
        ChatMessage(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "heure_locale",
                        "arguments": '{"fuseau": "Europe/Paris"}',
                    },
                }
            ],
        ),
        ChatMessage(
            "tool",
            "2026-12-14 12:00:00 (Europe/Paris)",
            tool_call_id="call_1",
        ),
        ChatMessage("assistant", "Il est midi à Paris."),
    ]
    return session


def test_round_trip_tours_tools(tmp_path: Path) -> None:
    """Save/load préserve les tours tools ; re-sérialisation stable."""
    source = _session_with_tool_turns()
    path = save_session(source, directory=tmp_path, name="tools.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["messages"][1]["tool_calls"][0]["function"]["name"] == "heure_locale"
    assert data["messages"][2]["tool_call_id"] == "call_1"

    target = ChatSession(url="http://srv:8080/v1/chat/completions")
    load_session(target, "tools.json", directory=tmp_path)
    assert target.history == source.history

    path2 = save_session(target, directory=tmp_path, name="tools2.json")
    assert json.loads(path2.read_text(encoding="utf-8"))["messages"] == data["messages"]


def test_chargement_fixture_pre_tools(tmp_path: Path) -> None:
    """Un fichier pré-tools (role/content seuls) se charge inchangé."""
    fixture = {
        "saved_at": "2026-12-01T10:00:00",
        "params": {"model": "m1"},
        "messages": [
            {"role": "user", "content": "bonjour"},
            {"role": "assistant", "content": "salut"},
        ],
    }
    (tmp_path / "ancien.json").write_text(json.dumps(fixture), encoding="utf-8")
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    load_session(session, "ancien.json", directory=tmp_path)
    assert session.history == [
        ChatMessage("user", "bonjour"),
        ChatMessage("assistant", "salut"),
    ]
    assert all(
        message.tool_calls is None and message.tool_call_id is None
        for message in session.history
    )


def test_message_tool_sans_tool_call_id_leve(tmp_path: Path) -> None:
    """Un message ``tool`` sans ``tool_call_id`` est refusé (fichier invalide)."""
    fixture = {
        "saved_at": "2026-12-01T10:00:00",
        "params": {},
        "messages": [{"role": "tool", "content": "résultat"}],
    }
    (tmp_path / "invalide.json").write_text(json.dumps(fixture), encoding="utf-8")
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    with pytest.raises(ChatError, match="tool_call_id"):
        load_session(session, "invalide.json", directory=tmp_path)


def test_tool_calls_invalide_leve(tmp_path: Path) -> None:
    """Un ``tool_calls`` sans ``function`` exploitable est refusé."""
    fixture = {
        "saved_at": "2026-12-01T10:00:00",
        "params": {},
        "messages": [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "c1"}],
            }
        ],
    }
    (tmp_path / "invalide2.json").write_text(json.dumps(fixture), encoding="utf-8")
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    with pytest.raises(ChatError, match="tool_call"):
        load_session(session, "invalide2.json", directory=tmp_path)
