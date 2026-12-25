"""Tests de l'outil de calibration (PRD-022/T01).

Artefacts synthétiques dans ``tmp_path`` : filtres de corpus, métriques par agent,
sortie Markdown reproductible, lecture seule.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from ai_studio.thering.calibration import build_markdown, collect_corpus, main

SINCE = "2026-12-20T11:26:16+00:00"


def _write_run(
    root: Path,
    test_id: str,
    run_name: str,
    *,
    started_at: str = "2026-12-21T10:00:00+00:00",
    dry_run: bool = False,
    stop: str = "all_dead",
    verdict: str = "pass",
    run_status: str = "valid",
    tokens: int = 1000,
    events: list[dict[str, Any]] | None = None,
    agents: list[str] | None = None,
    per_agent_tokens: dict[str, int] | None = None,
) -> Path:
    run_dir = root / test_id / run_name
    run_dir.mkdir(parents=True)
    handles = agents or ["alpha"]
    meta = {
        "test_id": test_id,
        "name": f"Test {test_id}",
        "dry_run": dry_run,
        "started_at": started_at,
        "git_commit": "abc1234",
        "agents": handles,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    report = {
        "budget": {
            "total_tokens": tokens,
            "per_agent": {
                handle: {"total_tokens": (per_agent_tokens or {}).get(handle, tokens)}
                for handle in handles
            },
        },
        "lifecycle": {"stopped_reason": stop},
        "verification": {"verdict": verdict, "run_status": run_status},
    }
    (run_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False), encoding="utf-8"
    )
    log_events = (
        events
        if events is not None
        else [
            {
                "event": "activation_end",
                "agent": "alpha",
                "kind": "init",
                "context_tokens": 100,
                "tokens_cumulative": tokens,
            },
        ]
    )
    (run_dir / "log.jsonl").write_text(
        "\n".join(json.dumps(event, ensure_ascii=False) for event in log_events) + "\n",
        encoding="utf-8",
    )
    return run_dir


def test_collect_corpus_filtres_et_exclusions(tmp_path: Path) -> None:
    """Seuls les runs live valides postérieurs à --since entrent dans le corpus."""
    _write_run(tmp_path, "TEST-999", "valid")
    _write_run(tmp_path, "TEST-999", "dry", dry_run=True)
    _write_run(tmp_path, "TEST-999", "stop", stop="kill_switch")
    _write_run(tmp_path, "TEST-999", "invalid", run_status="invalid")
    _write_run(tmp_path, "TEST-999", "old", started_at="2026-12-19T00:00:00+00:00")
    # Un dossier non-harness (ancien PoC) est ignoré purement et simplement.
    legacy = tmp_path / "stage1" / "old"
    legacy.mkdir(parents=True)
    (legacy / "meta.json").write_text(json.dumps({"test": "stage1"}), encoding="utf-8")

    corpus = collect_corpus(tmp_path, since=SINCE)
    assert [run.run_name for run in corpus.runs] == ["valid"]
    reasons = Counter(item.reason for item in corpus.excluded)
    assert reasons == {
        "dry-run": 1,
        "kill_switch": 1,
        "invalid": 1,
        "avant --since": 1,
    }


def test_metriques_par_agent_et_markdown(tmp_path: Path) -> None:
    """Naissance médiane, Δ par activation, max, coût max et fins d'agent."""

    def events(birth: int, second: int, *, death: str | None) -> list[dict[str, Any]]:
        out = [
            {
                "event": "activation_end",
                "agent": "alpha",
                "kind": "init",
                "context_tokens": birth,
            },
            {
                "event": "activation_end",
                "agent": "alpha",
                "kind": "wake",
                "context_tokens": second,
            },
        ]
        if death:
            out.append({"event": "agent_death", "agent": "alpha", "cause": death})
        return out

    _write_run(
        tmp_path,
        "TEST-999",
        "run-1",
        tokens=1000,
        events=events(100, 180, death="max_wakes"),
        per_agent_tokens={"alpha": 1000},
    )
    _write_run(
        tmp_path,
        "TEST-999",
        "run-2",
        tokens=2000,
        events=events(200, 260, death=None),
        per_agent_tokens={"alpha": 1500},
    )
    corpus = collect_corpus(tmp_path, since=SINCE)
    markdown = build_markdown(corpus, runs_dir=tmp_path, since=SINCE)
    # Naissance médiane (100+200)/2 = 150 ; Δ (80, 60) → 70 ; max = 260 ; coût max 1500.
    assert "| TEST-999 | alpha | 2 | 150 | 70 | 260 | 1500 |" in markdown
    assert "max_wakes×1, vivant×1" in markdown
    # Synthèse par test : coût médian 1500, max 2000.
    assert "| TEST-999 | 2 | all_dead×2 | pass×2 | 1500 | 2000 |" in markdown


def test_cli_exclut_un_test_et_ne_modifie_pas_les_artefacts(
    tmp_path: Path, capsys: Any
) -> None:
    """`--exclude-test` retire un test ; le script reste en lecture seule."""
    run_dir = _write_run(tmp_path, "TEST-999", "run-1")
    _write_run(tmp_path, "TEST-013", "arène")
    before = {
        name: (run_dir / name).read_bytes()
        for name in ("meta.json", "report.json", "log.jsonl")
    }
    assert main(["--runs-dir", str(tmp_path), "--since", SINCE]) == 0
    out = capsys.readouterr().out
    assert "TEST-013" in out and "TEST-999" in out
    assert (
        main(
            [
                "--runs-dir",
                str(tmp_path),
                "--since",
                SINCE,
                "--exclude-test",
                "TEST-013",
            ]
        )
        == 0
    )
    filtered = capsys.readouterr().out
    assert "| TEST-013 |" not in filtered
    assert "| TEST-999 |" in filtered
    after = {
        name: (run_dir / name).read_bytes()
        for name in ("meta.json", "report.json", "log.jsonl")
    }
    assert before == after
