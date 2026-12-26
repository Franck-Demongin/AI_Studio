"""Tests du journal d'audit du harness (PRD-010/T01 encodage)."""

from __future__ import annotations

import subprocess

import pytest

from ai_studio.thering.runtime.audit import git_commit


def test_git_commit_subprocess_encoding_utf8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le sous-processus `git rev-parse` décode explicitement en UTF-8."""
    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> object:
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, stdout="abc1234\n", stderr="")

    monkeypatch.setattr("ai_studio.thering.runtime.audit.subprocess.run", fake_run)
    assert git_commit() == "abc1234"
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"
