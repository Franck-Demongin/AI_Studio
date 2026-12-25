"""Tests UI API : verrouillage run, bascule à chaud et modal serveur préexistant
(PRD-026/TICKET-04)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ai_studio.thering.console.api import providers_api
from ai_studio.thering.console.api.inference import InferenceManager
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
default = "polystrata"

[providers.polystrata]
kind = "polystrata"
base_url = "http://127.0.0.1:8080/v1"
lifecycle = "managed"
directory = "/tmp/upstream"
default_model = "modele-A"

[providers.ollama]
base_url = "http://127.0.0.1:11434/v1"
kind = "ollama-native"
lifecycle = "external"
local = true
default_model = "gemma4:12b"
"""


def _setup(tmp_path: Path, monkeypatch: Any) -> tuple[Path, InferenceManager]:
    path = tmp_path / "settings.toml"
    path.write_text(_SETTINGS, encoding="utf-8")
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
    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.stop_preexisting_server",
        lambda chat_url: stopped.append(chat_url),
    )
    manager = InferenceManager()
    monkeypatch.setattr(
        "ai_studio.thering.console.api.main._inference_manager", manager
    )
    return path, manager


stopped: list[str] = []


def test_post_defaults_verrouille_pendant_run(tmp_path: Path, monkeypatch: Any) -> None:
    settings, _manager = _setup(tmp_path, monkeypatch)

    class _ActiveManager:
        def active_info(self) -> dict[str, str]:
            return {"test_id": "TEST-001", "run": "run-1", "pid": 1}

        def launch_info(self) -> None:
            return None

    monkeypatch.setattr("ai_studio.thering.console.api.main._manager", _ActiveManager())
    original = settings.read_text(encoding="utf-8")
    response = client.post(
        "/api/defaults",
        json={"provider": "ollama", "model": "gemma4:12b"},
    )
    assert response.status_code == 409
    assert "verrouillés" in response.json()["detail"]
    assert settings.read_text(encoding="utf-8") == original


def test_default_change_bascule_chaud_serveur_possede(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings_path, manager = _setup(tmp_path, monkeypatch)
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.switch_polystrata_model",
        lambda chat_url, model, token=None: calls.append((chat_url, model)),
    )
    manager._owned["polystrata"] = object()
    manager.apply_default_change("polystrata", "modele-B")
    assert calls == [("http://127.0.0.1:8080/v1/chat/completions", "modele-B")]
    assert manager.owned_ids() == ["polystrata"]


def test_post_defaults_modal_serveur_preexistant(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings, _manager = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [{"name": "gemma4:12b", "capabilities": ["completion", "tools"]}]
        },
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.probe_ready",
        lambda url, timeout=0.5: True,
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
    stopped.clear()
    body = {"provider": "ollama", "model": "gemma4:12b"}
    original = settings.read_text(encoding="utf-8")
    first = client.post("/api/defaults", json=body)
    assert first.status_code == 200
    assert first.json()["requires_confirmation"] is True
    assert stopped == []
    assert settings.read_text(encoding="utf-8") == original

    second = client.post(
        "/api/defaults",
        json={**body, "confirm_close_preexisting": True},
    )
    assert second.status_code == 200, second.text
    assert second.json()["default_provider"] == "ollama"
    assert stopped == ["http://127.0.0.1:8080/v1/chat/completions"]


def test_post_defaults_ferme_serveur_possede_si_autre_provider(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _settings_path, manager = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "_fetch_json",
        lambda url, token=None: {
            "models": [{"name": "gemma4:12b", "capabilities": ["completion", "tools"]}]
        },
    )
    stops: list[int] = []

    class _Owned:
        def stop(self) -> None:
            stops.append(1)

    manager._owned["polystrata"] = _Owned()
    response = client.post(
        "/api/defaults",
        json={"provider": "ollama", "model": "gemma4:12b"},
    )
    assert response.status_code == 200, response.text
    assert stops == [1]
    assert manager.owned_ids() == []


def test_post_defaults_bascule_chaud_possede_et_persiste(
    tmp_path: Path, monkeypatch: Any
) -> None:
    settings, manager = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "list_upstream_models",
        lambda directory: [
            {"id": "a", "name": "modele-A", "component_status": "present"},
            {"id": "b", "name": "modele-B", "component_status": "present"},
        ],
    )
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.switch_polystrata_model",
        lambda chat_url, model, token=None: calls.append((chat_url, model)),
    )

    class _Owned:
        pass

    manager._owned["polystrata"] = _Owned()
    response = client.post(
        "/api/defaults",
        json={"provider": "polystrata", "model": "modele-B"},
    )
    assert response.status_code == 200, response.text
    assert calls == [("http://127.0.0.1:8080/v1/chat/completions", "modele-B")]
    assert manager.owned_ids() == ["polystrata"]
    assert 'default_model = "modele-B"' in settings.read_text(encoding="utf-8")


def test_apply_default_change_thinking_seul_ne_bascule_pas(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T03 : même provider/modèle (thinking seul) → aucune bascule."""
    settings, manager = _setup(tmp_path, monkeypatch)
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.switch_polystrata_model",
        lambda chat_url, model, token=None: calls.append((chat_url, model)),
    )
    manager._owned["polystrata"] = object()
    manager.apply_default_change("polystrata", "modele-A")
    assert calls == []
    assert settings.exists()


def test_change_default_inference_rollback_si_application_echoue(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T03 : échec de bascule → settings restaurés à l'identique."""
    from ai_studio.core.providers import ProviderUnavailableError
    from ai_studio.thering.console.api.defaults_service import change_default_inference

    settings, _manager = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "list_upstream_models",
        lambda directory: [
            {"id": "a", "name": "modele-A", "component_status": "present"},
            {"id": "b", "name": "modele-B", "component_status": "present"},
        ],
    )
    original = settings.read_text(encoding="utf-8")

    class _FailingInference:
        def default_change_plan(self, provider_id: str, model_id: str) -> dict:
            return {"requires_confirmation": False, "model_changed": True}

        def apply_default_change(self, *args: Any, **kwargs: Any) -> None:
            raise ProviderUnavailableError("bascule impossible")

    with pytest.raises(ProviderUnavailableError):
        change_default_inference(
            "polystrata",
            "modele-B",
            inference=_FailingInference(),
        )
    assert settings.read_text(encoding="utf-8") == original


def test_change_default_inference_aucune_ecriture_si_refus(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """PRD-028/T03 : validation refusée → aucun effet de bord ni écriture."""
    from ai_studio.core.providers import ProviderConfigError
    from ai_studio.thering.console.api.defaults_service import change_default_inference

    settings, _manager = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        providers_api,
        "list_upstream_models",
        lambda directory: [
            {"id": "a", "name": "modele-A", "component_status": "present"},
        ],
    )
    original = settings.read_text(encoding="utf-8")

    class _Inference:
        def default_change_plan(self, provider_id: str, model_id: str) -> dict:
            raise AssertionError("plan ne doit pas être appelé si validation refusée")

        def apply_default_change(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("apply ne doit pas être appelé si validation refusée")

    with pytest.raises(ProviderConfigError):
        change_default_inference("polystrata", "absent", inference=_Inference())
    assert settings.read_text(encoding="utf-8") == original
