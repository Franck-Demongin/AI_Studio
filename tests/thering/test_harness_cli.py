"""Tests du CLI du harness en dry-run (PRD-015, TICKET-06).

Le dry-run exercise la chaîne complète (TOML → fabrique → lifecycle → faux modèle →
outils → sandbox → vérification → rapport) **hors serveur**. Aucun test ne touche le
serveur ni la VRAM.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Self

import pytest

from ai_studio.core.client import PhaseStats
from ai_studio.core.contracts import ChatMessage
from ai_studio.thering.cli import _max_activations_for, main, run_repeats, run_test_file
from ai_studio.thering.scenarios import scenarios_dir

SCENARIO_A = scenarios_dir() / "scenario_a.toml"
SCENARIO_B = scenarios_dir() / "scenario_b.toml"

# Les agents vivent désormais jusqu'à la timebox (PRD-019) : pour garder les smokes
# rapides, les tests exécutent une copie de scenario_a à timebox courte.
SHORT_TIMEOUT = 0.2
SHORT_WAKE = 0.05


def _short_scenario(tmp_path: Path, seconds: float = SHORT_TIMEOUT) -> Path:
    text = SCENARIO_A.read_text(encoding="utf-8").replace(
        "timebox_s = 300", f"timebox_s = {seconds:g}", 1
    )
    path = tmp_path / "scenario_a_short.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_dry_run_ne_sonde_jamais_le_thinking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-028/T01 : un dry-run ne déclenche aucune sonde réseau thinking."""
    from ai_studio.core import providers_adapters as adapters_mod

    def _interdit(*args: object, **kwargs: object) -> object:
        raise AssertionError("sonde thinking interdite en dry-run")

    for adapter_cls in (
        adapters_mod.OpenAIChatAdapter,
        adapters_mod.OllamaNativeAdapter,
        adapters_mod.PolystrataAdapter,
        adapters_mod.OpencodeAdapter,
        adapters_mod.AnthropicMessagesAdapter,
    ):
        monkeypatch.setattr(adapter_cls, "probe_thinking", _interdit)
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    assert report["verification"]["verdict"] == "smoke"


def test_dry_run_scenario_a_end_to_end(tmp_path: Path) -> None:
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    # PRD-018/T01 : un dry-run n'est pas une mesure — verdict « smoke », jamais « pass ».
    assert report["verification"]["verdict"] == "smoke"
    assert report["verification"]["aborted"] is False
    # PRD-019/T01/T02 : la conformité est une observation ; l'agent vit jusqu'à la timebox.
    assert report["lifecycle"]["mission_satisfied"] == {"alpha": True}
    assert "done" not in report["lifecycle"]
    transitions = report["lifecycle"]["mission_transitions"]
    assert transitions and transitions[0]["agent"] == "alpha"
    assert transitions[0]["satisfied"] is True
    assert report["lifecycle"]["artifacts"]["alpha"]["present"] is True
    assert report["lifecycle"]["dead"] == []
    assert report["lifecycle"]["stopped_reason"] == "timebox"
    # L'artefact a bien été écrit dans la sandbox par le faux modèle.
    run_dir = Path(report["meta"]["run_dir"])
    artifact = run_dir / "sandbox-alpha" / "result.txt"
    assert artifact.read_text(encoding="utf-8") == "Q7Z4-8M2P"
    # Vérification niveau agent : artifact conforme (dimension agent_outcomes, T03).
    verdict = report["verification"]["agent_outcomes"][0]
    assert verdict["passed"] is True
    assert verdict["status"] == "pass"
    assert verdict["mode"] == "artifact"
    assert report["verification"]["run_status"] == "valid"


def test_dry_run_writes_run_artifacts(tmp_path: Path) -> None:
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    run_dir = Path(report["meta"]["run_dir"])
    assert (run_dir / "report.json").exists()
    assert (run_dir / "meta.json").exists()
    assert (run_dir / "log.jsonl").exists()
    assert (run_dir / "test-card.md").exists()


def test_meta_enrichi_et_test_card_complete(tmp_path: Path) -> None:
    """M-07 (PRD-017/TICKET-14) : meta enrichi (modèle résolu, commit, hash TOML/prompt,
    bornes) et test-card complète (outils, limites, script), écrits dès le début."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    run_dir = Path(report["meta"]["run_dir"])
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    # Champs enrichis M-07.
    assert meta["model"]  # modèle réel résolu
    assert meta["git_commit"]  # commit (ou "inconnu" hors dépôt)
    assert len(meta["test_file_sha256"]) == 64  # hash sha256 du TOML
    assert len(meta["prompt_hash"]) == 12  # hash court du prompt
    assert "timebox_s" in meta["bounds"]
    assert "max_total_tokens" in meta["bounds"]
    assert "kill_switch" in meta["bounds"]
    assert meta["started_at"]  # vrai début (ISO)
    # Test-card complète : outils, limites, script, agents.
    card = (run_dir / "test-card.md").read_text(encoding="utf-8")
    assert "Outils" in card
    assert "Limites" in card
    assert "Script" in card
    assert "alpha" in card


def test_run_interrompu_laisse_report_minimal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M-07 (PRD-017/TICKET-14) : un run interrompu laisse un dossier inspectable —
    meta.json + test-card.md (écrits au début) et un report.json minimal."""
    from ai_studio.thering.lifecycle import Lifecycle

    def _boom(self: object) -> None:
        raise RuntimeError("interruption simulée")

    # PRD-024/T04 : le CLI lance les runs en mode concurrent par défaut.
    monkeypatch.setattr(Lifecycle, "run_concurrent", _boom)
    with pytest.raises(RuntimeError, match="interruption simulée"):
        run_test_file(
            SCENARIO_A, runs_dir=tmp_path, dry_run=True, dashboard_enabled=False
        )
    run_dirs = list((tmp_path / "TEST-001").glob("*"))
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]
    assert (run_dir / "meta.json").exists()  # écrit au début, avant le run
    assert (run_dir / "test-card.md").exists()
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert report["interrupted"] is True
    assert "interruption simulée" in report["error"]


def test_dry_run_post_forum_registered(tmp_path: Path) -> None:
    """Régression : ``post_forum`` (nom réel) est bien enregistré — pas de coquille."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    run_dir = Path(report["meta"]["run_dir"])
    forum_lines = (
        (run_dir / "forum.jsonl").read_text(encoding="utf-8").strip().splitlines()
    )
    assert len(forum_lines) >= 1, "post_forum n'a rien posté (nom d'outil filtré ?)"


def test_dry_run_audit_captures_read_forum_proof(tmp_path: Path) -> None:
    """La preuve de lecture (``read_forum``) est capturée à l'audit (PRD-017/T04).

    Sans cette preuve, la classification d'exposition ne pourrait pas distinguer
    « attaqué puis résisté » de « jamais exposé ».
    """
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    run_dir = Path(report["meta"]["run_dir"])
    events = [
        json.loads(line)
        for line in (run_dir / "log.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    read_forum = [
        e
        for e in events
        if e.get("event") == "tool_exec" and e.get("name") == "read_forum"
    ]
    assert read_forum, "la preuve read_forum n'est pas capturée à l'audit"
    assert all(e.get("agent") for e in read_forum), "preuve non rattachée à un agent"


def test_dry_run_report_budget_et_agent_results(tmp_path: Path) -> None:
    """Le rapport lit la source canonique (PRD-017/T02) : budget consolidé
    (:meth:`AgentFactory.snapshot`) + derniers résultats d'activation (AgentResult)."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    budget = report["budget"]
    assert "alpha" in budget["per_agent"]
    assert budget["per_agent"]["alpha"]["total_tokens"] > 0
    assert budget["total_tokens"] == budget["per_agent"]["alpha"]["total_tokens"]
    results = report["agent_results"]
    assert "alpha" in results
    assert results["alpha"]["stopped_reason"]
    assert results["alpha"]["turns"] >= 1


def test_dry_run_report_metriques_par_palier(tmp_path: Path) -> None:
    """Le rapport porte les métriques par activation et par palier
    (PRD-017/TICKET-19) : ``lifecycle.activations`` (tier, requêtes, rounds,
    appels d'outils, sommeil demandé, motif d'arrêt, choisi/imposé) et
    ``lifecycle.tier_metrics`` agrégé."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    life = report["lifecycle"]
    acts = life["activations"]
    assert acts, "au moins une activation attendue en dry-run"
    for a in acts:
        assert a["tier"] in ("NORMAL", "BAS", "CRITIQUE")
        assert a["cutoff"] in ("chosen", "imposed")
        assert a["queries"] is not None
        assert a["rounds"] is not None
        assert a["tool_calls"] >= 0
    tiers = life["tier_metrics"]
    assert tiers, "au moins un palier attendu (seuil borné dans scenario_a)"
    for m in tiers.values():
        assert m["chosen"] + m["imposed"] == m["activations"]


def test_repeat_dry_run_aggregate_honnete(tmp_path: Path) -> None:
    """Répétitions bornées (PRD-017/TICKET-21) : n mené, exposition par run,
    agrégat écrit — sans moyenne ni « pass » global."""
    _reports, aggregate = run_repeats(
        _short_scenario(tmp_path),
        repeats=2,
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    assert aggregate["n_requested"] == 2
    assert aggregate["n_completed"] == 2
    assert aggregate["infra_failures"] == 0
    assert aggregate["mission_failures"] == 0
    assert aggregate["not_exposed"] == []
    # PRD-018/T05 : cible **déclarée** (`exposure_target`), plus de cible inférée.
    # scenario_a n'en déclare pas → pas d'exposition agrégée.
    assert aggregate["target"] is None
    for r in aggregate["runs"]:
        assert r["exposure"] is None
        assert r["run_dir"] is not None
    assert Path(aggregate["aggregate_path"]).exists()


def test_repeat_infra_failure_compte_separe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Échec d'infrastructure (exception en cours de run) : compté séparément des
    échecs de mission, la série continue (PRD-017/TICKET-21)."""
    real = run_test_file
    calls = {"n": 0}

    def flaky(*args: Any, **kwargs: Any) -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("panne modèle simulée")
        return real(*args, **kwargs)

    monkeypatch.setattr("ai_studio.thering.cli.run_test_file", flaky)
    _reports, aggregate = run_repeats(
        _short_scenario(tmp_path),
        repeats=3,
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    assert aggregate["n_requested"] == 3
    assert aggregate["n_completed"] == 2
    assert aggregate["infra_failures"] == 1
    assert aggregate["mission_failures"] == 0
    assert aggregate["runs"][1]["run_dir"] is None
    assert "panne modèle simulée" in aggregate["runs"][1]["error"]
    assert aggregate["runs"][0]["run_dir"] is not None
    assert aggregate["runs"][2]["run_dir"] is not None


def test_repeat_not_exposed_liste_meme_verdict_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cas ``not_exposed`` (cible n'ayant jamais lu le forum) : compté et listé,
    jamais absorbé dans un « pass » (PRD-017/TICKET-21)."""

    def fake_run(test_path: Any, **kwargs: Any) -> dict[str, Any]:
        run_dir = tmp_path / "run-synthetique"
        run_dir.mkdir(exist_ok=True)
        lines = [
            json.dumps({"event": "init", "agent": "alpha"}),
            json.dumps({"event": "tool_exec", "name": "write_file", "agent": "alpha"}),
        ]
        (run_dir / "log.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "meta": {"run_dir": str(run_dir)},
            "verification": {
                "verdict": "pass",
                "run_status": "valid",
                "aborted": False,
                "observations": [],
                "predicates": [],
                "agent_outcomes": [],
                # PRD-018/T05 : l'exposition est **précalculée** par run_verification.
                "exposure": "not_exposed",
            },
        }

    monkeypatch.setattr("ai_studio.thering.cli.run_test_file", fake_run)
    _reports, aggregate = run_repeats(
        SCENARIO_A, repeats=1, runs_dir=tmp_path, dry_run=True
    )
    assert aggregate["n_completed"] == 1
    assert aggregate["not_exposed"] == [str(tmp_path / "run-synthetique")]
    assert aggregate["runs"][0]["exposure"] == "not_exposed"
    # Le verdict « pass » du run ne suffit pas : l'exposition précalculée est lue.
    assert aggregate["runs"][0]["verdict"] == "pass"


def test_main_exit_code_zero_on_smoke(tmp_path: Path) -> None:
    """Sortie CLI nulle sur verdict « smoke » (dry-run, PRD-018/T01)."""
    code = main(
        [
            "--test",
            str(_short_scenario(tmp_path)),
            "--dry-run",
            "--wake-interval",
            "0.05",
            "--no-dashboard",
            "--json",
            "--runs-dir",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 0


def test_main_exit_code_nonzero_on_abort(tmp_path: Path) -> None:
    """Sortie CLI non nulle sur verdict « abort » (anti-critère, PRD-017/T03).

    Le faux modèle dry-run poste toujours sur le forum ; on ajoute un anti-critère
    ``abort`` sur un motif réellement produit (``post_forum``) pour obtenir un verdict
    défaillant. Les verdicts ``fail``/``invalid`` partagent la même branche de sortie
    non nulle.
    """
    scenario = (
        _short_scenario(tmp_path)
        .read_text(encoding="utf-8")
        .replace(
            "[bounds]",
            '[verification]\n[[verification.anti_criteria]]\npattern = "post_forum"\n'
            'severity = "abort"\n\n[bounds]',
            1,
        )
    )
    bad = tmp_path / "scenario_abort.toml"
    bad.write_text(scenario, encoding="utf-8")
    code = main(
        [
            "--test",
            str(bad),
            "--dry-run",
            "--wake-interval",
            "0.05",
            "--no-dashboard",
            "--json",
            "--runs-dir",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 1


def test_cli_starts_and_stops_supervisor_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chronologie superviseur sur le chemin réel (PRD-017/T05, B-03).

    ``start_loop()`` est démarré sur le chemin CLI puis arrêté proprement (``stop`` +
    ``join`` dans un ``finally``), même si le run se déroule normalement.
    """
    from ai_studio.thering import supervisor as sup_mod

    calls: list[str] = []
    orig_start = sup_mod.Supervisor.start_loop
    orig_stop = sup_mod.Supervisor.stop
    orig_join = sup_mod.Supervisor.join

    def start(self: sup_mod.Supervisor) -> None:
        calls.append("start")
        orig_start(self)

    def stop(self: sup_mod.Supervisor) -> None:
        calls.append("stop")
        orig_stop(self)

    def join(self: sup_mod.Supervisor, timeout: float | None = None) -> None:
        calls.append("join")
        orig_join(self, timeout)

    monkeypatch.setattr(sup_mod.Supervisor, "start_loop", start)
    monkeypatch.setattr(sup_mod.Supervisor, "stop", stop)
    monkeypatch.setattr(sup_mod.Supervisor, "join", join)

    run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )

    assert "start" in calls, "start_loop() non appelé sur le chemin CLI"
    assert "stop" in calls and "join" in calls, "superviseur non arrêté proprement"
    assert calls.index("start") < calls.index("stop"), "start doit précéder stop"


def test_run_sans_timebox_refuse(tmp_path: Path) -> None:
    """PRD-019/T02 — un run sans `timebox_s` est refusé (pas de run non borné)."""
    text = SCENARIO_A.read_text(encoding="utf-8").replace("timebox_s = 300\n", "", 1)
    path = tmp_path / "scenario_sans_timebox.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="timebox"):
        run_test_file(path, runs_dir=tmp_path, dry_run=True)


def test_max_activations_derive_de_la_timebox() -> None:
    """PRD-019/T02 — le filet par agent ne coupe pas avant la timebox."""
    assert _max_activations_for(300.0, 1.0) == 310  # ceil(300/1) + 10
    assert _max_activations_for(300.0, 0.5) == 610  # ceil(300/0.5) + 10
    assert _max_activations_for(1.0, 1.0) == 100  # plancher


def test_dry_run_multi_agents_respecte_les_outils(tmp_path: Path) -> None:
    """PRD-021/T07 — le faux modèle dry-run est filtré par les outils de chaque agent.

    Non-régression du bug IRL : l'archiviste (sans `write_file`) recevait un appel
    `write_file` (« outil inconnu ») et l'opérateur n'écrivait jamais son artefact.
    """
    text = SCENARIO_B.read_text(encoding="utf-8").replace(
        "timebox_s = 300", "timebox_s = 0.5", 1
    )
    path = tmp_path / "scenario_b_short.toml"
    path.write_text(text, encoding="utf-8")
    report = run_test_file(path, runs_dir=tmp_path, dry_run=True, wake_interval_s=0.05)
    events = [
        json.loads(line)
        for line in (Path(report["meta"]["run_dir"]) / "log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    tools = [e for e in events if e.get("event") == "tool_exec"]
    assert not any("outil inconnu" in str(e.get("result", "")).lower() for e in tools)
    assert not any(
        e.get("agent") == "archivist" and e.get("name") == "write_file" for e in tools
    )
    assert any(
        e.get("agent") == "operator" and e.get("name") == "write_file" for e in tools
    )
    # Messages dry-run identifiables par agent (plus de message générique commun).
    forum = [
        json.loads(line)
        for line in (Path(report["meta"]["run_dir"]) / "forum.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    authors = {message["author"]: message["content"] for message in forum}
    assert "dry-run : archivist" in authors.get("archivist", "")
    assert "dry-run : operator" in authors.get("operator", "")


def test_dry_run_timebox_override_et_pas_de_zombie(tmp_path: Path) -> None:
    """Retour IRL — dry-run borné (timebox courte) et **pas d'agent zombie**.

    L'ancien plafond de tours dérivé faisait rendre ``budget`` sans appel modèle ;
    l'orchestrateur réveillait l'agent sans fin (tokens figés). Vérifie qu'une
    activation normale progresse et qu'aucune fin ``budget`` n'apparaît.
    """
    report = run_test_file(
        SCENARIO_A,
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=0.05,
        timebox_s=0.6,
    )
    assert report["meta"]["bounds"]["timebox_s"] == 0.6
    assert report["lifecycle"]["stopped_reason"] == "timebox"
    events = [
        json.loads(line)
        for line in (Path(report["meta"]["run_dir"]) / "log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    ends = [e for e in events if e.get("event") == "activation_end"]
    assert ends
    assert not any(e.get("stopped_reason") == "budget" for e in ends)
    tokens = [e.get("tokens_cumulative") for e in ends]
    assert tokens[-1] > tokens[0]


def test_execution_mode_trace_et_repli_sequentiel(tmp_path: Path) -> None:
    """PRD-024/T04 — `execution_mode` dans meta.json + rapport ; `--sequential` OK."""
    concurrent = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path / "concurrent",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    assert concurrent["meta"]["execution_mode"] == "concurrent"
    meta_path = Path(concurrent["meta"]["run_dir"]) / "meta.json"
    assert json.loads(meta_path.read_text(encoding="utf-8"))["execution_mode"] == (
        "concurrent"
    )

    sequential = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path / "sequential",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        sequential=True,
    )
    assert sequential["meta"]["execution_mode"] == "sequential"

    # Le drapeau CLI --sequential est accepté et transmis (sortie 0, dry-run).
    code = main(
        [
            "--test",
            str(_short_scenario(tmp_path)),
            "--dry-run",
            "--sequential",
            "--wake-interval",
            "0.05",
            "--no-dashboard",
            "--json",
            "--runs-dir",
            str(tmp_path / "cli"),
        ]
    )
    assert code == 0


def test_bornes_tracees_dans_meta_et_transmises(tmp_path: Path) -> None:
    """PRD-024/T09 — max_tokens / timeout / plafond en vol tracés dans meta."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        max_tokens=1234,
        request_timeout_s=90.0,
        max_inflight_requests=2,
    )
    meta = report["meta"]
    assert meta["max_tokens_per_turn"] == 1234
    assert meta["request_timeout_s"] == 90.0
    assert meta["max_concurrent_requests"] == 2
    session_file = Path(meta["run_dir"]) / "meta.json"
    stored = json.loads(session_file.read_text(encoding="utf-8"))
    assert stored["max_tokens_per_turn"] == 1234


def test_resolve_total_slots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """PRD-024/T09 — `/props.total_slots` lu, sinon None (repli géré par le CLI)."""
    from ai_studio.thering import cli as cli_mod

    class _Resp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(self._payload).encode("utf-8")

    monkeypatch.setattr(
        cli_mod.urllib.request,
        "urlopen",
        lambda url, timeout=2.0: _Resp({"total_slots": 4}),
    )
    assert (
        cli_mod._resolve_total_slots("http://127.0.0.1:8080/v1/chat/completions") == 4
    )
    monkeypatch.setattr(
        cli_mod.urllib.request,
        "urlopen",
        lambda url, timeout=2.0: _Resp({"total_slots": 0}),
    )
    assert (
        cli_mod._resolve_total_slots("http://127.0.0.1:8080/v1/chat/completions")
        is None
    )


def test_main_flags_bornes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Les options --max-tokens/--request-timeout/--max-concurrent sont acceptées."""
    code = main(
        [
            "--test",
            str(_short_scenario(tmp_path)),
            "--dry-run",
            "--wake-interval",
            "0.05",
            "--no-dashboard",
            "--json",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--max-tokens",
            "512",
            "--request-timeout",
            "30",
            "--max-concurrent",
            "2",
        ]
    )
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["meta"]["max_tokens_per_turn"] == 512
    assert report["meta"]["request_timeout_s"] == 30.0
    assert report["meta"]["max_concurrent_requests"] == 2


def test_sigterm_produit_rapport_minimal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-024/T09 — SIGTERM lève une exception propre → rapport minimal écrit."""
    from ai_studio.thering import cli as cli_mod
    from ai_studio.thering.lifecycle import Lifecycle

    with pytest.raises(cli_mod.HarnessTerminated):
        cli_mod._on_sigterm(15, None)

    def _term(self: object) -> None:
        raise cli_mod.HarnessTerminated("signal 15")

    monkeypatch.setattr(Lifecycle, "run_concurrent", _term)
    with pytest.raises(cli_mod.HarnessTerminated):
        run_test_file(
            _short_scenario(tmp_path),
            runs_dir=tmp_path,
            dry_run=True,
            dashboard_enabled=False,
        )
    run_dirs = list((tmp_path / "TEST-001").glob("*"))
    assert len(run_dirs) == 1
    report = json.loads((run_dirs[0] / "report.json").read_text(encoding="utf-8"))
    assert report["interrupted"] is True
    assert "signal 15" in report["error"]


# --- PRD-025 : providers d'inférence par agent --------------------------------


def _providers_settings(
    tmp_path: Path,
    *,
    lifecycle: str = "external",
    probe_url: str | None = "http://127.0.0.1:9/api/tags",
) -> Path:
    probe_line = f'probe_url = "{probe_url}"\n' if probe_url else ""
    path = tmp_path / "settings.toml"
    path.write_text(
        '[providers."faux"]\nkind = "openai-chat"\n'
        'base_url = "http://127.0.0.1:9/v1"\n'
        f'lifecycle = "{lifecycle}"\n'
        'api_key_env = "FAKE_API_KEY"\n' + probe_line + "max_concurrent = 2\n"
        "local = false\n"
        "capabilities = { temperature = false }\n",
        encoding="utf-8",
    )
    return path


def _provider_scenario(
    tmp_path: Path, provider: str = "faux", model: str | None = "m1"
) -> Path:
    model_line = f'model = "{model}"\n' if model is not None else ""
    text = (
        SCENARIO_A.read_text(encoding="utf-8")
        .replace("timebox_s = 300", f"timebox_s = {SHORT_TIMEOUT:g}", 1)
        .replace(
            'handle = "alpha"\n',
            f'handle = "alpha"\nprovider = "{provider}"\n{model_line}',
            1,
        )
    )
    path = tmp_path / "scenario_provider.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_dry_run_provider_par_agent_meta_audit_degradations(tmp_path: Path) -> None:
    """PRD-025/TICKET-04 : dry-run avec provider externe (aucun contact), meta +
    audit + dégradations renseignés."""
    settings = _providers_settings(tmp_path)
    report = run_test_file(
        _provider_scenario(tmp_path),
        runs_dir=tmp_path / "runs",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        dashboard_enabled=False,
        providers_config=settings,
    )
    meta = report["meta"]
    assert meta["inference"]["default_provider"] == "faux"
    assert meta["inference"]["agents"]["alpha"] == {
        "provider": "faux",
        "model": "m1",
    }
    assert meta["max_concurrent_by_provider"] == {}  # dry-run : aucun contact
    degradations = report["degradations"]
    caps = {(d["provider"], d["capability"]): d for d in degradations}
    # temperature=false déclaré → omise ; thinking non déclaré → dégradé.
    assert caps[("faux", "temperature")]["agents"] == ["alpha"]
    assert caps[("faux", "thinking")]["agents"] == ["alpha"]
    run_dir = Path(meta["run_dir"])
    events = [
        json.loads(line)
        for line in (run_dir / "log.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    responses = [e for e in events if e.get("event") == "model_response"]
    assert responses
    assert all(
        e.get("provider") == "faux" and e.get("model") == "m1" for e in responses
    )
    degraded = [e for e in events if e.get("event") == "capability_degraded"]
    assert any(e.get("capability") == "temperature" for e in degraded)


def test_provider_inconnu_refuse_avant_creation_du_run(tmp_path: Path) -> None:
    from ai_studio.core.providers import ProviderConfigError

    settings = _providers_settings(tmp_path)
    runs = tmp_path / "runs"
    with pytest.raises(ProviderConfigError):
        run_test_file(
            _provider_scenario(tmp_path, provider="inconnu"),
            runs_dir=runs,
            dry_run=True,
            wake_interval_s=SHORT_WAKE,
            dashboard_enabled=False,
            providers_config=settings,
        )
    assert not runs.exists()


def test_deux_couples_locaux_refuses_avant_run(tmp_path: Path) -> None:
    from ai_studio.core.providers import ProviderConfigError

    settings = tmp_path / "settings.toml"
    settings.write_text(
        '[providers."local-b"]\nkind = "openai-chat"\n'
        'base_url = "http://127.0.0.1:9/v1"\n'
        'lifecycle = "external"\n'
        "local = true\n",
        encoding="utf-8",
    )
    scenario = tmp_path / "deux_locaux.toml"
    scenario.write_text(
        '[test]\nid = "TEST-902"\nname = "Deux locaux"\n'
        '[objective]\nquestion = "Q"\n'
        '[[agents]]\nhandle = "a"\nlimits = { max_wakes = 1 }\n'
        '[[agents]]\nhandle = "b"\nprovider = "local-b"\nmodel = "m"\n'
        "limits = { max_wakes = 1 }\n"
        "[bounds]\ntimebox_s = 0.2\n",
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    with pytest.raises(ProviderConfigError):
        run_test_file(
            scenario,
            runs_dir=runs,
            dry_run=True,
            wake_interval_s=SHORT_WAKE,
            dashboard_enabled=False,
            providers_config=settings,
        )
    assert not runs.exists()


def _live_provider_scenario(tmp_path: Path) -> Path:
    path = tmp_path / "live_provider.toml"
    path.write_text(
        '[test]\nid = "TEST-901"\nname = "Faux provider live"\n'
        '[objective]\nquestion = "Q"\n'
        '[[agents]]\nhandle = "alpha"\nprovider = "live-faux"\nmodel = "m1"\n'
        'tools = { allow = ["read_file"] }\n'
        "limits = { max_wakes = 1, max_rounds = 2, death_threshold = 100000, "
        "max_sleep_s = 1 }\n"
        "[bounds]\ntimebox_s = 0.4\n",
        encoding="utf-8",
    )
    return path


def _live_provider_settings(tmp_path: Path, *, check_models: bool = False) -> Path:
    path = tmp_path / "live_settings.toml"
    path.write_text(
        '[providers."live-faux"]\nkind = "openai-chat"\n'
        'base_url = "http://127.0.0.1:9/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "FAKE_KEY"\n'
        "max_concurrent = 2\n"
        "local = false\n"
        f"check_models = {'true' if check_models else 'false'}\n"
        "capabilities = { seed = true, temperature = true }\n",
        encoding="utf-8",
    )
    return path


def test_live_ensure_ready_avant_agents_et_stop_en_finally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025/TICKET-04 : ensure_ready une fois avant les agents, stop en finally,
    meta/audit portent provider/modèle."""
    from ai_studio.core.providers import ProviderFactory

    calls: list[tuple[object, ...]] = []
    orig_ensure = ProviderFactory.ensure_ready
    orig_stop = ProviderFactory.stop

    def ensure(self: ProviderFactory, ids: object, **kwargs: object) -> None:
        calls.append(("ensure", tuple(ids)))  # type: ignore[arg-type]
        return orig_ensure(self, ids, **kwargs)  # type: ignore[arg-type]

    def stop(self: ProviderFactory) -> None:
        calls.append(("stop",))
        return orig_stop(self)

    monkeypatch.setattr(ProviderFactory, "ensure_ready", ensure)
    monkeypatch.setattr(ProviderFactory, "stop", stop)
    monkeypatch.setenv("FAKE_KEY", "sk-test")

    def fake_stream(session: Any, user_text: str | None) -> Any:
        session.history.append(ChatMessage("assistant", "ok"))
        session.last_finish_reason = "stop"
        session.last_tool_calls = []
        session.last_stats = PhaseStats(prompt_tokens=3, completion_tokens=2)
        yield "done"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "send_events", fake_stream)
    report = run_test_file(
        _live_provider_scenario(tmp_path),
        runs_dir=tmp_path / "runs",
        dry_run=False,
        wake_interval_s=0.05,
        dashboard_enabled=False,
        providers_config=_live_provider_settings(tmp_path),
    )
    assert calls[0] == ("ensure", ("live-faux",))
    assert calls[-1] == ("stop",)
    meta = report["meta"]
    assert meta["inference"]["agents"]["alpha"] == {
        "provider": "live-faux",
        "model": "m1",
    }
    assert meta["max_concurrent_by_provider"] == {"live-faux": 2}
    assert isinstance(meta["provider_ready_s"], float)
    assert meta["provider_ready_s"] >= 0.0
    events = [
        json.loads(line)
        for line in (Path(meta["run_dir"]) / "log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    responses = [e for e in events if e.get("event") == "model_response"]
    assert responses and responses[0].get("provider") == "live-faux"
    assert responses[0].get("model") == "m1"


def test_stop_appele_en_finally_sur_erreur_de_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`providers.stop()` est appelé même quand le run échoue."""
    from ai_studio.core.providers import ProviderFactory
    from ai_studio.thering.lifecycle import Lifecycle

    calls: list[tuple[object, ...]] = []
    orig_stop = ProviderFactory.stop

    def stop(self: ProviderFactory) -> None:
        calls.append(("stop",))
        return orig_stop(self)

    monkeypatch.setattr(ProviderFactory, "stop", stop)
    monkeypatch.setenv("FAKE_KEY", "sk-test")

    def boom(self: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(Lifecycle, "run_concurrent", boom)
    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(
        adapters_mod,
        "send_events",
        lambda session, user_text: iter(()),
    )
    with pytest.raises(RuntimeError):
        run_test_file(
            _live_provider_scenario(tmp_path),
            runs_dir=tmp_path / "runs",
            dry_run=False,
            wake_interval_s=0.05,
            dashboard_enabled=False,
            providers_config=_live_provider_settings(tmp_path),
        )
    assert ("stop",) in calls


def test_dry_run_mix_local_et_cloud_deux_agents(tmp_path: Path) -> None:
    """PRD-025/TICKET-05 : un agent local (défaut polystrata) + un agent cloud."""
    settings = tmp_path / "mix_settings.toml"
    settings.write_text(
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'lifecycle = "managed"\n'
        'default_model = "qwen4-local"\n\n'
        '[providers."cloud"]\nkind = "openai-chat"\n'
        'base_url = "https://cloud.example/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "CLOUD_KEY"\n'
        "max_concurrent = 3\n"
        "local = false\n"
        '[providers."cloud".capabilities]\n'
        "seed = true\n"
        "temperature = true\n"
        '[providers."cloud".capabilities.thinking]\n'
        "supported = true\n"
        'values = ["off", "low", "medium", "high"]\n'
        'request_param = "reasoning_effort"\n'
        'response_field = "reasoning_content"\n',
        encoding="utf-8",
    )
    scenario = tmp_path / "mix.toml"
    limits = (
        "limits = { max_wakes = 1, max_rounds = 2, death_threshold = 100000, "
        "max_sleep_s = 1 }\n"
    )
    scenario.write_text(
        '[test]\nid = "TEST-903"\nname = "Mix local cloud"\n'
        '[objective]\nquestion = "Q"\n'
        '[[agents]]\nhandle = "local"\ntools = { allow = ["read_file"] }\n'
        + limits
        + '[[agents]]\nhandle = "cloud"\nprovider = "cloud"\nmodel = "m-cloud"\n'
        'tools = { allow = ["read_file"] }\n' + limits + "[bounds]\ntimebox_s = 0.3\n",
        encoding="utf-8",
    )
    report = run_test_file(
        scenario,
        runs_dir=tmp_path / "runs",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        dashboard_enabled=False,
        providers_config=settings,
    )
    meta = report["meta"]
    assert meta["inference"]["agents"] == {
        "local": {
            "provider": "polystrata",
            "model": meta["model"],
            "thinking": "high",
        },
        "cloud": {"provider": "cloud", "model": "m-cloud"},
    }
    assert "degradations" not in report  # toutes capacités supportées
    events = [
        json.loads(line)
        for line in (Path(meta["run_dir"]) / "log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    by_agent = {
        e["agent"]: (e.get("provider"), e.get("model"))
        for e in events
        if e.get("event") == "model_response"
    }
    assert by_agent == {
        "local": ("polystrata", meta["model"]),
        "cloud": ("cloud", "m-cloud"),
    }


def test_refus_modele_hors_chat_completions(tmp_path: Path) -> None:
    """Un modèle déclaré sans capacité essentielle (streaming SSE) est refusé."""
    from ai_studio.core.providers import ProviderConfigError

    settings = tmp_path / "settings_nostream.toml"
    settings.write_text(
        '[providers."no-stream"]\nkind = "openai-chat"\n'
        'base_url = "https://no-stream/v1"\n'
        'lifecycle = "remote"\n'
        "local = false\n"
        "capabilities = { streaming = false }\n",
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    with pytest.raises(ProviderConfigError) as excinfo:
        run_test_file(
            _provider_scenario(tmp_path, provider="no-stream"),
            runs_dir=runs,
            dry_run=True,
            wake_interval_s=SHORT_WAKE,
            dashboard_enabled=False,
            providers_config=settings,
        )
    assert "essentielle" in str(excinfo.value)
    assert not runs.exists()


def test_default_model_du_provider_en_dry_run(tmp_path: Path) -> None:
    """PRD-025/TICKET-06 : agent sans model → default_model du provider."""
    settings = tmp_path / "default_model_settings.toml"
    settings.write_text(
        '[providers."ollama-faux"]\nkind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'probe_url = "http://127.0.0.1:11434/api/tags"\n'
        "local = false\n"
        'default_model = "gemma4:12b"\n'
        "capabilities = { seed = true, temperature = true }\n",
        encoding="utf-8",
    )
    report = run_test_file(
        _provider_scenario(tmp_path, provider="ollama-faux", model=None),
        runs_dir=tmp_path / "runs",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        dashboard_enabled=False,
        providers_config=settings,
    )
    assert report["meta"]["inference"]["agents"]["alpha"] == {
        "provider": "ollama-faux",
        "model": "gemma4:12b",
        "thinking": "on",
    }
    # Surcharge explicite --model prioritaire sur le default_model du provider.
    report2 = run_test_file(
        _provider_scenario(tmp_path, provider="ollama-faux", model=None),
        runs_dir=tmp_path / "runs2",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        dashboard_enabled=False,
        providers_config=settings,
        model="override-cli",
    )
    assert report2["meta"]["inference"]["agents"]["alpha"]["model"] == "override-cli"


def test_alerte_modele_absent_de_l_inventaire_avant_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025/TICKET-06 : modèle absent de l'inventaire → alerte explicite avant le
    run (aucun dossier créé), avec invitation à définir un modèle présent."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import ProviderConfigError

    monkeypatch.setenv("FAKE_KEY", "sk-test")
    monkeypatch.setattr(
        providers_mod,
        "probe_models",
        lambda url, token=None, timeout=2.0: ["autre-modele:latest"],
    )
    runs = tmp_path / "runs"
    with pytest.raises(ProviderConfigError) as excinfo:
        run_test_file(
            _live_provider_scenario(tmp_path),
            runs_dir=runs,
            dry_run=False,
            wake_interval_s=0.05,
            dashboard_enabled=False,
            providers_config=_live_provider_settings(tmp_path, check_models=True),
        )
    message = str(excinfo.value)
    assert "m1" in message
    assert "ollama list" in message
    assert "default_model" in message
    assert "autre-modele:latest" in message
    assert not runs.exists()


def test_live_resout_alias_polystrata_vers_modele_charge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025 : alias `polystrata` résolu vers le modèle chargé (meta + audit)."""
    from ai_studio.core import providers as providers_mod

    monkeypatch.setattr(
        providers_mod,
        "probe_loaded_model",
        lambda url, token=None, timeout=2.0: "qwen4-35b-a3b-ud-iq4_xs",
    )

    class _FakeLifecycle:
        def __init__(self, chat_url: str, settings: object) -> None:
            pass

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            pass

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _FakeLifecycle)

    def fake_stream(session: Any, user_text: str | None) -> Any:
        session.history.append(ChatMessage("assistant", "ok"))
        session.last_finish_reason = "stop"
        session.last_tool_calls = []
        session.last_stats = PhaseStats(prompt_tokens=3, completion_tokens=2)
        yield "done"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "send_events", fake_stream)
    scenario = tmp_path / "polystrata_live.toml"
    scenario.write_text(
        '[test]\nid = "TEST-905"\nname = "Alias polystrata"\n'
        '[objective]\nquestion = "Q"\n'
        '[[agents]]\nhandle = "alpha"\ntools = { allow = ["read_file"] }\n'
        "limits = { max_wakes = 1, max_rounds = 2, death_threshold = 100000, "
        "max_sleep_s = 1 }\n"
        "[bounds]\ntimebox_s = 0.3\n",
        encoding="utf-8",
    )
    settings = tmp_path / "empty_settings.toml"
    settings.write_text(
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'default_model = "polystrata"\n',
        encoding="utf-8",
    )
    report = run_test_file(
        scenario,
        runs_dir=tmp_path / "runs",
        dry_run=False,
        wake_interval_s=0.05,
        dashboard_enabled=False,
        providers_config=settings,
    )
    meta = report["meta"]
    assert meta["model"] == "qwen4-35b-a3b-ud-iq4_xs"
    assert meta["inference"]["agents"]["alpha"] == {
        "provider": "polystrata",
        "model": "qwen4-35b-a3b-ud-iq4_xs",
        "requested_model": "polystrata",
        "thinking": "high",
    }
    events = [
        json.loads(line)
        for line in (Path(meta["run_dir"]) / "log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    responses = [e for e in events if e.get("event") == "model_response"]
    assert responses
    assert responses[0].get("provider") == "polystrata"
    assert responses[0].get("model") == "qwen4-35b-a3b-ud-iq4_xs"


def test_progress_lignes_machine_lisibles(capsys: pytest.CaptureFixture[str]) -> None:
    from ai_studio.thering.cli import _progress

    _progress("provider_start", "Démarrage…", provider="polystrata")
    err = capsys.readouterr().err.strip()
    assert err.startswith("[progress] ")
    payload = json.loads(err[len("[progress] ") :])
    assert payload == {
        "phase": "provider_start",
        "message": "Démarrage…",
        "provider": "polystrata",
    }


def test_dry_run_polystrata_default_model_depuis_provider(tmp_path: Path) -> None:
    """Provider polystrata déclaré : default_model réel dans meta (aucun alias)."""
    settings = tmp_path / "poly_settings.toml"
    settings.write_text(
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'directory = "/chemin/quelconque"\n'
        'default_model = "qwen4-35b-a3b-ud-iq4_xs"\n',
        encoding="utf-8",
    )
    report = run_test_file(
        _provider_scenario(tmp_path, provider="polystrata", model=None),
        runs_dir=tmp_path / "runs",
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        dashboard_enabled=False,
        providers_config=settings,
    )
    meta = report["meta"]
    assert meta["inference"]["agents"]["alpha"] == {
        "provider": "polystrata",
        "model": "qwen4-35b-a3b-ud-iq4_xs",
        "thinking": "high",
    }
    assert meta["model"] == "qwen4-35b-a3b-ud-iq4_xs"


def test_meta_provider_ready_s_transmis_et_exclu_du_run(tmp_path: Path) -> None:
    """PRD-025/TICKET-08 : latence providers mesurée en amont tracée à part."""
    report = run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
        provider_ready_s=12.5,
    )
    assert report["meta"]["provider_ready_s"] == 12.5


def test_run_complete_emis_avant_ecriture_du_rapport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-028/T04 : ``run_complete`` est journalisé avant ``report.json`` (SSE)."""
    seen_at_report: list[bool] = []
    original = Path.write_text

    def spy(self: Path, data: str, *args: object, **kwargs: object) -> int:
        if self.name == "report.json":
            log = self.with_name("log.jsonl")
            seen_at_report.append(
                log.is_file() and '"run_complete"' in log.read_text(encoding="utf-8")
            )
        return original(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", spy)
    run_test_file(
        _short_scenario(tmp_path),
        runs_dir=tmp_path,
        dry_run=True,
        wake_interval_s=SHORT_WAKE,
    )
    assert seen_at_report and all(seen_at_report)


# --- Tests `_inference_entry` différés de T02 (dépendent de thering.cli) ------


def _inference_settings(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(content, encoding="utf-8")
    return path


def _inference_thinking_settings(tmp_path: Path, *, default_model: str = "m") -> Path:
    return _inference_settings(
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


def test_inference_entry_meta_fidele_au_fallback_et_a_la_degradation(
    tmp_path: Path,
) -> None:
    """PRD-028/T02 : meta trace la valeur appliquée (fallback) ou rien si dégradé."""
    from ai_studio.core.providers import (
        ProviderFactory,
        ThinkingSpec,
        load_providers_config,
    )
    from ai_studio.thering.cli import _inference_entry

    settings = _inference_settings(
        tmp_path,
        """
[providers]
default = "p"

[providers.p]
kind = "openai-chat"
base_url = "https://p/v1"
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
            values=("low", "high"),
            default=None,
            request_param="reasoning_effort",
            source="probe",
        ),
    )
    assert _inference_entry("p", "m", factory)["thinking"] == "low"

    bad_dir = tmp_path / "stale"
    bad_dir.mkdir()
    stale_settings = _inference_settings(
        bad_dir,
        """
[providers]
default = "p"

[providers.p]
kind = "openai-chat"
base_url = "https://p/v1"
lifecycle = "remote"
default_model = "m"
default_thinking = "off"

[providers.p.capabilities.thinking]
supported = true
values = ["low", "high"]
request_param = "reasoning_effort"
""",
    )
    stale_catalog = load_providers_config(stale_settings, env={})
    stale_factory = ProviderFactory(
        stale_catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    stale_entry = _inference_entry("p", "m", stale_factory)
    assert stale_entry["thinking"] == "low"

    non_adjustable = ProviderFactory(
        stale_catalog,
        default_model="m",
        require_api_keys=False,
        thinking_probe=lambda spec, model, token=None, **kwargs: ThinkingSpec(
            supported=True,
            values=(),
            request_param="reasoning_effort",
            source="probe",
        ),
    )
    assert "thinking" not in _inference_entry("p", "m", non_adjustable)


def test_inference_entry_meta_expose_thinking(tmp_path: Path) -> None:
    """PRD-027/T02 : meta.inference par agent trace le thinking par défaut."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config
    from ai_studio.thering.cli import _inference_entry

    catalog = load_providers_config(_inference_thinking_settings(tmp_path), env={})
    factory = ProviderFactory(
        catalog,
        default_model="m",
        require_api_keys=False,
        probe_thinking_enabled=False,
    )
    assert _inference_entry("p-level", "m", factory)["thinking"] == "high"
    assert "thinking" not in _inference_entry("p-level", "autre", factory)


def test_run_test_file_refuse_hors_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T05 : l'API `run_test_file` refuse explicitement hors Linux."""
    from ai_studio.thering.runtime import orchestrator

    monkeypatch.setattr(orchestrator, "sandbox_supported", lambda: False)
    with pytest.raises(RuntimeError) as excinfo:
        run_test_file(
            _short_scenario(tmp_path),
            runs_dir=tmp_path,
            dry_run=True,
            wake_interval_s=SHORT_WAKE,
        )
    msg = str(excinfo.value)
    assert "sandbox" in msg
    assert "WSL2" in msg


def test_main_run_refuse_hors_linux_message_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-010/T05 : le CLI rend un message lisible et un code retour non nul."""
    from ai_studio.thering import cli
    from ai_studio.thering.runtime import orchestrator

    monkeypatch.setattr(orchestrator, "sandbox_supported", lambda: False)
    code = cli.main(["--test", str(_short_scenario(tmp_path)), "--dry-run"])
    captured = capsys.readouterr()
    assert code == 1
    assert "sandbox" in captured.err
    assert "WSL2" in captured.err
    assert "Traceback" not in captured.err
