"""Tests multi-plateformes du fail-closed sandbox TheRing (PRD-010/T05)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.runtime.orchestrator import default_config
from ai_studio.thering.runtime.poc_tools import ForumAccess, build_registry


def test_build_registry_sans_workspace_hors_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T05 : hors Linux, aucun tool workspace (fail-closed)."""
    monkeypatch.setattr(
        "ai_studio.thering.runtime.poc_tools.sandbox_supported", lambda: False
    )
    journal = ForumJournal(tmp_path / "forum.jsonl")
    access = ForumAccess(journal, "alpha")
    registry = build_registry(tmp_path, access)
    names = {spec.name for spec in registry.specs()}
    assert "read_file" not in names
    assert "write_file" not in names
    assert "list_directory" not in names
    assert "read_forum" in names
    assert "post_forum" in names


def test_run_refuse_hors_linux_avant_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T05 : `run` refuse hors Linux avant toute création de run."""
    from ai_studio.thering.runtime import orchestrator

    monkeypatch.setattr(orchestrator, "sandbox_supported", lambda: False)
    monkeypatch.setattr(
        orchestrator,
        "setup_run_dir",
        lambda *a, **k: pytest.fail("dossier de run créé hors Linux"),
    )
    config = default_config(runs_dir=tmp_path, dry_run=True)
    with pytest.raises(RuntimeError) as excinfo:
        orchestrator.run("stage1", config)
    msg = str(excinfo.value)
    assert "sandbox" in msg
    assert "WSL2" in msg
