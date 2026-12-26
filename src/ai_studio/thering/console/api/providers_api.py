"""Catalogue providers/modèles pour la console (PRD-026/TICKET-01, PRD-032/T04).

Lecture seule : expose les providers déclarés dans ``settings.toml`` et, pour un
provider donné, les modèles éligibles agents avec leurs capacités synthétiques.
L'inventaire et la description des modèles viennent de la fabrique de providers
(adaptateurs ``kind``) — aucune logique d'inventaire n'est dupliquée ici.
Aucune valeur de clé n'est jamais renvoyée (seulement un booléen de présence).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ai_studio.core.env import charger_env
from ai_studio.core.providers import (
    PROVIDERS_SETTINGS_PATH,
    CapabilitiesSpec,
    ProviderCatalog,
    ProviderConfigError,
    ProviderFactory,
    ProviderSpec,
    ProviderUnavailableError,
    list_upstream_models,
    load_providers_config,
    probe_thinking,
    thinking_to_dict,
    update_default_inference,
)
from ai_studio.core.providers_http import request_json
from ai_studio.thering.console.api.config import console_thinking_descriptor


def _get_env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    if env is not None:
        return env
    charger_env()
    return os.environ


def _key_present(spec: ProviderSpec, env: Mapping[str, str]) -> bool:
    if not spec.api_key_env:
        return True
    return bool(str(env.get(spec.api_key_env, "")).strip())


def _key_required(spec: ProviderSpec) -> bool:
    return bool(spec.lifecycle == "remote" and spec.api_key_env)


def _caps_payload(caps: CapabilitiesSpec) -> dict[str, bool]:
    """Sérialise les capacités (forme API historique ``reasoning_*`` dérivée)."""
    thinking = caps.thinking
    reasoning = bool(thinking.supported) if thinking is not None else False
    reasoning_effort = bool(
        thinking is not None
        and thinking.supported
        and bool(thinking.values)
        and thinking.request_param in ("reasoning_effort", "thinking")
    )
    return {
        "streaming": caps.streaming,
        "tools": caps.tools,
        "usage": caps.usage,
        "seed": caps.seed,
        "temperature": caps.temperature,
        "reasoning_effort": reasoning_effort,
        "reasoning": reasoning,
    }


def list_providers(
    *,
    catalog: ProviderCatalog | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Liste les providers déclarés (métadonnées sûres, sans secret)."""
    try:
        current = catalog or load_providers_config(PROVIDERS_SETTINGS_PATH)
    except ProviderConfigError as exc:
        return {
            "providers": [],
            "default_provider": None,
            "error": str(exc),
        }
    environ = _get_env(env)
    items: list[dict[str, Any]] = []
    for provider_id in sorted(current.providers):
        spec = current.providers[provider_id]
        items.append(
            {
                "id": provider_id,
                "is_default": provider_id == current.default,
                "lifecycle": spec.lifecycle,
                "local": True if spec.local is None else spec.local,
                "key_present": _key_present(spec, environ),
                "requires_key": _key_required(spec),
                "default_model": spec.default_model,
            }
        )
    return {
        "providers": items,
        "default_provider": current.default,
        "error": None,
    }


def _fetch_json(url: str, token: str | None = None) -> dict[str, Any] | None:
    """GET JSON best-effort (UA client + Bearer optionnel), sans exposer le jeton."""
    return request_json(url, token=token, timeout=2.5)


def _fetch_adapter(
    url: str, *, token: str | None = None, **kwargs: Any
) -> dict[str, Any] | None:
    """Adapte ``_fetch_json(url, token)`` à la signature des adaptateurs."""
    return _fetch_json(url, token)


def _build_factory(
    catalog: ProviderCatalog,
    *,
    environ: Mapping[str, str],
    fetch: Callable[[str, str | None], dict[str, Any] | None] | None,
    upstream_list: Callable[[str], list[dict[str, Any]]] | None,
) -> ProviderFactory:
    if fetch is None:
        fetch_adapter: Callable[..., dict[str, Any] | None] = _fetch_adapter
    else:

        def fetch_adapter(
            url: str, *, token: str | None = None, **kwargs: Any
        ) -> dict[str, Any] | None:
            return fetch(url, token)

    return ProviderFactory(
        catalog,
        default_model="",  # chaque provider déclare son propre default_model
        require_api_keys=False,
        env=environ,
        fetch_json=fetch_adapter,
        upstream_list=(
            list_upstream_models if upstream_list is None else upstream_list
        ),
        thinking_probe=lambda spec, model, token: probe_thinking(spec, model, token),
    )


def list_provider_models(
    provider_id: str,
    *,
    catalog: ProviderCatalog | None = None,
    env: Mapping[str, str] | None = None,
    fetch: Callable[[str, str | None], dict[str, Any] | None] | None = None,
    upstream_list: Callable[[str], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Modèles éligibles agents d'un provider, avec capacités synthétiques.

    Consomme l'interface normalisée de la fabrique (``inventory_models``) ;
    la forme du payload JSON reste inchangée pour le frontend.

    Raises:
        KeyError: provider inconnu (quand le catalogue est valide).
    """
    try:
        current = catalog or load_providers_config(PROVIDERS_SETTINGS_PATH)
    except ProviderConfigError as exc:
        return {
            "provider": provider_id,
            "models": [],
            "error": str(exc),
            "error_kind": "config",
        }
    if provider_id not in current.providers:
        raise KeyError(f"provider inconnu : {provider_id}")
    spec = current.providers[provider_id]
    environ = _get_env(env)
    if _key_required(spec) and not _key_present(spec, environ):
        return {
            "provider": provider_id,
            "models": [],
            "error": (
                f"clé API absente pour le provider {provider_id!r} "
                f"(variable {spec.api_key_env})"
            ),
            "error_kind": "key_missing",
        }
    token = str(environ.get(spec.api_key_env, "")).strip() if spec.api_key_env else None
    factory = _build_factory(
        current, environ=environ, fetch=fetch, upstream_list=upstream_list
    )
    try:
        result = factory.inventory_models(provider_id)
    except ProviderConfigError as exc:
        return {
            "provider": provider_id,
            "models": [],
            "error": str(exc),
            "error_kind": "config",
        }
    if result.error is not None:
        return {
            "provider": provider_id,
            "models": [],
            "error": result.error.message,
            "error_kind": result.error.kind,
        }
    models: list[dict[str, Any]] = []
    for descriptor in result.models:
        if not descriptor.eligible_agent:
            continue
        caps = descriptor.capabilities
        thinking = descriptor.thinking
        if spec.kind == "ollama-native" and thinking is not None and thinking.supported:
            probed = console_thinking_descriptor(
                spec,
                descriptor.id,
                token=token or None,
                probe=probe_thinking,
                settings_path=PROVIDERS_SETTINGS_PATH,
            )
            if probed.supported:
                thinking = probed
        models.append(
            {
                "id": descriptor.id,
                "name": descriptor.name or descriptor.id,
                "local": descriptor.local,
                "capabilities": _caps_payload(caps),
                "thinking": thinking_to_dict(thinking),
            }
        )
    return {"provider": provider_id, "models": models, "error": None}


def validate_default_selection(
    provider_id: str,
    model_id: str,
    *,
    catalog: ProviderCatalog | None = None,
    env: Mapping[str, str] | None = None,
    fetch: Callable[[str, str | None], dict[str, Any] | None] | None = None,
    upstream_list: Callable[[str], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Valide un couple provider/modèle par défaut (provider déclaré, clé, inventaire,
    éligibilité agent).

    Raises:
        KeyError: provider inconnu.
        ProviderConfigError: sélection invalide (modèle absent/non éligible, clé
            absente, configuration invalide).
        ProviderUnavailableError: provider hors ligne / inventaire illisible.
    """
    provider_id = provider_id.strip()
    model_id = model_id.strip()
    if not provider_id or not model_id:
        raise ProviderConfigError("provider et modèle par défaut requis")
    try:
        current = catalog or load_providers_config(PROVIDERS_SETTINGS_PATH)
    except ProviderConfigError as exc:
        raise ProviderConfigError(str(exc)) from exc
    if provider_id not in current.providers:
        raise KeyError(f"provider inconnu : {provider_id}")
    spec = current.providers[provider_id]
    payload = list_provider_models(
        provider_id,
        catalog=current,
        env=env,
        fetch=fetch,
        upstream_list=upstream_list,
    )
    error = payload.get("error")
    if error:
        if payload.get("error_kind") in ("unavailable", "format"):
            raise ProviderUnavailableError(str(error))
        raise ProviderConfigError(str(error))
    model_entries = payload.get("models", [])
    ids = [str(item["id"]) for item in model_entries]
    if model_id not in ids:
        preview = ", ".join(ids) or "aucun"
        raise ProviderConfigError(
            f"modèle {model_id!r} absent ou non éligible agent pour le provider "
            f"{provider_id!r} (disponibles : {preview})"
        )
    thinking = next(
        (item.get("thinking") for item in model_entries if item.get("id") == model_id),
        None,
    )
    # Sondes directes pour Ollama local et Polystrata (/props) ; les autres
    # providers (OpenCode) tirent déjà leur descripteur du catalogue interrogé.
    if spec.kind in ("ollama-native", "polystrata") or (spec.capacity_url is not None):
        environ = _get_env(env)
        token = (
            str(environ.get(spec.api_key_env, "")).strip() or None
            if spec.api_key_env
            else None
        )
        descriptor = console_thinking_descriptor(
            spec,
            model_id,
            token=token,
            probe=probe_thinking,
            settings_path=PROVIDERS_SETTINGS_PATH,
        )
        thinking = thinking_to_dict(descriptor)
    return {
        "provider": provider_id,
        "model": model_id,
        "spec": spec,
        "thinking": thinking,
    }


def persist_default_inference(
    provider_id: str,
    model_id: str,
    *,
    path: Path | None = None,
    default_thinking: str | None = None,
    update_thinking: bool = False,
) -> None:
    """Écrit le provider/modèle par défaut sans revalider (déjà validé)."""
    update_default_inference(
        provider_id.strip(),
        model_id.strip(),
        path=PROVIDERS_SETTINGS_PATH if path is None else path,
        default_thinking=default_thinking,
        update_thinking=update_thinking,
    )


def apply_default_inference(
    provider_id: str,
    model_id: str,
    *,
    path: Path | None = None,
    catalog: ProviderCatalog | None = None,
    env: Mapping[str, str] | None = None,
    fetch: Callable[[str, str | None], dict[str, Any] | None] | None = None,
    upstream_list: Callable[[str], list[dict[str, Any]]] | None = None,
    default_thinking: str | None = None,
    update_thinking: bool = False,
) -> None:
    """Valide et persiste le provider/modèle par défaut dans ``settings.toml``."""
    validate_default_selection(
        provider_id,
        model_id,
        catalog=catalog,
        env=env,
        fetch=fetch,
        upstream_list=upstream_list,
    )
    persist_default_inference(
        provider_id,
        model_id,
        path=path,
        default_thinking=default_thinking,
        update_thinking=update_thinking,
    )


__all__ = [
    "PROVIDERS_SETTINGS_PATH",
]
