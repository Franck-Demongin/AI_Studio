"""Tests du gestionnaire d'inférence app-level de la console (PRD-025/TICKET-08)."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ai_studio.core.providers import ProviderConfigError
from ai_studio.thering.console.api import main as main_mod
from ai_studio.thering.console.api.inference import InferenceManager
from ai_studio.thering.console.api.run_manager import RunManager, RunStartError

_SCENARIO_POLY = """
[test]
id = "TEST-T08"
name = "Console inference"
[objective]
question = "?"
[[agents]]
handle = "alpha"
instructions = "x"
[bounds]
timebox_s = 1
"""

_SCENARIO_CLOUD = """
[test]
id = "TEST-T09"
name = "Console inference cloud"
[objective]
question = "?"
[[agents]]
handle = "beta"
provider = "cloud"
model = "m-cloud"
instructions = "x"
[bounds]
timebox_s = 1
"""


def _fake_upstream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    root = tmp_path / "PolyStrata"
    terminal = root / "terminal"
    (terminal / ".venv" / "bin").mkdir(parents=True, exist_ok=True)
    (terminal / "strata.py").write_text("# fake", encoding="utf-8")
    python = terminal / ".venv" / "bin" / "python"
    python.write_text("#!/bin/sh\n", encoding="utf-8")
    python.chmod(0o755)
    names = ("modele-A", "modele-B", "qwen4-35b-a3b-ud-iq4_xs")
    entries = []
    for index, name in enumerate(names, 1):
        cfg = terminal / f"strata-modele-{index}.json"
        cfg.write_text("{}", encoding="utf-8")
        entries.append(
            {
                "id": f"modele-{index}",
                "name": name,
                "source_config": str(cfg),
                "component_status": "present",
            }
        )
    cfg = terminal / "strata-modele-3.json"

    def fake_run(command: list[str], **kwargs: object) -> object:
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"models": entries}), stderr=""
        )

    monkeypatch.setattr("ai_studio.core.providers_upstream.subprocess.run", fake_run)
    return root, cfg


def _settings(tmp_path: Path, *, root: Path, default_model: str) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(
        '[providers]\ndefault = "polystrata"\n\n'
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        f'directory = "{root}"\n'
        f'default_model = "{default_model}"\n'
        "[providers.cloud]\nkind = 'openai-chat'\n"
        'base_url = "https://cloud/v1"\n'
        'lifecycle = "remote"\n'
        "local = false\n",
        encoding="utf-8",
    )
    return path


def _scenario(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


class _FakeLifecycle:
    def __init__(self, chat_url: str, settings: object, etat: dict[str, Any]) -> None:
        self.chat_url = chat_url
        self.settings = settings
        self.etat = etat
        self.owns_server = True
        self.stops = 0

    def ensure(self) -> bool:
        self.etat["up"] = True
        self.etat["loaded"] = self.etat["launch_model"]
        return True

    def stop(self) -> None:
        self.stops += 1
        self.etat["up"] = False
        self.etat["loaded"] = None


def _install_fakes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    launch_model: str = "qwen4-35b-a3b-ud-iq4_xs",
) -> dict[str, Any]:
    from ai_studio.core import providers as providers_mod
    from ai_studio.core import providers_adapters as adapters_mod

    root, _cfg = _fake_upstream(tmp_path, monkeypatch)
    settings = _settings(tmp_path, root=root, default_model=launch_model)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.PROVIDERS_SETTINGS_PATH", settings
    )
    etat: dict[str, Any] = {
        "up": False,
        "loaded": None,
        "launch_model": launch_model,
        "instances": [],
        "switches": [],
        "phases": [],
    }

    def _make_lifecycle(chat_url: str, settings: object) -> _FakeLifecycle:
        lifecycle = _FakeLifecycle(chat_url, settings, etat)
        etat["instances"].append(lifecycle)
        return lifecycle

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _make_lifecycle)
    monkeypatch.setattr(
        providers_mod, "_probe_ok", lambda url, timeout=2.0: bool(etat["up"])
    )
    monkeypatch.setattr(
        providers_mod,
        "probe_loaded_model",
        lambda url, token=None, timeout=2.0: etat["loaded"] if etat["up"] else None,
    )

    def fake_switch(chat_url: str, model: str, token: str | None = None) -> None:
        etat["switches"].append((chat_url, model))
        etat["loaded"] = model

    monkeypatch.setattr(adapters_mod, "switch_polystrata_model", fake_switch)
    etat["root"] = root
    etat["settings"] = settings
    return etat


def test_prepare_lazy_keepalive_et_stop_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etat = _install_fakes(tmp_path, monkeypatch)
    scenario = _scenario(tmp_path, "poly.toml", _SCENARIO_POLY)
    manager = InferenceManager()
    phases: list[tuple[str, str, str | None]] = []
    d1 = manager.prepare_test_file(
        scenario, on_phase=lambda p, m, prov: phases.append((p, m, prov))
    )
    assert d1 >= 0.0
    assert len(etat["instances"]) == 1
    assert manager.owned_ids() == ["polystrata"]
    assert phases and phases[0][0] == "provider_start"
    assert phases[-1][0] == "provider_ready"
    assert etat["up"] is True

    # Deuxième run : serveur déjà prêt, keep-alive (aucun nouveau lancement).
    d2 = manager.prepare_test_file(scenario)
    assert d2 >= 0.0
    assert len(etat["instances"]) == 1
    assert manager.owned_ids() == ["polystrata"]

    manager.stop_all()
    manager.stop_all()
    assert etat["instances"][0].stops == 1
    assert manager.owned_ids() == []
    assert etat["up"] is False


def test_prepare_bascule_modele_serveur_possede(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etat = _install_fakes(tmp_path, monkeypatch, launch_model="modele-A")
    scenario = _scenario(tmp_path, "poly.toml", _SCENARIO_POLY)
    manager = InferenceManager()
    manager.prepare_test_file(scenario)
    lifecycle = etat["instances"][0]
    assert etat["loaded"] == "modele-A"

    # Le défaut change dans settings.toml → bascule à chaud (serveur possédé).
    settings = etat["settings"]
    settings.write_text(
        settings.read_text(encoding="utf-8").replace(
            'default_model = "modele-A"', 'default_model = "modele-B"'
        ),
        encoding="utf-8",
    )
    manager.prepare_test_file(scenario)
    assert etat["switches"] == [
        ("http://127.0.0.1:8080/v1/chat/completions", "modele-B")
    ]
    assert etat["loaded"] == "modele-B"
    assert len(etat["instances"]) == 1
    assert manager.owned_ids() == ["polystrata"]
    manager.stop_all()
    assert lifecycle.stops == 1


def test_prepare_serveur_preexistant_non_bascule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etat = _install_fakes(tmp_path, monkeypatch, launch_model="modele-B")
    etat["up"] = True
    etat["loaded"] = "modele-A"
    scenario = _scenario(tmp_path, "poly.toml", _SCENARIO_POLY)
    manager = InferenceManager()
    manager.prepare_test_file(scenario)
    assert etat["switches"] == []
    assert etat["instances"] == []
    assert manager.owned_ids() == []
    manager.stop_all()  # no-op


def test_prepare_arrete_serveur_possede_devenu_inutile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etat = _install_fakes(tmp_path, monkeypatch)
    scenario_poly = _scenario(tmp_path, "poly.toml", _SCENARIO_POLY)
    scenario_cloud = _scenario(tmp_path, "cloud.toml", _SCENARIO_CLOUD)
    manager = InferenceManager()
    manager.prepare_test_file(scenario_poly)
    assert manager.owned_ids() == ["polystrata"]
    lifecycle = etat["instances"][0]
    manager.prepare_test_file(scenario_cloud)
    assert manager.owned_ids() == []
    assert lifecycle.stops == 1


def test_run_manager_passe_provider_ready_s_et_phases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    (scenarios / "s.toml").write_text(_SCENARIO_POLY, encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    monkeypatch.setenv("AI_STUDIO_SCENARIOS_DIR", str(scenarios))
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(runs))
    appels: list[tuple[Path, float]] = []

    class _FakeInference:
        def prepare_test_file(self, path: Path, *, on_phase: Any = None) -> float:
            if on_phase is not None:
                on_phase("provider_start", "Démarrage du serveur…", "polystrata")
                on_phase("provider_ready", "Provider prêt", "polystrata")
            appels.append((Path(path), 12.5))
            return 12.5

    commands: list[list[str]] = []
    popen_kwargs: list[dict[str, object]] = []

    class _FakeProc:
        def __init__(self) -> None:
            self.pid = 4242
            self.returncode = None
            self.stderr = io.StringIO("")

        def poll(self) -> int | None:
            return self.returncode

    def fake_popen(command: list[str], **kwargs: object) -> _FakeProc:
        commands.append(list(command))
        popen_kwargs.append(dict(kwargs))
        target = runs / "TEST-T08" / "20990101-0000_fake"
        target.mkdir(parents=True, exist_ok=True)
        return _FakeProc()

    monkeypatch.setattr(
        "ai_studio.thering.console.api.run_manager.subprocess.Popen", fake_popen
    )
    manager = RunManager(inference=_FakeInference())
    result = manager.start("TEST-T08", dry_run=False, wake_interval_s=0.05)
    assert result["run"] == "20990101-0000_fake"
    assert appels and appels[0][1] == 12.5
    assert "--provider-ready-s" in commands[0]
    assert commands[0][commands[0].index("--provider-ready-s") + 1] == "12.5"
    # PRD-010/T01 : décodage explicite UTF-8 du stderr du run CLI.
    assert popen_kwargs[0]["encoding"] == "utf-8"
    assert popen_kwargs[0]["errors"] == "replace"


def test_run_manager_erreur_preparation_remontee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    (scenarios / "s.toml").write_text(_SCENARIO_POLY, encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    monkeypatch.setenv("AI_STUDIO_SCENARIOS_DIR", str(scenarios))
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(runs))

    class _FailingInference:
        def prepare_test_file(self, path: Path, *, on_phase: Any = None) -> float:
            raise ProviderConfigError("modèle absent de l'inventaire")

    monkeypatch.setattr(
        "ai_studio.thering.console.api.run_manager.subprocess.Popen",
        lambda *a, **k: pytest.fail("pas de CLI si préparation en échec"),
    )
    manager = RunManager(inference=_FailingInference())
    with pytest.raises(RunStartError) as excinfo:
        manager.start("TEST-T08", dry_run=False, wake_interval_s=0.05)
    assert "modèle absent" in str(excinfo.value)


def test_lifespan_arrete_les_serveurs_possedes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stopped: list[bool] = []

    class _FakeManager:
        def stop_all(self) -> None:
            stopped.append(True)

    monkeypatch.setattr(main_mod, "_inference_manager", _FakeManager())
    with TestClient(main_mod.app):
        pass
    assert stopped == [True]


def test_prepare_ne_bloque_pas_stop_all_pendant_ensure_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-028/T04 : le verrou n'est pas tenu pendant ensure_ready (I/O)."""
    import threading

    from ai_studio.core.providers import ProviderFactory

    etat = _install_fakes(tmp_path, monkeypatch)
    scenario = _scenario(tmp_path, "poly.toml", _SCENARIO_POLY)
    manager = InferenceManager()
    entered = threading.Event()
    release = threading.Event()
    orig_ensure = ProviderFactory.ensure_ready

    def blocking_ensure(self, *args, **kwargs):
        entered.set()
        release.wait(timeout=5)
        return orig_ensure(self, *args, **kwargs)

    monkeypatch.setattr(ProviderFactory, "ensure_ready", blocking_ensure)
    errors: list[BaseException] = []

    def _prepare() -> None:
        try:
            manager.prepare_test_file(scenario)
        except BaseException as exc:  # noqa: BLE001 — capturé pour le test
            errors.append(exc)

    worker = threading.Thread(target=_prepare, daemon=True)
    worker.start()
    assert entered.wait(timeout=2.0)
    done = threading.Event()

    def _call() -> None:
        manager.owned_ids()
        manager.stop_all()
        done.set()

    probe = threading.Thread(target=_call, daemon=True)
    probe.start()
    assert done.wait(timeout=0.5), "stop_all/owned_ids bloqués pendant ensure_ready"
    release.set()
    worker.join(timeout=2.0)
    assert not errors
    assert etat["up"] is True


def test_listening_pids_subprocess_encoding_utf8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T01 : `ss` est décodé explicitement en UTF-8."""
    from ai_studio.thering.console.api.inference import _listening_pids

    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> object:
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(
        "ai_studio.thering.console.api.inference.subprocess.run", fake_run
    )
    assert _listening_pids(8080) == set()
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"


def test_stop_preexisting_server_non_supporte_hors_linux(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T06 : hors Linux, erreur claire sans lancer `ss`/`/proc`."""
    from ai_studio.core.providers import ProviderUnavailableError
    from ai_studio.thering.console.api import inference as inference_mod
    from ai_studio.thering.console.api.inference import stop_preexisting_server

    monkeypatch.setattr(inference_mod.sys, "platform", "win32")
    monkeypatch.setattr(
        inference_mod.subprocess,
        "run",
        lambda *a, **k: pytest.fail("ss ne doit pas être lancé hors Linux"),
    )
    with pytest.raises(ProviderUnavailableError) as excinfo:
        stop_preexisting_server("http://127.0.0.1:8080/v1/chat/completions")
    msg = str(excinfo.value)
    assert "non supportée" in msg
    assert "plateforme" in msg
    assert "WSL2" in msg
