"""Tests multi-plateformes du refus CLI TheRing hors Linux (PRD-010/T05)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.thering.cli import run_test_file
from ai_studio.thering.scenarios import scenarios_dir

SCENARIO_A = scenarios_dir() / "scenario_a.toml"
SHORT_TIMEOUT = 0.2
SHORT_WAKE = 0.05


def _short_scenario(tmp_path: Path, seconds: float = SHORT_TIMEOUT) -> Path:
    text = SCENARIO_A.read_text(encoding="utf-8").replace(
        "timebox_s = 300", f"timebox_s = {seconds:g}", 1
    )
    path = tmp_path / "scenario_a_short.toml"
    path.write_text(text, encoding="utf-8")
    return path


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
