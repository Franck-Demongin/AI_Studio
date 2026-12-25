"""Tests du transport natif Ollama ``/api/chat`` (PRD-027)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Self

import pytest

from ai_studio.core import ollama_native
from ai_studio.core.contracts import ChatError, ChatSession
from ai_studio.core.ollama_native import (
    build_native_payload,
    convert_messages,
    native_chat_url,
    stream_ollama_native,
)
from ai_studio.core.providers import ProviderFactory, load_providers_config


class _FakeResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False

    def __iter__(self) -> Any:
        return iter(self._lines)


def _fake_urlopen(
    monkeypatch: pytest.MonkeyPatch, lines: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    def fake_urlopen(request: Any, timeout: float | None = None) -> _FakeResponse:
        seen.append(
            {
                "url": request.full_url,
                "payload": json.loads(request.data.decode("utf-8")),
                "headers": dict(request.headers),
                "timeout": timeout,
            }
        )
        return _FakeResponse(
            [
                json.dumps(line, ensure_ascii=False).encode("utf-8") + b"\n"
                for line in lines
            ]
        )

    monkeypatch.setattr(ollama_native.urllib.request, "urlopen", fake_urlopen)
    return seen


def test_native_chat_url_et_conversion_messages() -> None:
    assert native_chat_url("http://127.0.0.1:11434/v1") == (
        "http://127.0.0.1:11434/api/chat"
    )
    assert native_chat_url("https://ollama.example/v1/") == (
        "https://ollama.example/api/chat"
    )
    assert native_chat_url("https://ollama.example/proxy/ollama/v1") == (
        "https://ollama.example/proxy/ollama/api/chat"
    )
    converted = convert_messages(
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "bonjour"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "post_forum",
                            "arguments": '{"content":"salut"}',
                        },
                    }
                ],
            },
            {"role": "tool", "content": "ok", "tool_call_id": "call_1"},
        ]
    )
    assert converted[0] == {"role": "system", "content": "sys"}
    assert converted[2]["content"] == ""
    assert converted[2]["tool_calls"] == [
        {
            "function": {
                "name": "post_forum",
                "arguments": {"content": "salut"},
            },
        }
    ]
    assert converted[3] == {"role": "tool", "content": "ok", "tool_name": "post_forum"}
    mixed = convert_messages(
        [
            {
                "role": "assistant",
                "content": "Je vais poster sur le forum.",
                "tool_calls": [
                    {
                        "id": "call_2",
                        "function": {
                            "name": "post_forum",
                            "arguments": '{"content":"x"}',
                        },
                    }
                ],
            }
        ]
    )
    assert mixed == [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "function": {
                        "name": "post_forum",
                        "arguments": {"content": "x"},
                    }
                }
            ],
        }
    ]
    multimodal = convert_messages(
        [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "décris"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,QUJD"},
                    },
                ],
            }
        ]
    )
    assert multimodal == [
        {
            "role": "user",
            "content": "décris",
            "images": ["QUJD"],
        }
    ]


def test_build_native_payload_think_et_options() -> None:
    session = ChatSession(
        model="gemma4:e4b",
        temperature=0.0,
        seed=7,
        max_tokens=128,
        thinking="off",
        tools=[],
    )
    payload = build_native_payload(
        session, messages=[{"role": "user", "content": "salut"}]
    )
    assert payload["model"] == "gemma4:e4b"
    assert payload["think"] is False
    assert payload["options"] == {"temperature": 0.0, "seed": 7, "num_predict": 128}
    assert payload["stream"] is True
    assert "reasoning_effort" not in payload

    levels = build_native_payload(
        ChatSession(model="deepseek", thinking="high", tools=[]),
        messages=[{"role": "user", "content": "salut"}],
    )
    assert levels["think"] == "high"
    assert "options" not in levels

    no_think = build_native_payload(
        ChatSession(model="gemma4:e4b", tools=[]),
        messages=[{"role": "user", "content": "salut"}],
    )
    assert "think" not in no_think


def test_stream_ollama_native_contenu_thinking_outils_et_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _fake_urlopen(
        monkeypatch,
        [
            {
                "message": {"role": "assistant", "thinking": "je réfléchis"},
                "done": False,
            },
            {"message": {"role": "assistant", "content": "Bonjour "}, "done": False},
            {"message": {"role": "assistant", "content": "monde"}, "done": False},
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "post_forum",
                                "arguments": {"content": "salut"},
                            }
                        }
                    ],
                },
                "done": False,
            },
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 12,
                "eval_count": 4,
            },
        ],
    )
    session = ChatSession(
        model="gemma4:e4b",
        temperature=0.0,
        thinking="off",
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "post_forum",
                    "description": "poster",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
    )
    events = list(
        stream_ollama_native("http://127.0.0.1:11434/api/chat", session, "Bonjour")
    )
    assert [(event.phase, event.text) for event in events[:3]] == [
        ("reasoning", "je réfléchis"),
        ("content", "Bonjour "),
        ("content", "monde"),
    ]
    assert events[3].phase == "tool_call"
    assert events[3].name == "post_forum"
    assert seen[0]["url"] == "http://127.0.0.1:11434/api/chat"
    assert seen[0]["payload"]["think"] is False
    assert seen[0]["payload"]["tools"][0]["function"]["name"] == "post_forum"
    assert session.last_reasoning == "je réfléchis"
    assert session.last_stats.prompt_tokens == 12
    assert session.last_stats.completion_tokens == 4
    assert session.last_finish_reason == "tool_calls"
    assert len(session.last_tool_calls) == 1
    call = session.last_tool_calls[0]
    assert call["function"]["name"] == "post_forum"
    assert json.loads(call["function"]["arguments"]) == {"content": "salut"}
    assert session.history[-1].role == "assistant"
    assert session.history[-1].content == "Bonjour monde"


def test_stream_ollama_native_reponse_vide_done_acceptee(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_urlopen(
        monkeypatch,
        [
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 10,
                "eval_count": 1,
            }
        ],
    )
    session = ChatSession(model="gemma4:e4b", thinking="off")
    events = list(
        stream_ollama_native("http://127.0.0.1:11434/api/chat", session, "test")
    )
    assert events == []
    assert session.last_finish_reason == "stop"
    assert session.last_tool_calls == []
    assert session.history[-1].role == "assistant"
    assert session.history[-1].content == ""
    assert session.last_stats.completion_tokens == 1


def test_stream_ollama_native_flux_vraiment_vide_leve_erreur(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_urlopen(monkeypatch, [])
    session = ChatSession(model="gemma4:e4b")
    with pytest.raises(ChatError, match="aucun token"):
        list(stream_ollama_native("http://127.0.0.1:11434/api/chat", session, "test"))


def test_runtime_ollama_local_utilise_api_native(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "settings.toml"
    settings.write_text(
        """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
probe_url = "http://127.0.0.1:11434/api/tags"
default_model = "gemma4:e4b"
default_thinking = "off"

[providers.ollama.capabilities.thinking]
supported = true
values = ["off", "on"]
default = "on"
request_param = "think"
response_field = "reasoning"
""",
        encoding="utf-8",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="gemma4:e4b",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    session = factory.build_session("a")
    assert session.think is False
    seen = _fake_urlopen(
        monkeypatch,
        [
            {"message": {"role": "assistant", "content": "OK"}, "done": False},
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 5,
                "eval_count": 1,
            },
        ],
    )
    events = list(factory.stream_fn("ollama")(session, "salut"))
    assert [event.text for event in events] == ["OK"]
    assert seen[0]["url"] == "http://127.0.0.1:11434/api/chat"
    assert seen[0]["payload"]["think"] is False
    assert "reasoning_effort" not in seen[0]["payload"]
