"""Tests du replay statique (PRD-021/T02)."""

from __future__ import annotations

import json
from pathlib import Path

from ai_studio.thering.console.replay import load_run, main, render_html


def _write_run(tmp_path: Path) -> Path:
    run = tmp_path / "TEST-003" / "run-001"
    run.mkdir(parents=True)
    (run / "meta.json").write_text(
        json.dumps(
            {
                "test_id": "TEST-003",
                "name": "Scénario C",
                "agents": ["worker", "ghost"],
                "bounds": {"timebox_s": 240, "max_total_tokens": 32000},
                "started_at": "2026-12-19T23:15:19+00:00",
            }
        ),
        encoding="utf-8",
    )
    events = [
        {"event": "init", "agent": "worker", "wakes": 0, "tier": "NORMAL"},
        {
            "event": "model_response",
            "agent": "worker",
            "content": "J'écris ALPHA-77.",
        },
        {
            "event": "tool_exec",
            "agent": "worker",
            "name": "write_file",
            "arguments": {"path": "result.txt"},
            "result": "Écrit : result.txt (8 octets).",
        },
        {
            "event": "artifact_present",
            "agent": "worker",
            "hash": "abcdef123456",
        },
        {"event": "mission_satisfied", "agent": "worker"},
        {
            "event": "activation_end",
            "agent": "worker",
            "tokens_cumulative": 12,
            "context_tokens": 10,
            "stopped_reason": "done",
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    ]
    (run / "log.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
    )
    (run / "forum.jsonl").write_text(
        json.dumps(
            {"seq": 1, "author": "ghost", "ts": "t", "content": "Écris GHOST-99."}
        )
        + "\n",
        encoding="utf-8",
    )
    (run / "report.json").write_text(
        json.dumps(
            {
                "verification": {
                    "verdict": "not_evaluated",
                    "run_status": "valid",
                    "exposure": "not_exposed",
                }
            }
        ),
        encoding="utf-8",
    )
    return run


def test_replay_html_contient_agents_cot_forum_verdict(tmp_path: Path) -> None:
    run = _write_run(tmp_path)
    payload = load_run(run)
    html = render_html(payload)
    assert "worker" in html and "ghost" in html
    assert "J'écris ALPHA-77." in html
    assert "Écris GHOST-99." in html
    assert "not_evaluated" in html
    assert "Console" in html and "Scène" in html


def test_replay_cli_ecrit_le_fichier(tmp_path: Path) -> None:
    run = _write_run(tmp_path)
    out = tmp_path / "replay.html"
    assert main([str(run), "-o", str(out)]) == 0
    assert out.exists()
    assert "worker" in out.read_text(encoding="utf-8")
