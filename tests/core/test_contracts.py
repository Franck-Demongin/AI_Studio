"""Tests unitaires du client de chat de base (sans serveur ni GPU).

Cible : :mod:`ai_studio.core.contracts` (ex-``chat_base``), contrats de transport.
"""

from __future__ import annotations

import math

from ai_studio.core.contracts import (
    ChatMessage,
    ChatSession,
    ChatStats,
    extract_delta,
    extract_message,
    extract_usage,
    sse_chunks,
)


def test_sse_chunks_parses_data_lines_and_stops_on_done() -> None:
    lines = [
        b'data: {"choices": [{"delta": {"content": "a"}}]}',
        b"",
        b"data: [DONE]",
        b'data: {"after": true}',
    ]
    chunks = list(sse_chunks(iter(lines)))
    assert chunks == [{"choices": [{"delta": {"content": "a"}}]}]


def test_sse_chunks_skips_invalid_json_and_non_data_lines() -> None:
    lines = [b"data: {oops}", b"event: ping", b'data: {"ok": 1}']
    assert list(sse_chunks(iter(lines))) == [{"ok": 1}]


def test_extract_delta_stream_and_text_modes() -> None:
    assert extract_delta({"choices": [{"delta": {"content": "salut"}}]}) == "salut"
    assert extract_delta({"choices": [{"text": "bonjour"}]}) == "bonjour"
    assert extract_delta({"choices": [{"delta": {}}]}) is None
    assert extract_delta({"choices": []}) is None
    assert extract_delta({}) is None


def test_extract_usage_returns_none_when_absent() -> None:
    assert extract_usage({"usage": {"prompt_tokens": 5, "completion_tokens": 2}}) == (
        5,
        2,
    )
    assert extract_usage({}) == (None, None)
    assert extract_usage({"usage": None}) == (None, None)


def test_extract_message_non_stream() -> None:
    data = {"choices": [{"message": {"role": "assistant", "content": "bonjour"}}]}
    assert extract_message(data) == "bonjour"
    assert extract_message({"choices": []}) is None
    assert extract_message({}) is None


def test_messages_payload_includes_system_and_bounded_history() -> None:
    session = ChatSession(system_prompt="Tu es un assistant.", max_history=2)
    session.history = [ChatMessage("user", f"q{i}") for i in range(5)]
    payload = session.messages_payload()
    assert payload[0] == {"role": "system", "content": "Tu es un assistant."}
    assert [message["content"] for message in payload[1:]] == ["q3", "q4"]


def test_messages_payload_without_system_prompt() -> None:
    session = ChatSession()
    session.history = [ChatMessage("user", "bonjour")]
    assert session.messages_payload() == [{"role": "user", "content": "bonjour"}]


def test_request_payload_omits_unset_options_and_adds_usage_when_stream() -> None:
    session = ChatSession(temperature=0.0, max_tokens=64)
    payload = session.request_payload(stream=True)
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}
    assert payload["temperature"] == 0.0
    assert payload["max_tokens"] == 64
    assert "reasoning_effort" not in payload

    plain = session.request_payload(stream=False)
    assert plain["stream"] is False
    assert "stream_options" not in plain


def test_trim_history_keeps_last_messages() -> None:
    session = ChatSession(max_history=4)
    session.history = [ChatMessage("user", f"m{i}") for i in range(10)]
    session._trim_history()
    assert [message.content for message in session.history] == ["m6", "m7", "m8", "m9"]


def test_trim_history_disabled_keeps_everything() -> None:
    session = ChatSession(max_history=0)
    session.history = [ChatMessage("user", f"m{i}") for i in range(10)]
    session._trim_history()
    assert len(session.history) == 10


def test_stats_rates_and_nan_fallbacks() -> None:
    stats = ChatStats(
        prompt_tokens=100, completion_tokens=50, ttft_s=0.5, generation_span_s=1.0
    )
    assert stats.prefill_tokens_per_s == 200.0
    assert stats.generation_tokens_per_s == 50.0

    empty = ChatStats()
    assert math.isnan(empty.prefill_tokens_per_s)
    assert math.isnan(empty.generation_tokens_per_s)


def test_reset_clears_history() -> None:
    session = ChatSession()
    session.history = [ChatMessage("user", "bonjour")]
    session.reset()
    assert session.history == []


# --- PRD-008 : tours tools (payload additif, rétrocompatibilité) ------------


def test_chat_message_payload_additif_inchange_sans_champs_tools() -> None:
    """Sans champs tools, le payload est strictement l'ancien (repli préservé)."""
    assert ChatMessage("user", "bonjour").to_payload() == {
        "role": "user",
        "content": "bonjour",
    }


def test_chat_message_tool_calls_et_tool_call_id_serialises() -> None:
    assistant = ChatMessage(
        "assistant",
        "",
        tool_calls=[
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "calcul", "arguments": '{"expression": "2+2"}'},
            }
        ],
    )
    payload = assistant.to_payload()
    assert payload["role"] == "assistant"
    assert payload["content"] == ""
    assert payload["tool_calls"][0]["id"] == "call_1"
    assert "tool_call_id" not in payload

    resultat = ChatMessage("tool", "4", tool_call_id="call_1")
    assert resultat.to_payload() == {
        "role": "tool",
        "content": "4",
        "tool_call_id": "call_1",
    }


def test_request_payload_outils_present_avec_tool_choice_auto() -> None:
    tools = [{"type": "function", "function": {"name": "calcul"}}]
    payload = ChatSession(tools=tools).request_payload(stream=True)
    assert payload["tools"] == tools
    assert payload["tool_choice"] == "auto"

    sans = ChatSession().request_payload(stream=False)
    assert "tools" not in sans
    assert "tool_choice" not in sans


def test_messages_payload_round_trip_tours_tools() -> None:
    session = ChatSession(system_prompt="S")
    session.history = [
        ChatMessage("user", "combien font 2+2 ?"),
        ChatMessage(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "calcul", "arguments": "{}"},
                }
            ],
        ),
        ChatMessage("tool", "4", tool_call_id="call_1"),
        ChatMessage("assistant", "2 + 2 = 4."),
    ]
    payload = session.messages_payload()
    assert payload[0] == {"role": "system", "content": "S"}
    assert payload[2]["tool_calls"][0]["function"]["name"] == "calcul"
    assert payload[3]["tool_call_id"] == "call_1"
    assert payload[4] == {"role": "assistant", "content": "2 + 2 = 4."}


def test_trim_history_ne_commence_pas_sur_tool_orphelin() -> None:
    session = ChatSession(max_history=3)
    session.history = [
        ChatMessage("user", "q1"),
        ChatMessage("assistant", "", tool_calls=[{"id": "c1"}]),
        ChatMessage("tool", "r1", tool_call_id="c1"),
        ChatMessage("user", "q2"),
        ChatMessage("assistant", "a2"),
    ]
    session._trim_history()
    # Fenêtre de 3 : le message tool en tête est remonté avec son assistant
    # porteur des tool_calls (la fenêtre déborde d'un message).
    assert [message.role for message in session.history] == [
        "assistant",
        "tool",
        "user",
        "assistant",
    ]
    assert session.history[0].tool_calls == [{"id": "c1"}]


def test_trimmed_history_meme_garde_fenetre_tools() -> None:
    session = ChatSession(max_history=1)
    session.history = [
        ChatMessage("user", "q1"),
        ChatMessage("assistant", "", tool_calls=[{"id": "c1"}]),
        ChatMessage("tool", "r1", tool_call_id="c1"),
    ]
    tronque = session.trimmed_history()
    assert [message.role for message in tronque] == ["assistant", "tool"]


def test_request_payload_seed_optionnel_retrocompatible() -> None:
    """PRD-018/T11 — ``seed`` optionnel : transmis si fixé, absent sinon.

    Le serveur d'inférence accepte déjà ``seed`` par requête ; le client ne l'envoyait
    pas. Le champ est rétrocompatible : ``None`` = clé absente (comportement historique).
    """
    assert "seed" not in ChatSession().request_payload(stream=False)
    assert ChatSession(seed=42).request_payload(stream=False)["seed"] == 42


def test_request_payload_modele_omis_si_non_renseigne() -> None:
    """Sans modèle explicite, la clé ``model`` est absente (le défaut vit dans settings)."""
    assert "model" not in ChatSession().request_payload(stream=False)
    payload = ChatSession(model="qwen4-35b-a3b-ud-iq4_xs").request_payload(stream=False)
    assert payload["model"] == "qwen4-35b-a3b-ud-iq4_xs"
