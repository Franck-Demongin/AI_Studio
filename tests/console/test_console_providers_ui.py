"""Tests du catalogue providers/modèles de l'UI (PRD-026/TICKET-01)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ai_studio.thering.console.api import providers_api
from ai_studio.thering.console.api.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _thinking_probe_sans_reseau(monkeypatch: pytest.MonkeyPatch) -> None:
    """Aucune sonde réseau réelle dans les tests console (fakes explicites ailleurs)."""
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.providers_api.probe_thinking",
        lambda *args, **kwargs: None,
    )


_SETTINGS = """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
kind = "ollama-native"
lifecycle = "external"
default_model = "gemma4:12b"
local = true

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
kind = "opencode"
lifecycle = "remote"
api_key_env = "GO_KEY"
local = false

[providers.polystrata]
kind = "polystrata"
base_url = "http://127.0.0.1:8080/v1"
"""


def _settings(tmp_path: Path, monkeypatch: Any, text: str = _SETTINGS) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(providers_api, "PROVIDERS_SETTINGS_PATH", path)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", path
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.PROVIDERS_SETTINGS_PATH", path
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.probe_ready",
        lambda url, timeout=0.5: False,
    )
    return path


def test_providers_liste_metadonnees_sans_secret(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings(tmp_path, monkeypatch)
    monkeypatch.setenv("GO_KEY", "sk-secret-ne-pas-fuiter")
    response = client.get("/api/providers")
    assert response.status_code == 200
    data = response.json()
    assert data["error"] is None
    assert data["default_provider"] == "ollama"
    by_id = {item["id"]: item for item in data["providers"]}
    assert set(by_id) >= {"ollama", "opencode-go", "polystrata"}
    assert by_id["ollama"]["is_default"] is True
    assert by_id["opencode-go"]["key_present"] is True
    assert by_id["opencode-go"]["local"] is False
    assert "sk-secret-ne-pas-fuiter" not in response.text


def test_provider_models_filtre_tools_et_capacites(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [
                {
                    "name": "m-ok",
                    "capabilities": ["completion", "tools", "thinking"],
                },
                {"name": "m-no-tools", "capabilities": ["completion"]},
            ]
        },
    )
    response = client.get("/api/providers/ollama/models")
    assert response.status_code == 200
    data = response.json()
    assert data["error"] is None
    assert data["provider"] == "ollama"
    assert [model["id"] for model in data["models"]] == ["m-ok"]
    caps = data["models"][0]["capabilities"]
    assert caps["tools"] is True and caps["reasoning"] is True
    assert data["models"][0]["local"] is True


def test_provider_models_cle_absente_et_hors_ligne(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings(tmp_path, monkeypatch)
    monkeypatch.delenv("GO_KEY", raising=False)
    monkeypatch.setattr(
        providers_api,
        "load_dotenv",
        lambda *args, **kwargs: False,
    )
    data = client.get("/api/providers/opencode-go/models").json()
    assert data["models"] == []
    assert data["error"] and "GO_KEY" in data["error"]

    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: None)
    data = client.get("/api/providers/opencode-go/models").json()
    assert data["models"] == []
    assert data["error"] and "injoignable" in data["error"]


def test_provider_models_polystrata_upstream_present_uniquement(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "polystrata"

[providers.polystrata]
kind = "polystrata"
directory = "/tmp/upstream"
default_model = "modele-A"
"""
    _settings(tmp_path, monkeypatch, settings)
    entries = [
        {"id": "a", "name": "modele-A", "component_status": "present"},
        {"id": "b", "name": "modele-B", "component_status": "missing_or_invalid"},
    ]
    data = providers_api.list_provider_models(
        "polystrata", env={}, upstream_list=lambda directory: entries
    )
    assert data["error"] is None
    assert [model["id"] for model in data["models"]] == ["modele-A"]


def test_provider_inconnu_404(tmp_path: Path, monkeypatch: Any) -> None:
    _settings(tmp_path, monkeypatch)
    assert client.get("/api/providers/nope/models").status_code == 404


def test_post_defaults_valide_et_persiste(tmp_path: Path, monkeypatch: Any) -> None:
    settings = _settings(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "data": [{"id": "gemma4:12b"}, {"id": "qwen4:iq4_xs"}]
            if "11434" in url
            else [{"id": "deepseek-v4.1-flash"}]
        },
    )
    response = client.post(
        "/api/defaults",
        json={"provider": "opencode-go", "model": "deepseek-v4.1-flash"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["default_provider"] == "opencode-go"
    assert response.json()["default_model"] == "deepseek-v4.1-flash"
    text = settings.read_text(encoding="utf-8")
    assert 'default = "opencode-go"' in text
    assert 'default_model = "deepseek-v4.1-flash"' in text
    # Autres providers/clés préservés.
    assert "[providers.ollama]" in text and 'default_model = "gemma4:12b"' in text


def test_post_defaults_refuse_et_ne_modifie_pas(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    original = settings.read_text(encoding="utf-8")

    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [
                {"name": "autre-modele", "capabilities": ["completion", "tools"]}
            ]
        },
    )
    response = client.post(
        "/api/defaults",
        json={"provider": "ollama", "model": "absent"},
    )
    assert response.status_code == 400
    assert settings.read_text(encoding="utf-8") == original

    monkeypatch.delenv("GO_KEY", raising=False)
    monkeypatch.setattr(providers_api, "load_dotenv", lambda *a, **k: False)
    response = client.post(
        "/api/defaults",
        json={"provider": "opencode-go", "model": "deepseek-v4.1-flash"},
    )
    assert response.status_code == 400
    assert "GO_KEY" in response.json()["detail"]
    assert settings.read_text(encoding="utf-8") == original


def test_post_defaults_provider_inconnu(tmp_path: Path, monkeypatch: Any) -> None:
    _settings(tmp_path, monkeypatch)
    response = client.post("/api/defaults", json={"provider": "inconnu", "model": "m"})
    assert response.status_code == 404


def test_provider_models_opencode_parse_metadonnees_et_filtre(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings(tmp_path, monkeypatch)
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    payload = {
        "data": [
            {
                "id": "deepseek-v4.1-flash",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {"base_url": "/inference/go/openai/v1"}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True, "effort": ["low", "high", "max"]},
                    "temperature": True,
                },
            },
            {
                "id": "kimi-k3",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True, "effort": ["max"]},
                    "temperature": False,
                },
            },
            {
                "id": "text-embedding-3-small",
                "type": "embedding",
                "recommended_api": "embeddings",
                "api": {"embeddings": {}},
                "capabilities": {
                    "tools": {"supported": False},
                    "reasoning": {"supported": False},
                    "temperature": False,
                },
            },
            {
                "id": "jev-1.14",
                "type": "decision",
                "recommended_api": "systemone",
                "api": {"systemone": {}},
                "capabilities": {"tools": {"supported": False}},
            },
            {
                "id": "gpt-6-luna",
                "type": "chat",
                "recommended_api": "responses",
                "api": {"responses": {}},
                "capabilities": {"tools": {"supported": True}},
            },
            {
                "id": "iceman-contributor-free",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {
                    "chat-completions": {
                        "compatibility": {"reasoning_field": "reasoning_details"}
                    }
                },
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True},
                },
            },
            {
                "id": "toggle-only",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True, "toggle": True},
                },
            },
        ]
    }
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: payload)
    data = client.get("/api/providers/opencode-go/models").json()
    assert data["error"] is None
    by_id = {m["id"]: m for m in data["models"]}
    assert set(by_id) == {
        "deepseek-v4.1-flash",
        "kimi-k3",
        "iceman-contributor-free",
        "toggle-only",
    }
    deepseek = by_id["deepseek-v4.1-flash"]["capabilities"]
    assert deepseek["tools"] is True
    assert deepseek["reasoning"] is True
    assert deepseek["reasoning_effort"] is True
    assert deepseek["temperature"] is True
    deepseek_thinking = by_id["deepseek-v4.1-flash"]["thinking"]
    assert deepseek_thinking["values"] == ["low", "high", "max"]
    assert deepseek_thinking["request_param"] == "reasoning_effort"
    kimi = by_id["kimi-k3"]["capabilities"]
    assert kimi["temperature"] is False
    free = by_id["iceman-contributor-free"]["capabilities"]
    assert free["temperature"] is False
    assert free["reasoning_effort"] is False
    free_thinking = by_id["iceman-contributor-free"]["thinking"]
    assert free_thinking["supported"] is True
    assert free_thinking["values"] == []
    assert free_thinking["response_field"] == "reasoning_details"
    toggle = by_id["toggle-only"]
    assert toggle["thinking"]["values"] == ["off", "on"]
    assert toggle["thinking"]["request_param"] == "thinking"


def test_provider_models_ollama_tags_capabilities(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
kind = "ollama-native"
lifecycle = "external"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true
"""
    _settings(tmp_path, monkeypatch, settings)
    payload = {
        "models": [
            {
                "name": "gemma4:12b",
                "capabilities": ["completion", "tools", "thinking"],
            },
            {"name": "nomic-embed-text:latest", "capabilities": ["embedding"]},
            {"name": "vision-only:latest", "capabilities": ["completion", "vision"]},
        ]
    }
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: payload)
    data = client.get("/api/providers/ollama/models").json()
    assert data["error"] is None
    assert [m["id"] for m in data["models"]] == ["gemma4:12b"]
    caps = data["models"][0]["capabilities"]
    assert caps["tools"] is True
    assert caps["reasoning"] is True
    thinking = data["models"][0]["thinking"]
    assert thinking["values"] == ["off", "on"]
    assert thinking["request_param"] == "think"


def test_ollama_defaults_show_bool_et_post_thinking(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
kind = "ollama-native"
lifecycle = "external"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true
default_model = "gemma4:e4b"
"""
    settings_path = _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [
                {
                    "name": "gemma4:e4b",
                    "capabilities": ["completion", "tools", "thinking"],
                }
            ]
        },
    )
    from ai_studio.core.providers import ThinkingSpec

    monkeypatch.setattr(
        providers_api,
        "probe_thinking",
        lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "on"),
            default="on",
            request_param="think",
            response_field="reasoning",
            source="probe",
        ),
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking",
        lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "on"),
            default="on",
            request_param="think",
            response_field="reasoning",
            source="probe",
        ),
    )
    defaults = client.get("/api/defaults").json()
    assert defaults["thinking"]["values"] == ["off", "on"]
    assert defaults["thinking"]["default"] == "on"
    assert defaults["thinking"]["request_param"] == "think"
    assert defaults["effective_thinking"] == "on"

    response = client.post(
        "/api/defaults",
        json={"provider": "ollama", "model": "gemma4:e4b", "thinking": "off"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["default_thinking"] == "off"
    assert response.json()["thinking"]["values"] == ["off", "on"]
    assert 'default_thinking = "off"' in settings_path.read_text(encoding="utf-8")


def test_provider_models_opencode_utilise_liste_console(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "opencode"

[providers.opencode]
base_url = "https://opencode.ai/inference/openai/v1"
kind = "opencode"
lifecycle = "remote"
api_key_env = "GO_KEY"
local = false
session_header = "x-opencode-session"
"""
    _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    seen: list[str] = []
    console_payload = {
        "opencode": {
            "id": "opencode",
            "models": {
                "big-pickle": {
                    "id": "big-pickle",
                    "name": "Big Pickle",
                    "type": "chat",
                    "api": {"chat-completions": {}},
                    "capabilities": {
                        "tools": {"supported": True},
                        "reasoning": {"supported": True, "effort": ["high"]},
                    },
                    "cost": {"text": {"input": {"price": 0}}},
                },
                "claude-sonnet-5-5": {
                    "id": "claude-sonnet-5-5",
                    "type": "chat",
                    "api": {"messages": {}},
                    "capabilities": {"tools": {"supported": True}},
                },
            },
        },
        "opencode-go": {"id": "opencode-go", "models": {}},
    }

    def fake_fetch(url: str, token: str | None = None) -> dict[str, Any]:
        seen.append(url)
        return console_payload

    monkeypatch.setattr(providers_api, "_fetch_json", fake_fetch)
    data = client.get("/api/providers/opencode/models").json()
    assert data["error"] is None
    assert seen == ["https://opencode.ai/console/api/v1/models"]
    assert [m["id"] for m in data["models"]] == ["big-pickle"]


_THINKING_SETTINGS = """
[providers]
default = "polystrata"

[providers.polystrata]
kind = "polystrata"
base_url = "http://127.0.0.1:8080/v1"

[providers.p-level]
kind = "openai-chat"
base_url = "https://level/v1"
lifecycle = "remote"
local = false
default_model = "m"
[providers.p-level.capabilities.thinking]
supported = true
values = ["off", "low", "medium", "high", "xhigh"]
default = "high"
request_param = "reasoning_effort"
response_field = "reasoning_content"
"""


def test_catalogue_et_defaults_exposent_thinking(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = _settings(tmp_path, monkeypatch, _THINKING_SETTINGS)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {"data": [{"id": "m"}]},
    )
    models = client.get("/api/providers/p-level/models").json()
    assert models["error"] is None
    thinking = models["models"][0]["thinking"]
    assert thinking["supported"] is True
    assert thinking["values"] == ["off", "low", "medium", "high", "xhigh"]
    assert thinking["default"] == "high"
    defaults = client.get("/api/defaults").json()
    assert defaults["default_provider"] == "polystrata"
    assert defaults["thinking"]["values"] == ["off", "low", "medium", "high", "xhigh"]
    assert settings.exists()


def test_post_defaults_persiste_thinking_et_refuse_invalide(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = _settings(tmp_path, monkeypatch, _THINKING_SETTINGS)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {"data": [{"id": "m"}]},
    )
    response = client.post(
        "/api/defaults",
        json={"provider": "p-level", "model": "m", "thinking": "xhigh"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["default_provider"] == "p-level"
    assert data["default_thinking"] == "xhigh"
    assert data["effective_thinking"] == "xhigh"
    text = settings.read_text(encoding="utf-8")
    assert 'default_thinking = "xhigh"' in text

    before = settings.read_text(encoding="utf-8")
    bad = client.post(
        "/api/defaults",
        json={"provider": "p-level", "model": "m", "thinking": "max"},
    )
    assert bad.status_code == 400
    assert "valeurs possibles" in bad.json()["detail"]
    assert "off, low, medium, high, xhigh" in bad.json()["detail"]
    assert settings.read_text(encoding="utf-8") == before

    cleared = client.post(
        "/api/defaults",
        json={"provider": "p-level", "model": "m", "thinking": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["default_thinking"] is None
    assert 'default_thinking = "xhigh"' not in settings.read_text(encoding="utf-8")


def test_opencode_go_defaults_fideles_et_refus_hors_valeurs(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "opencode-go"

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
kind = "opencode"
lifecycle = "remote"
api_key_env = "GO_KEY"
local = false
default_model = "deepseek-v4.1-flash"
"""
    settings_path = _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    payload = {
        "data": [
            {
                "id": "deepseek-v4.1-flash",
                "name": "DeepSeek V4.1 Flash",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {"base_url": "/inference/go/openai/v1"}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {
                        "supported": True,
                        "effort": ["low", "high", "max"],
                    },
                },
            }
        ]
    }
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: payload)
    from ai_studio.core.providers import ThinkingSpec

    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking",
        lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("low", "high", "max"),
            request_param="reasoning_effort",
            response_field="reasoning_content",
            source="probe",
        ),
    )
    defaults = client.get("/api/defaults").json()
    assert defaults["thinking"]["values"] == ["low", "high", "max"]
    assert defaults["thinking"]["default"] is None
    assert defaults["default_thinking"] is None
    assert defaults["effective_thinking"] == "low"

    bad = client.post(
        "/api/defaults",
        json={
            "provider": "opencode-go",
            "model": "deepseek-v4.1-flash",
            "thinking": "off",
        },
    )
    assert bad.status_code == 400
    assert "low, high, max" in bad.json()["detail"]
    assert 'default_thinking = "off"' not in settings_path.read_text(encoding="utf-8")

    ok = client.post(
        "/api/defaults",
        json={
            "provider": "opencode-go",
            "model": "deepseek-v4.1-flash",
            "thinking": "low",
        },
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["default_thinking"] == "low"
    assert 'default_thinking = "low"' in settings_path.read_text(encoding="utf-8")


def test_changement_modele_efface_default_thinking_incompatible(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings = """
[providers]
default = "opencode-go"

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
kind = "opencode"
lifecycle = "remote"
api_key_env = "GO_KEY"
local = false
default_model = "deepseek-v4.1-flash"
default_thinking = "low"
"""
    settings_path = _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setenv("GO_KEY", "sk-test-opencode")
    payload = {
        "data": [
            {
                "id": "deepseek-v4.1-flash",
                "name": "DeepSeek",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True, "effort": ["low", "high", "max"]},
                },
            },
            {
                "id": "mimo-v2.6-flash",
                "name": "MiMo",
                "type": "chat",
                "recommended_api": "chat-completions",
                "api": {"chat-completions": {}},
                "capabilities": {
                    "tools": {"supported": True},
                    "reasoning": {"supported": True},
                },
            },
        ]
    }
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: payload)
    from ai_studio.core.providers import ThinkingSpec

    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking",
        lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=(("low", "high", "max") if model == "deepseek-v4.1-flash" else ()),
            request_param="reasoning_effort",
            response_field="reasoning_content",
            source="probe",
        ),
    )
    response = client.post(
        "/api/defaults",
        json={"provider": "opencode-go", "model": "mimo-v2.6-flash"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["default_model"] == "mimo-v2.6-flash"
    assert data["thinking"]["supported"] is True
    assert data["thinking"]["values"] == []
    assert data["default_thinking"] is None
    assert data["effective_thinking"] is None
    assert 'default_thinking = "low"' not in settings_path.read_text(encoding="utf-8")


def test_provider_models_ollama_expose_les_paliers_reels(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T04 : /api/providers/{ollama}/models sonde /api/show par modèle."""
    settings = """
[providers]
default = "ollama"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
kind = "ollama-native"
lifecycle = "external"
probe_url = "http://127.0.0.1:11434/api/tags"
local = true
"""
    _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [
                {
                    "name": "deepseek-levels",
                    "capabilities": ["completion", "tools", "thinking"],
                }
            ]
        },
    )
    from ai_studio.core.providers import ThinkingSpec

    monkeypatch.setattr(
        providers_api,
        "probe_thinking",
        lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=("off", "low", "high", "max"),
            default="high",
            request_param="think",
            response_field="reasoning",
            source="probe",
        ),
    )
    data = client.get("/api/providers/ollama/models").json()
    assert data["error"] is None
    thinking = data["models"][0]["thinking"]
    assert thinking["values"] == ["off", "low", "high", "max"]
    assert thinking["default"] == "high"
    assert thinking["source"] == "probe"


def test_inventaire_erreurs_structurees_et_format_explicite(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T04 : kind d'erreur stable ; un champ ``type`` OpenAI reste simple."""
    settings = """
[providers]
default = "simple"

[providers.simple]
kind = "openai-chat"
base_url = "https://simple.example/v1"
lifecycle = "remote"
api_key_env = "SIMPLE_KEY"

[providers."opencode-go"]
base_url = "https://opencode.ai/inference/go/openai/v1"
kind = "opencode"
lifecycle = "remote"
api_key_env = "GO_KEY"
"""
    _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setenv("SIMPLE_KEY", "sk-simple")
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "data": [{"id": "m-simple", "type": "model", "capabilities": {}}]
        },
    )
    data = client.get("/api/providers/simple/models").json()
    assert data["error"] is None
    assert [m["id"] for m in data["models"]] == ["m-simple"]

    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: None)
    data = client.get("/api/providers/simple/models").json()
    assert data["error_kind"] == "unavailable"

    monkeypatch.setattr(
        providers_api, "_fetch_json", lambda url, token=None: {"data": "bad"}
    )
    data = client.get("/api/providers/simple/models").json()
    assert data["error_kind"] == "format"


def test_post_defaults_provider_hors_ligne_renvoie_502(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T04 : erreur structurée unavailable → 502 (plus de sous-chaîne)."""
    settings = """
[providers]
default = "simple"

[providers.simple]
kind = "openai-chat"
base_url = "https://simple.example/v1"
lifecycle = "remote"
api_key_env = "SIMPLE_KEY"
"""
    _settings(tmp_path, monkeypatch, settings)
    monkeypatch.setenv("SIMPLE_KEY", "sk-simple")
    monkeypatch.setattr(providers_api, "_fetch_json", lambda url, token=None: None)
    response = client.post("/api/defaults", json={"provider": "simple", "model": "m"})
    assert response.status_code == 502


def test_describe_model_et_inventaire_console_sans_duplication() -> None:
    """PRD-032/T04 : describe_model (repli config + erreur) ; console sans duplication.

    Test différé de T02 (dépend de `providers_api`).
    """
    from ai_studio.core.providers import ProviderCatalog, ProviderFactory, ProviderSpec
    from ai_studio.thering.console.api import providers_api

    for name in (
        "_inventory",
        "_http_inventory",
        "_parse_models_payload",
        "_parse_opencode_entry",
        "_opencode_console_inventory",
        "InventoryError",
        "InventoryResult",
    ):
        assert not hasattr(providers_api, name)

    spec = ProviderSpec(provider_id="p", base_url="https://p/v1", lifecycle="remote")
    catalog = ProviderCatalog(default="p", providers={"p": spec})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        fetch_json=lambda url, **kwargs: None,
    )
    descriptor = factory.describe_model("p", "absent")
    assert descriptor.id == "absent"
    assert descriptor.source == "config"
    assert descriptor.error is not None
    assert "injoignable" in descriptor.error
