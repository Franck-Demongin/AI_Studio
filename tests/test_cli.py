"""Smoke du dispatcher `ai-studio` (squelette P1)."""

from __future__ import annotations

import pytest

import ai_studio
from ai_studio.cli import main


def test_version_rapportee(capsys: pytest.CaptureFixture[str]) -> None:
    """La version du paquet est lisible et correspond au pyproject."""
    assert ai_studio.__version__ == "0.1.0"
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"ai-studio {ai_studio.__version__}"


def test_help_racine(capsys: pytest.CaptureFixture[str]) -> None:
    """`ai-studio --help` liste les deux apps produit."""
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "katia" in out
    assert "thering" in out


def test_sous_commandes_routent_vers_les_apps() -> None:
    """Le dispatcher route vers les parseurs des deux apps (`--help` → 0)."""
    for app in ("katia", "thering"):
        with pytest.raises(SystemExit) as excinfo:
            main([app, "--help"])
        assert excinfo.value.code == 0


def test_commande_inconnue() -> None:
    """Une app inconnue sort en erreur (code 2)."""
    with pytest.raises(SystemExit) as excinfo:
        main(["inconnue"])
    assert excinfo.value.code == 2
