"""Configuration de la console web (PRD-021/T03)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ai_studio.core.env import charger_env
from ai_studio.core.providers import (
    PROVIDERS_SETTINGS_PATH,
    CachedThinkingResolver,
    ProviderConfigError,
    ProviderSpec,
    ThinkingSpec,
    load_providers_config,
    probe_loaded_model,
    probe_ready,
    probe_thinking,
    resolve_thinking_application,
    thinking_to_dict,
)
from ai_studio.core.server_lifecycle import health_url
from ai_studio.core.settings import runs_dir as _settings_runs_dir


def runs_dir() -> Path:
    """Dossier racine des runs (``AI_STUDIO_RUNS_DIR`` sinon ``~/thering-runs``)."""
    return _settings_runs_dir()


def web_dist() -> Path:
    """Build du frontend React (servi par FastAPI en mode local)."""
    return Path(__file__).resolve().parents[1] / "web" / "dist"


_THINKING_RESOLVER = CachedThinkingResolver(ttl=60.0, max_entries=128)


def invalidate_thinking_cache() -> None:
    """Vide le cache console des descripteurs thinking."""
    _THINKING_RESOLVER.clear()


def _settings_stamp(path: Path) -> tuple[str, int, int]:
    """Identité du fichier settings pour la clé de cache (chemin, mtime, taille)."""
    try:
        stat = path.stat()
    except OSError:
        return (str(path), 0, 0)
    return (str(path), stat.st_mtime_ns, stat.st_size)


def _provider_token(spec: ProviderSpec) -> str | None:
    """Jeton du provider lu depuis l'environnement (``.env`` chargé si besoin)."""
    if not spec.api_key_env:
        return None
    token = os.environ.get(spec.api_key_env) or None
    if token is None:
        charger_env()
        token = os.environ.get(spec.api_key_env) or None
    return (token or "").strip() or None


def _thinking_timeout(spec: ProviderSpec) -> float:
    """Timeout court de sonde adapté au kind du provider."""
    if spec.kind == "ollama-native":
        return 0.6
    if spec.kind == "opencode":
        return 1.5
    return 0.8


def console_thinking_descriptor(
    spec: ProviderSpec,
    model: str,
    *,
    token: str | None = None,
    probe: Any = None,
    settings_path: Path | None = None,
) -> ThinkingSpec:
    """Descripteur thinking d'un modèle via le résolveur/cache partagé console.

    Sonde live best-effort (Ollama `/api/show`, OpenCode catalogue, Polystrata
    `/props`) puis fallback déclaratif. Ne lève jamais pour une sonde en échec.
    """
    path = PROVIDERS_SETTINGS_PATH if settings_path is None else settings_path
    resolved_token = _provider_token(spec) if token is None else token
    probe_fn = probe_thinking if probe is None else probe
    return _THINKING_RESOLVER.descriptor(
        spec,
        model.strip(),
        token=resolved_token,
        allow_probe=True,
        probe=probe_fn,
        timeout=_thinking_timeout(spec),
        extra=_settings_stamp(path),
    )


def _thinking_for_default(
    spec: ProviderSpec, requested: str | None, *, model: str | None
) -> ThinkingSpec:
    """Descripteur thinking du modèle par défaut (modèle résolu prioritaire)."""
    resolved = (model or "").strip()
    if resolved and resolved != spec.provider_id:
        probe_model = resolved
    else:
        probe_model = (spec.default_model or requested or resolved or "").strip()
    return console_thinking_descriptor(
        spec,
        probe_model,
        token=_provider_token(spec),
        probe=probe_thinking,
        settings_path=PROVIDERS_SETTINGS_PATH,
    )


def default_inference() -> dict[str, Any]:
    """Provider et modèle par défaut, lus dans les settings utilisateur (XDG).

    Le modèle affiché est le ``default_model`` du provider ; pour un serveur local
    ``managed``, le modèle réellement chargé (``GET /v1/models``, timeout court
    best-effort) prime. Sans ``default_model`` et serveur éteint, le dernier modèle
    observé dans les runs est proposé, sinon ``None`` (modèle chargé inconnu). En
    cas de settings invalide, renvoie ``default_provider`` ``None`` + ``error``
    (jamais d'exception).

    Returns:
        Dict ``{default_provider, default_model, requested_model, lifecycle[, error]}``.
    """
    try:
        catalog = load_providers_config(PROVIDERS_SETTINGS_PATH)
    except ProviderConfigError as exc:
        return {
            "default_provider": None,
            "default_model": None,
            "model_source": None,
            "requested_model": None,
            "lifecycle": None,
            "server_state": None,
            "error": str(exc),
            "thinking": None,
            "default_thinking": None,
            "effective_thinking": None,
        }
    spec = catalog.default_provider
    requested = (spec.default_model or "").strip() or None
    model: str | None = requested
    source: str | None = "config" if requested else None
    loaded: str | None = None
    if spec.lifecycle == "managed":
        loaded = probe_loaded_model(spec.models_url, timeout=0.5)
        if loaded:
            model = loaded
            source = "probe"
        elif requested is None:
            last = _last_observed_model(spec.provider_id)
            if last:
                model = last
                source = "last_run"
    server_state: str | None = None
    if spec.lifecycle != "remote":
        probe_url = spec.probe_url or health_url(spec.chat_url)
        ready = loaded is not None or probe_ready(probe_url, timeout=0.5)
        server_state = "ready" if ready else "stopped"
    thinking_spec = _thinking_for_default(spec, requested, model=model)
    configured_thinking = (
        spec.default_thinking if spec.default_thinking in thinking_spec.values else None
    )
    decision = resolve_thinking_application(
        thinking_spec,
        default_thinking=configured_thinking,
        is_default_model=True,
    )
    return {
        "default_provider": spec.provider_id,
        "default_model": model,
        "model_source": source,
        "requested_model": requested,
        "lifecycle": spec.lifecycle,
        "server_state": server_state,
        "thinking": thinking_to_dict(thinking_spec),
        "default_thinking": configured_thinking,
        "effective_thinking": decision.applied,
    }


def _last_observed_model(provider_id: str, *, limit: int = 200) -> str | None:
    """Dernier modèle réel observé pour un provider dans les runs persistés.

    Parcourt les dossiers de runs les plus récents (``runs_dir()``, noms horodatés
    triés à rebours) et lit ``meta.json`` : ``inference.agents.*.model`` ou
    ``model`` quand le provider correspond et que la valeur n'est pas l'alias
    (identique à l'identifiant du provider). Best-effort : ``None`` si absent.
    """
    root = runs_dir()
    if not root.is_dir():
        return None
    metas: list[Path] = []
    try:
        for test_dir in root.iterdir():
            if not test_dir.is_dir():
                continue
            for run_dir in test_dir.iterdir():
                meta = run_dir / "meta.json"
                if meta.is_file():
                    metas.append(meta)
    except OSError:
        return None
    metas.sort(key=lambda path: path.parent.name, reverse=True)
    for meta_path in metas[:limit]:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict):
            continue
        agents = (meta.get("inference") or {}).get("agents") or {}
        for info in agents.values() if isinstance(agents, dict) else []:
            if not isinstance(info, dict):
                continue
            if info.get("provider") != provider_id:
                continue
            model = info.get("model")
            if isinstance(model, str) and model.strip() and model != provider_id:
                return model.strip()
        if meta.get("provider") == provider_id:
            model = meta.get("model")
            if isinstance(model, str) and model.strip() and model != provider_id:
                return model.strip()
    return None
