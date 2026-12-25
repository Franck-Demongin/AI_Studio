"""Tests unitaires de la brique client (PRD-008 / TICKET-03).

Cible : :mod:`ai_studio.core.client` — extracteurs tool calls, assemblage
des fragments SSE et phases ``tool_call`` de :func:`send_events`. Serveur
simulé (fixtures), sans HTTP réel.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Self

import pytest

from ai_studio.core.client import (
    StreamEvent,
    ToolCallAccumulator,
    extract_finish_reason,
    extract_tool_calls,
    send_events,
)
from ai_studio.core.contracts import ChatSession


class _FakeSseResponse:
    """Réponse SSE factuelle : lignes de bytes itérables + contexte manager."""

    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def __iter__(self) -> object:
        return iter(self._lines)


def _line(payload: dict[str, Any]) -> bytes:
    """Construit une ligne SSE ``data:`` à partir d'un payload JSON."""
    return ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8")


def _patch_sse(monkeypatch: pytest.MonkeyPatch, lines: list[bytes]) -> None:
    """Remplace ``urllib.request.urlopen`` par la réponse SSE fournie."""
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout=0.0: _FakeSseResponse(lines),
    )


# --- Extracteurs --------------------------------------------------------------


def test_extract_tool_calls_normalise_fragments() -> None:
    chunk = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 1,
                            "id": "call_9",
                            "type": "function",
                            "function": {"name": "calcul", "arguments": '{"a": '},
                        }
                    ]
                }
            }
        ]
    }
    assert extract_tool_calls(chunk) == [
        {"index": 1, "id": "call_9", "name": "calcul", "arguments": '{"a": '}
    ]


def test_extract_tool_calls_absent() -> None:
    assert extract_tool_calls({"choices": [{"delta": {"content": "x"}}]}) is None
    assert extract_tool_calls({"choices": [{"delta": {"tool_calls": []}}]}) is None
    assert extract_tool_calls({"choices": []}) is None
    assert extract_tool_calls({}) is None


def test_extract_finish_reason() -> None:
    assert (
        extract_finish_reason({"choices": [{"finish_reason": "tool_calls"}]})
        == "tool_calls"
    )
    assert extract_finish_reason({"choices": [{"delta": {}}]}) is None
    assert extract_finish_reason({}) is None


# --- Assemblage ----------------------------------------------------------------


def test_accumulator_multifragments_un_appel() -> None:
    acc = ToolCallAccumulator()
    acc.add([{"index": 0, "id": "c1", "name": "calcul", "arguments": '{"expr'}])
    acc.add([{"index": 0, "id": None, "name": None, "arguments": 'ession": "2+2'}])
    acc.add([{"index": 0, "id": None, "name": None, "arguments": '"}'}])
    assert acc.completed() == [
        {
            "id": "c1",
            "type": "function",
            "function": {"name": "calcul", "arguments": '{"expression": "2+2"}'},
        }
    ]
    assert acc.name_of(0) == "calcul"
    assert acc.name_of(1) == ""


def test_accumulator_appels_multiples_dans_ordre_index() -> None:
    acc = ToolCallAccumulator()
    acc.add([{"index": 1, "id": "c2", "name": "b", "arguments": "1"}])
    acc.add([{"index": 0, "id": "c1", "name": "a", "arguments": "0"}])
    completed = acc.completed()
    assert [call["id"] for call in completed] == ["c1", "c2"]
    assert [call["function"]["name"] for call in completed] == ["a", "b"]


# --- send_events : phases tool_call -------------------------------------------


def test_send_events_tool_call_phase_et_finish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reasoning + tool call multi-fragments + finish_reason tool_calls."""
    lines = [
        _line({"choices": [{"delta": {"role": "assistant", "content": ""}}]}),
        _line({"choices": [{"delta": {"reasoning_content": "hmm"}}]}),
        _line(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "heure_locale",
                                        "arguments": '{"fuseau": ',
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        _line(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "function": {"arguments": '"Europe/Paris"}'},
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        _line({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}),
        _line({"usage": {"prompt_tokens": 10, "completion_tokens": 6}}),
        b"data: [DONE]\n\n",
    ]
    _patch_sse(monkeypatch, lines)
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    events = list(send_events(session, "heure ?"))
    assert [event.phase for event in events] == [
        "reasoning",
        "tool_call",
        "tool_call",
    ]
    tool_events = [event for event in events if event.phase == "tool_call"]
    assert "".join(event.text for event in tool_events) == '{"fuseau": "Europe/Paris"}'
    assert all(event.name == "heure_locale" for event in tool_events)
    assert session.last_finish_reason == "tool_calls"
    assert session.last_tool_calls == [
        {
            "id": "call_1",
            "type": "function",
            "function": {
                "name": "heure_locale",
                "arguments": '{"fuseau": "Europe/Paris"}',
            },
        }
    ]
    assistant = session.history[-1]
    assert assistant.role == "assistant"
    assert assistant.content == ""
    assert assistant.tool_calls == session.last_tool_calls
    stats = session.last_stats
    assert stats is not None
    assert stats.prompt_tokens == 10


def test_send_events_tour_tools_pur_sans_contenu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un tour uniquement tool calls (aucun contenu) ne lève pas d'erreur."""
    lines = [
        _line(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "c1",
                                    "type": "function",
                                    "function": {
                                        "name": "calcul",
                                        "arguments": '{"expression": "2+2"}',
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        _line({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}),
        b"data: [DONE]\n\n",
    ]
    _patch_sse(monkeypatch, lines)
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    events = list(send_events(session, "2+2 ?"))
    assert [event.phase for event in events] == ["tool_call"]
    assert session.last_finish_reason == "tool_calls"
    assert session.last_tool_calls[0]["function"]["arguments"] == (
        '{"expression": "2+2"}'
    )
    assert session.history[-1].content == ""
    assert session.history[-1].tool_calls is not None


def test_send_events_sans_tool_calls_champs_vides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tour classique : last_tool_calls vide, finish_reason exposé, pas de tool_calls."""
    lines = [
        _line({"choices": [{"delta": {"content": "bonjour"}}]}),
        _line({"choices": [{"delta": {}, "finish_reason": "stop"}]}),
        b"data: [DONE]\n\n",
    ]
    _patch_sse(monkeypatch, lines)
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    events = list(send_events(session, "salut"))
    assert [event.phase for event in events] == ["content"]
    assert session.last_tool_calls == []
    assert session.last_finish_reason == "stop"
    assert session.history[-1].tool_calls is None
    assert StreamEvent("content", "x").name is None
