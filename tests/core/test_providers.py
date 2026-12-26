"""Tests de la configuration des providers d'inférence (PRD-025/TICKET-01).

Logique pure : chargement/validation de ``[providers]``, localité, capacités,
normalisation d'URL. Aucun réseau, aucun processus.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Self

import pytest

from ai_studio.core.contracts import DEFAULT_URL, ChatMessage, ChatSession
from ai_studio.core.providers import (
    CapabilitiesSpec,
    ModelSpec,
    ProviderCatalog,
    ProviderConfigError,
    ProviderFactory,
    ProviderSpec,
    ProviderUnavailableError,
    ThinkingSpec,
    load_providers_config,
    normalize_thinking_value,
    resolve_capabilities,
    resolve_local,
)
from ai_studio.core.server_lifecycle import ServerSettings

_FULL_CONFIG = """
[server]
directory = "/tmp"

[providers]
default = "ollama-cloud"

[providers.polystrata]
kind = "polystrata"
base_url = "http://127.0.0.1:8080/v1"
lifecycle = "managed"
capacity_url = "http://127.0.0.1:8080/props"
probe_url = "http://127.0.0.1:8080/health"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true
capabilities = { seed = true }

[providers.ollama-cloud]
kind = "openai-chat"
base_url = "https://ollama.com/v1/"
api_key_env = "OLLAMA_API_KEY"
max_concurrent = 3
lifecycle = "remote"
local = false
[providers.ollama-cloud.capabilities]
seed = true

[providers.ollama-cloud.capabilities.thinking]
supported = true
values = ["off", "low", "medium", "high"]
request_param = "reasoning_effort"
response_field = "reasoning_content"

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
kind = "opencode"
api_key_env = "OPENCODE_API_KEY"
max_concurrent = 1
lifecycle = "remote"
local = false

[providers."opencode-go".models."kimi-k3"]
local = false
capabilities = { temperature = false }
"""


def _settings(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_settings_absent_erreur_explicite(tmp_path: Path) -> None:
    """PRD-033/T01 : plus de preset ; ``settings.toml`` absent → erreur claire."""
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(tmp_path / "absent.toml", env={})
    message = str(excinfo.value)
    assert "[providers]" in message
    assert "kind" in message and "ollama-native" in message


def test_defauts_par_kind_sans_declaration(tmp_path: Path) -> None:
    """PRD-033/T01 : les défauts viennent du kind de l'adaptateur."""
    path = _settings(
        tmp_path,
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers.polystrata]\nkind = "polystrata"\n'
        'directory = "/srv/poly"\ndefault_model = "m"\n',
    )
    catalog = load_providers_config(path, env={})
    assert catalog.default == "polystrata"
    spec = catalog.default_provider
    assert spec.kind == "polystrata"
    assert spec.base_url == "http://127.0.0.1:8080/v1"
    assert spec.lifecycle == "managed"
    assert spec.local is True
    assert spec.check_models is False
    assert spec.api_key_env is None
    assert spec.chat_url == "http://127.0.0.1:8080/v1/chat/completions"
    assert spec.probe_url == "http://127.0.0.1:8080/health"
    assert spec.capacity_url == "http://127.0.0.1:8080/props"
    assert spec.capabilities.seed is True
    assert spec.capabilities.thinking is not None
    assert spec.capabilities.thinking.supported is True
    assert spec.capabilities.thinking.default == "high"
    assert spec.capabilities.thinking.values == (
        "off",
        "low",
        "medium",
        "high",
        "xhigh",
    )


def test_defauts_ollama_et_env_ignoree(tmp_path: Path) -> None:
    """PRD-033/T01 : défauts ollama-native ; env ``POLYSTRATA_URL`` ignorée."""
    path = _settings(
        tmp_path,
        '[providers.ollama]\nkind = "ollama-native"\ndefault_model = "gemma4:e4b"\n',
    )
    catalog = load_providers_config(
        path, env={"POLYSTRATA_URL": "http://127.0.0.1:9000/v1"}
    )
    spec = catalog.default_provider
    assert spec.base_url == "http://127.0.0.1:11434/v1"
    assert spec.lifecycle == "external"
    assert spec.probe_url == "http://127.0.0.1:11434/api/tags"
    assert spec.local is True
    assert spec.check_models is True
    assert spec.capabilities.seed is True


def test_settings_sans_section_providers_erreur(tmp_path: Path) -> None:
    path = _settings(
        tmp_path,
        "[server]\ndirectory = '/tmp'\n[sandbox]\nroot = '/tmp/ws'\n",
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(path, env={})
    message = str(excinfo.value)
    assert "[providers]" in message
    assert "[server]" in message


def test_section_providers_vide_ou_default_ambigu(tmp_path: Path) -> None:
    vide = _settings(tmp_path, "[providers]\n")
    with pytest.raises(ProviderConfigError):
        load_providers_config(vide, env={})
    deux = _settings(
        tmp_path,
        '[providers.p1]\nkind = "openai-chat"\nbase_url = "https://p1/v1"\n\n'
        '[providers.p2]\nkind = "openai-chat"\nbase_url = "https://p2/v1"\n',
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(deux, env={})
    assert "default" in str(excinfo.value)
    auto = _settings(
        tmp_path,
        '[providers.p1]\nkind = "openai-chat"\nbase_url = "https://p1/v1"\n',
    )
    assert load_providers_config(auto, env={}).default == "p1"


def test_kind_requis_declare_et_invalide(tmp_path: Path) -> None:
    """PRD-033/T01 : ``kind`` requis (allowlist), aucun défaut ni détection."""
    from ai_studio.core.providers import ADAPTER_KINDS

    content = (
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers.polystrata]\nkind = "polystrata"\n\n'
        '[providers.ollama]\nkind = "ollama-native"\n\n'
        '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    assert catalog.get("polystrata").kind == "polystrata"
    assert catalog.get("ollama").kind == "ollama-native"
    assert catalog.get("p").kind == "openai-chat"

    manquant = _settings(
        tmp_path,
        '[providers."p"]\nbase_url = "https://p/v1"\nlifecycle = "remote"\n',
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(manquant, env={})
    assert "kind" in str(excinfo.value)

    for bad in ("inconnu", "", "OpenAI-Chat"):
        bad_path = _settings(
            tmp_path,
            '[providers."p"]\nbase_url = "https://p/v1"\n'
            f'lifecycle = "remote"\nkind = "{bad}"\n',
        )
        with pytest.raises(ProviderConfigError) as excinfo:
            load_providers_config(bad_path, env={})
        if bad:
            assert "kind" in str(excinfo.value)
            for known in ADAPTER_KINDS:
                assert known in str(excinfo.value)


def test_registre_adaptateurs_et_contrat(tmp_path: Path) -> None:
    """PRD-032/T01 : registre interne en allowlist + contraction des méthodes."""
    from ai_studio.core import providers_adapters as adapters_mod
    from ai_studio.core.providers import (
        InventoryResult,
        ProviderAdapter,
        get_adapter,
        register_adapter,
    )

    class _FakeAdapter(ProviderAdapter):
        kind = "openai-chat"

        def stream(self, spec, session, user_text, *, images=None):  # type: ignore[no-untyped-def]
            return iter(())

        def describe_thinking(self, spec, model):  # type: ignore[no-untyped-def]
            raise NotImplementedError

        def probe_thinking(self, spec, model, token=None, *, fetch=None, timeout=2.0):  # type: ignore[no-untyped-def]
            return None

        def list_models(self, spec, ctx):  # type: ignore[no-untyped-def]
            return InventoryResult()

        def describe_model(self, spec, model, ctx):  # type: ignore[no-untyped-def]
            raise NotImplementedError

        def probe_ready(self, spec, ctx):  # type: ignore[no-untyped-def]
            return True

        def probe_capacity(self, spec, ctx):  # type: ignore[no-untyped-def]
            return None

        def probe_loaded_model(self, spec, token, ctx):  # type: ignore[no-untyped-def]
            return None

        def ensure_ready(
            self, spec, runtime, *, desired_model, allow_model_switch, ctx
        ):  # type: ignore[no-untyped-def]
            raise NotImplementedError

    for name in (
        "stream",
        "describe_thinking",
        "probe_thinking",
        "list_models",
        "describe_model",
        "probe_ready",
        "probe_capacity",
        "probe_loaded_model",
        "ensure_ready",
    ):
        assert callable(getattr(ProviderAdapter, name))

    monkeypatch_registry = dict(adapters_mod._ADAPTERS)
    try:
        adapters_mod._ADAPTERS.clear()
        spec = ProviderSpec(
            provider_id="p", base_url="https://p/v1", lifecycle="remote"
        )
        with pytest.raises(ProviderConfigError) as excinfo:
            get_adapter(spec)
        assert "non implémenté" in str(excinfo.value)
        fake = _FakeAdapter()
        register_adapter(fake)
        assert get_adapter(spec) is fake
        with pytest.raises(ProviderConfigError):
            register_adapter(fake)  # doublon
        assert adapters_mod.registered_kinds() == ("openai-chat",)

        # Allowlist : un adaptateur hors ADAPTER_KINDS est refusé.
        class _Bad(_FakeAdapter):
            kind = "pas-un-kind"

        with pytest.raises(ProviderConfigError):
            register_adapter(_Bad())
    finally:
        adapters_mod._ADAPTERS.clear()
        adapters_mod._ADAPTERS.update(monkeypatch_registry)
    assert isinstance(fake.list_models(spec, object()), InventoryResult)  # type: ignore[arg-type]


def test_adaptateurs_enregistres_conformite_et_fabrique() -> None:
    """PRD-032/T02 : adaptateurs enregistrés conformes, fabrique délègue."""
    from ai_studio.core.providers import (
        ADAPTER_KINDS,
        ProviderAdapter,
        get_adapter,
        registered_kinds,
    )

    kinds = registered_kinds()
    assert set(kinds) == set(ADAPTER_KINDS)
    assert set(kinds) >= {
        "openai-chat",
        "ollama-native",
        "polystrata",
        "opencode",
        "anthropic-messages",
    }
    for kind in kinds:
        spec = ProviderSpec(
            provider_id=kind, base_url="https://x/v1", lifecycle="remote", kind=kind
        )
        adapter = get_adapter(spec)
        assert isinstance(adapter, ProviderAdapter)
        assert adapter.kind == kind
        for name in (
            "stream",
            "describe_thinking",
            "probe_thinking",
            "list_models",
            "describe_model",
            "probe_ready",
            "probe_capacity",
            "probe_loaded_model",
            "ensure_ready",
        ):
            assert callable(getattr(adapter, name))


def test_factory_inventaire_normalise_et_describe_model(tmp_path: Path) -> None:
    """PRD-032/T02 : inventaire normalisé (ModelDescriptor) via adaptateur."""
    from ai_studio.core.providers import ModelDescriptor

    content = (
        '[providers]\ndefault = "p"\n\n'
        '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\nlifecycle = "remote"\n'
        '[providers."p".capabilities.thinking]\nsupported = true\n'
        'values = ["off", "low", "medium", "high"]\n'
        'request_param = "reasoning_effort"\nresponse_field = "reasoning_content"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    factory = ProviderFactory(
        catalog,
        default_model="m1",
        require_api_keys=False,
        models_probe=lambda url, token: ["m1", "m2"],
        fetch_json=lambda url, **kwargs: {"data": [{"id": "m1"}, {"id": "m2"}]},
    )
    result = factory.inventory_models("p")
    assert result.error is None
    assert [d.id for d in result.models] == ["m1", "m2"]
    descriptor = factory.describe_model("p", "m2")
    assert isinstance(descriptor, ModelDescriptor)
    assert descriptor.id == "m2"
    assert descriptor.thinking.values == ("off", "low", "medium", "high")
    assert descriptor.local is True
    assert descriptor.eligible_agent is True


def test_heuristiques_provider_supprimees() -> None:
    """PRD-032/T03 : plus d'heuristique URL/port dans l'API providers."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core import providers_config as config_mod

    for module in (providers_mod, config_mod):
        assert not hasattr(module, "is_ollama_local_provider")
        assert not hasattr(module, "opencode_provider_key")


def _anthropic_sse_bytes(events: list[dict[str, object]]) -> list[bytes]:
    lines: list[str] = []
    for event in events:
        lines.append(f"event: {event['type']}\n")
        lines.append("data: " + json.dumps(event) + "\n")
        lines.append("\n")
    return [line.encode("utf-8") for line in lines]


class _FakeAnthropicResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def __iter__(self) -> object:
        return iter(self._lines)


def _anthropic_settings(tmp_path: Path) -> Path:
    return _settings(
        tmp_path,
        """
[providers]
default = "claude"

[providers.claude]
base_url = "https://api.anthropic.com/v1"
kind = "anthropic-messages"
lifecycle = "remote"
api_key_env = "ANTHROPIC_API_KEY"
default_model = "claude-sonnet"
[providers.claude.capabilities.thinking]
supported = true
values = ["off", "low", "medium", "high"]
request_param = "reasoning_effort"
response_field = "thinking"
""",
    )


def test_adaptateur_anthropic_payload_et_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-032/T05 : mapping messages/outils/thinking + décodage SSE Anthropic."""
    import urllib.request

    catalog = load_providers_config(
        _anthropic_settings(tmp_path), env={"ANTHROPIC_API_KEY": "sk-ant"}
    )
    factory = ProviderFactory(
        catalog,
        default_model="claude-sonnet",
        env={"ANTHROPIC_API_KEY": "sk-ant"},
        probe_thinking_enabled=False,
    )
    session = factory.build_session(
        "chatbot",
        provider="claude",
        model="claude-sonnet",
        system_prompt="Tu es utile.",
        max_tokens=2000,
        thinking="high",
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "calc",
                    "description": "Calcule",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
    )
    events = [
        {
            "type": "message_start",
            "message": {"usage": {"input_tokens": 10}},
        },
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "thinking", "thinking": ""},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "thinking_delta", "thinking": "hmm"},
        },
        {
            "type": "content_block_start",
            "index": 1,
            "content_block": {"type": "text", "text": ""},
        },
        {
            "type": "content_block_delta",
            "index": 1,
            "delta": {"type": "text_delta", "text": "Bonjour"},
        },
        {
            "type": "content_block_start",
            "index": 2,
            "content_block": {
                "type": "tool_use",
                "id": "tu_1",
                "name": "calc",
                "input": {},
            },
        },
        {
            "type": "content_block_delta",
            "index": 2,
            "delta": {"type": "input_json_delta", "partial_json": '{"x":1}'},
        },
        {
            "type": "message_delta",
            "delta": {"stop_reason": "tool_use"},
            "usage": {"output_tokens": 5},
        },
        {"type": "message_stop"},
    ]
    captured: list[urllib.request.Request] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float = 0.0) -> object:
        captured.append(request)
        return _FakeAnthropicResponse(_anthropic_sse_bytes(events))

    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.urllib.request.urlopen", fake_urlopen
    )
    streamed = list(factory.stream_fn("claude")(session, "calcule"))
    assert [(event.phase, event.text) for event in streamed] == [
        ("reasoning", "hmm"),
        ("content", "Bonjour"),
        ("tool_call", '{"x":1}'),
    ]
    assert streamed[-1].name == "calc"
    assert len(captured) == 1
    request = captured[0]
    assert request.full_url == "https://api.anthropic.com/v1/messages"
    headers = {key.lower(): value for key, value in request.header_items()}
    assert headers["x-api-key"] == "sk-ant"
    assert headers["anthropic-version"] == "2023-06-01"
    body = json.loads(request.data.decode("utf-8"))
    assert body["model"] == "claude-sonnet"
    assert body["system"] == "Tu es utile."
    assert body["messages"] == [{"role": "user", "content": "calcule"}]
    assert body["tools"] == [
        {
            "name": "calc",
            "description": "Calcule",
            "input_schema": {"type": "object", "properties": {}},
        }
    ]
    assert body["thinking"] == {"type": "enabled", "budget_tokens": 8192}
    assert body["max_tokens"] > 8192
    assert session.last_reasoning == "hmm"
    assert session.last_finish_reason == "tool_calls"
    assert session.last_tool_calls == [
        {
            "id": "tu_1",
            "type": "function",
            "function": {"name": "calc", "arguments": '{"x":1}'},
        }
    ]
    assert session.history[-1].content == "Bonjour"
    assert session.last_stats is not None
    assert session.last_stats.prompt_tokens == 10
    assert session.last_stats.completion_tokens == 5


def test_adaptateur_anthropic_tool_result_et_thinking_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-032/T05 : tool_result mappé en bloc user, thinking off/absent."""
    import urllib.request

    catalog = load_providers_config(
        _anthropic_settings(tmp_path), env={"ANTHROPIC_API_KEY": "sk-ant"}
    )
    factory = ProviderFactory(
        catalog,
        default_model="claude-sonnet",
        env={"ANTHROPIC_API_KEY": "sk-ant"},
        probe_thinking_enabled=False,
    )
    session = factory.build_session(
        "chatbot", provider="claude", model="claude-sonnet", thinking="off"
    )
    session.history.append(ChatMessage("user", "calcule"))
    session.history.append(
        ChatMessage(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "tu_1",
                    "type": "function",
                    "function": {"name": "calc", "arguments": "{}"},
                }
            ],
        )
    )
    session.history.append(ChatMessage("tool", "42", tool_call_id="tu_1"))
    captured: list[urllib.request.Request] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float = 0.0) -> object:
        captured.append(request)
        return _FakeAnthropicResponse(
            _anthropic_sse_bytes(
                [
                    {
                        "type": "message_start",
                        "message": {"usage": {"input_tokens": 3}},
                    },
                    {
                        "type": "content_block_start",
                        "index": 0,
                        "content_block": {"type": "text", "text": ""},
                    },
                    {
                        "type": "content_block_delta",
                        "index": 0,
                        "delta": {"type": "text_delta", "text": "Fini"},
                    },
                    {
                        "type": "message_delta",
                        "delta": {"stop_reason": "end_turn"},
                        "usage": {"output_tokens": 1},
                    },
                    {"type": "message_stop"},
                ]
            )
        )

    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.urllib.request.urlopen", fake_urlopen
    )
    events = list(factory.stream_fn("claude")(session, None))
    assert [(event.phase, event.text) for event in events] == [("content", "Fini")]
    body = json.loads(captured[0].data.decode("utf-8"))
    assert body["thinking"] == {"type": "disabled"}
    assert body["messages"][0] == {"role": "user", "content": "calcule"}
    assert body["messages"][1] == {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": "tu_1", "name": "calc", "input": {}}],
    }
    assert body["messages"][2] == {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "tu_1", "content": "42"}],
    }
    assert session.last_finish_reason == "stop"

    # Modèle non par défaut sans thinking explicite → aucun champ thinking.
    session2 = factory.build_session("chatbot", provider="claude", model="claude-autre")
    list(factory.stream_fn("claude")(session2, "salut"))
    body2 = json.loads(captured[-1].data.decode("utf-8"))
    assert "thinking" not in body2


def test_adaptateur_anthropic_list_models(tmp_path: Path) -> None:
    """PRD-032/T05 : inventaire Anthropic normalisé via l'adaptateur."""
    catalog = load_providers_config(
        _anthropic_settings(tmp_path), env={"ANTHROPIC_API_KEY": "sk-ant"}
    )
    factory = ProviderFactory(
        catalog,
        default_model="claude-sonnet",
        env={"ANTHROPIC_API_KEY": "sk-ant"},
        fetch_json=lambda url, **kwargs: {
            "data": [
                {"id": "claude-sonnet", "display_name": "Claude Sonnet"},
                {"id": "claude-haiku"},
            ]
        },
    )
    descriptors = factory.list_models("claude")
    assert [d.id for d in descriptors] == ["claude-sonnet", "claude-haiku"]
    assert descriptors[0].name == "Claude Sonnet"
    assert descriptors[1].name == "claude-haiku"
    described = factory.describe_model("claude", "claude-haiku")
    assert described.local is True


def test_server_legacy_refuse_et_settings_obligatoire(tmp_path: Path) -> None:
    """PRD-033/T01 : plus de preset ; ``[server]`` seul → erreur explicite."""
    path = _settings(tmp_path, "[server]\ndirectory = '/tmp'\n")
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(path, env={})
    message = str(excinfo.value)
    assert "[providers]" in message
    assert "[server]" in message
    assert "kind" in message


def test_explain_providers_config_et_sources(tmp_path: Path) -> None:
    """PRD-033/T04 : introspection config résolue + source de chaque valeur."""
    from ai_studio.core.providers import explain_providers_config

    path = _settings(
        tmp_path,
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers.polystrata]\nkind = "polystrata"\n'
        'directory = "/srv/poly"\ndefault_model = "m"\n'
        'probe_url = "http://127.0.0.1:9999/health"\n'
        "capabilities = { seed = false }\n"
        '\n[providers.ollama]\nkind = "ollama-native"\n',
    )
    explanations = {e.provider_id: e for e in explain_providers_config(path, env={})}
    poly = explanations["polystrata"]
    assert poly.is_default is True
    assert poly.sources["kind"] == "settings.toml"
    assert poly.sources["base_url"] == "défaut kind"
    assert poly.sources["lifecycle"] == "défaut kind"
    assert poly.sources["probe_url"] == "settings.toml"
    assert poly.sources["capacity_url"] == "dérivé kind"
    assert poly.sources["capabilities"] == "settings.toml"
    assert poly.sources["directory"] == "settings.toml"
    ollama = explanations["ollama"]
    assert ollama.is_default is False
    assert ollama.sources["base_url"] == "défaut kind"
    assert ollama.sources["probe_url"] == "dérivé kind"
    assert ollama.sources["local"] == "défaut kind"
    assert ollama.sources["default_model"] == "—"


def test_hooks_adaptateur_polystrata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-033/T04 : hooks shared_defaults/current_model/switch_model par adaptateur."""
    from ai_studio.core import providers_adapters as adapters_mod
    from ai_studio.core.providers import get_adapter

    spec = ProviderSpec(
        provider_id="p",
        base_url="http://127.0.0.1:8080/v1",
        lifecycle="managed",
        kind="polystrata",
    )
    adapter = get_adapter(spec)
    assert adapter.shared_defaults_supported
    assert adapter.current_model_supported
    assert adapter.can_hot_switch
    vus: list[object] = []

    def fake_defaults(
        url: str, token: str | None = None, timeout: float = 10.0
    ) -> dict[str, int]:
        vus.append(("defaults", url))
        return {"temperature": 7}

    def fake_current(url: str, token: str | None = None) -> str:
        vus.append(("current", url))
        return "modele-A"

    def fake_switch(url: str, model: str, token: str | None = None) -> None:
        vus.append(("switch", url, model))

    monkeypatch.setattr(adapters_mod, "get_settings_defaults", fake_defaults)
    monkeypatch.setattr(adapters_mod, "current_model_id", fake_current)
    monkeypatch.setattr(adapters_mod, "switch_polystrata_model", fake_switch)
    session = ChatSession(url="http://127.0.0.1:8080/v1/chat/completions")
    assert adapter.shared_defaults(session) == {"temperature": 7}
    assert adapter.current_model(spec, None) == "modele-A"
    adapter.switch_model(spec, "modele-B", None)
    assert vus == [
        ("defaults", "http://127.0.0.1:8080/v1/chat/completions"),
        ("current", "http://127.0.0.1:8080/v1/chat/completions"),
        ("switch", "http://127.0.0.1:8080/v1/chat/completions", "modele-B"),
    ]
    other = ProviderSpec(
        provider_id="p", base_url="https://p/v1", lifecycle="remote", kind="openai-chat"
    )
    assert get_adapter(other).shared_defaults(session) is None
    with pytest.raises(ProviderConfigError):
        get_adapter(other).switch_model(other, "m")


def test_config_minimale_par_kind(tmp_path: Path) -> None:
    """PRD-033/T05 : config minimale par kind → défauts documentés."""
    contenus = {
        "openai-chat": (
            '[providers.p]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n'
        ),
        "ollama-native": '[providers.p]\nkind = "ollama-native"\n',
        "polystrata": '[providers.p]\nkind = "polystrata"\n',
        "opencode": (
            '[providers.p]\nkind = "opencode"\n'
            'base_url = "https://opencode.ai/inference/go/openai/v1"\n'
        ),
        "anthropic-messages": ('[providers.p]\nkind = "anthropic-messages"\n'),
    }
    attendus = {
        "openai-chat": {
            "base_url": "https://p/v1",
            "lifecycle": "remote",
            "probe_url": None,
            "check_models": True,
            "local": None,
            "session_header": None,
            "thinking": False,
        },
        "ollama-native": {
            "base_url": "http://127.0.0.1:11434/v1",
            "lifecycle": "external",
            "probe_url": "http://127.0.0.1:11434/api/tags",
            "check_models": True,
            "local": True,
            "session_header": None,
            "thinking": True,
        },
        "polystrata": {
            "base_url": "http://127.0.0.1:8080/v1",
            "lifecycle": "managed",
            "probe_url": "http://127.0.0.1:8080/health",
            "capacity_url": "http://127.0.0.1:8080/props",
            "check_models": False,
            "local": True,
            "session_header": None,
            "thinking": True,
        },
        "opencode": {
            "base_url": "https://opencode.ai/inference/go/openai/v1",
            "lifecycle": "remote",
            "probe_url": None,
            "check_models": True,
            "local": False,
            "session_header": "x-opencode-session",
            "thinking": False,
        },
        "anthropic-messages": {
            "base_url": "https://api.anthropic.com/v1",
            "lifecycle": "remote",
            "probe_url": None,
            "check_models": True,
            "local": None,
            "session_header": None,
            "thinking": True,
        },
    }
    for kind, content in contenus.items():
        path = _settings(tmp_path / kind if False else tmp_path, content)
        spec = load_providers_config(path, env={}).get("p")
        expected = attendus[kind]
        for field, value in expected.items():
            if field == "thinking":
                assert (spec.capabilities.thinking is not None) is value, kind
            else:
                assert getattr(spec, field) == value, (kind, field)
    from ai_studio.core.providers import resolve_thinking

    poly_spec = load_providers_config(
        _settings(tmp_path, contenus["polystrata"]), env={}
    ).get("p")
    desc = resolve_thinking(poly_spec, "m")
    assert desc.values == ("off", "low", "medium", "high", "xhigh")
    assert desc.default == "high"


def test_parsing_complet_des_providers(tmp_path: Path) -> None:
    catalog = load_providers_config(_settings(tmp_path, _FULL_CONFIG), env={})
    assert catalog.default == "ollama-cloud"
    assert sorted(catalog.providers) == [
        "ollama",
        "ollama-cloud",
        "opencode-go",
        "polystrata",
    ]

    local = catalog.get("ollama")
    assert local.lifecycle == "external"
    assert local.local is True
    assert local.probe_url == "http://127.0.0.1:11434/api/tags"
    assert local.capabilities.seed is True
    assert local.capabilities.temperature is True
    assert local.capabilities.thinking is not None
    assert local.capabilities.thinking.values == ("off", "on")
    assert local.capabilities.thinking.request_param == "think"

    cloud = catalog.get("ollama-cloud")
    assert cloud.base_url == "https://ollama.com/v1/"
    assert cloud.chat_url == "https://ollama.com/v1/chat/completions"
    assert cloud.api_key_env == "OLLAMA_API_KEY"
    assert cloud.max_concurrent == 3
    assert cloud.lifecycle == "remote"
    assert cloud.local is False
    assert cloud.capabilities.thinking is not None
    assert cloud.capabilities.thinking.values == (
        "off",
        "low",
        "medium",
        "high",
    )

    go = catalog.get("opencode-go")
    assert go.chat_url == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert go.max_concurrent == 1
    assert resolve_capabilities(go, "glm-5.3") == go.capabilities
    kimi = resolve_capabilities(go, "kimi-k3")
    assert kimi.temperature is False
    assert kimi.tools is True
    assert kimi.seed is False


def test_declaration_polystrata_surcharge_le_preset(tmp_path: Path) -> None:
    path = _settings(
        tmp_path,
        '[providers.polystrata]\nkind = "polystrata"\nbase_url = "http://127.0.0.1:7777/v1"\n'
        'lifecycle = "managed"\n',
    )
    catalog = load_providers_config(path, env={"POLYSTRATA_URL": "http://x:1/v1"})
    spec = catalog.get("polystrata")
    assert spec.chat_url == "http://127.0.0.1:7777/v1/chat/completions"
    # Surcharge PARTIELLE : le preset est conservé (managed, local, capacités…).
    assert spec.local is True
    assert spec.lifecycle == "managed"
    assert spec.check_models is False
    assert spec.capabilities.seed is True
    assert spec.probe_url == "http://127.0.0.1:7777/health"
    assert spec.capacity_url == "http://127.0.0.1:7777/props"


def test_polystrata_surcharge_default_model_conserve_preset(tmp_path: Path) -> None:
    """`[providers.polystrata] default_model = ...` surcharge le preset sans le perdre."""
    path = _settings(
        tmp_path,
        '[providers.polystrata]\nkind = "polystrata"\ndefault_model = "qwen4-35b-a3b-ud-iq4_xs"\n',
    )
    catalog = load_providers_config(path, env={})
    spec = catalog.get("polystrata")
    assert spec.default_model == "qwen4-35b-a3b-ud-iq4_xs"
    assert spec.lifecycle == "managed"
    assert spec.local is True
    assert spec.check_models is False
    assert spec.capabilities.seed is True
    factory = ProviderFactory(
        catalog, default_model="polystrata", require_api_keys=False
    )
    assert factory.resolve(provider=None, model=None) == (
        "polystrata",
        "qwen4-35b-a3b-ud-iq4_xs",
    )


_P = "[providers.x]\nkind = 'openai-chat'\nbase_url = 'https://x/v1'\nlifecycle = 'remote'\n"


@pytest.mark.parametrize(
    ("content", "fragment"),
    [
        ("[providers.x]\nkind = 'openai-chat'\nlifecycle = 'remote'\n", "base_url"),
        (
            "[providers.x]\nbase_url = 'https://x/v1'\nlifecycle = 'remote'\n",
            "kind",
        ),
        (
            "[providers.x]\nkind = 'openai-chat'\nbase_url = 'https://x/v1'\nlifecycle = 'local'\n",
            "lifecycle",
        ),
        (
            "[providers]\ndefault = 'nope'\n" + _P,
            "inconnu",
        ),
        (_P + "inconnue = true\n", "inconnue"),
        (
            _P + "[providers.x.capabilities]\nseed = 'oui'\n",
            "booléen",
        ),
        (
            _P + "[providers.x.capabilities]\ntools = false\n",
            "essentielle",
        ),
        (
            _P + "[providers.x.models.m]\ncapabilities = { usage = false }\n",
            "essentielle",
        ),
        (
            _P + "[providers.x.models.m]\ninconnue = 1\n",
            "inconnue",
        ),
        (_P + "max_concurrent = 0\n", "entier"),
        (_P + "max_concurrent = true\n", "entier"),
        (_P + "command = []\n", "liste"),
        (_P + "command = 'ollama serve'\n", "liste"),
        (_P + "api_key_env = '  '\n", "chaîne"),
        (_P + "local = 'yes'\n", "booléen"),
        (_P + "capabilities = 'oui'\n", "table"),
        (
            _P
            + "[providers.x.capabilities.thinking]\n"
            + "supported = true\nvalues = ['off', 'on']\n"
            + "request_param = 'thinkk'\n",
            "request_param",
        ),
        ("providers = 'x'\n", "table"),
        ("[[[", "illisible"),
    ],
)
def test_configurations_invalides(tmp_path: Path, content: str, fragment: str) -> None:
    with pytest.raises(ProviderConfigError) as excinfo:
        load_providers_config(_settings(tmp_path, content), env={})
    assert fragment in str(excinfo.value)


def test_validation_parallel_command_directory_par_kind_et_lifecycle(
    tmp_path: Path,
) -> None:
    """PRD-033/T03 : ``parallel``/``command``/``directory`` réservés à managed."""
    ok_poly = _settings(
        tmp_path,
        '[providers.polystrata]\nkind = "polystrata"\n'
        'directory = "/tmp/x"\ncommand = ["serve"]\nparallel = 4\n',
    )
    spec = load_providers_config(ok_poly, env={}).get("polystrata")
    assert spec.parallel == 4 and spec.lifecycle == "managed"

    invalides = [
        (
            '[providers.p]\nkind = "ollama-native"\nparallel = 2\n',
            "parallel",
        ),
        (
            (
                '[providers.p]\nkind = "polystrata"\nlifecycle = "external"\n'
                "parallel = 2\n"
            ),
            "parallel",
        ),
        (
            (
                '[providers.p]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n'
                'directory = "/tmp/x"\n'
            ),
            "command",
        ),
        (
            (
                '[providers.p]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n'
                'command = ["serve"]\n'
            ),
            "managed",
        ),
    ]
    for content, fragment in invalides:
        path = _settings(tmp_path, content)
        with pytest.raises(ProviderConfigError) as excinfo:
            load_providers_config(path, env={})
        assert fragment in str(excinfo.value)


def test_surface_et_avances_partitionnent_les_cles(tmp_path: Path) -> None:
    """PRD-033/T03 : clés surface utilisateur vs overrides avancés."""
    from ai_studio.core import providers_config as config_mod

    assert config_mod.SURFACE_PROVIDER_KEYS == {
        "kind",
        "base_url",
        "api_key_env",
        "default_model",
        "default_thinking",
        "max_concurrent",
        "parallel",
        "directory",
        "command",
    }
    assert config_mod.SURFACE_PROVIDER_KEYS.isdisjoint(
        config_mod.ADVANCED_PROVIDER_KEYS
    )
    assert (
        config_mod.SURFACE_PROVIDER_KEYS | config_mod.ADVANCED_PROVIDER_KEYS
        == config_mod._PROVIDER_KEYS
    )
    # Surcharges avancées toujours acceptées (probe/capacity/check_models/...).
    path = _settings(
        tmp_path,
        '[providers.p]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n'
        'lifecycle = "external"\nlocal = true\nprobe_url = "https://p/health"\n'
        'capacity_url = "https://p/props"\ncheck_models = false\n'
        'session_header = "x-session"\n'
        "capabilities = { temperature = false }\n"
        "[providers.p.models.m]\nlocal = false\n",
    )
    spec = load_providers_config(path, env={}).get("p")
    assert spec.lifecycle == "external"
    assert spec.local is True
    assert spec.probe_url == "https://p/health"
    assert spec.capacity_url == "https://p/props"
    assert spec.check_models is False
    assert spec.session_header == "x-session"
    assert spec.capabilities.temperature is False
    assert resolve_local(spec, "m") is False


def test_provider_inconnu(tmp_path: Path) -> None:
    catalog = load_providers_config(
        _settings(
            tmp_path,
            '[providers.p]\nkind = "openai-chat"\nbase_url = "https://p/v1"\n',
        ),
        env={},
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        catalog.get("absent")
    assert "absent" in str(excinfo.value)


def test_chat_url_normalisation() -> None:
    base = ProviderSpec(
        provider_id="x", base_url="https://hote/v1/", lifecycle="remote"
    )
    assert base.chat_url == "https://hote/v1/chat/completions"
    full = ProviderSpec(
        provider_id="x",
        base_url="https://hote/v1/chat/completions",
        lifecycle="remote",
    )
    assert full.chat_url == "https://hote/v1/chat/completions"


def test_resolve_local_ordre_de_resolution() -> None:
    sans_local = ProviderSpec(
        provider_id="p", base_url="https://x/v1", lifecycle="remote"
    )
    assert resolve_local(sans_local, "glm-5.3") is True
    assert resolve_local(sans_local, "gemma4:cloud") is False
    assert resolve_local(sans_local, "deepseek-v4.1-flash:1214-cloud") is False

    local_true = ProviderSpec(
        provider_id="p", base_url="https://x/v1", lifecycle="external", local=True
    )
    assert resolve_local(local_true, "llama3:8b") is True
    assert resolve_local(local_true, "gemma4:cloud") is False

    local_false = ProviderSpec(
        provider_id="p", base_url="https://x/v1", lifecycle="remote", local=False
    )
    assert resolve_local(local_false, "kimi-k3") is False

    surcharges = ProviderSpec(
        provider_id="p",
        base_url="https://x/v1",
        lifecycle="external",
        local=True,
        models={
            "gemma4:cloud": ModelSpec(local=True),
            "llama3:8b": ModelSpec(local=False),
        },
    )
    assert resolve_local(surcharges, "gemma4:cloud") is True
    assert resolve_local(surcharges, "llama3:8b") is False


def test_capacites_defaut_prudent() -> None:
    caps = CapabilitiesSpec()
    assert caps.streaming and caps.tools and caps.usage
    assert caps.temperature is True
    assert caps.seed is False
    assert caps.thinking is None


_PROVIDERS_CONFIG = """
[providers]
default = "polystrata"

[providers.polystrata]
kind = "polystrata"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true

[providers.ollama-cloud]
kind = "openai-chat"
base_url = "https://ollama.com/v1"
lifecycle = "remote"
api_key_env = "OLLAMA_API_KEY"
max_concurrent = 3
local = false
[providers.ollama-cloud.capabilities]
seed = true

[providers.ollama-cloud.capabilities.thinking]
supported = true
values = ["off", "low", "medium", "high"]
request_param = "reasoning_effort"
response_field = "reasoning_content"

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
lifecycle = "remote"
kind = "opencode"
api_key_env = "OPENCODE_API_KEY"
local = false
capabilities = { temperature = true }
"""


def _factory(
    tmp_path: Path,
    *,
    content: str = _PROVIDERS_CONFIG,
    default_model: str = "modele-global",
    env: dict[str, str] | None = None,
    **kwargs: object,
) -> ProviderFactory:
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    return ProviderFactory(
        catalog,
        default_model=default_model,
        env=env if env is not None else {},
        **kwargs,  # type: ignore[arg-type]
    )


def test_factory_resolution_defaut_et_surcharge(tmp_path: Path) -> None:
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "sk-cloud"})
    assert factory.resolve(provider=None, model=None) == (
        "polystrata",
        "modele-global",
    )
    assert factory.resolve(provider="ollama-cloud", model="gpt-oss:120b") == (
        "ollama-cloud",
        "gpt-oss:120b",
    )
    assert factory.resolve(provider=None, model="  ") == (
        "polystrata",
        "modele-global",
    )
    with pytest.raises(ProviderConfigError):
        factory.resolve(provider="inconnu", model="m")
    vide = _factory(tmp_path, default_model="  ")
    with pytest.raises(ProviderConfigError):
        vide.resolve(provider=None, model=None)


def test_build_session_champs_et_token(tmp_path: Path) -> None:
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "sk-cloud"})
    session = factory.build_session(
        "alice",
        provider="ollama-cloud",
        model="gpt-4o-mini",
        system_prompt="Consigne.",
        max_history=7,
        temperature=0.5,
        seed=7,
        max_tokens=321,
        thinking="high",
        tools=[{"type": "function", "function": {"name": "t"}}],
    )
    assert session.url == "https://ollama.com/v1/chat/completions"
    assert session.model == "gpt-4o-mini"
    assert session.token == "sk-cloud"
    assert session.system_prompt == "Consigne."
    assert session.max_history == 7
    assert session.temperature == 0.5
    assert session.seed == 7
    assert session.max_tokens == 321
    assert session.reasoning_effort == "high"
    assert session.thinking == "high"
    assert session.tools and session.tools[0]["function"]["name"] == "t"
    assert factory.degradations() == []


def test_degradations_et_omission_des_capacites(tmp_path: Path) -> None:
    content = _PROVIDERS_CONFIG + (
        '\n[providers."opencode-go".models."kimi-k3"]\n'
        "capabilities = { temperature = false, seed = true }\n"
    )
    factory = _factory(tmp_path, content=content, env={"OPENCODE_API_KEY": "sk-go"})
    session = factory.build_session(
        "a",
        provider="opencode-go",
        model="glm-5.3",
        temperature=0.3,
        seed=9,
    )
    # Provider temperature=true (config) ; thinking non déclaré → dégradé ;
    # seed non supporté → omis et dégradé.
    assert session.temperature == 0.3
    assert session.seed is None
    caps = {d.capability: d for d in factory.degradations()}
    assert caps["seed"].agents == ("a",)
    assert caps["thinking"].agents == ("a",)
    assert "temperature" not in caps
    kimi_session = factory.build_session(
        "b", provider="opencode-go", model="kimi-k3", temperature=0.4, seed=3
    )
    assert kimi_session.temperature is None
    assert kimi_session.seed == 3


def test_cle_api_absente_remote_et_require_false(tmp_path: Path) -> None:
    factory = _factory(tmp_path, env={})
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.build_session("a", provider="ollama-cloud", model="m")
    message = str(excinfo.value)
    assert "OLLAMA_API_KEY" in message
    assert "sk-" not in message

    relax = _factory(tmp_path, env={}, require_api_keys=False)
    session = relax.build_session("a", provider="ollama-cloud", model="m")
    assert session.token is None

    # polystrata (managed) : jeton optionnel même sans variable.
    session_poly = factory.build_session("a", provider=None, model=None)
    assert session_poly.token is None

    override = _factory(
        tmp_path,
        env={},
        token_overrides={"ollama-cloud": "cli-token"},
    )
    assert (
        override.build_session("a", provider="ollama-cloud", model="m").token
        == "cli-token"
    )


def test_concurrency_limit_declare_sonde_et_defaut(tmp_path: Path) -> None:
    appels: list[str] = []

    def sonde(url: str) -> int | None:
        appels.append(url)
        return 7

    content = _PROVIDERS_CONFIG + (
        '\n[providers.sonde]\nkind = "openai-chat"\nbase_url = "http://127.0.0.1:9/v1"\n'
        'lifecycle = "remote"\n'
        'capacity_url = "http://127.0.0.1:9/props"\n'
        '\n[providers.nu]\nkind = "openai-chat"\nbase_url = "https://nu/v1"\n'
        'lifecycle = "remote"\n'
    )
    factory = _factory(
        tmp_path, content=content, env={"OLLAMA_API_KEY": "k"}, capacity_probe=sonde
    )
    assert factory.concurrency_limit("ollama-cloud") == 3
    assert factory.concurrency_limit("sonde") == 7
    assert factory.concurrency_limit("sonde") == 7  # cache
    assert appels == ["http://127.0.0.1:9/props"]
    assert factory.concurrency_limit("polystrata") == 7  # sonde /props dérivée
    assert appels[-1] == "http://127.0.0.1:8080/props"
    assert factory.concurrency_limit("nu") == 1  # ni déclaré ni sonde → défaut


def test_concurrency_limit_sonde_vide_ou_en_echec(tmp_path: Path) -> None:
    content = _PROVIDERS_CONFIG + (
        '\n[providers.sonde]\nkind = "openai-chat"\nbase_url = "http://127.0.0.1:9/v1"\n'
        'lifecycle = "remote"\n'
        'capacity_url = "http://127.0.0.1:9/props"\n'
    )
    factory = _factory(
        tmp_path, content=content, env={}, capacity_probe=lambda url: None
    )
    assert factory.concurrency_limit("sonde") == 1


def test_check_local_exclusivity(tmp_path: Path) -> None:
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "k"})
    # Un local + du cloud : OK.
    factory.check_local_exclusivity(
        {
            "a": ("polystrata", "modele-global"),
            "b": ("ollama-cloud", "gpt-oss:120b"),
        }
    )
    # Même couple local partagé : OK.
    factory.check_local_exclusivity(
        {
            "a": ("ollama", "llama3:8b"),
            "b": ("ollama", "llama3:8b"),
        }
    )
    # Défaut cloud + un couple local commun : OK.
    factory.check_local_exclusivity(
        {
            "a": ("ollama-cloud", "gpt-oss:120b"),
            "b": ("ollama", "llama3:8b"),
            "c": ("ollama", "llama3:8b"),
        }
    )
    # Suffixe cloud sur provider local : exempté du slot local.
    factory.check_local_exclusivity(
        {
            "a": ("polystrata", "modele-global"),
            "b": ("ollama", "gemma4:cloud"),
        }
    )
    # Deux couples locaux distincts : refus.
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.check_local_exclusivity(
            {
                "a": ("ollama", "llama3:8b"),
                "b": ("ollama", "mistral:7b"),
            }
        )
    assert "llama3:8b" in str(excinfo.value)
    assert "mistral:7b" in str(excinfo.value)
    # Deux serveurs locaux distincts : refus.
    with pytest.raises(ProviderConfigError):
        factory.check_local_exclusivity(
            {
                "a": ("polystrata", "modele-global"),
                "b": ("ollama", "llama3:8b"),
            }
        )


def test_envoi_normalise_delegue_a_send_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    vus: list[tuple[object, object]] = []

    def faux_send_events(session: object, user_text: object):
        vus.append((session, user_text))
        yield "e1"
        yield "e2"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "send_events", faux_send_events)
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "k"})
    session = factory.build_session("a", provider="ollama-cloud", model="m")
    events = list(factory.stream_fn("ollama-cloud")(session, "bonjour"))
    assert events == ["e1", "e2"]
    assert vus[-1] == (session, "bonjour")
    factory.send_fn("ollama-cloud")(session, None)
    assert vus[-1] == (session, None)


def test_stream_transmet_images_au_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T02 : ``ProviderRuntime.stream`` propage ``images`` au transport."""

    vus: list[dict[str, object]] = []

    def faux_send_events(
        session: object, user_text: object, images: object = None
    ) -> object:
        vus.append({"session": session, "text": user_text, "images": images})
        yield "ok"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "send_events", faux_send_events)
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "k"})
    session = factory.build_session("a", provider="ollama-cloud", model="m")
    runtime = factory.runtime("ollama-cloud")
    assert list(runtime.stream(session, "q")) == ["ok"]
    assert vus[-1]["images"] is None
    assert list(runtime.stream(session, "q", images=["img"])) == ["ok"]
    assert vus[-1]["images"] == ["img"]

    natifs: list[dict[str, object]] = []

    def faux_natif(
        url: str, session: object, user_text: object, images: object = None
    ) -> object:
        natifs.append({"url": url, "text": user_text, "images": images})
        yield "ok"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod.ollama_native, "stream_ollama_native", faux_natif)
    ollama = factory.runtime("ollama")
    assert list(ollama.stream(session, "q", images=["img"])) == ["ok"]
    assert natifs[-1]["images"] == ["img"]


def test_ensure_ready_remote_sonde_et_idempotence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    content = _PROVIDERS_CONFIG + (
        '\n[providers.nu]\nkind = "openai-chat"\nbase_url = "https://nu/v1"\n'
        'lifecycle = "remote"\napi_key_env = "NU_API_KEY"\n'
        'probe_url = "https://nu/v1/models"\n'
    )
    sondes: list[str] = []
    resultat = {"ok": True}

    def fausse_sonde(url: str, timeout: float = 2.0) -> bool:
        sondes.append(url)
        return bool(resultat["ok"])

    monkeypatch.setattr(providers_mod, "_probe_ok", fausse_sonde)
    factory = _factory(tmp_path, content=content, env={"NU_API_KEY": "sk-nu"})
    factory.ensure_ready(["nu", "nu"])
    assert sondes == ["https://nu/v1/models"]
    factory.ensure_ready(["nu"])  # idempotent : pas de nouvelle sonde
    assert sondes == ["https://nu/v1/models"]
    factory.stop()  # remote : no-op

    resultat["ok"] = False
    with pytest.raises(ProviderUnavailableError) as excinfo:
        factory.ensure_ready(["nu"])
    assert "nu" in str(excinfo.value)
    assert "https://nu/v1/models" in str(excinfo.value)


def test_ensure_ready_remote_sans_sonde_et_cle_absente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    monkeypatch.setattr(
        providers_mod,
        "_probe_ok",
        lambda url, timeout=2.0: pytest.fail("aucune sonde ne doit être appelée"),
    )
    factory = _factory(tmp_path, env={"OLLAMA_API_KEY": "sk"})
    factory.ensure_ready(["ollama-cloud"])  # pas de probe_url → clé seule

    sans_cle = _factory(tmp_path, env={})
    with pytest.raises(ProviderConfigError) as excinfo:
        sans_cle.ensure_ready(["ollama-cloud"])
    assert "OLLAMA_API_KEY" in str(excinfo.value)
    relax = _factory(tmp_path, env={}, require_api_keys=False)
    relax.ensure_ready(["ollama-cloud"])  # clé non exigée


def test_ensure_ready_external_sonde_seule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: pytest.fail("external ne doit jamais lancer de serveur"),
    )
    sondes: list[str] = []
    ok = {"value": False}

    def fausse_sonde(url: str, timeout: float = 2.0) -> bool:
        sondes.append(url)
        return ok["value"]

    monkeypatch.setattr(providers_mod, "_probe_ok", fausse_sonde)
    factory = _factory(tmp_path, env={})
    with pytest.raises(ProviderUnavailableError) as excinfo:
        factory.ensure_ready(["ollama"])
    message = str(excinfo.value)
    assert "ollama" in message
    assert "http://127.0.0.1:11434/api/tags" in message
    assert "systemctl" in message
    assert sondes == ["http://127.0.0.1:11434/api/tags"]
    ok["value"] = True
    factory.ensure_ready(["ollama"])
    factory.stop()  # no-op


def test_ensure_ready_managed_delegue_et_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    instances: list[object] = []
    etat = {"ensure": True}
    relances: list[object] = []

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: ServerSettings) -> None:
            self.chat_url = chat_url
            self.settings = settings
            self.stops = 0
            instances.append(self)

        def ensure(self) -> bool:
            relances.append(self)
            return bool(etat["ensure"])

        def stop(self) -> None:
            self.stops += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)
    content = _PROVIDERS_CONFIG.replace(
        '[providers.polystrata]\nkind = "polystrata"\n',
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'lifecycle = "managed"\n'
        'directory = "/srv"\n'
        'command = ["run-server"]\n',
    )
    factory = _factory(tmp_path, content=content, env={})
    factory.ensure_ready(["polystrata", "polystrata"])
    assert len(instances) == 1
    first = instances[0]
    assert first.chat_url == DEFAULT_URL
    assert first.settings == ServerSettings(directory="/srv", command=["run-server"])
    factory.ensure_ready(["polystrata"])  # idempotent
    assert len(instances) == 1
    factory.stop()
    factory.stop()  # idempotent
    assert first.stops == 1

    etat["ensure"] = False
    with pytest.raises(ProviderUnavailableError) as excinfo:
        factory.ensure_ready(["polystrata"])
    message = str(excinfo.value)
    assert "polystrata" in message
    assert "[providers.polystrata]" in message
    assert "[server]" not in message
    factory.stop()  # sûr après échec


def test_ensure_ready_managed_sans_command_echec_explicite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T01 : plus de fallback ``[server]`` ; erreur explicite sans lancement."""
    from ai_studio.core import providers as providers_mod

    vus: list[ServerSettings] = []

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: ServerSettings) -> None:
            vus.append(settings)

        def ensure(self) -> bool:
            return False

        def stop(self) -> None:
            pass

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)
    factory = _factory(tmp_path, env={})
    with pytest.raises(ProviderUnavailableError) as excinfo:
        factory.ensure_ready(["polystrata"])
    message = str(excinfo.value)
    assert "[providers.polystrata]" in message
    assert "[server]" not in message
    assert vus == [ServerSettings(directory=None, command=None)]


def test_ensure_ready_managed_command_declaree_sans_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    instances: list[object] = []

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: ServerSettings) -> None:
            self.chat_url = chat_url
            self.settings = settings
            instances.append(self)

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            pass

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)
    content = _PROVIDERS_CONFIG + (
        '\n[providers.ollama-service]\nkind = "ollama-native"\nbase_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "managed"\ncommand = ["ollama", "serve"]\n'
        'directory = "/srv/ollama"\n'
    )
    factory = _factory(tmp_path, content=content, env={})
    factory.ensure_ready(["ollama-service"])
    assert len(instances) == 1
    assert instances[0].settings == ServerSettings(
        directory="/srv/ollama", command=["ollama", "serve"]
    )


def test_probe_capacity_et_probe_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import urllib.error

    from ai_studio.core import providers as providers_mod

    class _Resp:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return self._body

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda url, timeout=2.0: _Resp(b'{"total_slots": 4}'),
    )
    assert providers_mod.probe_capacity("http://h/props") == 4
    assert providers_mod._probe_ok("http://h/health") is True

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda url, timeout=2.0: _Resp(b'{"total_slots": 0}'),
    )
    assert providers_mod.probe_capacity("http://h/props") is None

    def _boom(url: str, timeout: float = 2.0) -> object:
        raise urllib.error.URLError("down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert providers_mod.probe_capacity("http://h/props") is None
    assert providers_mod._probe_ok("http://h/health") is False

    def _http_err(url: str, timeout: float = 2.0) -> object:
        raise urllib.error.HTTPError(url, 404, "not found", None, None)

    monkeypatch.setattr(urllib.request, "urlopen", _http_err)
    assert providers_mod._probe_ok("http://h/health") is True


def test_with_base_url_recalcule_les_sondes() -> None:
    spec = ProviderSpec(
        provider_id="polystrata",
        base_url="http://127.0.0.1:8080/v1",
        lifecycle="managed",
        capacity_url="http://127.0.0.1:8080/props",
        probe_url="http://127.0.0.1:8080/health",
    )
    updated = spec.with_base_url("http://127.0.0.1:9999/v1")
    assert updated.chat_url == "http://127.0.0.1:9999/v1/chat/completions"
    assert updated.probe_url == "http://127.0.0.1:9999/health"
    assert updated.capacity_url == "http://127.0.0.1:9999/props"
    # URL complète chat/completions acceptée telle quelle.
    full = spec.with_base_url("http://h:1/v1/chat/completions")
    assert full.chat_url == "http://h:1/v1/chat/completions"
    assert full.probe_url == "http://h:1/health"


def test_parse_default_model_et_check_models(tmp_path: Path) -> None:
    """PRD-025/TICKET-06 : clés `default_model` et `check_models`."""
    content = (
        '[providers]\ndefault = "ollama"\n\n'
        '[providers."ollama"]\nkind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'default_model = "gemma4:12b"\n'
        "check_models = false\n\n"
        '[providers."polystrata"]\nkind = "polystrata"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    spec = catalog.get("ollama")
    assert spec.default_model == "gemma4:12b"
    assert spec.check_models is False
    poly = catalog.get("polystrata")
    assert poly.check_models is False
    assert poly.default_model is None
    content2 = '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\nlifecycle = "remote"\n'
    assert (
        load_providers_config(_settings(tmp_path, content2), env={})
        .get("p")
        .check_models
        is True
    )


@pytest.mark.parametrize(
    "line",
    ['default_model = "  "\n', "default_model = 5\n", "check_models = 'oui'\n"],
)
def test_parse_default_model_check_models_invalides(tmp_path: Path, line: str) -> None:
    content = (
        '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\nlifecycle = "remote"\n'
        + line
    )
    with pytest.raises(ProviderConfigError):
        load_providers_config(_settings(tmp_path, content), env={})


def test_resolve_precedence_du_modele(tmp_path: Path) -> None:
    """Agent > surcharge CLI (--model) > default_model du provider > défaut du run."""
    content = (
        '[providers]\ndefault = "q"\n\n'
        '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\nlifecycle = "remote"\n'
        'default_model = "gemma4:12b"\n'
        '[providers."q"]\nkind = "openai-chat"\nbase_url = "https://q/v1"\nlifecycle = "remote"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    factory = ProviderFactory(catalog, default_model="fallback", require_api_keys=False)
    assert factory.resolve(provider="p", model=None) == ("p", "gemma4:12b")
    assert factory.resolve(provider="p", model="agent-model") == ("p", "agent-model")
    assert factory.resolve(provider="q", model=None) == ("q", "fallback")
    override = ProviderFactory(
        catalog,
        default_model="fallback",
        require_api_keys=False,
        model_override="cli-model",
    )
    assert override.resolve(provider="p", model=None) == ("p", "cli-model")
    assert override.resolve(provider="p", model="agent-model") == (
        "p",
        "agent-model",
    )
    assert override.resolve(provider=None, model=None) == (
        "q",
        "cli-model",
    )


def test_check_models_presence_absence_et_inventaire_ko(tmp_path: Path) -> None:
    content = (
        '[providers]\ndefault = "ollama"\n\n'
        '[providers."ollama"]\nkind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'default_model = "gemma4:12b"\n\n'
        '[providers."polystrata"]\nkind = "polystrata"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    appels: list[tuple[str, str | None]] = []

    def sonde(url: str, token: str | None) -> list[str] | None:
        appels.append((url, token))
        return ["gemma4:12b", "qwen4:iq4_xs"]

    factory = ProviderFactory(
        catalog, default_model="fallback", require_api_keys=False, models_probe=sonde
    )
    assignments = {
        "a": factory.resolve(provider="ollama", model=None),
        "b": factory.resolve(provider="ollama", model="qwen4:iq4_xs"),
    }
    factory.check_models(assignments)
    assert appels == [("http://127.0.0.1:11434/v1/models", None)]

    absent = ProviderFactory(
        catalog,
        default_model="fallback",
        require_api_keys=False,
        models_probe=lambda url, token: ["qwen4:iq4_xs"],
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        absent.check_models({"a": ("ollama", "gemma4:12b")})
    message = str(excinfo.value)
    assert "gemma4:12b" in message
    assert "qwen4:iq4_xs" in message
    assert "ollama list" in message

    ko = ProviderFactory(
        catalog,
        default_model="fallback",
        require_api_keys=False,
        models_probe=lambda url, token: None,
    )
    with pytest.raises(ProviderUnavailableError) as excinfo_ko:
        ko.check_models({"a": ("ollama", "gemma4:12b")})
    assert "http://127.0.0.1:11434/v1/models" in str(excinfo_ko.value)

    factory_skip = ProviderFactory(
        catalog,
        default_model="fallback",
        require_api_keys=False,
        models_probe=lambda url, token: pytest.fail("sonde interdite"),
    )
    factory_skip.check_models({"a": ("polystrata", "polystrata")})
    no_check = load_providers_config(
        _settings(
            tmp_path,
            '[providers."p"]\nkind = "openai-chat"\nbase_url = "https://p/v1"\nlifecycle = "remote"\n'
            "check_models = false\n",
        ),
        env={},
    )
    ProviderFactory(
        no_check,
        default_model="m",
        require_api_keys=False,
        models_probe=lambda url, token: pytest.fail("sonde interdite"),
    ).check_models({"a": ("p", "absent")})


def test_check_models_transmet_le_token_sans_le_divulgacher(tmp_path: Path) -> None:
    content = (
        '[providers."cloud"]\nkind = "openai-chat"\n'
        'base_url = "https://cloud/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "CLOUD_KEY"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    vus: list[tuple[str, str | None]] = []
    factory = ProviderFactory(
        catalog,
        default_model="m",
        env={"CLOUD_KEY": "sk-secret"},
        models_probe=lambda url, token: vus.append((url, token)) or ["absent"],
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.check_models({"a": ("cloud", "m")})
    assert vus == [("https://cloud/v1/models", "sk-secret")]
    assert "sk-secret" not in str(excinfo.value)


def test_probe_models_formes_openai_et_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import urllib.error

    from ai_studio.core import providers as providers_mod

    class _Resp:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return self._body

    requetes: list[object] = []

    def fake_urlopen(request: object, timeout: float = 2.0) -> object:
        requetes.append(request)
        return _Resp(b'{"data": [{"id": "gemma4:12b"}, {"id": " qwen4:iq4_xs "}]}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert providers_mod.probe_models("http://h/v1/models", "sk-tok") == [
        "gemma4:12b",
        "qwen4:iq4_xs",
    ]
    headers = dict(requetes[0].header_items())  # type: ignore[attr-defined]
    assert headers.get("Authorization") == "Bearer sk-tok"

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout=2.0: _Resp(
            b'{"models": [{"name": "gemma4:12b"}, {"name": "qwen4:iq4_xs"}]}'
        ),
    )
    assert providers_mod.probe_models("http://h/api/tags") == [
        "gemma4:12b",
        "qwen4:iq4_xs",
    ]

    def _boom(request: object, timeout: float = 2.0) -> object:
        raise urllib.error.URLError("down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert providers_mod.probe_models("http://h/v1/models") is None


def test_probe_loaded_model_formes(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.error

    from ai_studio.core import providers as providers_mod

    class _Resp:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return self._body

    def _set(body: bytes) -> None:
        monkeypatch.setattr(
            urllib.request,
            "urlopen",
            lambda request, timeout=2.0: _Resp(body),
        )

    _set(
        b'{"data": [{"id": "qwen4-35b-a3b-ud-iq4_xs", "status": {"value": "loaded"}}]}'
    )
    assert (
        providers_mod.probe_loaded_model("http://h/v1/models")
        == "qwen4-35b-a3b-ud-iq4_xs"
    )
    _set(b'{"data": [{"id": "modele-unique"}]}')
    assert providers_mod.probe_loaded_model("http://h/v1/models") == "modele-unique"
    _set(b'{"data": [{"id": "a"}, {"id": "b"}]}')
    assert providers_mod.probe_loaded_model("http://h/v1/models") is None

    def _boom(request: object, timeout: float = 2.0) -> object:
        raise urllib.error.URLError("down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert providers_mod.probe_loaded_model("http://h/v1/models") is None


def test_urls_natives_et_sondes_preservent_sous_chemin() -> None:
    """PRD-028/T05 : un sous-chemin de base_url est conservé dans les dérivations."""
    from ai_studio.core.ollama_native import native_chat_url
    from ai_studio.core.providers import probe_thinking

    assert (
        native_chat_url("http://h:11434/proxy/ollama/v1")
        == "http://h:11434/proxy/ollama/api/chat"
    )
    spec = ProviderSpec(
        provider_id="ollama",
        base_url="http://h:11434/proxy/ollama/v1",
        lifecycle="external",
        kind="ollama-native",
        probe_url="http://h:11434/proxy/ollama/api/tags",
    )
    seen: list[str] = []

    def fetch(url: str, **kwargs: object) -> dict[str, object]:
        seen.append(url)
        return {"thinking": {"values": [False, True], "default": True}}

    probe_thinking(spec, "m", fetch=fetch)
    assert seen == ["http://h:11434/proxy/ollama/api/show"]


def test_resolve_effective_models_alias_serveur_local(tmp_path: Path) -> None:
    content = (
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers."cloud"]\nkind = "openai-chat"\nbase_url = "https://cloud/v1"\nlifecycle = "remote"\n'
        '[providers."polystrata"]\nkind = "polystrata"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    sondes: list[tuple[str, str | None]] = []

    def sonde(url: str, token: str | None) -> str | None:
        sondes.append((url, token))
        return "qwen4-35b-a3b-ud-iq4_xs"

    factory = ProviderFactory(
        catalog,
        default_model="polystrata",
        require_api_keys=False,
        loaded_model_probe=sonde,
    )
    assignments = {
        "a": ("polystrata", "polystrata"),
        "b": ("cloud", "m-cloud"),
    }
    factory.resolve_effective_models(assignments)
    # Seul le provider managed (serveur local) est sondé.
    assert sondes == [("http://127.0.0.1:8080/v1/models", None)]
    assert (
        factory.effective_model("polystrata", "polystrata") == "qwen4-35b-a3b-ud-iq4_xs"
    )
    assert factory.effective_model("polystrata", "autre") == "autre"
    assert factory.effective_model("cloud", "m-cloud") == "m-cloud"

    # Sonde ambiguë/illisible → modèle demandé inchangé (best-effort).
    sans = ProviderFactory(
        catalog,
        default_model="polystrata",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: None,
    )
    sans.resolve_effective_models(assignments)
    assert sans.effective_model("polystrata", "polystrata") == "polystrata"


def _fake_upstream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    entries: list[dict[str, object]],
) -> tuple[Path, Path, list[list[str]]]:
    """Fausse installation PolyStrata amont (terminal/strata.py + venv) + faux CLI."""
    import json
    import subprocess

    root = tmp_path / "PolyStrata"
    terminal = root / "terminal"
    (terminal / ".venv" / "bin").mkdir(parents=True, exist_ok=True)
    (terminal / "strata.py").write_text("# fake strata", encoding="utf-8")
    python = terminal / ".venv" / "bin" / "python"
    python.write_text("#!/bin/sh\n", encoding="utf-8")
    python.chmod(0o755)
    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: object) -> object:
        commands.append(list(command))
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"ok": True, "models": entries}), stderr=""
        )

    monkeypatch.setattr(
        "ai_studio.core.providers_upstream.subprocess.run",
        fake_run,
    )
    return root, terminal, commands


def _polystrata_settings(tmp_path: Path, settings_text: str) -> Path:
    return _settings(tmp_path, settings_text)


def test_inventaire_upstream_et_selection_run_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025/TICKET-07 : inventaire `strata models list`, présence vérifiée."""
    from ai_studio.core.providers import list_upstream_models, select_upstream_model

    root = tmp_path / "PolyStrata"
    terminal = root / "terminal"
    (terminal / ".venv" / "bin").mkdir(parents=True)
    (terminal / "strata.py").write_text("# fake", encoding="utf-8")
    python = terminal / ".venv" / "bin" / "python"
    python.write_text("#!/bin/sh\n", encoding="utf-8")
    python.chmod(0o755)
    cfg_present = terminal / "strata-qwen4-ud-iq4_xs.json"
    cfg_missing = terminal / "strata-qwen4-ud-q3_k_xl.json"
    cfg_present.write_text("{}", encoding="utf-8")
    cfg_missing.write_text("{}", encoding="utf-8")
    entries = [
        {
            "id": "qwen4-ud-iq4_xs",
            "name": "qwen4-35b-a3b-ud-iq4_xs",
            "source_config": str(cfg_present),
            "component_status": "present",
            "missing": [],
        },
        {
            "id": "qwen4-ud-q3_k_xl",
            "name": "qwen4-35b-a3b-ud-q3_k_xl",
            "source_config": str(cfg_missing),
            "component_status": "missing_or_invalid",
            "missing": [{"file": "mmproj-BF16.gguf"}],
        },
    ]
    _, _, commands = _fake_upstream(tmp_path, monkeypatch, entries)
    listed = list_upstream_models(str(root))
    assert len(listed) == 2
    cmd = commands[0]
    assert cmd[1] == str(terminal / "strata.py")
    assert cmd[2:6] == ["models", "list", "--installed", "--install-dir"]
    assert cmd[6] == str(terminal)
    assert "--quiet" in cmd and "--output" in cmd and "json" in cmd
    assert select_upstream_model(str(root), "qwen4-35b-a3b-ud-iq4_xs") == cfg_present
    with pytest.raises(ProviderConfigError) as excinfo:
        select_upstream_model(str(root), "qwen4-35b-a3b-ud-q3_k_xl")
    msg = str(excinfo.value)
    assert "composants manquants" in msg
    assert "mmproj-BF16.gguf" in msg
    assert "qwen4-35b-a3b-ud-iq4_xs" in msg
    assert "setup.sh" in msg
    with pytest.raises(ProviderConfigError) as excinfo2:
        select_upstream_model(str(root), "modele-inconnu")
    assert "présents" in str(excinfo2.value)


def test_inventaire_upstream_subprocess_encoding_utf8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T01 : l'inventaire upstream décode explicitement en UTF-8."""
    import json
    import subprocess

    from ai_studio.core.providers import list_upstream_models

    root = tmp_path / "PolyStrata"
    terminal = root / "terminal"
    (terminal / ".venv" / "bin").mkdir(parents=True)
    (terminal / "strata.py").write_text("# fake", encoding="utf-8")
    python = terminal / ".venv" / "bin" / "python"
    python.write_text("#!/bin/sh\n", encoding="utf-8")
    python.chmod(0o755)
    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> object:
        captured.update(kwargs)
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"ok": True, "models": []}), stderr=""
        )

    monkeypatch.setattr("ai_studio.core.providers_upstream.subprocess.run", fake_run)
    assert list_upstream_models(str(root)) == []
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"


def test_inventaire_upstream_outil_indisponible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core.providers import list_upstream_models

    with pytest.raises(ProviderUnavailableError) as excinfo:
        list_upstream_models(str(tmp_path / "absent"))
    assert "introuvable" in str(excinfo.value)

    root, terminal, _commands = _fake_upstream(tmp_path, monkeypatch, [])
    (terminal / "strata.py").unlink()
    with pytest.raises(ProviderUnavailableError):
        list_upstream_models(str(root))

    (terminal / "strata.py").write_text("# fake", encoding="utf-8")

    class _Fail:
        returncode = 1
        stdout = ""
        stderr = "boom inventaire"

    monkeypatch.setattr(
        "ai_studio.core.providers_upstream.subprocess.run",
        lambda command, **kwargs: _Fail(),
    )
    with pytest.raises(ProviderUnavailableError) as excinfo2:
        list_upstream_models(str(root))
    assert "boom inventaire" in str(excinfo2.value)


def test_ensure_ready_polystrata_par_run_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025/TICKET-07 : lancement via `strata serve --profile <config>` du modèle."""
    from ai_studio.core import providers as providers_mod

    target = "qwen4-35b-a3b-ud-iq4_xs"
    cfg = tmp_path / "PolyStrata" / "terminal" / "strata-qwen4-ud-iq4_xs.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("{}", encoding="utf-8")
    root, terminal, _commands = _fake_upstream(
        tmp_path,
        monkeypatch,
        [
            {
                "id": "qwen4-ud-iq4_xs",
                "name": target,
                "source_config": str(cfg),
                "component_status": "present",
            }
        ],
    )
    settings_path = _polystrata_settings(
        tmp_path,
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:9099/v1"\n'
        "directory = '" + str(root) + "'\n"
        f'default_model = "{target}"\n'
        "local = true\n"
        "parallel = 4\n",
    )
    catalog = load_providers_config(settings_path, env={})
    instances: list[object] = []

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: ServerSettings) -> None:
            self.chat_url = chat_url
            self.settings = settings
            self.stops = 0
            instances.append(self)

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            self.stops += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)
    monkeypatch.setattr(providers_mod, "_probe_ok", lambda url, timeout=2.0: False)
    factory = ProviderFactory(
        catalog,
        default_model="polystrata",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: target,
    )
    factory.ensure_ready(["polystrata"], models_by_provider={"polystrata": target})
    assert len(instances) == 1
    lifecycle = instances[0]
    assert lifecycle.chat_url == "http://127.0.0.1:9099/v1/chat/completions"
    assert lifecycle.settings.directory == str(terminal)
    cmd = list(lifecycle.settings.command or [])
    assert cmd[2:6] == ["serve", "--profile", str(cfg), "--port"]
    assert cmd[6] == "9099"
    assert cmd[cmd.index("--parallel") + 1] == "4"
    assert cmd[-1] == "--quiet"
    factory.stop()
    factory.stop()
    assert lifecycle.stops == 1


def test_ensure_ready_polystrata_modele_absent_alerte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    target = "qwen4-35b-a3b-ud-iq4_xs"
    root = tmp_path / "PolyStrata"
    terminal = root / "terminal"
    (terminal / ".venv" / "bin").mkdir(parents=True)
    (terminal / "strata.py").write_text("# fake", encoding="utf-8")
    python = terminal / ".venv" / "bin" / "python"
    python.write_text("#!/bin/sh\n", encoding="utf-8")
    python.chmod(0o755)
    other_cfg = terminal / "strata-qwen4-ud-q3_k_xl.json"
    other_cfg.write_text("{}", encoding="utf-8")
    _fake_upstream(
        tmp_path,
        monkeypatch,
        [
            {
                "id": "qwen4-ud-q3_k_xl",
                "name": "qwen4-35b-a3b-ud-q3_k_xl",
                "source_config": str(other_cfg),
                "component_status": "present",
            }
        ],
    )
    settings_path = _polystrata_settings(
        tmp_path,
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        "directory = '" + str(root) + "'\n"
        f'default_model = "{target}"\n',
    )
    catalog = load_providers_config(settings_path, env={})
    monkeypatch.setattr(providers_mod, "_probe_ok", lambda url, timeout=2.0: False)
    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: pytest.fail("aucun lancement si modèle absent"),
    )
    factory = ProviderFactory(
        catalog, default_model="polystrata", require_api_keys=False
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.ensure_ready(["polystrata"], models_by_provider={"polystrata": target})
    msg = str(excinfo.value)
    assert target in msg
    assert "qwen4-35b-a3b-ud-q3_k_xl" in msg
    assert "setup.sh" in msg


def test_ensure_ready_polystrata_serveur_deja_lance_utilise_modele_charge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Serveur déjà lancé → le modèle chargé est utilisé (pas d'erreur, pas de lancement)."""
    from ai_studio.core import providers as providers_mod

    target = "qwen4-35b-a3b-ud-iq4_xs"
    loaded = "modele-charge-Y"
    settings_path = _polystrata_settings(
        tmp_path,
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'directory = "/chemin/quelconque"\n'
        f'default_model = "{target}"\n',
    )
    catalog = load_providers_config(settings_path, env={})
    monkeypatch.setattr(providers_mod, "_probe_ok", lambda url, timeout=2.0: True)
    from ai_studio.core import providers_upstream as upstream_mod

    monkeypatch.setattr(
        upstream_mod.subprocess,
        "run",
        lambda *a, **k: pytest.fail("inventaire non nécessaire serveur déjà lancé"),
    )
    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: pytest.fail("pas de lancement si serveur déjà là"),
    )
    factory = ProviderFactory(
        catalog,
        default_model="polystrata",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: loaded,
    )
    factory.ensure_ready(["polystrata"], models_by_provider={"polystrata": target})
    assert factory.effective_model("polystrata", target) == loaded
    session = factory.build_session("a", provider="polystrata", model=None)
    assert session.model == loaded
    factory.stop()  # no-op (aucun serveur possédé)


def test_ensure_ready_polystrata_incoherence_apres_lancement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    target = "qwen4-35b-a3b-ud-iq4_xs"
    cfg = tmp_path / "PolyStrata" / "terminal" / "strata-qwen4-ud-iq4_xs.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("{}", encoding="utf-8")
    root, _terminal, _commands = _fake_upstream(
        tmp_path,
        monkeypatch,
        [
            {
                "id": "qwen4-ud-iq4_xs",
                "name": target,
                "source_config": str(cfg),
                "component_status": "present",
            }
        ],
    )
    settings_path = _polystrata_settings(
        tmp_path,
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        "directory = '" + str(root) + "'\n"
        f'default_model = "{target}"\n',
    )
    catalog = load_providers_config(settings_path, env={})
    instances: list[object] = []

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: ServerSettings) -> None:
            self.stops = 0
            instances.append(self)

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            self.stops += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)
    monkeypatch.setattr(providers_mod, "_probe_ok", lambda url, timeout=2.0: False)
    factory = ProviderFactory(
        catalog,
        default_model="polystrata",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: "autre-modele",
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.ensure_ready(["polystrata"], models_by_provider={"polystrata": target})
    assert "autre-modele" in str(excinfo.value)
    assert target in str(excinfo.value)
    assert instances and instances[0].stops == 1


def test_switch_polystrata_model_http_et_erreurs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io
    import urllib.error

    from ai_studio.core import providers_upstream

    requetes: list[object] = []

    class _Resp:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"status": "loaded"}'

    def fake_urlopen(request: object, timeout: float = 180.0) -> object:
        requetes.append(request)
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    providers_upstream.switch_polystrata_model(
        "http://127.0.0.1:8080/v1/chat/completions", "modele-B", "sk-tok"
    )
    req = requetes[0]
    assert req.full_url == "http://127.0.0.1:8080/api/models/load"  # type: ignore[attr-defined]
    assert json.loads(req.data.decode("utf-8")) == {"model": "modele-B"}  # type: ignore[attr-defined]
    assert dict(req.header_items()).get("Authorization") == "Bearer sk-tok"  # type: ignore[attr-defined]

    def _http_err(code: int, body: bytes):
        def _raise(request: object, timeout: float = 180.0) -> object:
            raise urllib.error.HTTPError(
                "http://h", code, "err", None, io.BytesIO(body)
            )

        return _raise

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        _http_err(404, b'{"error": {"message": "no model named \'x\'"}}'),
    )
    with pytest.raises(ProviderConfigError) as excinfo:
        providers_upstream.switch_polystrata_model("http://h/v1", "x")
    assert "no model named" in str(excinfo.value)

    monkeypatch.setattr(urllib.request, "urlopen", _http_err(503, b"{}"))
    with pytest.raises(ProviderUnavailableError):
        providers_upstream.switch_polystrata_model("http://h/v1", "x")

    def _boom(request: object, timeout: float = 180.0) -> object:
        raise urllib.error.URLError("down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    with pytest.raises(ProviderUnavailableError):
        providers_upstream.switch_polystrata_model("http://h/v1", "x")


def test_ensure_ready_bascule_seulement_serveur_possede(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ai_studio.core import providers as providers_mod

    target = "modele-B"
    settings_path = _settings(
        tmp_path,
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'directory = "/chemin/quelconque"\n'
        f'default_model = "{target}"\n',
    )
    catalog = load_providers_config(settings_path, env={})
    monkeypatch.setattr(providers_mod, "_probe_ok", lambda url, timeout=2.0: True)
    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: pytest.fail("pas de lancement serveur déjà en marche"),
    )
    etat = {"loaded": "modele-A"}
    bascules: list[tuple[str, str]] = []

    def fake_switch(chat_url: str, model: str, token: str | None = None) -> None:
        bascules.append((chat_url, model))
        etat["loaded"] = model

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "switch_polystrata_model", fake_switch)

    # CLI (allow_model_switch=False) : serveur non possédé → modèle chargé utilisé.
    cli_factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: etat["loaded"],
    )
    cli_factory.ensure_ready(["polystrata"], models_by_provider={"polystrata": target})
    assert bascules == []
    assert cli_factory.effective_model("polystrata", target) == "modele-A"

    # Console (serveur possédé) : bascule à chaud vers le modèle demandé.
    console_factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        loaded_model_probe=lambda url, token: etat["loaded"],
    )
    console_factory.ensure_ready(
        ["polystrata"],
        models_by_provider={"polystrata": target},
        allow_model_switch=True,
    )
    assert bascules == [("http://127.0.0.1:8080/v1/chat/completions", target)]
    assert etat["loaded"] == target
    assert console_factory.effective_model("polystrata", target) == target


def test_session_header_genere_un_id_par_session(tmp_path: Path) -> None:
    """`session_header` déclaré → ID de session stable par conversation."""
    content = (
        '[providers."opencode-go"]\nkind = "opencode"\n'
        'base_url = "https://example.invalid/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "GO_KEY"\n'
        "local = false\n"
        'session_header = "x-opencode-session"\n'
    )
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    spec = catalog.get("opencode-go")
    assert spec.session_header == "x-opencode-session"
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        env={},
    )
    first = factory.build_session("a", provider="opencode-go", model="kimi-k3")
    second = factory.build_session("b", provider="opencode-go", model="kimi-k3")
    first_sid = first.extra_headers["x-opencode-session"]
    second_sid = second.extra_headers["x-opencode-session"]
    assert first_sid.startswith("ses_")
    assert second_sid.startswith("ses_")
    assert first_sid != second_sid


def test_update_default_inference_preserve_et_atomique(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-026/T02 : mise à jour ciblée, commentaires préservés, échec atomique."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import update_default_inference

    path = tmp_path / "settings.toml"
    original = (
        "# commentaire gardé\n"
        "[providers]\n"
        'default = "ollama"\n\n'
        "[providers.ollama]\nkind = 'ollama-native'\n"
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'default_model = "gemma4:12b"\n\n'
        "[sandbox]\n"
        'root = "/tmp/sandbox"\n'
    )
    path.write_text(original, encoding="utf-8")
    update_default_inference("ollama", "qwen4:iq4_xs", path=path)
    text = path.read_text(encoding="utf-8")
    assert "# commentaire gardé" in text
    assert 'default_model = "qwen4:iq4_xs"' in text
    assert 'root = "/tmp/sandbox"' in text
    assert (
        load_providers_config(path, env={}).get("ollama").default_model
        == "qwen4:iq4_xs"
    )

    # Échec du remplacement : fichier d'origine intact, pas de fichier temporaire.
    before = path.read_text(encoding="utf-8")
    monkeypatch.setattr(
        providers_mod.os,
        "replace",
        lambda src, dst: (_ for _ in ()).throw(OSError("boom")),
    )
    with pytest.raises(ProviderConfigError):
        update_default_inference("ollama", "autre-modele", path=path)
    assert path.read_text(encoding="utf-8") == before
    assert not list(tmp_path.glob(".*.tmp"))


def test_update_default_inference_cree_settings_absent(tmp_path: Path) -> None:
    """PRD-028/T03 : settings absent → création minimale validée."""
    from ai_studio.core.providers import update_default_inference

    path = tmp_path / "sous" / "settings.toml"
    update_default_inference(
        "polystrata",
        "modele-A",
        kind="polystrata",
        path=path,
        default_thinking="high",
        update_thinking=True,
    )
    assert path.is_file()
    catalog = load_providers_config(path, env={})
    assert catalog.default == "polystrata"
    assert catalog.get("polystrata").default_model == "modele-A"
    assert catalog.get("polystrata").default_thinking == "high"


def test_release_ollama_models_keep_alive_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """PRD-025/T03 : libération VRAM Ollama via /api/ps + /api/generate keep_alive=0."""
    import io
    import json
    import urllib.request

    from ai_studio.core.providers import release_ollama_models

    seen: list[tuple[str, dict[str, object] | None]] = []

    class _Response(io.BytesIO):
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

    def fake_urlopen(request: object, timeout: float = 0.0) -> _Response:
        url = request.full_url  # type: ignore[attr-defined]
        data = request.data  # type: ignore[attr-defined]
        seen.append((url, json.loads(data) if data else None))
        if url.endswith("/api/ps"):
            return _Response(json.dumps({"models": [{"name": "gemma4:12b"}]}).encode())
        return _Response(b"{}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    unloaded = release_ollama_models("http://127.0.0.1:11434/v1")
    assert unloaded == ["gemma4:12b"]
    assert seen[0][0].endswith("/api/ps")
    assert seen[1][0].endswith("/api/generate")
    assert seen[1][1] == {
        "model": "gemma4:12b",
        "prompt": "",
        "stream": False,
        "keep_alive": 0,
    }


def test_factory_libere_ollama_avant_lancement_managed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un serveur local managed libère Ollama local avant son lancement."""
    from ai_studio.core import providers as providers_mod

    content = """
[providers]
default = "polystrata"

[providers.polystrata]
kind = "polystrata"
base_url = "http://127.0.0.1:8080/v1"
lifecycle = "managed"
directory = "/tmp/upstream"
default_model = "modele-A"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true
"""
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    calls: list[str] = []
    monkeypatch.setattr(
        providers_mod, "release_ollama_models", lambda url: calls.append(url) or []
    )
    factory = ProviderFactory(catalog, default_model="modele-A", require_api_keys=False)
    factory._release_competing_local_resources("polystrata")
    assert calls == ["http://127.0.0.1:11434/v1"]


def test_provider_parallel_parse_et_borne(tmp_path: Path) -> None:
    """`parallel` : entier 1..1024, surcharge partielle du provider polystrata."""
    path = _settings(
        tmp_path,
        '[providers.polystrata]\nkind = "polystrata"\ndirectory = "/tmp/x"\nparallel = 4\n',
    )
    catalog = load_providers_config(path, env={})
    assert catalog.get("polystrata").parallel == 4
    bad = _settings(
        tmp_path,
        '[providers.polystrata]\nkind = "polystrata"\ndirectory = "/tmp/x"\nparallel = 0\n',
    )
    with pytest.raises(ProviderConfigError):
        load_providers_config(bad, env={})


def test_normalize_thinking_et_descripteurs_par_kind() -> None:
    """PRD-033/T02 : normalisation canonique ; descripteurs viennent du kind."""
    from ai_studio.core.providers import resolve_thinking

    assert normalize_thinking_value(False) == "off"
    assert normalize_thinking_value(True) == "on"
    assert normalize_thinking_value("none") == "off"
    assert normalize_thinking_value("TRUE") == "on"
    assert normalize_thinking_value("xhigh") == "xhigh"
    assert normalize_thinking_value("inconnu") is None

    generic = ProviderSpec(provider_id="p", base_url="https://p/v1", lifecycle="remote")
    assert resolve_thinking(generic, "m").supported is False

    ollama = ProviderSpec(
        provider_id="o",
        base_url="http://127.0.0.1:11434/v1",
        lifecycle="external",
        kind="ollama-native",
    )
    spec = resolve_thinking(ollama, "m")
    assert spec.supported is True
    assert spec.values == ("off", "on")
    assert spec.request_param == "think"
    assert spec.response_field == "reasoning"

    poly = ProviderSpec(
        provider_id="p",
        base_url="http://127.0.0.1:8080/v1",
        lifecycle="managed",
        kind="polystrata",
    )
    poly_spec = resolve_thinking(poly, "m")
    assert poly_spec.values == ("off", "low", "medium", "high", "xhigh")
    assert poly_spec.default == "high"
    assert poly_spec.request_param == "reasoning_effort"

    declared = ProviderSpec(
        provider_id="p",
        base_url="https://p/v1",
        lifecycle="remote",
        capabilities=CapabilitiesSpec(
            thinking=ThinkingSpec(
                supported=True,
                values=("off", "on"),
                request_param="thinking",
                response_field="reasoning_content",
                source="config",
            )
        ),
    )
    declared_spec = resolve_thinking(declared, "m")
    assert declared_spec.values == ("off", "on")
    assert declared_spec.request_param == "thinking"


def test_parse_thinking_table_config(tmp_path: Path) -> None:
    """PRD-027/T01 : un descripteur thinking explicite est parsé/validé."""
    content = """
[providers.polystrata]
kind = "polystrata"
default_thinking = "high"

[providers.polystrata.capabilities.thinking]
supported = true
values = ["off", "low", "high", "xhigh"]
default = "high"
request_param = "reasoning_effort"
response_field = "reasoning_content"
"""
    catalog = load_providers_config(_settings(tmp_path, content), env={})
    spec = catalog.get("polystrata")
    assert spec.default_thinking == "high"
    assert spec.capabilities.thinking is not None
    assert spec.capabilities.thinking.values == ("off", "low", "high", "xhigh")
    assert spec.capabilities.thinking.default == "high"


def test_probe_thinking_ollama_show_bool_et_niveaux() -> None:
    """PRD-027/T01 : sonde /api/show (booléen Nemotron et niveaux DeepSeek)."""
    from ai_studio.core.providers import probe_thinking

    spec = ProviderSpec(
        provider_id="ollama",
        base_url="http://127.0.0.1:11434/v1",
        lifecycle="external",
        kind="ollama-native",
        probe_url="http://127.0.0.1:11434/api/tags",
    )
    seen: list[str] = []

    def fetch(url: str, *, data=None, token=None, timeout=2.0):
        seen.append(url)
        model = data["model"] if isinstance(data, dict) else ""
        if model == "nemotron":
            return {"thinking": {"values": [False, True], "default": True}}
        return {
            "thinking": {
                "values": [False, "low", "high", "max"],
                "default": "high",
            }
        }

    bool_spec = probe_thinking(spec, "nemotron", fetch=fetch)
    assert bool_spec is not None
    assert bool_spec.supported is True
    assert bool_spec.values == ("off", "on")
    assert bool_spec.default == "on"
    assert bool_spec.request_param == "think"
    assert bool_spec.response_field == "reasoning"
    assert bool_spec.source == "probe"
    assert seen[0].endswith("/api/show")
    levels = probe_thinking(spec, "deepseek", fetch=fetch)
    assert levels is not None
    assert levels.values == ("off", "low", "high", "max")
    assert levels.default == "high"
    assert levels.request_param == "think"


def test_probe_thinking_ollama_show_trie_et_capabilities_seules() -> None:
    """PRD-027 (correctif) : tri canonique off/on/niveaux + fallback capabilities."""
    from ai_studio.core.providers import probe_thinking

    spec = ProviderSpec(
        provider_id="ollama",
        base_url="http://127.0.0.1:11434/v1",
        lifecycle="external",
        kind="ollama-native",
        probe_url="http://127.0.0.1:11434/api/tags",
    )

    def fetch(url: str, *, data=None, token=None, timeout=2.0):
        model = data["model"] if isinstance(data, dict) else ""
        if model == "gemma4:e4b":
            return {"thinking": {"values": [True, False], "default": True}}
        if model == "niveaux":
            return {"thinking": {"values": ["max", "low", "high"], "default": "high"}}
        return {"capabilities": ["completion", "tools", "thinking"]}

    bool_spec = probe_thinking(spec, "gemma4:e4b", fetch=fetch)
    assert bool_spec is not None
    assert bool_spec.values == ("off", "on")
    assert bool_spec.default == "on"
    assert bool_spec.request_param == "think"

    levels = probe_thinking(spec, "niveaux", fetch=fetch)
    assert levels is not None
    assert levels.values == ("low", "high", "max")
    assert levels.request_param == "think"

    legacy = probe_thinking(spec, "ancien", fetch=fetch)
    assert legacy is not None
    assert legacy.supported is True
    assert legacy.values == ("off", "on")
    assert legacy.request_param == "think"


def test_probe_thinking_polystrata_props() -> None:
    """PRD-027/T01 : sonde /props Polystrata Qwen4."""
    from ai_studio.core.providers import probe_thinking

    spec = ProviderSpec(
        provider_id="polystrata",
        base_url="http://127.0.0.1:8080/v1",
        lifecycle="managed",
        kind="polystrata",
        capacity_url="http://127.0.0.1:8080/props",
    )

    def fetch(url: str, *, data=None, token=None, timeout=2.0):
        assert url.endswith("/props")
        return {
            "reasoning_effort": {
                "supported_efforts": [
                    "none",
                    "low",
                    "medium",
                    "high",
                    "xhigh",
                ],
                "default_effort": "high",
            }
        }

    result = probe_thinking(spec, "qwen4", fetch=fetch)
    assert result is not None
    assert result.supported is True
    assert result.values == ("off", "low", "medium", "high", "xhigh")
    assert result.default == "high"
    assert result.request_param == "reasoning_effort"
    assert result.source == "probe"


def test_probe_thinking_opencode_metadata() -> None:
    """PRD-027/T01 : sonde catalogue OpenCode (efforts + toggle)."""
    from ai_studio.core.providers import probe_thinking

    spec = ProviderSpec(
        provider_id="opencode-go",
        base_url="https://opencode.ai/inference/go/openai/v1",
        lifecycle="remote",
        kind="opencode",
    )
    payload = {
        "opencode-go": {
            "models": {
                "deepseek-v4.1-flash": {
                    "id": "deepseek-v4.1-flash",
                    "capabilities": {
                        "reasoning": {
                            "supported": True,
                            "effort": ["low", "high", "max"],
                            "default": {"type": "effort", "value": "high"},
                        }
                    },
                },
                "toggle-only": {
                    "id": "toggle-only",
                    "capabilities": {"reasoning": {"supported": True, "toggle": True}},
                    "api": {
                        "chat-completions": {
                            "compatibility": {"reasoning_field": "reasoning_details"}
                        }
                    },
                },
                "none-model": {
                    "id": "none-model",
                    "capabilities": {
                        "reasoning": {
                            "supported": True,
                            "effort": ["none", "low"],
                        }
                    },
                },
                "toggle-effort": {
                    "id": "toggle-effort",
                    "capabilities": {
                        "reasoning": {
                            "supported": True,
                            "toggle": True,
                            "effort": ["low", "high"],
                        }
                    },
                },
                "no-control": {
                    "id": "no-control",
                    "capabilities": {"reasoning": {"supported": True}},
                },
            }
        }
    }

    def fetch(url: str, *, data=None, token=None, timeout=2.0):
        assert "opencode.ai/console/api/v1/models" in url
        return payload

    result = probe_thinking(spec, "deepseek-v4.1-flash", token="sk", fetch=fetch)
    assert result is not None
    assert result.values == ("low", "high", "max")
    assert result.default == "high"
    assert result.request_param == "reasoning_effort"
    assert result.response_field == "reasoning_content"
    toggle = probe_thinking(spec, "toggle-only", token="sk", fetch=fetch)
    assert toggle is not None
    assert toggle.values == ("off", "on")
    assert toggle.request_param == "thinking"
    assert toggle.response_field == "reasoning_details"
    none_model = probe_thinking(spec, "none-model", token="sk", fetch=fetch)
    assert none_model is not None
    assert none_model.values == ("off", "low")
    assert none_model.request_param == "reasoning_effort"
    toggle_effort = probe_thinking(spec, "toggle-effort", token="sk", fetch=fetch)
    assert toggle_effort is not None
    assert toggle_effort.values == ("off", "low", "high")
    assert toggle_effort.request_param == "reasoning_effort"
    no_control = probe_thinking(spec, "no-control", token="sk", fetch=fetch)
    assert no_control is not None
    assert no_control.supported is True
    assert no_control.values == ()


def test_factory_thinking_for_cache_et_fallback(tmp_path: Path) -> None:
    """PRD-027/T01 : cache par couple et fallback legacy sans sonde."""
    provider = ProviderSpec(
        provider_id="p",
        base_url="https://p/v1",
        lifecycle="remote",
        capabilities=CapabilitiesSpec(
            thinking=ThinkingSpec(
                supported=True,
                values=("off", "low", "medium", "high"),
                request_param="reasoning_effort",
                response_field="reasoning_content",
                source="config",
            )
        ),
    )
    catalog = ProviderCatalog(default="p", providers={"p": provider})
    calls: list[str] = []

    def probe(spec: ProviderSpec, model: str, token: str | None) -> ThinkingSpec:
        calls.append(model)
        return ThinkingSpec(
            supported=True,
            values=("off", "high"),
            default="high",
            request_param="reasoning_effort",
            source="probe",
        )

    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        thinking_probe=probe,
    )
    first = factory.thinking_for("p", "m")
    second = factory.thinking_for("p", "m")
    assert first is second
    assert calls == ["m"]
    assert first.source == "probe"

    no_probe = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    fallback = no_probe.thinking_for("p", "m")
    assert fallback.source == "config"


def _thinking_settings(tmp_path: Path, *, default_model: str = "m") -> Path:
    return _settings(
        tmp_path,
        f"""
[providers]
default = "p-level"

[providers.p-bool]
kind = "openai-chat"
base_url = "https://bool/v1"
lifecycle = "remote"
local = false
default_model = "{default_model}"
default_thinking = "on"
[providers.p-bool.capabilities.thinking]
supported = true
values = ["off", "on"]
default = "on"
request_param = "think"
response_field = "reasoning"

[providers.p-level]
kind = "openai-chat"
base_url = "https://level/v1"
lifecycle = "remote"
local = false
default_model = "{default_model}"
default_thinking = "high"
[providers.p-level.capabilities.thinking]
supported = true
values = ["off", "low", "medium", "high", "xhigh"]
default = "high"
request_param = "reasoning_effort"
response_field = "reasoning_content"
""",
    )


def test_build_session_thinking_bool_et_niveaux(tmp_path: Path) -> None:
    """PRD-027/T02 : booléen -> think, niveaux -> reasoning_effort, refus explicite."""
    catalog = load_providers_config(_thinking_settings(tmp_path), env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    bool_off = factory.build_session("a", provider="p-bool", model="m", thinking=False)
    assert bool_off.think is False
    assert bool_off.reasoning_effort is None
    assert bool_off.thinking == "off"
    assert bool_off.request_payload(stream=False)["think"] is False
    bool_on = factory.build_session("b", provider="p-bool", model="m", thinking=True)
    assert bool_on.think is True
    assert bool_on.request_payload(stream=False)["think"] is True

    levels = factory.build_session("c", provider="p-level", model="m", thinking="xhigh")
    assert levels.reasoning_effort == "xhigh"
    assert levels.thinking == "xhigh"
    assert levels.request_payload(stream=False)["reasoning_effort"] == "xhigh"
    off = factory.build_session("d", provider="p-level", model="m", thinking="off")
    assert off.reasoning_effort == "none"
    with pytest.raises(ProviderConfigError) as excinfo:
        factory.build_session("e", provider="p-level", model="m", thinking="max")
    assert "valeurs possibles" in str(excinfo.value)
    assert "off, low, medium, high, xhigh" in str(excinfo.value)


def test_build_session_thinking_declare_sans_degradation_reasoning(
    tmp_path: Path,
) -> None:
    """PRD-028/T01 : un thinking déclaré supporté n'émet pas de dégradation reasoning."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "p"

[providers.p]
kind = "openai-chat"
base_url = "https://p/v1"
lifecycle = "remote"
default_model = "m"

[providers.p.capabilities.thinking]
supported = true
values = ["off", "on"]
request_param = "think"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    session = factory.build_session("a")
    # Décision PRD-028 §5.1 : modèle réglable sans défaut déclaré → premier niveau
    # non-off appliqué explicitement.
    assert session.thinking == "on"
    assert session.think is True
    assert {d.capability for d in factory.degradations()} == set()


def test_resolve_thinking_application_priorite_et_degradation() -> None:
    """PRD-028/T02 : priorité explicite > default_thinking > défaut > fallback."""
    from ai_studio.core.providers import resolve_thinking_application

    descriptor = ThinkingSpec(
        supported=True,
        values=("off", "low", "high"),
        default="high",
        request_param="reasoning_effort",
        response_field="reasoning_content",
        source="probe",
    )
    explicit = resolve_thinking_application(
        descriptor, requested="low", default_thinking="high", is_default_model=True
    )
    assert explicit.applied == "low"
    assert explicit.param == "reasoning_effort" and explicit.value == "low"

    configured = resolve_thinking_application(
        descriptor, default_thinking="low", is_default_model=True
    )
    assert configured.applied == "low"

    declared = resolve_thinking_application(descriptor, is_default_model=True)
    assert declared.applied == "high"

    no_default = ThinkingSpec(
        supported=True,
        values=("low", "high"),
        request_param="reasoning_effort",
        source="probe",
    )
    fallback = resolve_thinking_application(no_default, is_default_model=True)
    assert fallback.applied == "low"

    degraded = resolve_thinking_application(
        descriptor, default_thinking="max", is_default_model=True
    )
    assert degraded.degraded is True
    assert degraded.applied == "high"

    non_default = resolve_thinking_application(descriptor, is_default_model=False)
    assert non_default.applied is None

    with pytest.raises(ProviderConfigError):
        resolve_thinking_application(descriptor, requested="max")


def test_build_session_default_thinking_provider_non_defaut_sans_default_model(
    tmp_path: Path,
) -> None:
    """PRD-028/T02 : default_thinking s'applique au modèle effectif du provider."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "p"

[providers.p]
kind = "openai-chat"
base_url = "https://p/v1"
lifecycle = "remote"
default_thinking = "high"

[providers.p.capabilities.thinking]
supported = true
values = ["off", "high"]
default = "off"
request_param = "reasoning_effort"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    session = factory.build_session("a", provider="p")
    assert session.model == "m"
    assert session.thinking == "high"
    assert session.reasoning_effort == "high"


def test_build_session_default_thinking_modele_defaut(tmp_path: Path) -> None:
    """PRD-027/T02 : default_thinking s'applique au modèle par défaut seulement."""
    catalog = load_providers_config(_thinking_settings(tmp_path), env={})
    factory = ProviderFactory(
        catalog,
        default_model="global",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    inherited = factory.build_session("a", provider="p-level", model=None)
    assert inherited.thinking == "high"
    assert inherited.reasoning_effort == "high"
    explicit = factory.build_session("b", provider="p-level", model="autre")
    assert explicit.thinking is None
    assert explicit.reasoning_effort is None


def test_build_session_ollama_off_et_on_dialecte_think(
    tmp_path: Path,
) -> None:
    """PRD-027 : Ollama local expose le dialecte natif ``think`` (booléen/niveau)."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
default_model = "gemma4:e4b"
default_thinking = "off"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="gemma4:e4b",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "on"),
            default="on",
            request_param="think",
            response_field="reasoning",
            source="probe",
        ),
    )
    session = factory.build_session("a")
    payload = session.request_payload(stream=True)
    assert session.thinking == "off"
    assert session.think is False
    assert session.reasoning_effort is None
    assert payload["think"] is False
    assert "reasoning_effort" not in payload

    on_dir = tmp_path / "on"
    on_dir.mkdir()
    on_settings = _settings(
        on_dir,
        """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
lifecycle = "external"
kind = "ollama-native"
default_model = "gemma4:e4b"
default_thinking = "on"
""",
    )
    on_catalog = load_providers_config(on_settings, env={})
    on_factory = ProviderFactory(
        on_catalog,
        default_model="gemma4:e4b",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "on"),
            default="on",
            request_param="think",
            response_field="reasoning",
            source="probe",
        ),
    )
    on_payload = on_factory.build_session("b").request_payload(stream=True)
    assert on_payload["think"] is True
    assert "reasoning_effort" not in on_payload


def test_build_session_toggle_envoie_objet_thinking(tmp_path: Path) -> None:
    """Descripteur ``thinking`` (interrupteur) : payload ``thinking`` objet."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "p-toggle"

[providers.p-toggle]
kind = "openai-chat"
base_url = "https://p/v1"
lifecycle = "remote"
default_model = "m"
default_thinking = "off"

[providers.p-toggle.capabilities.thinking]
supported = true
values = ["off", "on"]
request_param = "thinking"
response_field = "reasoning_content"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    session = factory.build_session("a")
    payload = session.request_payload(stream=True)
    assert session.thinking == "off"
    assert session.thinking_control == {"type": "disabled"}
    assert payload["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in payload
    assert "think" not in payload

    on = factory.build_session("b", thinking="on")
    assert on.thinking_control == {"type": "enabled"}
    assert on.request_payload(stream=True)["thinking"] == {"type": "enabled"}


def test_build_session_fallback_probe_sans_defaut(tmp_path: Path) -> None:
    """Modèle sondé sans défaut déclaré : premier niveau non-off appliqué."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "oc"

[providers.oc]
kind = "openai-chat"
base_url = "https://opencode.ai/inference/go/openai/v1"
lifecycle = "remote"
default_model = "m"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("low", "high", "max"),
            request_param="reasoning_effort",
            response_field="reasoning_content",
            source="probe",
        ),
    )
    session = factory.build_session("a")
    assert session.thinking == "low"
    assert session.reasoning_effort == "low"
    assert session.request_payload(stream=True)["reasoning_effort"] == "low"

    toggle_factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "on"),
            request_param="thinking",
            response_field="reasoning_content",
            source="probe",
        ),
    )
    toggle = toggle_factory.build_session("b")
    assert toggle.thinking == "on"
    assert toggle.thinking_control == {"type": "enabled"}
    assert toggle.request_payload(stream=True)["thinking"] == {"type": "enabled"}


def test_build_session_default_thinking_obsolete_degrade(tmp_path: Path) -> None:
    """Un default_thinking persisté devenu incompatible dégrade sans crasher."""
    settings = _settings(
        tmp_path,
        """
[providers]
default = "oc"

[providers.oc]
kind = "openai-chat"
base_url = "https://opencode.ai/inference/go/openai/v1"
lifecycle = "remote"
default_model = "mimo"
default_thinking = "off"
""",
    )
    catalog = load_providers_config(settings, env={})
    factory = ProviderFactory(
        catalog,
        default_model="mimo",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=(),
            request_param="reasoning_effort",
            response_field="reasoning_content",
            source="probe",
        ),
    )
    session = factory.build_session("a")
    assert session.thinking is None
    assert session.reasoning_effort is None
    assert session.think is None
    caps = {d.capability: d for d in factory.degradations()}
    assert caps["thinking"].agents == ("a",)


def test_facade_providers_expose_api_publique() -> None:
    """PRD-028/T06 : le découpage conserve les symboles publics historiques."""
    from ai_studio.core import providers

    attendus = [
        "ProviderFactory",
        "ProviderConfigError",
        "ProviderUnavailableError",
        "ProviderSpec",
        "ProviderCatalog",
        "CapabilitiesSpec",
        "ThinkingSpec",
        "ThinkingDecision",
        "load_providers_config",
        "update_default_inference",
        "resolve_thinking",
        "thinking_payload",
        "probe_thinking",
        "list_upstream_models",
        "select_upstream_model",
        "release_ollama_models",
    ]
    for name in attendus:
        assert hasattr(providers, name), name
    assert "ProviderSpec" in providers.__all__


def test_readme_documente_toutes_les_cles_providers() -> None:
    """PRD-033/T05 : chaque clé acceptée (surface + avancé) est documentée."""
    from ai_studio.core.providers import (
        ADAPTER_KINDS,
        ADVANCED_PROVIDER_KEYS,
        SURFACE_PROVIDER_KEYS,
    )

    root = Path(__file__).resolve().parents[2]
    readme = (root / "README.md").read_text(encoding="utf-8")
    for key in sorted(SURFACE_PROVIDER_KEYS | ADVANCED_PROVIDER_KEYS):
        assert f"`{key}`" in readme, key
    for kind in ADAPTER_KINDS:
        assert f"`{kind}`" in readme, kind
    assert "ai-studio katia providers" in readme
    assert "reasoning_effort" in readme  # mention de suppression/migration
