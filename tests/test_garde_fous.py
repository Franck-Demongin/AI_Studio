"""Garde-fous transverses du portage (PRD-001, T09).

- aucun fallback legacy : config absente → erreur explicite avec exemple minimal
  pour les trois surfaces (KatIA, TheRing, Console API), sans accès à
  `~/.polystrata` ;
- chemins de ressources résolus depuis `__file__` ;
- ressources empaquetées (`scenarios/`, `console/web/`) présentes dans le wheel,
  sans `node_modules`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _env_sans_config(tmp_path: Path) -> dict[str, str]:
    """Environnement isolé : HOME et XDG_CONFIG_HOME vides, sans config."""
    home = tmp_path / "home"
    config = tmp_path / "config"
    home.mkdir()
    config.mkdir()
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["XDG_CONFIG_HOME"] = str(config)
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    env.pop("AI_STUDIO_RUNS_DIR", None)
    return env


def _run_python(code: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )


def _assert_erreur_config_sortie(sortie: str, config_dir: Path) -> None:
    compact = "".join(sortie.split())
    assert "settings absent" in sortie
    assert f"({config_dir / 'ai-studio' / 'settings.toml'})" in compact
    assert "[providers]" in sortie
    assert 'kind = "ollama-native"' in sortie


def test_katia_config_absente_erreur_explicite(tmp_path: Path) -> None:
    """KatIA : config absente → erreur explicite avec exemple minimal."""
    env = _env_sans_config(tmp_path)
    result = _run_python(
        "from ai_studio.katia.cli import main\nraise SystemExit(main(['providers']))\n",
        env,
    )
    assert result.returncode == 1
    _assert_erreur_config_sortie(result.stdout + result.stderr, tmp_path / "config")
    assert not (tmp_path / "home" / ".polystrata").exists()


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="sandbox TheRing Linux uniquement (PRD-010 fail-closed)",
)
def test_thering_config_absente_erreur_explicite(tmp_path: Path) -> None:
    """TheRing : config absente → erreur explicite avec exemple minimal."""
    from ai_studio.thering.scenarios import scenarios_dir

    env = _env_sans_config(tmp_path)
    result = _run_python(
        "from ai_studio.thering.cli import main\n"
        "raise SystemExit(main(['--test', "
        f"r'{scenarios_dir() / 'scenario_a.toml'}', "
        "'--dry-run', '--no-dashboard', '--runs-dir', "
        f"r'{tmp_path / 'runs'}']))\n",
        env,
    )
    assert result.returncode == 1
    _assert_erreur_config_sortie(result.stdout + result.stderr, tmp_path / "config")
    assert not (tmp_path / "home" / ".polystrata").exists()


def test_console_config_absente_erreur_explicite(tmp_path: Path) -> None:
    """Console API : config absente → erreur explicite, jamais de fallback."""
    env = _env_sans_config(tmp_path)
    result = _run_python(
        "from fastapi.testclient import TestClient\n"
        "from ai_studio.thering.console.api.main import app\n"
        "data = TestClient(app).get('/api/providers').json()\n"
        "print(data['error'])\n"
        "assert data['default_provider'] is None\n",
        env,
    )
    assert result.returncode == 0, result.stderr
    _assert_erreur_config_sortie(result.stdout, tmp_path / "config")
    assert not (tmp_path / "home" / ".polystrata").exists()


def test_ressources_resolues_depuis_file() -> None:
    """Scénarios et dist frontend sont résolus depuis `__file__` (jamais le CWD)."""
    from ai_studio.thering import scenarios
    from ai_studio.thering.console.api import config

    assert scenarios.scenarios_dir() == Path(scenarios.__file__).resolve().parent
    assert config.web_dist() == (
        Path(config.__file__).resolve().parents[1] / "web" / "dist"
    )
    assert (scenarios.scenarios_dir() / "scenario_a.toml").is_file()


def test_prd_brouillon_sans_tickets() -> None:
    """C-013 : un PRD en état brouillon ne porte ni dossier ni ticket."""
    prds = sorted((ROOT / "docs" / "prds").glob("*/*/PRD.md"))
    assert prds, "aucun PRD trouvé"
    for prd_path in prds:
        text = prd_path.read_text(encoding="utf-8")
        state_line = next((line for line in text.splitlines() if "État :" in line), "")
        if "brouillon" not in state_line.lower():
            continue
        tickets_dir = prd_path.parent / "tickets"
        assert not tickets_dir.exists(), (
            f"PRD brouillon avec dossier tickets (C-013) : {prd_path}"
        )


def test_status_minceur() -> None:
    """C-009 : `STATUS.md` reste un point de reprise court, pas un historique."""
    text = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) <= 80, (
        f"STATUS.md gonflé ({len(lines)} lignes > 80) — C-009 : remplacer/synthétiser, "
        "déplacer le détail vers `CHANGELOG.md`, les PRD et `git log`."
    )
    for heading in ("## État courant", "## Prochaine action"):
        assert heading in text, f"section manquante dans STATUS.md : {heading}"


def test_wheel_contient_les_ressources_sans_node_modules(tmp_path: Path) -> None:
    """Le wheel embarque `scenarios/` et `console/web/` (sources + dist), pas node_modules."""
    if shutil.which("uv") is None:
        pytest.skip("uv absent : construction du wheel impossible")
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=120,
    )
    wheels = list(tmp_path.glob("ai_studio-*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
    scenario_files = [
        n for n in names if n.startswith("ai_studio/thering/scenarios/scenario_")
    ]
    assert len(scenario_files) == 16
    assert "ai_studio/thering/scenarios/scenario_a.toml" in names
    for suffix in (
        "console/web/package.json",
        "console/web/package-lock.json",
        "console/web/vite.config.js",
        "console/web/index.html",
        "console/web/src/App.jsx",
        "console/web/dist/index.html",
    ):
        assert f"ai_studio/thering/{suffix}" in names, suffix
    assert not [n for n in names if "node_modules" in n]
