"""Tests des chemins de configuration et réglages de session (T01).

Cible : :mod:`ai_studio.core.settings` — chemins XDG dérivés au runtime, aucun
fallback legacy, config absente → erreur explicite avec exemple minimal.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.core.contracts import ChatSession
from ai_studio.core.settings import (
    SettingsError,
    apply_setting,
    chats_dir,
    require_settings_file,
    runs_dir,
    settings_path,
)


def test_settings_path_suit_xdg_config_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`XDG_CONFIG_HOME` défini → settings sous ce dossier, jamais le legacy."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert settings_path() == tmp_path / "ai-studio" / "settings.toml"
    assert "polystrata" not in str(settings_path())


def test_settings_path_defaut_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans `XDG_CONFIG_HOME` → `~/.config/ai-studio/settings.toml`."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert settings_path() == Path.home() / ".config" / "ai-studio" / "settings.toml"


def test_chats_dir_suit_xdg_data_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`XDG_DATA_HOME` défini → chats sous ce dossier, jamais le legacy."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert chats_dir() == tmp_path / "ai-studio" / "chats"
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert chats_dir() == Path.home() / ".local" / "share" / "ai-studio" / "chats"


def test_runs_dir_env_ou_defaut(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`AI_STUDIO_RUNS_DIR` surcharge `~/thering-runs`."""
    monkeypatch.setenv("AI_STUDIO_RUNS_DIR", str(tmp_path / "runs"))
    assert runs_dir() == tmp_path / "runs"
    monkeypatch.delenv("AI_STUDIO_RUNS_DIR", raising=False)
    assert runs_dir() == Path.home() / "thering-runs"


def test_config_absente_erreur_explicite(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Config absente (XDG vide) → erreur explicite avec exemple minimal."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(SettingsError) as excinfo:
        require_settings_file()
    message = str(excinfo.value)
    assert "settings absent" in message
    assert str(tmp_path / "ai-studio" / "settings.toml") in message
    assert "[providers]" in message
    assert 'kind = "ollama-native"' in message
    assert "polystrata" not in message


def test_config_presente_renvoie_chemin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Le fichier présent est renvoyé tel quel."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = settings_path()
    path.parent.mkdir(parents=True)
    path.write_text("[providers]\ndefault = 'ollama'\n", encoding="utf-8")
    assert require_settings_file() == path


def test_apply_setting_et_bornes() -> None:
    """`apply_setting` applique les réglages de session et refuse hors bornes."""
    from ai_studio.core.contracts import ChatError

    session = ChatSession()
    assert apply_setting(session, "temperature", "0.7") == "temperature = 0.7"
    assert session.temperature == 0.7
    with pytest.raises(ChatError, match="hors bornes"):
        apply_setting(session, "temperature", "3")
    assert session.temperature == 0.7
