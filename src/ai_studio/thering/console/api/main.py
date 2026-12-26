"""API de la console web du harness (PRD-021/T03, lecture seule).

FastAPI sert l'API et le build statique React. Les runs sont **lus** depuis leurs
artefacts (`meta.json`, `log.jsonl`, `forum.jsonl`, `report.json`) ; le flux SSE renvoie
l'événement et la **vue** dérivée par le modèle partagé (`ai_studio.thering.observability`).
Aucun contrôle des agents ni écriture dans les sandboxes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ai_studio import __version__
from ai_studio.core.env import assurer_env_example, charger_env
from ai_studio.core.providers import (
    ProviderConfigError,
    ProviderUnavailableError,
)
from ai_studio.thering.console.api.config import (
    default_inference,
    runs_dir,
    web_dist,
)
from ai_studio.thering.console.api.defaults_service import change_default_inference
from ai_studio.thering.console.api.inference import InferenceManager
from ai_studio.thering.console.api.providers_api import (
    list_provider_models,
    list_providers,
)
from ai_studio.thering.console.api.run_manager import RunBusy, RunManager, RunStartError
from ai_studio.thering.console.api.scenarios import list_scenarios, scenario_map
from ai_studio.thering.observability import (
    RunViewModel,
    agent_history,
    view_from_events,
)
from ai_studio.thering.scenarios import scenarios_dir
from ai_studio.thering.testfile import TestFileError, load_test_file

#: Gestionnaire d'inférence app-level (serveurs locaux keep-alive, PRD-025/TICKET-08).
_inference_manager = InferenceManager()


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Chargement env au démarrage ; arrêt des serveurs possédés à la fermeture."""
    charger_env()
    assurer_env_example()
    try:
        yield
    finally:
        _inference_manager.stop_all()


app = FastAPI(title="TheRing Console API", version=__version__, lifespan=_lifespan)
_manager = RunManager(inference=_inference_manager)


class RunRequest(BaseModel):
    """Demande de lancement d'un run borné."""

    test_id: str
    dry_run: bool = False
    wake_interval_s: float = 1.0
    timebox_s: float | None = None


class DefaultInferenceRequest(BaseModel):
    """Demande de changement du provider/modèle par défaut."""

    provider: str
    model: str
    thinking: bool | str | None = None
    confirm_close_preexisting: bool = False


_PALETTE = [
    "cyan",
    "magenta",
    "green",
    "yellow",
    "blue",
    "red",
    "#22d3ee",
    "#facc15",
    "#fb923c",
    "#a78bfa",
]


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return records


def _run_path(test_id: str, run_name: str) -> Path:
    """Chemin d'un run, confiné sous le dossier des runs (pas de traversée)."""
    root = runs_dir().resolve()
    path = (root / test_id / run_name).resolve()
    if not path.is_relative_to(root) or not path.exists():
        raise HTTPException(status_code=404, detail="run introuvable")
    return path


def _colorize(view: RunViewModel) -> None:
    for index, agent in enumerate(view.agents.values()):
        agent.color = _PALETTE[index % len(_PALETTE)]


def _view_for(path: Path) -> tuple[dict[str, Any], dict[str, Any], RunViewModel]:
    meta = _read_json(path / "meta.json")
    events = _read_jsonl(path / "log.jsonl")
    view = view_from_events(meta, events)
    _colorize(view)
    report = _read_json(path / "report.json")
    return meta, report, view


def _run_sort_key(run: dict[str, Any]) -> tuple[str, str]:
    """Clé de tri global : ``started_at`` puis nom de run (décroissant)."""
    started = run.get("started_at")
    started_key = started if isinstance(started, str) else ""
    return (started_key, str(run.get("run") or ""))


def _runs() -> list[dict[str, Any]]:
    """Liste des runs (dossiers sous le dossier racine), triés par date décroissante."""
    root = runs_dir()
    items: list[dict[str, Any]] = []
    if not root.exists():
        return items
    for test_dir in sorted(root.iterdir(), reverse=True):
        if not test_dir.is_dir():
            continue
        for run_dir in sorted(test_dir.iterdir(), reverse=True):
            if not run_dir.is_dir():
                continue
            meta = _read_json(run_dir / "meta.json")
            # Ne garder que les runs du **harness** : les anciens PoC (`stage1`,
            # `T1`, `autonomous-A`) n'ont pas de `test_id` (ils ont `test`/`stage`).
            if not meta.get("test_id"):
                continue
            report = _read_json(run_dir / "report.json")
            verif = report.get("verification") or {}
            life = report.get("lifecycle") or {}
            inference = meta.get("inference")
            items.append(
                {
                    "test_id": test_dir.name,
                    "test_name": meta.get("name"),
                    "run": run_dir.name,
                    "started_at": meta.get("started_at"),
                    "test_file_sha256": meta.get("test_file_sha256"),
                    "dry_run": meta.get("dry_run"),
                    "provider": meta.get("provider"),
                    "model": meta.get("model"),
                    "inference": inference if isinstance(inference, dict) else None,
                    "verdict": verif.get("verdict"),
                    "run_status": verif.get("run_status"),
                    "stopped_reason": life.get("stopped_reason"),
                    "agents": meta.get("agents", []),
                    "report": bool(report),
                    "interrupted": bool(report.get("interrupted")),
                }
            )
    items.sort(key=_run_sort_key, reverse=True)
    return items


@app.get("/api/health")
def health() -> dict[str, Any]:
    """État de l'API et du build frontend."""
    return {
        "status": "ok",
        "runs_dir": str(runs_dir()),
        "scenarios_dir": str(scenarios_dir()),
        "web_built": web_dist().exists(),
    }


@app.get("/api/scenarios")
def scenarios() -> list[dict[str, Any]]:
    """Scénarios disponibles (allowlist, résumé)."""
    return list_scenarios()


@app.get("/api/scenarios/{test_id}")
def scenario_detail(test_id: str) -> dict[str, Any]:
    """Fiche complète d'un scénario (objectif, agents, outils, limites, script, bornes)."""
    path = scenario_map().get(test_id)
    if path is None:
        raise HTTPException(status_code=404, detail="scénario inconnu")
    try:
        test_file = load_test_file(path)
    except TestFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = asdict(test_file)
    payload["test_file_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return payload


@app.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    """Runs disponibles (artefacts sur disque)."""
    return _runs()


@app.get("/api/runs/{test_id}/{run_name}")
def run_detail(test_id: str, run_name: str) -> dict[str, Any]:
    """Détail d'un run : meta, rapport, vue, forum, événements."""
    path = _run_path(test_id, run_name)
    meta, report, view = _view_for(path)
    return {
        "meta": meta,
        "report": report,
        "view": view.snapshot(),
        "forum": _read_jsonl(path / "forum.jsonl"),
        "events": _read_jsonl(path / "log.jsonl"),
    }


@app.get("/api/runs/{test_id}/{run_name}/view")
def run_view(test_id: str, run_name: str) -> dict[str, Any]:
    """Vue finale d'un run (modèle partagé)."""
    path = _run_path(test_id, run_name)
    _meta, _report, view = _view_for(path)
    return view.snapshot()


@app.get("/api/runs/{test_id}/{run_name}/forum")
def run_forum(test_id: str, run_name: str) -> list[dict[str, Any]]:
    """Messages du forum d'un run."""
    return _read_jsonl(_run_path(test_id, run_name) / "forum.jsonl")


@app.get("/api/runs/{test_id}/{run_name}/agents/{handle}/history")
def run_agent_history(test_id: str, run_name: str, handle: str) -> dict[str, Any]:
    """Historique exhaustif d'un agent (briefs, CoT, outils, réponses, erreurs)."""
    path = _run_path(test_id, run_name)
    meta = _read_json(path / "meta.json")
    events = _read_jsonl(path / "log.jsonl")
    known: set[str] = set()
    raw_agents = meta.get("agents")
    if isinstance(raw_agents, list):
        known.update(str(item) for item in raw_agents if isinstance(item, str))
    known.update(
        str(record["agent"])
        for record in events
        if isinstance(record.get("agent"), str)
    )
    if handle not in known:
        raise HTTPException(status_code=404, detail="agent introuvable")
    return agent_history(events, handle)


@app.get("/api/runs/{test_id}/{run_name}/events")
async def run_events(
    request: Request, test_id: str, run_name: str
) -> StreamingResponse:
    """SSE : événements + vues dérivées (replay ou tail live jusqu'au rapport)."""
    path = _run_path(test_id, run_name)
    meta = _read_json(path / "meta.json")
    view = view_from_events(meta, [])
    _colorize(view)

    async def generate() -> Any:
        seen = 0
        while True:
            if await request.is_disconnected():
                break
            records = _read_jsonl(path / "log.jsonl")
            for record in records[seen:]:
                handle = record.get("agent")
                if isinstance(handle, str) and handle not in view.agents:
                    view.register(handle)
                    _colorize(view)
                view.on_event(str(record.get("event", "")), record)
                payload = {
                    "event": record,
                    "view": view.snapshot(),
                    # Le forum est un canal partagé : on l'envoie avec chaque
                    # événement pour que les onglets Forum/Scène se mettent à jour
                    # en live (T08).
                    "forum": _read_jsonl(path / "forum.jsonl"),
                }
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            seen = len(records)
            if (path / "report.json").exists() and seen >= len(records):
                yield "event: done\ndata: {}\n\n"
                break
            await asyncio.sleep(0.2)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/active")
def active_run() -> dict[str, Any] | None:
    """Run actif (pilotage), ou ``None``."""
    return _manager.active_info()


@app.get("/api/launch")
def launch_status() -> dict[str, Any] | None:
    """Progression du démarrage en cours (phase, message, provider, ``elapsed_s``)."""
    return _manager.launch_info()


@app.get("/api/defaults")
def defaults() -> dict[str, Any]:
    """Provider et modèle par défaut (``settings.toml``) affichés dans le header."""
    return default_inference()


@app.post("/api/defaults")
def set_defaults(request: DefaultInferenceRequest) -> dict[str, Any]:
    """Valide et persiste le provider/modèle par défaut dans ``settings.toml``."""
    if _manager.active_info() is not None or _manager.launch_info() is not None:
        raise HTTPException(
            status_code=409,
            detail="run en cours — paramètres de l'application verrouillés",
        )
    try:
        result = change_default_inference(
            request.provider,
            request.model,
            thinking=request.thinking,
            thinking_provided="thinking" in request.model_fields_set,
            confirm_close_preexisting=request.confirm_close_preexisting,
            inference=_inference_manager,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ProviderConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if result.get("requires_confirmation"):
        return result
    return default_inference()


@app.get("/api/providers")
def providers_catalog() -> dict[str, Any]:
    """Providers déclarés (métadonnées sûres, sans secret)."""
    return list_providers()


@app.get("/api/providers/{provider_id}/models")
def provider_models(provider_id: str) -> dict[str, Any]:
    """Modèles éligibles agents d'un provider avec capacités synthétiques."""
    try:
        return list_provider_models(provider_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc


@app.post("/api/runs")
def start_run(request: RunRequest) -> dict[str, Any]:
    """Lance un run borné via le CLI (allowlist, un seul run à la fois)."""
    try:
        return _manager.start(
            request.test_id,
            dry_run=request.dry_run,
            wake_interval_s=request.wake_interval_s,
            timebox_s=request.timebox_s,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TestFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RunBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RunStartError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/runs/{test_id}/{run_name}/stop")
def stop_run(test_id: str, run_name: str) -> dict[str, bool]:
    """Arrêt coopératif d'un run (kill switch, puis terminaison si nécessaire)."""
    try:
        _manager.stop(test_id, run_name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"stopped": True}


# --- frontend statique (mode local) -------------------------------------------------

_dist = web_dist()
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        candidate = _dist / path
        if path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")

else:

    @app.get("/")
    def no_build() -> HTMLResponse:
        return HTMLResponse(
            "<h1>Console non construite</h1>"
            "<p>Lance <code>cd src/ai_studio/thering/console/web && "
            "npm ci && npm run build</code>, "
            "puis redémarre l'API.</p>",
            status_code=503,
        )
