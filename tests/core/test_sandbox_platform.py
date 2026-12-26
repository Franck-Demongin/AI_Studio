"""Tests multi-plateformes du garde plateforme sandbox (PRD-010/T04)."""

from __future__ import annotations

import pytest

from ai_studio.core import filesystem
from ai_studio.core.tools import ToolRegistry


def test_sandbox_supported_selon_plateforme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T04 : seule Linux est supportée (fail-closed ailleurs)."""
    monkeypatch.setattr(filesystem.sys, "platform", "win32")
    assert filesystem.sandbox_supported() is False
    monkeypatch.setattr(filesystem.sys, "platform", "darwin")
    assert filesystem.sandbox_supported() is False
    monkeypatch.setattr(filesystem.sys, "platform", "linux")
    assert filesystem.sandbox_supported() is True


def test_enregistrer_fs_plateforme_non_supportee_aucun_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T04 : hors Linux, aucun tool et aucune lecture de config."""
    monkeypatch.setattr(filesystem, "sandbox_supported", lambda: False)
    monkeypatch.setattr(
        filesystem,
        "charger_racine_sandbox",
        lambda *a, **k: pytest.fail("config lue hors Linux"),
    )
    monkeypatch.setattr(
        filesystem,
        "valider_racine",
        lambda *a, **k: pytest.fail("racine validée hors Linux"),
    )
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False
    assert registre.specs() == []
