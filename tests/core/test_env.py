"""Tests du chargement central des secrets .env (PRD-012/TICKET-01)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from ai_studio.core import env as env_mod


@pytest.fixture
def xdg(tmp_path: Path) -> Path:
    """Dossier XDG_CONFIG_HOME isolé pour le test."""
    dossier = tmp_path / "xdg-config"
    dossier.mkdir()
    return dossier


@pytest.fixture(autouse=True)
def _environ_isole(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, xdg: Path
) -> Iterator[None]:
    """Isole l'environnement, le cwd et le dossier de config pour chaque test."""
    saved = dict(os.environ)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.delenv(env_mod.EXPLICIT_ENV_VAR, raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(env_mod, "_explicit_warning_emitted", False)
    yield
    os.environ.clear()
    os.environ.update(saved)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_charge_env_du_cwd(tmp_path: Path) -> None:
    _write(tmp_path / ".env", "AI_STUDIO_ENV_TEST_A=depuis-cwd\n")
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_A"] == "depuis-cwd"


def test_charge_env_du_parent_et_plus_proche_gagne(tmp_path: Path) -> None:
    _write(tmp_path / ".env", "AI_STUDIO_ENV_TEST_B=parent\n")
    enfant = tmp_path / "projet"
    _write(enfant / ".env", "AI_STUDIO_ENV_TEST_B=enfant\n")
    os.chdir(enfant)
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_B"] == "enfant"


def test_charge_env_config_utilisateur(tmp_path: Path, xdg: Path) -> None:
    _write(xdg / "ai-studio" / ".env", "AI_STUDIO_ENV_TEST_C=config\n")
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_C"] == "config"


def test_precedence_cwd_sur_config_et_explicite_sur_cwd(
    tmp_path: Path, xdg: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(xdg / "ai-studio" / ".env", "AI_STUDIO_ENV_TEST_D=config\n")
    _write(tmp_path / ".env", "AI_STUDIO_ENV_TEST_D=cwd\n")
    explicite = tmp_path / "explicite.env"
    _write(explicite, "AI_STUDIO_ENV_TEST_D=explicite\n")
    monkeypatch.setenv(env_mod.EXPLICIT_ENV_VAR, str(explicite))
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_D"] == "explicite"

    # Sans explicite, cwd gagne sur config.
    monkeypatch.delenv("AI_STUDIO_ENV_TEST_D", raising=False)
    monkeypatch.delenv(env_mod.EXPLICIT_ENV_VAR)
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_D"] == "cwd"


def test_variable_processus_jamais_ecrasee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / ".env", "AI_STUDIO_ENV_TEST_E=fichier\n")
    monkeypatch.setenv("AI_STUDIO_ENV_TEST_E", "processus")
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_E"] == "processus"


def test_explicite_invalide_avertit_une_fois_et_continue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write(tmp_path / ".env", "AI_STUDIO_ENV_TEST_F=cwd\n")
    monkeypatch.setenv(env_mod.EXPLICIT_ENV_VAR, str(tmp_path / "absent" / ".env"))
    env_mod.charger_env()
    env_mod.charger_env()
    captured = capsys.readouterr()
    assert os.environ["AI_STUDIO_ENV_TEST_F"] == "cwd"
    assert captured.err.count("AI_STUDIO_ENV_FILE") == 1
    assert str(tmp_path / "absent") not in captured.err


def test_absence_env_ne_crasse_pas(tmp_path: Path) -> None:
    env_mod.charger_env()
    assert not (tmp_path / ".env").exists()


def test_ne_lit_pas_le_env_du_depot_ni_du_paquet() -> None:
    """Garde-fou : cwd et config isolés → un .env du dépôt n'est pas lu."""
    os.environ.pop("TAVILY_API_KEY", None)
    env_mod.charger_env()
    assert "TAVILY_API_KEY" not in os.environ


def test_utilise_chemin_home_par_defaut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sans XDG_CONFIG_HOME : dossier ~/.config/ai-studio (base Path.home)."""
    monkeypatch.delenv("XDG_CONFIG_HOME")
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    _write(home / ".config" / "ai-studio" / ".env", "AI_STUDIO_ENV_TEST_G=home\n")
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_G"] == "home"


def test_utf8_et_crlf(tmp_path: Path) -> None:
    (tmp_path / ".env").write_bytes(
        "AI_STUDIO_ENV_TEST_UTF8=caf\u00e9\r\nAI_STUDIO_ENV_TEST_2=ok\r\n".encode(
            "utf-8"
        )
    )
    env_mod.charger_env()
    assert os.environ["AI_STUDIO_ENV_TEST_UTF8"] == "café"
    assert os.environ["AI_STUDIO_ENV_TEST_2"] == "ok"


# ---------------------------------------------------------------------------
# .env.example au premier lancement
# ---------------------------------------------------------------------------


def test_cree_env_example_sans_settings(xdg: Path) -> None:
    chemin = env_mod.assurer_env_example()
    assert chemin == xdg / "ai-studio" / ".env.example"
    contenu = chemin.read_text(encoding="utf-8")
    assert "TAVILY_API_KEY=" in contenu
    assert "cp .env.example .env" in contenu
    assert not (xdg / "ai-studio" / ".env").exists()
    # Idempotent : pas de recréation ni écrasement.
    chemin.write_text("marqueur\n", encoding="utf-8")
    assert env_mod.assurer_env_example() is None
    assert chemin.read_text(encoding="utf-8") == "marqueur\n"


def test_env_example_lit_les_api_key_env_des_settings(xdg: Path) -> None:
    _write(
        xdg / "ai-studio" / "settings.toml",
        '[providers]\ndefault = "opencode-go"\n\n'
        '[providers."opencode-go"]\nkind = "opencode"\n'
        'api_key_env = "OPENCODE_API_KEY"\n\n'
        '[providers.ollama-cloud]\nkind = "ollama-native"\n'
        'api_key_env = "OLLAMA_API_KEY"\n\n'
        '[providers.dup]\nkind = "openai-chat"\n'
        'api_key_env = "OPENCODE_API_KEY"\n',
    )
    chemin = env_mod.assurer_env_example()
    contenu = chemin.read_text(encoding="utf-8")
    assert "TAVILY_API_KEY=" in contenu
    assert "OPENCODE_API_KEY=" in contenu
    assert "OLLAMA_API_KEY=" in contenu
    assert contenu.count("OPENCODE_API_KEY=") == 1
    assert "opencode-go" in contenu


def test_env_example_settings_illisible_repli_minimal(xdg: Path) -> None:
    _write(xdg / "ai-studio" / "settings.toml", "ceci n'est pas du toml = [")
    chemin = env_mod.assurer_env_example()
    contenu = chemin.read_text(encoding="utf-8")
    assert "TAVILY_API_KEY=" in contenu
    assert "OPENCODE_API_KEY" not in contenu


def test_env_example_non_cree_si_env_existe(xdg: Path) -> None:
    _write(xdg / "ai-studio" / ".env", "TAVILY_API_KEY=secret\n")
    assert env_mod.assurer_env_example() is None
    assert not (xdg / "ai-studio" / ".env.example").exists()


def test_env_example_best_effort_echec_ecriture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    xdg = tmp_path / "xdg-bloque"
    (xdg / "ai-studio").mkdir(parents=True)
    (xdg / "ai-studio").rmdir()
    (xdg / "ai-studio").write_text("fichier, pas dossier", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    assert env_mod.assurer_env_example() is None
