"""Tests du cycle de vie serveur (PRD-005).

Logique pure testée réellement (port fermé = serveur absent, sans mock) ; le
lancement/arrêt réels sont un test live opt-in (``POLYSTRATA_LIVE_SERVER_TESTS=1``).
"""

from __future__ import annotations

import os
import socket

import pytest

from ai_studio.core.server_lifecycle import (
    ServerLifecycle,
    ServerSettings,
    health_url,
    is_localhost,
    is_server_up,
)

_TARGET = "http://127.0.0.1:8080/v1/chat/completions"


def _dead_port_url() -> str:
    """URL chat/completions sur un port libre (fermé) → serveur absent, sans mock."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}/v1/chat/completions"


def test_health_url_and_localhost() -> None:
    assert health_url(_TARGET) == "http://127.0.0.1:8080/health"
    assert is_localhost(_TARGET)
    assert is_localhost("http://localhost:8080/v1/chat/completions")
    assert not is_localhost("http://10.0.0.5:8080/v1/chat/completions")


def test_is_server_up_dead_port() -> None:
    assert not is_server_up(health_url(_dead_port_url()))


def test_lifecycle_down_unconfigured_no_launch() -> None:
    lifecycle = ServerLifecycle(_dead_port_url(), ServerSettings())
    assert lifecycle.ensure() is False
    assert lifecycle.owns_server is False


def test_lifecycle_down_remote_no_launch() -> None:
    lifecycle = ServerLifecycle(
        "http://10.0.0.5:8080/v1/chat/completions",
        ServerSettings(command=["./setup.sh"]),
    )
    assert lifecycle.ensure() is False  # auto-launch limité à localhost
    assert lifecycle.owns_server is False


def test_stop_noop_when_not_owned() -> None:
    lifecycle = ServerLifecycle(_dead_port_url(), ServerSettings())
    lifecycle.stop()  # no-op : le serveur préexistant (ou absent) est laissé tel quel
    assert lifecycle.owns_server is False


def test_launch_exports_execv_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le lancement exporte STRATA_EXECV=1 : setup.py execve vers server.py, donc le
    SIGTERM de ``stop()`` atteint le serveur lui-même (sinon orphelin — test à froid
    2026-12-14). Vérifié via l'API publique ; Popen factice, rien n'est lancé."""
    captured: dict[str, object] = {}

    class _FakeProc:
        def poll(self) -> int | None:
            return (
                None  # jamais prêt : ensure() échoue vite, mais le lancement a eu lieu
            )

    def fake_popen(command: list[str], **kwargs: object) -> _FakeProc:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return _FakeProc()

    monkeypatch.setattr("ai_studio.core.server_lifecycle.subprocess.Popen", fake_popen)
    lifecycle = ServerLifecycle(
        _dead_port_url(),
        ServerSettings(directory=".", command=["./setup.sh", "--yes"]),
        ready_timeout=0.0,
    )
    assert lifecycle.ensure() is False  # faux serveur jamais prêt
    assert lifecycle.owns_server is True  # le lancement a bien eu lieu
    env = captured["kwargs"]["env"]
    assert env["STRATA_EXECV"] == "1"


@pytest.mark.skipif(
    os.environ.get("POLYSTRATA_LIVE_SERVER_TESTS") != "1",
    reason="lancement réel du serveur (lourd) ; POLYSTRATA_LIVE_SERVER_TESTS=1",
)
def test_live_launch_and_stop() -> None:
    """Live opt-in : lance réellement le serveur configuré puis l'arrête.

    Utilise le serveur réel (``setup.sh``) sur son port ; à exécuter uniquement hors
    serveur de dev en cours (conflit de port / GPU). Skip si le serveur est déjà up.
    """
    from ai_studio.core.providers import load_providers_config

    spec = load_providers_config().get("polystrata")
    if not spec.command:
        pytest.skip("pas de commande de lancement déclarée dans [providers.polystrata]")
    settings = ServerSettings(directory=spec.directory, command=list(spec.command))
    if is_server_up(health_url(_TARGET)):
        pytest.skip("serveur déjà up ; l'arrêter d'abord pour tester le lancement")
    lifecycle = ServerLifecycle(_TARGET, settings)
    assert lifecycle.ensure() is True
    assert lifecycle.owns_server is True
    lifecycle.stop()
    assert not is_server_up(health_url(_TARGET))
