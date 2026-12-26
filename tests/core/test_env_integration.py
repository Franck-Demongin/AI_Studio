"""Intégration du chargement .env (PRD-012/TICKET-02)."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from ai_studio.core import env as env_mod
from ai_studio.core import tavily


@pytest.fixture(autouse=True)
def _isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    saved = dict(os.environ)
    xdg = tmp_path / "xdg-config"
    xdg.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.delenv(env_mod.EXPLICIT_ENV_VAR, raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(env_mod, "_explicit_warning_emitted", False)
    yield
    os.environ.clear()
    os.environ.update(saved)


def test_load_api_key_depuis_env_du_cwd(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("TAVILY_API_KEY=tvly-depuis-cwd\n", encoding="utf-8")
    assert tavily.load_api_key() == "tvly-depuis-cwd"


def test_provider_token_depuis_env_du_cwd(tmp_path: Path) -> None:
    from ai_studio.core.providers import load_providers_config
    from ai_studio.thering.console.api.config import _provider_token

    (tmp_path / ".env").write_text("CLOUD_KEY=cle-provider-cwd\n", encoding="utf-8")
    settings = tmp_path / "settings.toml"
    settings.write_text(
        '[providers]\ndefault = "cloud"\n\n'
        '[providers.cloud]\nkind = "openai-chat"\n'
        'base_url = "https://cloud/v1"\nlifecycle = "remote"\n'
        'api_key_env = "CLOUD_KEY"\n',
        encoding="utf-8",
    )
    catalog = load_providers_config(settings, env={})
    assert _provider_token(catalog.get("cloud")) == "cle-provider-cwd"


def test_regression_script_non_interactif(tmp_path: Path) -> None:
    """Un script (pas python -c) depuis un cwd avec .env charge la clé du cwd."""
    work = tmp_path / "work"
    work.mkdir()
    (work / ".env").write_text("TAVILY_API_KEY=tvly-script-test\n", encoding="utf-8")
    script = work / "run_check.py"
    script.write_text(
        "from ai_studio.core.env import charger_env\n"
        "from ai_studio.core.tavily import load_api_key\n"
        "charger_env()\n"
        "print(load_api_key())\n",
        encoding="utf-8",
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"TAVILY_API_KEY", env_mod.EXPLICIT_ENV_VAR}
    }
    env["XDG_CONFIG_HOME"] = str(tmp_path / "xdg-script")
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "tvly-script-test"


def test_dispatcher_cli_charge_env_et_example(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ai_studio import cli

    appels: list[str] = []
    monkeypatch.setattr(cli, "charger_env", lambda: appels.append("env"))
    monkeypatch.setattr(cli, "assurer_env_example", lambda: appels.append("example"))
    assert cli.main(["--version"]) == 0
    assert appels == ["env", "example"]


def test_lifespan_console_charge_env_et_example(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from ai_studio.thering.console.api import main as main_mod

    appels: list[str] = []
    monkeypatch.setattr(main_mod, "charger_env", lambda: appels.append("env"))
    monkeypatch.setattr(
        main_mod, "assurer_env_example", lambda: appels.append("example")
    )
    with TestClient(main_mod.app):
        pass
    assert appels == ["env", "example"]


def test_plus_de_load_dotenv_direct_dans_src() -> None:
    root = Path(__file__).resolve().parents[2] / "src" / "ai_studio"
    fautifs = [
        str(p)
        for p in root.rglob("*.py")
        if "load_dotenv" in p.read_text(encoding="utf-8")
    ]
    assert fautifs == []
