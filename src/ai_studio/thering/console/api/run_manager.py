"""Gestion des runs lancés depuis la console (PRD-021/T04).

L'API ne réimplémente pas le harness : elle lance le **CLI** en sous-processus
(point d'entrée unique), attend le dossier de run créé, et l'arrête via le fichier
`STOP` (kill switch). Un seul run à la fois (machine partagée).
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from ai_studio.core.providers import ProviderConfigError, ProviderUnavailableError
from ai_studio.core.server_lifecycle import DEFAULT_READY_TIMEOUT
from ai_studio.thering.console.api.config import runs_dir
from ai_studio.thering.console.api.scenarios import resolve_scenario
from ai_studio.thering.testfile import load_test_file

#: Attente maximale du dossier de run : la disponibilité des providers (ex.
#: lancement automatique du serveur polystrata) peut prendre jusqu'à
#: ``DEFAULT_READY_TIMEOUT`` secondes avant que le CLI ne crée le dossier.
_START_WAIT_S = DEFAULT_READY_TIMEOUT + 15.0

#: Préfixe des lignes de progression émises par le CLI sur stderr.
_PROGRESS_PREFIX = "[progress] "


class RunBusy(Exception):
    """Un run est déjà en cours."""


class RunStartError(Exception):
    """Échec du démarrage du run (CLI en erreur ou aucun dossier créé à temps)."""


class RunManager:
    """Lance/arrête des runs bornés via le CLI, un seul à la fois."""

    def __init__(self, inference: Any | None = None) -> None:
        self._lock = threading.Lock()
        self._active: dict[str, Any] | None = None
        #: Gestionnaire d'inférence app-level (optionnel : sans lui, pas de
        #: pré-démarrage/bascule des serveurs locaux — tests/outillage).
        self._inference = inference
        # État du démarrage en cours (lu par ``GET /api/launch`` pendant que le POST
        # /api/runs attend la création du dossier de run).
        self._launch_lock = threading.Lock()
        self._launch: dict[str, Any] | None = None

    def launch_info(self) -> dict[str, Any] | None:
        """État du démarrage en cours (phase, message, provider, elapsed_s) ou None."""
        with self._launch_lock:
            if self._launch is None:
                return None
            info = dict(self._launch)
        started = info.pop("_started_monotonic", time.monotonic())
        info["elapsed_s"] = round(max(time.monotonic() - started, 0.0), 1)
        return info

    def _set_launch(self, **fields: Any) -> None:
        with self._launch_lock:
            if self._launch is not None:
                self._launch.update(fields)

    def _read_stderr(
        self,
        stream: Any,
        lines: list[str],
        lines_lock: threading.Lock,
    ) -> None:
        """Lit stderr du CLI : met à jour la progression, collecte les erreurs."""
        if stream is None:
            return
        try:
            for raw in stream:
                line = raw.rstrip("\n")
                if line.startswith(_PROGRESS_PREFIX):
                    try:
                        payload = json.loads(line[len(_PROGRESS_PREFIX) :])
                    except (json.JSONDecodeError, ValueError):
                        continue
                    if isinstance(payload, dict):
                        self._set_launch(
                            phase=str(payload.get("phase", "starting")),
                            message=str(payload.get("message", "")),
                            provider=payload.get("provider"),
                        )
                    continue
                if line.strip():
                    with lines_lock:
                        lines.append(line.strip())
        except (OSError, ValueError):
            return

    def _scenario_path(self, test_id: str) -> Path:
        """Chemin du scénario (allowlist partagée, dossier des scénarios)."""
        return resolve_scenario(test_id)

    def _active_process(self) -> subprocess.Popen[str] | None:
        if self._active is None:
            return None
        process = self._active.get("process")
        if isinstance(process, subprocess.Popen) and process.poll() is None:
            return process
        self._active = None
        return None

    def active_info(self) -> dict[str, Any] | None:
        """Run actif (sans le processus) ou ``None``."""
        with self._lock:
            active = self._active
            if active is None or self._active_process() is None:
                return None
            return {
                "test_id": active["test_id"],
                "run": active["run"],
                "pid": active["process"].pid,
            }

    def _wait_new_run(
        self, test_id: str, existing: set[str], process: subprocess.Popen[str]
    ) -> str | None:
        test_dir = runs_dir() / test_id
        deadline = time.monotonic() + _START_WAIT_S
        while time.monotonic() < deadline:
            if test_dir.exists():
                candidates = {
                    path.name for path in test_dir.iterdir() if path.is_dir()
                } - existing
                if candidates:
                    return max(candidates)
            if process.poll() is not None:
                return None
            time.sleep(0.05)
        return None

    def start(
        self,
        test_id: str,
        *,
        dry_run: bool = False,
        wake_interval_s: float = 1.0,
        timebox_s: float | None = None,
    ) -> dict[str, Any]:
        """Lance un run borné (sous-processus CLI) ; retourne son dossier.

        Raises:
            FileNotFoundError: scénario inconnu (allowlist).
            TestFileError: scénario invalide.
            RunBusy: un run est déjà en cours.
            RunStartError: le CLI a échoué avant de créer le dossier de run
                (message de la dernière ligne de stderr), ou le dossier n'est pas
                apparu dans le délai d'attente.
        """
        if wake_interval_s <= 0:
            raise ValueError("wake_interval_s doit être > 0")
        if timebox_s is not None and timebox_s <= 0:
            raise ValueError("timebox_s doit être > 0")
        with self._lock:
            if self._active_process() is not None:
                raise RunBusy("un run est déjà en cours")
        with self._launch_lock:
            if self._launch is not None:
                raise RunBusy("un run est déjà en cours")
            self._launch = {
                "test_id": test_id,
                "phase": "starting",
                "message": "Lancement du run…",
                "provider": None,
                "run": None,
                "_started_monotonic": time.monotonic(),
            }
        try:
            path = self._scenario_path(test_id)
            test_file = load_test_file(path)
            self._set_launch(test_id=test_file.test_id)
            test_dir = runs_dir() / test_id
            existing = (
                {p.name for p in test_dir.iterdir() if p.is_dir()}
                if test_dir.exists()
                else set()
            )
            provider_ready_s: float | None = None
            if not dry_run and self._inference is not None:
                # PRD-025/TICKET-08 : serveur local démarré/basculé par l'app
                # (keep-alive), latence mesurée et exclue du décompte du run.
                try:
                    provider_ready_s = self._inference.prepare_test_file(
                        path,
                        on_phase=lambda phase, message, provider: self._set_launch(
                            phase=phase, message=message, provider=provider
                        ),
                    )
                except (ProviderConfigError, ProviderUnavailableError) as exc:
                    raise RunStartError(f"échec du lancement du run : {exc}") from exc
            command = [
                sys.executable,
                "-m",
                "ai_studio.thering.cli",
                "--test",
                str(path),
                "--no-dashboard",
                "--json",
                "--runs-dir",
                str(runs_dir()),
                "--wake-interval",
                str(wake_interval_s),
            ]
            if dry_run:
                command.append("--dry-run")
            if timebox_s is not None:
                command.extend(["--timebox", str(timebox_s)])
            if provider_ready_s is not None:
                command.extend(["--provider-ready-s", str(provider_ready_s)])
            process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            stderr_lines: list[str] = []
            stderr_lock = threading.Lock()
            reader = threading.Thread(
                target=self._read_stderr,
                args=(process.stderr, stderr_lines, stderr_lock),
                daemon=True,
            )
            reader.start()
            run_name = self._wait_new_run(test_id, existing, process)
            if run_name is None:
                # PRD-025 : le CLI échoue AVANT de créer le dossier de run
                # (validation, disponibilité/démarrage du provider, inventaire
                # des modèles) — l'erreur doit remonter à l'UI, jamais muette.
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                    reader.join(timeout=1.0)
                    raise RunStartError(
                        "délai d'attente du dossier de run dépassé "
                        f"({int(_START_WAIT_S)} s) — démarrage du provider "
                        "trop long ou bloqué ?"
                    )
                reader.join(timeout=2.0)
                with stderr_lock:
                    collected = list(stderr_lines)
                detail = collected[-1] if collected else ""
                if not detail:
                    detail = (
                        "le CLI a quitté avec le code "
                        f"{process.returncode} sans message"
                    )
                raise RunStartError(f"échec du lancement du run : {detail}")
            self._set_launch(phase="run_created", message="Run démarré", run=run_name)
            with self._lock:
                self._active = {
                    "test_id": test_file.test_id,
                    "run": run_name,
                    "process": process,
                }
            return {
                "test_id": test_file.test_id,
                "run": run_name,
                "pid": process.pid,
            }
        finally:
            with self._launch_lock:
                self._launch = None

    def stop(self, test_id: str, run_name: str) -> None:
        """Arrêt coopératif : poser le kill switch, puis terminer si nécessaire."""
        run_path = (runs_dir() / test_id / run_name).resolve()
        root = runs_dir().resolve()
        if not run_path.is_relative_to(root) or not run_path.exists():
            raise FileNotFoundError(f"run inconnu : {test_id}/{run_name}")
        with self._lock:
            active = self._active
        # Run déjà terminé (rapport écrit, y compris rapport minimal d'interruption) :
        # rien à arrêter et pas de marqueur STOP dans l'artefact (PRD-021/T27).
        if (run_path / "report.json").exists():
            if (
                active is not None
                and active["run"] == run_name
                and active["test_id"] == test_id
            ):
                with self._lock:
                    self._active = None
            return
        (run_path / "STOP").write_text("stop", encoding="utf-8")
        if (
            active is not None
            and active["run"] == run_name
            and active["test_id"] == test_id
        ):
            process = active["process"]
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            with self._lock:
                self._active = None
