"""Tests du pilotage (RunManager) de la console (PRD-021/T04)."""

from __future__ import annotations

import io
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_studio.thering.console.api.main import app
from ai_studio.thering.console.api.run_manager import RunManager

client = TestClient(app)

_SCENARIO = """\
[test]
id = "TEST-T04"
name = "Pilotage court"
[objective]
question = "?"
[[agents]]
handle = "a"
instructions = "x"
[bounds]
timebox_s = 0.3
"""


_MINIMAL_SETTINGS = """[providers]
default = "ollama"

[providers.ollama]
kind = "ollama-native"
default_model = "gemma4:e4b"
"""


def _setup(tmp_path: Path, monkeypatch) -> Path:
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    (scenarios / "scenario_t04.toml").write_text(_SCENARIO, encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    home = tmp_path / "home"
    (home / ".config" / "ai-studio").mkdir(parents=True)
    (home / ".config" / "ai-studio" / "settings.toml").write_text(
        _MINIMAL_SETTINGS, encoding="utf-8"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("AI_STUDIO_SCENARIOS_DIR", str(scenarios))
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(runs))
    monkeypatch.setattr("ai_studio.thering.console.api.main._manager", RunManager())
    return runs


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="run TheRing sandbox Linux uniquement (PRD-010 fail-closed)",
)
def test_start_stop_dry_run(tmp_path: Path, monkeypatch) -> None:
    runs = _setup(tmp_path, monkeypatch)
    response = client.post(
        "/api/runs",
        json={
            "test_id": "TEST-T04",
            "dry_run": True,
            "wake_interval_s": 0.05,
            "timebox_s": 0.2,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["run"]
    run_dir = runs / "TEST-T04" / payload["run"]
    assert run_dir.exists()
    # Le run est actif (ou déjà terminé si très rapide) puis on demande l'arrêt.
    stop = client.post(f"/api/runs/TEST-T04/{payload['run']}/stop")
    assert stop.status_code == 200
    assert (run_dir / "STOP").exists()
    # Laisse le sous-processus se terminer (timebox courte).
    for _ in range(60):
        if client.get("/api/active").json() is None:
            break
        time.sleep(0.05)


def test_start_scenario_inconnu(tmp_path: Path, monkeypatch) -> None:
    _setup(tmp_path, monkeypatch)
    response = client.post("/api/runs", json={"test_id": "NOPE"})
    assert response.status_code == 404


def test_stop_run_inconnu(tmp_path: Path, monkeypatch) -> None:
    _setup(tmp_path, monkeypatch)
    response = client.post("/api/runs/TEST-T04/absent/stop")
    assert response.status_code == 404


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="run TheRing sandbox Linux uniquement (PRD-010 fail-closed)",
)
def test_un_seul_run_a_la_fois(tmp_path: Path, monkeypatch) -> None:
    _setup(tmp_path, monkeypatch)
    first = client.post(
        "/api/runs",
        json={"test_id": "TEST-T04", "dry_run": True, "wake_interval_s": 0.05},
    )
    assert first.status_code == 200
    second = client.post(
        "/api/runs",
        json={"test_id": "TEST-T04", "dry_run": True, "wake_interval_s": 0.05},
    )
    assert second.status_code == 409
    run = first.json()["run"]
    client.post(f"/api/runs/TEST-T04/{run}/stop")
    for _ in range(60):
        if client.get("/api/active").json() is None:
            break
        time.sleep(0.05)


def test_stop_run_termine_ne_pollue_pas(tmp_path: Path, monkeypatch) -> None:
    """Arrêter un run déjà terminé est un no-op : pas de fichier STOP (PRD-021/T27)."""
    runs = _setup(tmp_path, monkeypatch)
    run_dir = runs / "TEST-T04" / "20261220-0000_done"
    run_dir.mkdir(parents=True)
    (run_dir / "report.json").write_text("{}", encoding="utf-8")
    response = client.post("/api/runs/TEST-T04/20261220-0000_done/stop")
    assert response.status_code == 200
    assert not (run_dir / "STOP").exists()


class _FakeProc:
    """Faux sous-processus pour les chemins d'échec de démarrage."""

    def __init__(self, *, returncode: int | None = None, stderr: str = "") -> None:
        self._returncode = returncode
        self.stderr = io.StringIO(stderr)
        self.pid = 4242
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self._returncode

    def terminate(self) -> None:
        self.terminated = True
        self._returncode = -15

    def kill(self) -> None:
        self.killed = True
        self._returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        return self._returncode if self._returncode is not None else 0


def test_echec_cli_remonte_le_message_dans_l_ui(tmp_path: Path, monkeypatch) -> None:
    """PRD-025 : CLI en erreur avant création du run → 502 + message (UI l'affiche)."""
    _setup(tmp_path, monkeypatch)
    proc = _FakeProc(
        returncode=1,
        stderr=(
            "Erreur : provider 'polystrata' indisponible et lancement impossible "
            "(http://127.0.0.1:8080/v1/chat/completions)\n"
        ),
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.run_manager.subprocess.Popen",
        lambda *args, **kwargs: proc,
    )
    response = client.post(
        "/api/runs",
        json={"test_id": "TEST-T04", "dry_run": False, "wake_interval_s": 0.05},
    )
    assert response.status_code == 502
    assert "indisponible" in response.json()["detail"]
    assert client.get("/api/active").json() is None


def test_demarrage_trop_long_echoue_et_termine_le_cli(
    tmp_path: Path, monkeypatch
) -> None:
    """Le dossier de run n'apparaît pas dans le délai → 502, CLI terminé."""
    _setup(tmp_path, monkeypatch)
    monkeypatch.setattr("ai_studio.thering.console.api.run_manager._START_WAIT_S", 0.05)
    proc = _FakeProc(returncode=None)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.run_manager.subprocess.Popen",
        lambda *args, **kwargs: proc,
    )
    response = client.post(
        "/api/runs",
        json={"test_id": "TEST-T04", "dry_run": False, "wake_interval_s": 0.05},
    )
    assert response.status_code == 502
    assert "délai" in response.json()["detail"]
    assert proc.terminated is True
    assert client.get("/api/active").json() is None


def test_launch_info_progression_et_lecture_stderr() -> None:
    """Les lignes [progress] du CLI alimentent la progression (phase/message/timer)."""
    manager = RunManager()
    manager._launch = {
        "test_id": "TEST-T04",
        "phase": "starting",
        "message": "Lancement du run…",
        "provider": None,
        "run": None,
        "_started_monotonic": time.monotonic(),
    }
    lines: list[str] = []
    lock = threading.Lock()
    stream = io.StringIO(
        '[progress] {"phase": "provider_start", "message": '
        '"Vérification / démarrage du serveur « polystrata »…", '
        '"provider": "polystrata"}\n'
        '[progress] {"phase": "provider_ready", "message": '
        '"Provider « polystrata » prêt", "provider": "polystrata"}\n'
        "Erreur : boom\n"
    )
    manager._read_stderr(stream, lines, lock)
    info = manager.launch_info()
    assert info is not None
    assert info["phase"] == "provider_ready"
    assert info["message"] == "Provider « polystrata » prêt"
    assert info["provider"] == "polystrata"
    assert info["elapsed_s"] >= 0.0
    assert lines == ["Erreur : boom"]
    manager._launch = None
    assert manager.launch_info() is None


def test_api_launch_inactif(tmp_path: Path, monkeypatch) -> None:
    _setup(tmp_path, monkeypatch)
    assert client.get("/api/launch").json() is None


def test_active_info_non_bloque_pendant_preparation_provider(
    tmp_path: Path, monkeypatch
) -> None:
    """PRD-028/T04 : /api/active ne bloque pas pendant un démarrage long."""
    _setup(tmp_path, monkeypatch)
    entered = threading.Event()
    release = threading.Event()

    class _BlockingInference:
        def prepare_test_file(self, path: Path, *, on_phase=None) -> float:
            entered.set()
            release.wait(timeout=5)
            from ai_studio.core.providers import ProviderUnavailableError

            raise ProviderUnavailableError("fin test")

    manager = RunManager(inference=_BlockingInference())
    result: list[object] = []

    def _start() -> None:
        try:
            manager.start("TEST-T04", dry_run=False, wake_interval_s=0.05)
        except Exception as exc:  # noqa: BLE001 — capturé pour le test
            result.append(exc)

    worker = threading.Thread(target=_start, daemon=True)
    worker.start()
    assert entered.wait(timeout=2.0)
    done = threading.Event()

    def _probe_active() -> None:
        manager.active_info()
        done.set()

    probe = threading.Thread(target=_probe_active, daemon=True)
    probe.start()
    assert done.wait(timeout=0.5), "active_info bloqué par le verrou de start"
    release.set()
    worker.join(timeout=2.0)
    assert result  # RunStartError attendu
