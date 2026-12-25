"""Contrat d'adaptateur provider, registre et adaptateurs par famille d'API.

Un **adaptateur** porte toutes les différences structurelles d'une famille d'API
(transport/streaming, descripteur thinking, inventaire/description des modèles,
sondes, disponibilité). La fabrique (``core.providers``) orchestre résolution,
clés, capacités, dégradations, concurrence et cycle de vie, et délègue le reste à
l'adaptateur sélectionné par ``ProviderSpec.kind`` (registre interne en allowlist,
aucun import dynamique).
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from typing import Any, ClassVar

from ai_studio.core import ollama_native
from ai_studio.core.client import (
    PhaseStats,
    StreamEvent,
    current_model_id,
    send_events,
)
from ai_studio.core.contracts import USER_AGENT, ChatError, ChatMessage, ChatSession
from ai_studio.core.images import ImageFailure, ImageRef, detect_images
from ai_studio.core.ollama_native import native_chat_url
from ai_studio.core.providers_config import (
    ADAPTER_KINDS,
    OPENCODE_CONSOLE_MODELS_URL,
    CapabilitiesSpec,
    ProviderConfigError,
    ProviderSpec,
    ProviderUnavailableError,
    ThinkingSpec,
    resolve_capabilities,
    resolve_local,
)
from ai_studio.core.providers_http import request_json
from ai_studio.core.providers_thinking import (
    _thinking_from_ollama_show,
    _thinking_from_polystrata_props,
    thinking_from_opencode_entry,
)
from ai_studio.core.providers_upstream import switch_polystrata_model
from ai_studio.core.server_lifecycle import ServerSettings, health_url
from ai_studio.core.settings import get_settings_defaults


@dataclass(frozen=True)
class InventoryError:
    """Erreur structurée d'inventaire (kind stable + message lisible)."""

    kind: str
    message: str


@dataclass(frozen=True)
class ModelDescriptor:
    """Modèle normalisé exposé par la fabrique (console, chatbot, harness).

    Attributes:
        id: Identifiant exact du modèle.
        name: Nom lisible (identifiant par défaut).
        capabilities: Capacités effectives du modèle.
        thinking: Descripteur thinking du modèle.
        local: Le modèle consomme-t-il l'unique slot local.
        source: Origine des métadonnées (``probe``, ``config``, ``default``).
        loaded: Modèle marqué chargé par le serveur (si connu).
        current: Modèle marqué courant par le serveur (si connu).
        eligible_agent: Éligible comme modèle d'agent (capacités essentielles).
        error: Erreur de description éventuelle (best-effort).
    """

    id: str
    name: str
    capabilities: CapabilitiesSpec
    thinking: ThinkingSpec
    local: bool
    source: str = "config"
    loaded: bool = False
    current: bool = False
    eligible_agent: bool = True
    error: str | None = None


@dataclass(frozen=True)
class InventoryResult:
    """Résultat d'inventaire : modèles normalisés + erreur structurée éventuelle."""

    models: list[ModelDescriptor] = field(default_factory=list)
    error: InventoryError | None = None


@dataclass
class AdapterContext:
    """Services injectés par la fabrique dans les adaptateurs.

    Permet à la fabrique de garder la main sur les clés, les sondes injectables
    (tests), la concurrence et le cycle de vie, sans que les adaptateurs
    connaissent la fabrique.

    Attributes:
        token_for: Jeton du provider (ou ``None``), lève si clé requise absente.
        probe_ok: Sonde de disponibilité (réponse HTTP obtenue).
        request_json: GET/POST JSON best-effort (sondes, inventaires).
        models_probe: Inventaire OpenAI ``/models`` (ids).
        loaded_model_probe: Modèle chargé d'un serveur local.
        capacity_probe: Capacité ``total_slots`` d'un serveur local.
        upstream_list: Inventaire amont PolyStrata (``directory``).
        release_local_models: Libère les modèles Ollama locaux d'un provider.
        release_competing: Libère les ressources locales concurrentes d'un run.
        record_effective_model: Enregistre un alias résolu vers le modèle chargé.
        model_override: Surcharge explicite du modèle (``--model``).
    """

    token_for: Callable[[ProviderSpec], str | None]
    probe_ok: Callable[[str], bool]
    request_json: Callable[..., dict[str, Any] | None]
    models_probe: Callable[[str, str | None], list[str] | None]
    loaded_model_probe: Callable[[str, str | None], str | None]
    capacity_probe: Callable[[str], int | None]
    upstream_list: Callable[[str], list[dict[str, Any]]]
    release_local_models: Callable[[ProviderSpec], Any]
    release_competing: Callable[[str], None]
    record_effective_model: Callable[[str, str, str], None]
    model_override: str | None = None


def eligible_agent(caps: CapabilitiesSpec) -> bool:
    """Critère PRD-026 : capacités essentielles (streaming, tools, usage)."""
    return bool(caps.streaming and caps.tools and caps.usage)


def config_descriptor(
    adapter: ProviderAdapter, spec: ProviderSpec, model: str
) -> ModelDescriptor:
    """Modèle décrit depuis la config déclarative (sans réseau)."""
    caps = resolve_capabilities(spec, model)
    return ModelDescriptor(
        id=model,
        name=model,
        capabilities=caps,
        thinking=adapter.describe_thinking(spec, model),
        local=resolve_local(spec, model),
        source="config",
        eligible_agent=eligible_agent(caps),
    )


@dataclass(frozen=True)
class AdapterDefaults:
    """Défauts d'une famille d'API (``kind``), appliqués avant les surcharges.

    Attributes:
        base_url: URL racine par défaut (``None`` = requise dans settings).
        lifecycle: stratégie de cycle de vie par défaut (``managed`` /
            ``external`` / ``remote``).
        probe_path: chemin de sonde de disponibilité dérivé de ``base_url``
            (``None`` = aucune sonde par défaut).
        capacity_path: chemin de sonde de capacité dérivé de ``base_url``.
        check_models: vérifier l'inventaire des modèles au démarrage live.
        local: localité par défaut (``None`` = résolue par suffixe/déclaration).
        session_header: en-tête de session injecté par la fabrique.
        capabilities: capacités par défaut (surchargées par la config).
    """

    base_url: str | None = None
    lifecycle: str = "remote"
    probe_path: str | None = None
    capacity_path: str | None = None
    check_models: bool = True
    local: bool | None = None
    session_header: str | None = None
    capabilities: CapabilitiesSpec = field(default_factory=CapabilitiesSpec)


class ProviderAdapter(ABC):
    """Contrat d'adaptateur d'une famille d'API provider.

    Chaque adaptateur implémente : transport normalisé (``stream``), thinking
    (``describe_thinking``/``probe_thinking``), modèles
    (``list_models``/``describe_model``), sondes et disponibilité
    (``ensure_ready``).
    """

    kind: ClassVar[str]
    defaults: ClassVar[AdapterDefaults] = AdapterDefaults()
    #: Capacités de hooks spécifiques (défauts neutres pour les autres kinds).
    shared_defaults_supported: ClassVar[bool] = False
    current_model_supported: ClassVar[bool] = False
    can_hot_switch: ClassVar[bool] = False

    def shared_defaults(self, session: ChatSession) -> dict[str, Any] | None:
        """Défauts partagés serveur (hook optionnel ; ``None`` si non supporté)."""
        return None

    def current_model(self, spec: ProviderSpec, token: str | None = None) -> str | None:
        """Modèle chargé du serveur (hook optionnel ; ``None`` si non supporté)."""
        return None

    def switch_model(
        self, spec: ProviderSpec, model: str, token: str | None = None
    ) -> None:
        """Bascule à chaud vers ``model`` (hook optionnel)."""
        raise ProviderConfigError(
            f"bascule à chaud non supportée pour le kind {self.kind!r}"
        )

    @abstractmethod
    def stream(
        self,
        spec: ProviderSpec,
        session: ChatSession,
        user_text: str | None,
        *,
        images: list[Any] | None = None,
    ) -> Iterator[Any]:
        """Envoi normalisé : générateur d'événements de flux du provider."""

    @abstractmethod
    def describe_thinking(self, spec: ProviderSpec, model: str) -> ThinkingSpec:
        """Descripteur thinking déclaratif d'un modèle (sans réseau)."""

    @abstractmethod
    def probe_thinking(
        self,
        spec: ProviderSpec,
        model: str,
        token: str | None = None,
        *,
        fetch: Callable[..., dict[str, Any] | None] | None = None,
        timeout: float = 2.0,
    ) -> ThinkingSpec | None:
        """Sonde le descripteur thinking d'un modèle (best-effort, ``None`` sinon)."""

    @abstractmethod
    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        """Inventaire des modèles du provider, normalisé."""

    def describe_model(
        self, spec: ProviderSpec, model: str, ctx: AdapterContext
    ) -> ModelDescriptor:
        """Description normalisée d'un modèle (inventaire puis config).

        Args:
            spec: déclaration du provider.
            model: identifiant du modèle.
            ctx: services de la fabrique.

        Returns:
            Le :class:`ModelDescriptor` (erreur d'inventaire portée si besoin).
        """
        result = self.list_models(spec, ctx)
        for descriptor in result.models:
            if descriptor.id == model:
                return descriptor
        base = config_descriptor(self, spec, model)
        if result.error is not None:
            return replace(base, error=result.error.message)
        return base

    @abstractmethod
    def probe_ready(self, spec: ProviderSpec, ctx: AdapterContext) -> bool:
        """Sonde de disponibilité du provider."""

    @abstractmethod
    def probe_capacity(self, spec: ProviderSpec, ctx: AdapterContext) -> int | None:
        """Capacité de requêtes simultanées du provider (``None`` si inconnue)."""

    @abstractmethod
    def probe_loaded_model(
        self, spec: ProviderSpec, token: str | None, ctx: AdapterContext
    ) -> str | None:
        """Modèle réellement chargé d'un serveur local (``None`` si ambigu)."""

    @abstractmethod
    def ensure_ready(
        self,
        spec: ProviderSpec,
        runtime: Any,
        *,
        desired_model: str | None,
        allow_model_switch: bool,
        ctx: AdapterContext,
    ) -> None:
        """Assure la disponibilité du provider (sonde/lancement/upstream)."""

    def release_competing_resources(
        self, spec: ProviderSpec, ctx: AdapterContext
    ) -> None:
        """Libère les ressources locales concurrentes avant un lancement local.

        Args:
            spec: déclaration du provider concurrent.
            ctx: services de la fabrique.
        """


class OpenAIChatAdapter(ProviderAdapter):
    """Famille OpenAI Chat Completions (SSE, payload OpenAI, ``/models``)."""

    kind = "openai-chat"
    defaults = AdapterDefaults(
        lifecycle="remote",
        capabilities=CapabilitiesSpec(),
    )

    def stream(
        self,
        spec: ProviderSpec,
        session: ChatSession,
        user_text: str | None,
        *,
        images: list[Any] | None = None,
    ) -> Iterator[Any]:
        if images is None:
            return send_events(session, user_text)
        return send_events(session, user_text, images=images)

    def describe_thinking(self, spec: ProviderSpec, model: str) -> ThinkingSpec:
        caps = resolve_capabilities(spec, model)
        if caps.thinking is not None:
            return caps.thinking
        default_thinking = self.defaults.capabilities.thinking
        if default_thinking is not None:
            return default_thinking
        return ThinkingSpec(supported=False, source="default")

    def probe_thinking(
        self,
        spec: ProviderSpec,
        model: str,
        token: str | None = None,
        *,
        fetch: Callable[..., dict[str, Any] | None] | None = None,
        timeout: float = 2.0,
    ) -> ThinkingSpec | None:
        return None

    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        token = ctx.token_for(spec)
        payload = ctx.request_json(spec.models_url, token=token, timeout=2.5)
        if payload is None:
            return InventoryResult(
                [],
                InventoryError(
                    "unavailable",
                    f"provider {spec.provider_id!r} injoignable ou inventaire illisible",
                ),
            )
        entries = payload.get("data")
        if not isinstance(entries, list):
            entries = payload.get("models")
        if not isinstance(entries, list):
            return InventoryResult(
                [],
                InventoryError(
                    "format", f"inventaire illisible pour {spec.provider_id!r}"
                ),
            )
        models: list[ModelDescriptor] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ident = entry.get("id") or entry.get("name")
            if not isinstance(ident, str) or not ident.strip():
                continue
            ident = ident.strip()
            if ident in seen:
                continue
            seen.add(ident)
            caps = resolve_capabilities(spec, ident)
            models.append(
                ModelDescriptor(
                    id=ident,
                    name=ident,
                    capabilities=caps,
                    thinking=self.describe_thinking(spec, ident),
                    local=resolve_local(spec, ident),
                    source="probe",
                    eligible_agent=eligible_agent(caps),
                )
            )
        return InventoryResult(models)

    def probe_ready(self, spec: ProviderSpec, ctx: AdapterContext) -> bool:
        probe_url = spec.probe_url or health_url(spec.chat_url)
        return ctx.probe_ok(probe_url)

    def probe_capacity(self, spec: ProviderSpec, ctx: AdapterContext) -> int | None:
        if spec.capacity_url is None:
            return None
        return ctx.capacity_probe(spec.capacity_url)

    def probe_loaded_model(
        self, spec: ProviderSpec, token: str | None, ctx: AdapterContext
    ) -> str | None:
        return ctx.loaded_model_probe(spec.models_url, token)

    def ensure_ready(
        self,
        spec: ProviderSpec,
        runtime: Any,
        *,
        desired_model: str | None,
        allow_model_switch: bool,
        ctx: AdapterContext,
    ) -> None:
        if runtime.ensured:
            return
        if spec.lifecycle == "remote":
            if spec.probe_url is not None and not ctx.probe_ok(spec.probe_url):
                raise ProviderUnavailableError(
                    f"provider {spec.provider_id!r} injoignable "
                    f"(sonde {spec.probe_url})"
                )
            runtime.mark_ready()
            return
        if spec.lifecycle == "external":
            probe = spec.probe_url or health_url(spec.chat_url)
            if not ctx.probe_ok(probe):
                raise ProviderUnavailableError(
                    f"provider {spec.provider_id!r} indisponible (sonde {probe}) — "
                    "service géré hors application : le démarrer manuellement "
                    "(ex. systemctl --user start ollama)"
                )
            runtime.mark_ready()
            return
        # managed : lancement local (serveur déjà présent → réutilisé, non possédé)
        probe_url = spec.probe_url or health_url(spec.chat_url)
        if not ctx.probe_ok(probe_url):
            ctx.release_competing(spec.provider_id)
        settings = ServerSettings(
            directory=spec.directory,
            command=list(spec.command) if spec.command else None,
        )
        runtime.start_managed(settings)


class OllamaNativeAdapter(OpenAIChatAdapter):
    """Famille Ollama locale : API native ``/api/chat`` et ``/api/tags``."""

    kind = "ollama-native"
    defaults = AdapterDefaults(
        base_url="http://127.0.0.1:11434/v1",
        lifecycle="external",
        probe_path="/api/tags",
        local=True,
        capabilities=CapabilitiesSpec(
            seed=True,
            temperature=True,
            thinking=ThinkingSpec(
                supported=True,
                values=("off", "on"),
                request_param="think",
                response_field="reasoning",
                source="config",
            ),
        ),
    )

    def stream(
        self,
        spec: ProviderSpec,
        session: ChatSession,
        user_text: str | None,
        *,
        images: list[Any] | None = None,
    ) -> Iterator[Any]:
        url = native_chat_url(spec.base_url)
        if images is None:
            return ollama_native.stream_ollama_native(url, session, user_text)
        return ollama_native.stream_ollama_native(
            url, session, user_text, images=images
        )

    def probe_thinking(
        self,
        spec: ProviderSpec,
        model: str,
        token: str | None = None,
        *,
        fetch: Callable[..., dict[str, Any] | None] | None = None,
        timeout: float = 2.0,
    ) -> ThinkingSpec | None:
        if fetch is None:

            def fetch_fn(
                url: str,
                *,
                data: dict[str, Any] | None = None,
                token: str | None = None,
            ) -> dict[str, Any] | None:
                return request_json(url, data=data, token=token, timeout=timeout)

        else:
            fetch_fn = fetch
        payload = fetch_fn(
            derive_url_http(spec.base_url, "/api/show"),
            data={"model": model},
            token=None,
        )
        if payload is None:
            return None
        return _thinking_from_ollama_show(payload)

    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        token = ctx.token_for(spec)
        url = spec.probe_url or derive_url_http(spec.base_url, "/api/tags")
        payload = ctx.request_json(url, token=token, timeout=2.5)
        if payload is None:
            return InventoryResult(
                [],
                InventoryError(
                    "unavailable",
                    f"provider {spec.provider_id!r} injoignable ou inventaire illisible",
                ),
            )
        entries = payload.get("models")
        if not isinstance(entries, list):
            return InventoryResult(
                [],
                InventoryError(
                    "format", f"inventaire illisible pour {spec.provider_id!r}"
                ),
            )
        models: list[ModelDescriptor] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ident = entry.get("name") or entry.get("model")
            if not isinstance(ident, str) or not ident.strip():
                continue
            ident = ident.strip()
            raw_caps = entry.get("capabilities")
            caps_list = raw_caps if isinstance(raw_caps, list) else []
            if "completion" not in caps_list or "tools" not in caps_list:
                continue
            base = resolve_capabilities(spec, ident)
            thinking_cap = "thinking" in caps_list
            thinking = ThinkingSpec(
                supported=thinking_cap,
                values=("off", "on") if thinking_cap else (),
                request_param="think" if thinking_cap else None,
                response_field="reasoning",
                source="probe",
            )
            caps = CapabilitiesSpec(
                streaming=base.streaming,
                tools=True,
                usage=base.usage,
                seed=base.seed,
                temperature=base.temperature,
                thinking=thinking,
            )
            if ident in seen:
                continue
            seen.add(ident)
            is_local = resolve_local(spec, ident)
            models.append(
                ModelDescriptor(
                    id=ident,
                    name=ident,
                    capabilities=caps,
                    thinking=thinking,
                    local=is_local,
                    source="probe",
                    eligible_agent=eligible_agent(caps),
                )
            )
        return InventoryResult(models)

    def release_competing_resources(
        self, spec: ProviderSpec, ctx: AdapterContext
    ) -> None:
        ctx.release_local_models(spec)


class PolystrataAdapter(OpenAIChatAdapter):
    """Famille PolyStrata : OpenAI chat + upstream, ``/props``, bascule à chaud."""

    kind = "polystrata"
    shared_defaults_supported = True
    current_model_supported = True
    can_hot_switch = True
    defaults = AdapterDefaults(
        base_url="http://127.0.0.1:8080/v1",
        lifecycle="managed",
        probe_path="/health",
        capacity_path="/props",
        check_models=False,
        local=True,
        capabilities=CapabilitiesSpec(
            seed=True,
            temperature=True,
            thinking=ThinkingSpec(
                supported=True,
                values=("off", "low", "medium", "high", "xhigh"),
                default="high",
                request_param="reasoning_effort",
                response_field="reasoning_content",
                source="default",
            ),
        ),
    )

    def shared_defaults(self, session: ChatSession) -> dict[str, Any] | None:
        """Défauts partagés du serveur polystrata (``GET /settings``)."""
        return get_settings_defaults(session.url, session.token)

    def current_model(self, spec: ProviderSpec, token: str | None = None) -> str | None:
        """Modèle chargé du serveur polystrata (``GET /api/models``)."""
        return current_model_id(spec.chat_url, token)

    def switch_model(
        self, spec: ProviderSpec, model: str, token: str | None = None
    ) -> None:
        """Bascule à chaud du serveur polystrata (``POST /api/models/load``)."""
        switch_polystrata_model(spec.chat_url, model, token)

    def probe_thinking(
        self,
        spec: ProviderSpec,
        model: str,
        token: str | None = None,
        *,
        fetch: Callable[..., dict[str, Any] | None] | None = None,
        timeout: float = 2.0,
    ) -> ThinkingSpec | None:
        if fetch is None:

            def fetch_fn(
                url: str,
                *,
                data: dict[str, Any] | None = None,
                token: str | None = None,
            ) -> dict[str, Any] | None:
                return request_json(url, data=data, token=token, timeout=timeout)

        else:
            fetch_fn = fetch
        url = spec.capacity_url or derive_url_http(spec.base_url, "/props")
        payload = fetch_fn(url, data=None, token=token)
        if payload is None:
            return None
        return _thinking_from_polystrata_props(payload)

    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        if spec.directory:
            try:
                entries = ctx.upstream_list(spec.directory)
            except ProviderUnavailableError as exc:
                return InventoryResult([], InventoryError("unavailable", str(exc)))
            models: list[ModelDescriptor] = []
            seen: set[str] = set()
            for entry in entries:
                if (
                    not isinstance(entry, dict)
                    or entry.get("component_status") != "present"
                ):
                    continue
                ident = entry.get("name") or entry.get("id")
                if not isinstance(ident, str) or not ident.strip():
                    continue
                ident = ident.strip()
                if ident in seen:
                    continue
                seen.add(ident)
                caps = resolve_capabilities(spec, ident)
                models.append(
                    ModelDescriptor(
                        id=ident,
                        name=ident,
                        capabilities=caps,
                        thinking=self.describe_thinking(spec, ident),
                        local=resolve_local(spec, ident),
                        source="probe",
                        eligible_agent=eligible_agent(caps),
                    )
                )
            if not models:
                return InventoryResult(
                    [],
                    InventoryError(
                        "config",
                        f"aucun modèle installé pour le provider {spec.provider_id!r}",
                    ),
                )
            return InventoryResult(models)
        return super().list_models(spec, ctx)

    def ensure_ready(
        self,
        spec: ProviderSpec,
        runtime: Any,
        *,
        desired_model: str | None,
        allow_model_switch: bool,
        ctx: AdapterContext,
    ) -> None:
        if (
            spec.lifecycle == "managed"
            and spec.command is None
            and spec.directory is not None
        ):
            self._ensure_upstream(
                spec,
                runtime,
                desired_model,
                allow_model_switch=allow_model_switch,
                ctx=ctx,
            )
            return
        super().ensure_ready(
            spec,
            runtime,
            desired_model=desired_model,
            allow_model_switch=allow_model_switch,
            ctx=ctx,
        )

    def _ensure_upstream(
        self,
        spec: ProviderSpec,
        runtime: Any,
        desired: str | None,
        *,
        allow_model_switch: bool,
        ctx: AdapterContext,
    ) -> None:
        if runtime.ensured:
            return
        from ai_studio.core.providers_upstream import (
            _resolve_terminal_dir,
            _resolve_terminal_python,
            select_upstream_model,
        )

        token = ctx.token_for(spec)
        probe_url = spec.probe_url or health_url(spec.chat_url)
        if ctx.probe_ok(probe_url):
            loaded = ctx.loaded_model_probe(spec.models_url, token)
            if loaded and desired and desired != loaded:
                if allow_model_switch and desired != spec.provider_id:
                    self.switch_model(spec, desired, token)
                    switched = ctx.loaded_model_probe(spec.models_url, token)
                    if switched is not None and switched != desired:
                        raise ProviderConfigError(
                            f"polystrata : bascule demandée vers {desired!r} mais le "
                            f"serveur sert {switched!r}"
                        )
                else:
                    ctx.record_effective_model(spec.provider_id, desired, loaded)
            runtime.mark_ready()
            return
        target = (desired or spec.default_model or "").strip()
        if not target:
            raise ProviderConfigError(
                "polystrata : définir `default_model` dans [providers.polystrata] "
                "(ou un `model` d'agent) pour choisir le run config lancé"
            )
        directory = spec.directory or ""
        terminal_dir = _resolve_terminal_dir(directory)
        source_config = select_upstream_model(directory, target)
        python = _resolve_terminal_python(terminal_dir)
        command = [
            str(python),
            str(terminal_dir / "strata.py"),
            "serve",
            "--profile",
            str(source_config),
        ]
        port = urllib.parse.urlsplit(spec.chat_url).port
        if port is not None:
            command += ["--port", str(port)]
        if spec.parallel is not None:
            command += ["--parallel", str(spec.parallel)]
        command.append("--quiet")
        settings = ServerSettings(directory=str(terminal_dir), command=command)
        ctx.release_competing(spec.provider_id)
        runtime.launch_with_settings(settings)
        loaded = ctx.loaded_model_probe(spec.models_url, token)
        if loaded is not None and loaded != target:
            runtime.stop()
            raise ProviderConfigError(
                f"polystrata : le serveur lancé sert {loaded!r}, attendu {target!r} "
                f"(run config {source_config} incohérent ?)"
            )


def _opencode_console_key(spec: ProviderSpec) -> str:
    """Clé du catalogue console OpenCode dérivée de la ``base_url``."""
    parts = urllib.parse.urlsplit(spec.base_url)
    path = parts.path or ""
    return "opencode-go" if "/go/" in path else "opencode"


def _opencode_entry(
    entry: dict[str, Any],
) -> tuple[str, str, CapabilitiesSpec] | None:
    """Convertit une entrée catalogue OpenCode en modèle agent éligible."""
    ident = entry.get("id")
    if not isinstance(ident, str) or not ident.strip():
        return None
    if entry.get("type") != "chat":
        return None
    api = entry.get("api")
    if not isinstance(api, dict) or "chat-completions" not in api:
        return None
    raw_caps = entry.get("capabilities")
    if not isinstance(raw_caps, dict):
        raw_caps = {}
    tools_raw = raw_caps.get("tools")
    tools = bool(
        tools_raw.get("supported") if isinstance(tools_raw, dict) else tools_raw
    )
    if not tools:
        return None
    temperature_raw = raw_caps.get("temperature")
    temperature = bool(temperature_raw) if temperature_raw is not None else False
    caps = CapabilitiesSpec(
        streaming=True,
        tools=True,
        usage=True,
        seed=False,
        temperature=temperature,
        thinking=thinking_from_opencode_entry(entry),
    )
    label = entry.get("name")
    name = (
        str(label).strip()
        if isinstance(label, str) and label.strip()
        else ident.strip()
    )
    return ident.strip(), name, caps


class OpencodeAdapter(OpenAIChatAdapter):
    """Famille OpenCode : chat OpenAI-compatible + catalogue console dédié."""

    kind = "opencode"
    defaults = AdapterDefaults(
        lifecycle="remote",
        local=False,
        session_header="x-opencode-session",
        capabilities=CapabilitiesSpec(
            seed=False,
            temperature=False,
        ),
    )

    def _fetch(self, ctx: AdapterContext, url: str, token: str | None) -> Any:
        return ctx.request_json(url, token=token, timeout=2.5)

    def probe_thinking(
        self,
        spec: ProviderSpec,
        model: str,
        token: str | None = None,
        *,
        fetch: Callable[..., dict[str, Any] | None] | None = None,
        timeout: float = 2.0,
    ) -> ThinkingSpec | None:
        if fetch is None:

            def fetch_fn(
                url: str,
                *,
                data: dict[str, Any] | None = None,
                token: str | None = None,
            ) -> dict[str, Any] | None:
                return request_json(url, data=data, token=token, timeout=timeout)

        else:
            fetch_fn = fetch
        payload = fetch_fn(OPENCODE_CONSOLE_MODELS_URL, data=None, token=token)
        if not isinstance(payload, dict):
            return None
        provider = payload.get(_opencode_console_key(spec))
        models = provider.get("models") if isinstance(provider, dict) else None
        entry = models.get(model) if isinstance(models, dict) else None
        if not isinstance(entry, dict):
            return None
        return thinking_from_opencode_entry(entry)

    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        token = ctx.token_for(spec)
        payload = self._fetch(ctx, OPENCODE_CONSOLE_MODELS_URL, token)
        entries: list[Any] | None = None
        strict_opencode = False
        if isinstance(payload, dict):
            provider = payload.get(_opencode_console_key(spec))
            models = provider.get("models") if isinstance(provider, dict) else None
            if isinstance(models, dict):
                entries = list(models.values())
                strict_opencode = True
        if entries is None:
            payload = self._fetch(ctx, spec.models_url, token)
            if payload is None:
                return InventoryResult(
                    [],
                    InventoryError(
                        "unavailable",
                        f"provider {spec.provider_id!r} injoignable ou inventaire illisible",
                    ),
                )
            raw_entries = payload.get("data")
            if not isinstance(raw_entries, list):
                raw_entries = payload.get("models")
            if not isinstance(raw_entries, list):
                return InventoryResult(
                    [],
                    InventoryError(
                        "format",
                        f"inventaire illisible pour {spec.provider_id!r}",
                    ),
                )
            entries = raw_entries
            strict_opencode = any(
                isinstance(entry, dict)
                and isinstance(entry.get("api"), dict)
                and "chat-completions" in entry["api"]
                for entry in entries
            )
        models_out: list[ModelDescriptor] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if strict_opencode:
                parsed = _opencode_entry(entry)
                if parsed is None:
                    continue
                ident, name, caps = parsed
                if ident in seen:
                    continue
                seen.add(ident)
                models_out.append(
                    ModelDescriptor(
                        id=ident,
                        name=name,
                        capabilities=caps,
                        thinking=caps.thinking or self.describe_thinking(spec, ident),
                        local=resolve_local(spec, ident),
                        source="probe",
                        eligible_agent=eligible_agent(caps),
                    )
                )
                continue
            simple_id = entry.get("id") or entry.get("name")
            if not isinstance(simple_id, str) or not simple_id.strip():
                continue
            simple_id = simple_id.strip()
            if simple_id in seen:
                continue
            seen.add(simple_id)
            caps = resolve_capabilities(spec, simple_id)
            models_out.append(
                ModelDescriptor(
                    id=simple_id,
                    name=simple_id,
                    capabilities=caps,
                    thinking=self.describe_thinking(spec, simple_id),
                    local=resolve_local(spec, simple_id),
                    source="probe",
                    eligible_agent=eligible_agent(caps),
                )
            )
        return InventoryResult(models_out)


class AnthropicMessagesAdapter(OpenAIChatAdapter):
    """Famille Anthropic Messages (adaptateur preuve, PRD-032/T05).

    Transport ``POST /v1/messages`` (SSE Anthropic), mapping messages/outils
    OpenAI-like → Anthropic et événements → :class:`StreamEvent` ; thinking via
    l'objet ``thinking`` (budget de tokens).
    """

    kind = "anthropic-messages"
    defaults = AdapterDefaults(
        base_url="https://api.anthropic.com/v1",
        lifecycle="remote",
        capabilities=CapabilitiesSpec(
            temperature=True,
            thinking=ThinkingSpec(
                supported=True,
                values=("off", "low", "medium", "high"),
                request_param="reasoning_effort",
                response_field="thinking",
                source="config",
            ),
        ),
    )

    #: Budgets de tokens de pensée par niveau canonique.
    _THINKING_BUDGETS: ClassVar[dict[str, int]] = {
        "low": 1024,
        "medium": 4096,
        "high": 8192,
        "max": 16000,
        "xhigh": 16000,
    }

    @staticmethod
    def _endpoint(spec: ProviderSpec) -> str:
        base = spec.base_url.strip().rstrip("/")
        if base.endswith("/messages"):
            return base
        if base.endswith("/v1"):
            return f"{base}/messages"
        return f"{base}/v1/messages"

    def list_models(self, spec: ProviderSpec, ctx: AdapterContext) -> InventoryResult:
        token = ctx.token_for(spec)
        payload = ctx.request_json(spec.models_url, token=token, timeout=2.5)
        if payload is None:
            return InventoryResult(
                [],
                InventoryError(
                    "unavailable",
                    f"provider {spec.provider_id!r} injoignable ou inventaire illisible",
                ),
            )
        entries = payload.get("data")
        if not isinstance(entries, list):
            return InventoryResult(
                [],
                InventoryError(
                    "format", f"inventaire illisible pour {spec.provider_id!r}"
                ),
            )
        models: list[ModelDescriptor] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ident = entry.get("id")
            if not isinstance(ident, str) or not ident.strip():
                continue
            ident = ident.strip()
            if ident in seen:
                continue
            seen.add(ident)
            label = entry.get("display_name")
            name = (
                str(label).strip()
                if isinstance(label, str) and label.strip()
                else ident
            )
            caps = resolve_capabilities(spec, ident)
            models.append(
                ModelDescriptor(
                    id=ident,
                    name=name,
                    capabilities=caps,
                    thinking=self.describe_thinking(spec, ident),
                    local=resolve_local(spec, ident),
                    source="probe",
                    eligible_agent=eligible_agent(caps),
                )
            )
        return InventoryResult(models)

    def _image_block(self, ref: ImageRef) -> dict[str, Any] | None:
        try:
            data = base64.b64encode(ref.path.read_bytes()).decode("ascii")
        except OSError:
            return None
        media = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
        }.get(ref.format, "image/png")
        return {
            "type": "image",
            "source": {"type": "base64", "media_type": media, "data": data},
        }

    def _messages_payload(
        self,
        session: ChatSession,
        images: list[ImageRef | ImageFailure],
    ) -> tuple[str | None, list[dict[str, Any]]]:
        system_parts: list[str] = []
        if session.system_prompt:
            system_parts.append(session.system_prompt)
        messages: list[dict[str, Any]] = []
        history = session.trimmed_history()
        for index, message in enumerate(history):
            if message.role == "system":
                system_parts.append(message.content)
                continue
            if message.role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id or "",
                    "content": message.content,
                }
                if (
                    messages
                    and messages[-1]["role"] == "user"
                    and isinstance(messages[-1]["content"], list)
                    and messages[-1].get("_tool_results")
                ):
                    messages[-1]["content"].append(block)
                else:
                    messages.append(
                        {"role": "user", "content": [block], "_tool_results": True}
                    )
                continue
            if message.role == "assistant":
                blocks: list[dict[str, Any]] = []
                if message.content:
                    blocks.append({"type": "text", "text": message.content})
                for call in message.tool_calls or []:
                    fn = call.get("function") or {}
                    raw_args = fn.get("arguments") or "{}"
                    try:
                        parsed = json.loads(raw_args)
                    except (TypeError, ValueError):
                        parsed = {}
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": str(call.get("id") or ""),
                            "name": str(fn.get("name") or ""),
                            "input": parsed if isinstance(parsed, dict) else {},
                        }
                    )
                if not blocks:
                    blocks.append({"type": "text", "text": message.content})
                messages.append({"role": "assistant", "content": blocks})
                continue
            # user
            is_last = index == len(history) - 1
            if is_last and any(isinstance(ref, ImageRef) for ref in images):
                blocks = [
                    block
                    for ref in images
                    if isinstance(ref, ImageRef)
                    for block in [self._image_block(ref)]
                    if block is not None
                ]
                if message.content:
                    blocks.append({"type": "text", "text": message.content})
                messages.append({"role": "user", "content": blocks})
            else:
                messages.append({"role": "user", "content": message.content})
        system = "\n".join(part for part in system_parts if part) or None
        for item in messages:
            item.pop("_tool_results", None)
        return system, messages

    def _payload(
        self,
        spec: ProviderSpec,
        session: ChatSession,
        images: list[ImageRef | ImageFailure],
    ) -> dict[str, Any]:
        system, messages = self._messages_payload(session, images)
        payload: dict[str, Any] = {
            "model": session.model,
            "messages": messages,
            "max_tokens": session.max_tokens if session.max_tokens else 1024,
        }
        if system:
            payload["system"] = system
        if session.temperature is not None:
            payload["temperature"] = session.temperature
        if session.tools:
            tools: list[dict[str, Any]] = []
            for tool in session.tools:
                fn = tool.get("function") if isinstance(tool, dict) else None
                if not isinstance(fn, dict):
                    continue
                tools.append(
                    {
                        "name": fn.get("name", ""),
                        "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters")
                        or {"type": "object", "properties": {}},
                    }
                )
            if tools:
                payload["tools"] = tools
        if session.thinking not in (None, "off"):
            budget = self._THINKING_BUDGETS.get(str(session.thinking), 4096)
            if payload["max_tokens"] <= budget:
                payload["max_tokens"] = budget + 1024
            payload["thinking"] = {"type": "enabled", "budget_tokens": budget}
        elif session.thinking == "off":
            payload["thinking"] = {"type": "disabled"}
        return payload

    @staticmethod
    def _sse_events(response: Any) -> Iterator[dict[str, Any]]:
        data_lines: list[str] = []
        for raw in response:
            line = (
                raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            )
            stripped = line.strip()
            if not stripped:
                if data_lines:
                    try:
                        payload = json.loads("\n".join(data_lines))
                    except json.JSONDecodeError:
                        payload = None
                    if isinstance(payload, dict):
                        yield payload
                data_lines = []
                continue
            if stripped.startswith("data:"):
                data_lines.append(stripped[len("data:") :].strip())
        if data_lines:
            try:
                payload = json.loads("\n".join(data_lines))
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, dict):
                yield payload

    def stream(
        self,
        spec: ProviderSpec,
        session: ChatSession,
        user_text: str | None,
        *,
        images: list[Any] | None = None,
    ) -> Iterator[Any]:
        if user_text is None:
            image_list: list[ImageRef | ImageFailure] = []
        elif images is None:
            image_list = detect_images(user_text)
        else:
            image_list = list(images)
        session.last_tool_calls = []
        session.last_finish_reason = None
        session.last_reasoning = ""
        if user_text is not None:
            session.history.append(ChatMessage("user", user_text))
        payload = self._payload(spec, session, image_list)
        token = session.token
        headers = {
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "anthropic-version": "2023-06-01",
            **session.extra_headers,
        }
        if token:
            headers["x-api-key"] = token
        url = self._endpoint(spec)
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        started = time.perf_counter()
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_blocks: dict[int, dict[str, Any]] = {}
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        finish_reason: str | None = None
        try:
            with urllib.request.urlopen(request, timeout=session.timeout) as response:
                for event in self._sse_events(response):
                    kind = event.get("type")
                    if kind == "error":
                        err = event.get("error") or {}
                        raise ChatError(
                            f"Erreur Anthropic : {err.get('message', 'inconnue')}"
                        )
                    if kind == "message_start":
                        message = event.get("message") or {}
                        usage = (
                            message.get("usage") if isinstance(message, dict) else {}
                        )
                        if isinstance(usage, dict):
                            raw_in = usage.get("input_tokens")
                            if isinstance(raw_in, int):
                                prompt_tokens = raw_in
                        continue
                    if kind == "content_block_start":
                        index = event.get("index", 0)
                        block = event.get("content_block") or {}
                        if isinstance(block, dict) and block.get("type") == "tool_use":
                            tool_blocks[index] = {
                                "id": str(block.get("id") or ""),
                                "name": str(block.get("name") or ""),
                                "arguments": "",
                            }
                        continue
                    if kind == "content_block_delta":
                        index = event.get("index", 0)
                        delta = event.get("delta") or {}
                        if not isinstance(delta, dict):
                            continue
                        if delta.get("type") == "text_delta":
                            text = str(delta.get("text") or "")
                            if text:
                                text_parts.append(text)
                                yield StreamEvent("content", text)
                        elif delta.get("type") == "thinking_delta":
                            thought = str(delta.get("thinking") or "")
                            if thought:
                                reasoning_parts.append(thought)
                                yield StreamEvent("reasoning", thought)
                        elif delta.get("type") == "input_json_delta":
                            partial = str(delta.get("partial_json") or "")
                            if partial:
                                block = tool_blocks.get(index, {})
                                yield StreamEvent(
                                    "tool_call",
                                    partial,
                                    name=block.get("name") or None,
                                )
                                if index in tool_blocks:
                                    tool_blocks[index]["arguments"] += partial
                        continue
                    if kind == "content_block_stop":
                        continue
                    if kind == "message_delta":
                        delta = event.get("delta") or {}
                        if isinstance(delta, dict):
                            reason = delta.get("stop_reason")
                            if isinstance(reason, str):
                                finish_reason = {
                                    "end_turn": "stop",
                                    "stop_sequence": "stop",
                                    "tool_use": "tool_calls",
                                    "max_tokens": "length",
                                }.get(reason, reason)
                        usage = event.get("usage") or {}
                        if isinstance(usage, dict):
                            raw_out = usage.get("output_tokens")
                            if isinstance(raw_out, int):
                                completion_tokens = raw_out
                        continue
                    if kind == "message_stop":
                        break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise ChatError(f"Erreur HTTP {exc.code} : {detail}") from exc
        except urllib.error.URLError as exc:
            raise ChatError(f"Serveur injoignable ({url}) : {exc.reason}") from exc
        tool_calls: list[dict[str, Any]] = []
        for index in sorted(tool_blocks):
            block = tool_blocks[index]
            raw_args = block["arguments"] or "{}"
            tool_calls.append(
                {
                    "id": block["id"],
                    "type": "function",
                    "function": {"name": block["name"], "arguments": raw_args},
                }
            )
        text = "".join(text_parts)
        reasoning = "".join(reasoning_parts)
        if not text and not tool_calls:
            raise ChatError("Le serveur n'a renvoyé aucun token.")
        session.history.append(
            ChatMessage("assistant", text, tool_calls=tool_calls or None)
        )
        session.last_tool_calls = tool_calls
        session.last_finish_reason = finish_reason
        session.last_reasoning = reasoning
        session._trim_history()
        session.last_stats = PhaseStats(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_s=time.perf_counter() - started,
        )


def derive_url_http(base_url: str, path: str) -> str:
    """Dérive un chemin d'API depuis ``base_url`` (sous-chemin préservé)."""
    from ai_studio.core.providers_http import derive_url as _derive

    return _derive(base_url, path)


_ADAPTERS: dict[str, ProviderAdapter] = {}


def register_adapter(adapter: ProviderAdapter) -> None:
    """Enregistre une instance d'adaptateur dans le registre interne.

    Args:
        adapter: instance dont ``kind`` sert de clé (allowlist statique).

    Raises:
        ProviderConfigError: ``kind`` absent de l'allowlist ou déjà enregistré.
    """
    if adapter.kind not in ADAPTER_KINDS:
        raise ProviderConfigError(
            f"kind d'adaptateur inconnu {adapter.kind!r} — "
            f"attendus : {list(ADAPTER_KINDS)}"
        )
    if adapter.kind in _ADAPTERS:
        raise ProviderConfigError(
            f"adaptateur déjà enregistré pour le kind {adapter.kind!r}"
        )
    _ADAPTERS[adapter.kind] = adapter


def get_adapter(spec: ProviderSpec) -> ProviderAdapter:
    """Résout l'adaptateur d'un provider depuis son ``kind``.

    Args:
        spec: déclaration du provider.

    Returns:
        L'adaptateur enregistré.

    Raises:
        ProviderConfigError: ``kind`` non implémenté.
    """
    adapter = _ADAPTERS.get(spec.kind)
    if adapter is None:
        raise ProviderConfigError(
            f"kind de provider non implémenté : {spec.kind!r} "
            f"(implémentés : {sorted(_ADAPTERS)})"
        )
    return adapter


def registered_kinds() -> tuple[str, ...]:
    """Kinds effectivement enregistrés (ordre stable)."""
    return tuple(sorted(_ADAPTERS))


def adapter_defaults(kind: str) -> AdapterDefaults:
    """Défauts de la famille d'API ``kind`` (déclarés par l'adaptateur).

    Args:
        kind: identifiant de famille d'API (allowlist ``ADAPTER_KINDS``).

    Returns:
        Les :class:`AdapterDefaults` de l'adaptateur.

    Raises:
        ProviderConfigError: ``kind`` inconnu ou adaptateur non enregistré.
    """
    if kind not in ADAPTER_KINDS:
        raise ProviderConfigError(
            f"kind inconnu {kind!r} — attendus : {list(ADAPTER_KINDS)}"
        )
    adapter = _ADAPTERS.get(kind)
    if adapter is None:
        raise ProviderConfigError(
            f"kind de provider non implémenté : {kind!r} "
            f"(implémentés : {sorted(_ADAPTERS)})"
        )
    return adapter.defaults


# Enregistrement interne (allowlist statique, ordre indifférent).
for _adapter in (
    OpenAIChatAdapter(),
    OllamaNativeAdapter(),
    PolystrataAdapter(),
    OpencodeAdapter(),
    AnthropicMessagesAdapter(),
):
    register_adapter(_adapter)
