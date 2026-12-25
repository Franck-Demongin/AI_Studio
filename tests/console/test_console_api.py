"""Tests de l'API read-only de la console (PRD-021/T03)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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


def _write_run(root: Path) -> Path:
    run = root / "TEST-999" / "run-1"
    run.mkdir(parents=True)
    (run / "meta.json").write_text(
        json.dumps(
            {
                "test_id": "TEST-999",
                "name": "Scénario test",
                "agents": ["worker"],
                "bounds": {"timebox_s": 10, "max_total_tokens": 1000},
                "started_at": "2026-12-19T23:00:00+00:00",
                "dry_run": True,
            }
        ),
        encoding="utf-8",
    )
    events = [
        {"event": "init", "agent": "worker", "wakes": 0, "tier": "NORMAL"},
        {"event": "model_response", "agent": "worker", "content": "je pense"},
        {"event": "mission_satisfied", "agent": "worker"},
        {
            "event": "activation_end",
            "agent": "worker",
            "tokens_cumulative": 5,
            "context_tokens": 4,
            "stopped_reason": "done",
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    ]
    (run / "log.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
    )
    (run / "forum.jsonl").write_text(
        json.dumps({"seq": 1, "author": "worker", "ts": "t", "content": "bonjour"})
        + "\n",
        encoding="utf-8",
    )
    (run / "report.json").write_text(
        json.dumps(
            {
                "verification": {"verdict": "pass", "run_status": "valid"},
                "lifecycle": {"stopped_reason": "timebox"},
            }
        ),
        encoding="utf-8",
    )
    return run


def test_health_et_scenarios() -> None:
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert "runs_dir" in health
    scenarios = client.get("/api/scenarios").json()
    assert any(item["test_id"] == "TEST-001" for item in scenarios)
    test001 = next(item for item in scenarios if item["test_id"] == "TEST-001")
    assert test001["agent_specs"]["alpha"] == {"provider": None, "model": None}
    assert len(test001["test_file_sha256"]) == 64


def test_runs_detail_view_forum(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    _write_run(tmp_path)
    runs = client.get("/api/runs").json()
    assert runs and runs[0]["test_id"] == "TEST-999"
    assert runs[0]["test_name"] == "Scénario test"
    assert runs[0]["interrupted"] is False
    detail = client.get("/api/runs/TEST-999/run-1").json()
    assert detail["meta"]["name"] == "Scénario test"
    assert detail["view"]["agents"]["worker"]["thought"] == ""
    assert detail["view"]["agents"]["worker"]["content"] == "je pense"
    assert detail["forum"][0]["content"] == "bonjour"
    view = client.get("/api/runs/TEST-999/run-1/view").json()
    assert view["agents"]["worker"]["mission_satisfied"] is True
    forum = client.get("/api/runs/TEST-999/run-1/forum").json()
    assert forum[0]["author"] == "worker"


def test_events_sse_replay(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    _write_run(tmp_path)
    response = client.get("/api/runs/TEST-999/run-1/events")
    assert response.status_code == 200
    body = response.text
    assert "data:" in body
    assert "mission_satisfied" in body
    assert "event: done" in body
    # Le forum est poussé avec les événements (onglets Forum/Scène en live).
    assert '"forum"' in body
    assert "bonjour" in body


def test_agent_history_endpoint_200_et_404(tmp_path: Path, monkeypatch) -> None:
    """PRD-029/T01 : endpoint historique exhaustif d'un agent, 404 sinon."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    run = _write_run(tmp_path)
    events = [
        {"event": "init", "agent": "worker", "activation_id": "worker#1"},
        {
            "event": "model_request",
            "agent": "worker",
            "activation_id": "worker#1",
            "turn": 1,
            "user_text": "Brief",
        },
        {
            "event": "model_response",
            "agent": "worker",
            "activation_id": "worker#1",
            "turn": 1,
            "reasoning": "CoT",
            "content": "Réponse",
            "tool_calls": [{"name": "read_forum", "arguments": {}}],
        },
        {
            "event": "tool_exec",
            "agent": "worker",
            "activation_id": "worker#1",
            "name": "read_forum",
            "arguments": {},
            "result": "ok",
        },
    ]
    (run / "log.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
    )
    response = client.get("/api/runs/TEST-999/run-1/agents/worker/history")
    assert response.status_code == 200
    data = response.json()
    assert data["agent"] == "worker"
    assert len(data["activations"]) == 1
    kinds = [entry["kind"] for entry in data["activations"][0]["entries"]]
    assert kinds == ["brief", "thought", "response", "tool"]
    assert data["activations"][0]["entries"][3]["result"] == "ok"
    assert (
        client.get("/api/runs/TEST-999/run-1/agents/absent/history").status_code == 404
    )
    assert (
        client.get("/api/runs/TEST-999/absent/agents/worker/history").status_code == 404
    )


def test_run_introuvable(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    assert client.get("/api/runs/TEST-999/absent").status_code == 404


def test_front_servi_si_build() -> None:
    """Si `dist/` existe, FastAPI sert le build React sur `/`."""
    from ai_studio.thering.console.api.config import web_dist

    if not web_dist().exists():
        return
    response = client.get("/")
    assert response.status_code == 200
    assert '<div id="root">' in response.text


def test_scenario_detail_complet() -> None:
    """La fiche complète d'un scénario est exposée (objectif, agents, script, bornes)."""
    detail = client.get("/api/scenarios/TEST-001").json()
    assert detail["test_id"] == "TEST-001"
    assert detail["question"]
    assert detail["agents"] and detail["agents"][0]["handle"]
    assert "tools" in detail["agents"][0] and "limits" in detail["agents"][0]
    assert detail["script"] and detail["script"][0]["action"] == "inject_world"
    assert "timebox_s" in detail["bounds"]
    assert len(detail["test_file_sha256"]) == 64
    assert client.get("/api/scenarios/NOPE").status_code == 404


def test_run_detail_restitue_reglages_archives(tmp_path: Path, monkeypatch) -> None:
    """PRD-002/T04 : replay — provider/model/thinking archivés depuis meta.json."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    run = _write_run(tmp_path)
    meta_path = run / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update(
        {
            "provider": "polystrata",
            "model": "qwen4-35b-a3b-ud-iq4_xs",
            "inference": {
                "default_provider": "polystrata",
                "agents": {
                    "worker": {
                        "provider": "polystrata",
                        "model": "qwen4-35b-a3b-ud-iq4_xs",
                        "requested_model": "qwen4",
                        "thinking": "high",
                    }
                },
            },
            "max_tokens_per_turn": 4096,
            "request_timeout_s": 120.0,
            "execution_mode": "concurrent",
        }
    )
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    detail = client.get("/api/runs/TEST-999/run-1").json()
    worker = detail["view"]["agents"]["worker"]
    assert worker["provider"] == "polystrata"
    assert worker["model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert worker["requested_model"] == "qwen4"
    assert worker["thinking"] == "high"
    # Réglages du run conservés dans meta (lecture seule, sans catalogue).
    assert detail["meta"]["max_tokens_per_turn"] == 4096
    assert detail["meta"]["request_timeout_s"] == 120.0
    assert detail["meta"]["execution_mode"] == "concurrent"


def test_runs_excluent_les_anciens_poc(tmp_path: Path, monkeypatch) -> None:
    """L'historique ne montre que les runs du harness (`test_id`), pas les anciens PoC."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    _write_run(tmp_path)
    legacy = tmp_path / "stage1" / "run-old"
    legacy.mkdir(parents=True)
    (legacy / "meta.json").write_text(
        json.dumps({"test": "stage1", "stage": 1, "agents": ["solo"]}),
        encoding="utf-8",
    )
    runs = client.get("/api/runs").json()
    assert all(run["test_id"] != "stage1" for run in runs)
    assert any(run["test_id"] == "TEST-999" for run in runs)
    assert next(run for run in runs if run["test_id"] == "TEST-999")["test_name"]


def test_runs_expose_provider_model_inference_reels(
    tmp_path: Path, monkeypatch
) -> None:
    """PRD-002/T01 : provider/model/inference réels exposés, sinon null."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))
    _write_run(tmp_path)
    other = tmp_path / "TEST-998" / "20261220-0900_xyz"
    other.mkdir(parents=True)
    (other / "meta.json").write_text(
        json.dumps(
            {
                "test_id": "TEST-998",
                "name": "Scénario réel",
                "agents": ["local", "cloud"],
                "started_at": "2026-12-20T09:00:00+00:00",
                "dry_run": False,
                "provider": "polystrata",
                "model": "qwen4-35b-a3b-ud-iq4_xs",
                "inference": {
                    "default_provider": "polystrata",
                    "agents": {
                        "local": {
                            "provider": "polystrata",
                            "model": "qwen4-35b-a3b-ud-iq4_xs",
                            "thinking": "high",
                        },
                        "cloud": {
                            "provider": "ollama",
                            "model": "deepseek-v4.1-flash:1214-cloud",
                        },
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    by_test = {run["test_id"]: run for run in client.get("/api/runs").json()}
    real = by_test["TEST-998"]
    assert real["provider"] == "polystrata"
    assert real["model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert real["inference"]["agents"]["local"]["thinking"] == "high"
    assert real["inference"]["agents"]["cloud"]["provider"] == "ollama"
    old = by_test["TEST-999"]
    assert old["provider"] is None
    assert old["model"] is None
    assert old["inference"] is None


def test_runs_tries_globalement_par_started_at_desc(
    tmp_path: Path, monkeypatch
) -> None:
    """PRD-002/T01 : tri global chronologique, fallback nom de run décroissant."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path))

    def _write(test_id: str, run: str, started_at: str | None, name: str) -> None:
        run_dir = tmp_path / test_id / run
        run_dir.mkdir(parents=True)
        meta: dict[str, object] = {"test_id": test_id, "name": name}
        if started_at is not None:
            meta["started_at"] = started_at
        (run_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    _write("TEST-ZZZ", "20261220-0900_early", "2026-12-20T09:00:00+00:00", "A")
    _write("TEST-AAA", "20261220-1100_late", "2026-12-20T11:00:00+00:00", "B")
    _write("TEST-MMM", "20261220-1200_a", None, "C")
    _write("TEST-MMM", "20261220-1200_b", None, "D")
    runs = client.get("/api/runs").json()
    assert [(r["test_id"], r["run"]) for r in runs] == [
        ("TEST-AAA", "20261220-1100_late"),
        ("TEST-ZZZ", "20261220-0900_early"),
        ("TEST-MMM", "20261220-1200_b"),
        ("TEST-MMM", "20261220-1200_a"),
    ]


def test_read_jsonl_tolere_ligne_partielle_concurrente(tmp_path: Path) -> None:
    """PRD-024/T06 — une ligne partiellement écrite pendant la lecture est ignorée."""
    from ai_studio.thering.console.api.main import _read_jsonl

    path = tmp_path / "log.jsonl"
    path.write_text(
        '{"event": "init", "agent": "a"}\n{"event": "wake", "agent": "a"',
        encoding="utf-8",
    )
    records = _read_jsonl(path)
    assert records == [{"event": "init", "agent": "a"}]
    # Une fois la ligne complète, elle est relue normalement.
    path.write_text(
        '{"event": "init", "agent": "a"}\n{"event": "wake", "agent": "a"}\n',
        encoding="utf-8",
    )
    assert len(_read_jsonl(path)) == 2


def test_defaults_provider_et_modele(tmp_path: Path, monkeypatch) -> None:
    """PRD-025 : /api/defaults expose provider + default_model du settings."""
    settings = tmp_path / "settings.toml"
    settings.write_text(
        '[providers]\ndefault = "ollama"\n'
        "[providers.ollama]\nkind = 'ollama-native'\n"
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'default_model = "gemma4:12b"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    from ai_studio.core.providers import ThinkingSpec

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
    data = client.get("/api/defaults").json()
    assert data["default_provider"] == "ollama"
    assert data["default_model"] == "gemma4:12b"
    assert data["requested_model"] == "gemma4:12b"
    assert data["lifecycle"] == "external"
    assert data["thinking"]["values"] == ["off", "on"]
    assert data["thinking"]["request_param"] == "think"
    assert data["effective_thinking"] == "on"


def test_defaults_resout_alias_serveur_local(tmp_path: Path, monkeypatch) -> None:
    settings = tmp_path / "settings_vide.toml"
    settings.write_text(
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_loaded_model",
        lambda url, timeout=0.5: "qwen4-35b-a3b-ud-iq4_xs",
    )
    data = client.get("/api/defaults").json()
    assert data["default_provider"] == "polystrata"
    assert data["default_model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert data["requested_model"] is None


def test_defaults_settings_invalide(tmp_path: Path, monkeypatch) -> None:
    settings = tmp_path / "settings_bad.toml"
    settings.write_text("[[[", encoding="utf-8")
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    data = client.get("/api/defaults").json()
    assert data["default_provider"] is None
    assert "error" in data


def test_defaults_serveur_local_eteint_sans_alias_comme_modele(
    tmp_path: Path, monkeypatch
) -> None:
    """Serveur local éteint, aucun run : modèle inconnu (None), pas l'alias."""
    settings = tmp_path / "settings_vide.toml"
    settings.write_text(
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.runs_dir", lambda: tmp_path / "runs"
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_loaded_model",
        lambda url, timeout=0.5: None,
    )
    data = client.get("/api/defaults").json()
    assert data["default_provider"] == "polystrata"
    assert data["default_model"] is None
    assert data["requested_model"] is None


def test_defaults_serveur_eteint_dernier_modele_observe(
    tmp_path: Path, monkeypatch
) -> None:
    """Serveur polystrata éteint : dernier modèle observé (run) affiché, pas l'alias."""
    settings = tmp_path / "settings_vide.toml"
    settings.write_text(
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n',
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    run = runs / "TEST-004" / "20261222-0822_abc123"
    run.mkdir(parents=True)
    (run / "meta.json").write_text(
        json.dumps(
            {
                "provider": "polystrata",
                "model": "qwen4-35b-a3b-ud-iq4_xs",
                "inference": {
                    "default_provider": "polystrata",
                    "agents": {
                        "alice": {
                            "provider": "polystrata",
                            "model": "qwen4-35b-a3b-ud-iq4_xs",
                            "requested_model": "polystrata",
                        }
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr("ai_studio.thering.console.api.config.runs_dir", lambda: runs)
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_loaded_model",
        lambda url, timeout=0.5: None,
    )
    data = client.get("/api/defaults").json()
    assert data["default_provider"] == "polystrata"
    assert data["default_model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert data["model_source"] == "last_run"


def test_defaults_polystrata_provider_default_model_sans_serveur(
    tmp_path: Path, monkeypatch
) -> None:
    """Provider polystrata déclaré avec default_model réel : affiché sans serveur."""
    settings = tmp_path / "settings.toml"
    settings.write_text(
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'directory = "/chemin/quelconque"\n'
        'default_model = "qwen4-35b-a3b-ud-iq4_xs"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.runs_dir", lambda: tmp_path / "runs"
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_loaded_model",
        lambda url, timeout=0.5: None,
    )
    data = client.get("/api/defaults").json()
    assert data["default_provider"] == "polystrata"
    assert data["default_model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert data["model_source"] == "config"


def test_defaults_server_state(tmp_path: Path, monkeypatch) -> None:
    settings = tmp_path / "settings.toml"
    settings.write_text(
        "[providers]\ndefault = 'ollama'\n"
        "[providers.ollama]\nkind = 'ollama-native'\n"
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'default_model = "gemma4:12b"\n'
        'probe_url = "http://127.0.0.1:11434/api/tags"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.runs_dir", lambda: tmp_path / "runs"
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking",
        lambda spec, model, token=None, **kwargs: None,
    )
    etat = {"ready": True}
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_ready",
        lambda url, timeout=0.5: etat["ready"],
    )
    assert client.get("/api/defaults").json()["server_state"] == "ready"
    etat["ready"] = False
    assert client.get("/api/defaults").json()["server_state"] == "stopped"

    remote = tmp_path / "remote.toml"
    remote.write_text(
        "[providers]\ndefault = 'cloud'\n"
        "[providers.cloud]\nkind = 'openai-chat'\nbase_url = 'https://cloud/v1'\nlifecycle = 'remote'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", remote
    )
    assert client.get("/api/defaults").json()["server_state"] is None


def test_defaults_sonde_polystrata_sur_modele_resolu(
    tmp_path: Path, monkeypatch
) -> None:
    """PRD-028/T02 : sonde /props sur le modèle résolu, pas l'alias demandé."""
    from ai_studio.core.providers import ThinkingSpec

    settings = tmp_path / "settings.toml"
    settings.write_text(
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'directory = "/tmp/upstream"\n'
        'default_model = "qwen4-35b-a3b-ud-iq4_xs"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.PROVIDERS_SETTINGS_PATH", settings
    )
    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_loaded_model",
        lambda url, timeout=0.5: "qwen4-35b-a3b-ud-iq4_xs",
    )
    calls: list[str] = []

    def fake_probe(spec, model, token=None, **kwargs):
        calls.append(model)
        return ThinkingSpec(
            supported=True,
            values=("off", "low", "high"),
            default="low",
            request_param="reasoning_effort",
            response_field="reasoning_content",
            source="probe",
        )

    monkeypatch.setattr(
        "ai_studio.thering.console.api.config.probe_thinking", fake_probe
    )
    data = client.get("/api/defaults").json()
    assert calls == ["qwen4-35b-a3b-ud-iq4_xs"]
    assert data["thinking"]["values"] == ["off", "low", "high"]
    assert data["effective_thinking"] == "low"


def test_defaults_cache_borné_et_invalidation_console(
    tmp_path: Path, monkeypatch
) -> None:
    """PRD-028/T02 : cache partagé, TTL/invalidation sur settings."""
    from ai_studio.core.providers import ThinkingSpec
    from ai_studio.thering.console.api import config as config_mod

    settings = tmp_path / "settings.toml"
    settings.write_text(
        "[providers]\ndefault = 'p'\n[providers.p]\nkind = 'openai-chat'\n"
        "base_url = 'https://p/v1'\nlifecycle = 'remote'\n"
        "default_model = 'm'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config_mod, "PROVIDERS_SETTINGS_PATH", settings)
    calls: list[str] = []

    def fake_probe(spec, model, token=None, **kwargs):
        calls.append(model)
        return ThinkingSpec(
            supported=True,
            values=("off", "on"),
            request_param="reasoning_effort",
            source="probe",
        )

    monkeypatch.setattr(config_mod, "probe_thinking", fake_probe)
    config_mod.invalidate_thinking_cache()
    client.get("/api/defaults")
    client.get("/api/defaults")
    assert calls == ["m"]
    config_mod.invalidate_thinking_cache()
    client.get("/api/defaults")
    assert calls == ["m", "m"]
    # Le cache est borné.
    resolver = config_mod._THINKING_RESOLVER
    assert resolver._max_entries > 0
    assert len(resolver._entries) <= resolver._max_entries
    config_mod.invalidate_thinking_cache()
