"""Orchestrateur du skill ``console-ui-check``.

Usage :
    uv run python .agents/skills/console-ui-check/scripts/run_check.py \\
        --recipe history [--widths 1600,1440,...] [--height 900] [--out DIR]

Lance une Console **isolée** (fixtures déterministes, ou avec
``--real-config`` une copie lecture seule des données réelles : settings et
runs utilisateur — port libre, variables ``AI_STUDIO_RUNS_DIR``,
``AI_STUDIO_SCENARIOS_DIR``, ``XDG_CONFIG_HOME``, ``XDG_DATA_HOME``
temporaires), exécute le probe Playwright/Firefox puis arrête proprement la
Console et supprime les fixtures temporaires. Les captures et la sortie du
probe restent dans le dossier ``--out``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
FIXTURES_SCRIPT = SCRIPT_DIR / "fixtures.py"
PROBE_SCRIPT = SCRIPT_DIR / "probe.cjs"
DEFAULT_WIDTHS = "1600,1440,1280,1024,900,800,700"
DEFAULT_HEIGHT = 900
DEFAULT_RECIPE = "history"
DEFAULT_OUT_ROOT = Path("/tmp/console-ui-probe")
HEALTH_TIMEOUT_S = 30.0
PROBE_TIMEOUT_S = 180.0


def _find_repo_root() -> Path:
    """Remonte depuis le skill jusqu'à la racine du dépôt (``pyproject.toml``)."""
    for candidate in [SKILL_DIR, *SKILL_DIR.parents]:
        if (candidate / "pyproject.toml").is_file() and (
            candidate / "src" / "ai_studio"
        ).is_dir():
            return candidate
    raise RuntimeError("racine du dépôt AI Studio introuvable depuis le skill")


def _free_port() -> int:
    """Réserve un port TCP libre sur ``127.0.0.1`` (fermé aussitôt après)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def _read_tail(path: Path, max_chars: int = 4000) -> str:
    """Lit la fin d'un fichier texte (log Console) pour les diagnostics."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-max_chars:].strip()


def _build_frontend(repo_root: Path) -> None:
    """Construit le frontend Console (dist) avant le lancement."""
    web_dir = repo_root / "src" / "ai_studio" / "thering" / "console" / "web"
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=web_dir,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "").strip()[-2000:]
        raise RuntimeError(
            f"échec du build frontend (npm run build dans {web_dir}) : {details}"
        )


def _generate_fixtures(fixture_dir: Path) -> None:
    """Génère les fixtures déterministes dans ``fixture_dir``."""
    result = subprocess.run(
        [sys.executable, str(FIXTURES_SCRIPT), "--out", str(fixture_dir)],
        cwd=SCRIPT_DIR.parent,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "").strip()[-2000:]
        raise RuntimeError(f"échec de la génération des fixtures : {details}")


def _stop_process(proc: subprocess.Popen[bytes] | None) -> None:
    """Arrête proprement le processus Console (terminate puis kill)."""
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _wait_health(port: int, proc: subprocess.Popen[bytes]) -> dict[str, Any]:
    """Attend ``GET /api/health`` avec ``status=ok`` et ``web_built=true``."""
    deadline = time.monotonic() + HEALTH_TIMEOUT_S
    url = f"http://127.0.0.1:{port}/api/health"
    last_error = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"la Console s'est arrêtée avant d'être prête (code {proc.returncode})"
            )
        try:
            with urllib.request.urlopen(url, timeout=0.5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                last_error = f"réponse /api/health inattendue : {payload!r}"
            elif payload.get("status") != "ok":
                last_error = f"/api/health status={payload.get('status')!r}"
            elif payload.get("web_built") is not True:
                raise RuntimeError(
                    "build frontend absent (`web_built=false`) — lancer sans "
                    "`--no-build` ou exécuter `npm run build` dans console/web"
                )
            else:
                return payload
        except urllib.error.URLError as exc:
            last_error = str(exc.reason)
        except (OSError, ValueError) as exc:
            last_error = str(exc)
        time.sleep(0.1)
    raise RuntimeError(
        f"/api/health indisponible après {HEALTH_TIMEOUT_S:.0f} s ({last_error})"
    )


def _isolated_env(fixture_dir: Path, *, real_data: bool = False) -> dict[str, str]:
    """Environnement du sous-processus Console, isolé des dossiers utilisateur.

    Args:
        fixture_dir: bac à sable contenant les dossiers isolés.
        real_data: ``True`` → les scénarios du paquet sont utilisés (aucune
            surcharge ``AI_STUDIO_SCENARIOS_DIR``) ; ``False`` → scénarios de
            fixture.
    """
    env = os.environ.copy()
    env.update(
        {
            "AI_STUDIO_RUNS_DIR": str(fixture_dir / "runs"),
            "XDG_CONFIG_HOME": str(fixture_dir / "config"),
            "XDG_DATA_HOME": str(fixture_dir / "data"),
            "PYTHONUNBUFFERED": "1",
        }
    )
    if real_data:
        env.pop("AI_STUDIO_SCENARIOS_DIR", None)
    else:
        env["AI_STUDIO_SCENARIOS_DIR"] = str(fixture_dir / "scenarios")
    return env


def _apply_real_data(fixture_dir: Path) -> tuple[Path, int]:
    """Remplace les fixtures par une copie lecture seule des données réelles.

    Copie le ``settings.toml`` utilisateur dans le ``XDG_CONFIG_HOME`` isolé et
    le dossier de runs réel (``AI_STUDIO_RUNS_DIR`` ou ``~/thering-runs``) dans
    le bac à sable ; le dossier réel n'est jamais modifié. Les scénarios de
    fixture sont supprimés (les scénarios du paquet sont utilisés).

    Args:
        fixture_dir: bac à sable généré par les fixtures.

    Returns:
        ``(source_runs, nombre_de_runs_copiés)``.

    Raises:
        RuntimeError: settings ou dossier de runs utilisateur introuvable.
    """
    settings_source = Path.home() / ".config" / "ai-studio" / "settings.toml"
    if not settings_source.is_file():
        raise RuntimeError(f"settings.toml utilisateur introuvable : {settings_source}")
    runs_source = Path(
        os.environ.get("AI_STUDIO_RUNS_DIR") or (Path.home() / "thering-runs")
    ).expanduser()
    if not runs_source.is_dir():
        raise RuntimeError(
            f"dossier de runs réel introuvable : {runs_source} "
            "(AI_STUDIO_RUNS_DIR ou ~/thering-runs)"
        )
    shutil.copyfile(
        settings_source, fixture_dir / "config" / "ai-studio" / "settings.toml"
    )
    sandbox_runs = fixture_dir / "runs"
    shutil.rmtree(sandbox_runs)
    shutil.copytree(runs_source, sandbox_runs, symlinks=True)
    shutil.rmtree(fixture_dir / "scenarios", ignore_errors=True)
    run_count = sum(1 for meta in sandbox_runs.glob("*/*/meta.json"))
    return runs_source, run_count


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Analyse les arguments CLI de l'orchestrateur."""
    parser = argparse.ArgumentParser(
        description="Console isolée + probe Playwright/Firefox (skill console-ui-check)."
    )
    parser.add_argument(
        "--recipe",
        default=DEFAULT_RECIPE,
        help=f"recette à exécuter (défaut : {DEFAULT_RECIPE})",
    )
    parser.add_argument(
        "--widths",
        default=DEFAULT_WIDTHS,
        help=f"largeurs séparées par des virgules (défaut : {DEFAULT_WIDTHS})",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=DEFAULT_HEIGHT,
        help=f"hauteur du viewport (défaut : {DEFAULT_HEIGHT})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="dossier des captures (défaut : /tmp/console-ui-probe/<horodatage>/)",
    )
    parser.add_argument(
        "--device-scale-factor",
        type=float,
        default=1.0,
        help="ratio de pixels des captures/DPR (défaut : 1)",
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="ne pas reconstruire le frontend Console avant lancement",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="sortie JSON du probe (debug uniquement, hors contrat de preuve)",
    )
    parser.add_argument(
        "--real-config",
        action="store_true",
        help=(
            "utiliser les données réelles de la machine (lecture seule) : "
            "copie du settings.toml utilisateur et du dossier de runs réel "
            "(AI_STUDIO_RUNS_DIR ou ~/thering-runs) dans le bac à sable, "
            "scénarios du paquet — au lieu des fixtures déterministes ; "
            "requis pour provider-menu-live"
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI : exécute le probe dans une Console isolée."""
    args = _parse_args(argv)
    repo_root = _find_repo_root()
    out_dir = (
        args.out.resolve()
        if args.out is not None
        else DEFAULT_OUT_ROOT / datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    fixture_dir = Path(tempfile.mkdtemp(prefix="console-ui-check-fixtures-"))
    log_path = fixture_dir / "console-server.log"
    proc: subprocess.Popen[bytes] | None = None
    previous_handlers: dict[int, Any] = {}

    def _handle_signal(signum: int, _frame: Any) -> None:
        raise KeyboardInterrupt(f"signal {signum}")

    for sig in (signal.SIGINT, signal.SIGTERM):
        previous_handlers[sig] = signal.getsignal(sig)
        signal.signal(sig, _handle_signal)

    try:
        if not args.no_build:
            _build_frontend(repo_root)
        _generate_fixtures(fixture_dir)
        if args.real_config:
            runs_source, run_count = _apply_real_data(fixture_dir)
            print(
                "console-ui-check — données réelles (copie lecture seule) : "
                f"runs={runs_source} ({run_count} run(s)), "
                "settings=~/.config/ai-studio/settings.toml, "
                "scénarios=paquet",
                flush=True,
            )
        port = _free_port()
        with open(log_path, "wb") as log_file:
            proc = subprocess.Popen(
                [
                    "uv",
                    "run",
                    "ai-studio",
                    "thering",
                    "console",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=repo_root,
                env=_isolated_env(fixture_dir, real_data=args.real_config),
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            try:
                _wait_health(port, proc)
                command = [
                    "node",
                    str(PROBE_SCRIPT),
                    "--base-url",
                    f"http://127.0.0.1:{port}",
                    "--recipe",
                    args.recipe,
                    "--widths",
                    args.widths,
                    "--height",
                    str(args.height),
                    "--out",
                    str(out_dir),
                    "--device-scale-factor",
                    str(args.device_scale_factor),
                ]
                if args.json:
                    command.append("--json")
                result = subprocess.run(
                    command,
                    cwd=repo_root,
                    timeout=PROBE_TIMEOUT_S,
                    check=False,
                )
                return result.returncode
            finally:
                _stop_process(proc)
    except KeyboardInterrupt:
        print("Interrompu.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 — frontière CLI : erreur lisible
        print(f"ERREUR: {exc}", file=sys.stderr)
        tail = _read_tail(log_path)
        if tail:
            print("--- log Console ---", file=sys.stderr)
            print(tail, file=sys.stderr)
        return 1
    finally:
        _stop_process(proc)
        shutil.rmtree(fixture_dir, ignore_errors=True)
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
