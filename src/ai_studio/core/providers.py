"""Fabrique de fournisseurs d'inférence OpenAI-compatibles (PRD-025, PRD-028/T06).

Façade publique et runtime : ré-exporte la configuration, le thinking et les
helpers upstream depuis les modules dédiés, et porte ``ProviderRuntime`` /
``ProviderFactory`` (sessions, disponibilité, concurrence, dégradations).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

from ai_studio.core.contracts import DEFAULT_MAX_HISTORY, ChatSession
from ai_studio.core.providers_adapters import (
    AdapterContext,
    InventoryError,
    InventoryResult,
    ModelDescriptor,
    ProviderAdapter,
    get_adapter,
    register_adapter,
    registered_kinds,
)
from ai_studio.core.providers_config import (
    ADAPTER_KINDS,
    ADVANCED_PROVIDER_KEYS,
    CLOUD_MODEL_SUFFIX,
    DEFAULT_ADAPTER_KIND,
    ESSENTIAL_CAPABILITIES,
    OPENCODE_CONSOLE_MODELS_URL,
    OPTIONAL_CAPABILITIES,
    PROVIDERS_SETTINGS_PATH,
    SURFACE_PROVIDER_KEYS,
    VALID_LIFECYCLES,
    VALID_THINKING_PARAMS,
    CapabilitiesSpec,
    ModelSpec,
    ProviderCatalog,
    ProviderConfigError,
    ProviderExplanation,
    ProviderSpec,
    ProviderUnavailableError,
    ThinkingSpec,
    _models_url,
    explain_providers_config,
    fallback_thinking_value,
    load_providers_config,
    normalize_thinking_value,
    resolve_capabilities,
    resolve_local,
    sort_thinking_values,
    thinking_to_dict,
    update_default_inference,
    write_text_atomic,
)
from ai_studio.core.providers_http import probe_ok, request_json
from ai_studio.core.providers_thinking import (
    CachedThinkingResolver,
    ThinkingDecision,
    probe_thinking,
    resolve_thinking,
    resolve_thinking_application,
    resolve_thinking_descriptor,
    thinking_from_opencode_entry,
    thinking_payload,
)
from ai_studio.core.providers_upstream import (
    list_upstream_models,
    release_ollama_models,
    select_upstream_model,
    switch_polystrata_model,
)
from ai_studio.core.server_lifecycle import (
    ServerLifecycle,
    ServerSettings,
)
from ai_studio.core.settings import THINKING_VALUES

__all__ = [
    "ADAPTER_KINDS",
    "ADVANCED_PROVIDER_KEYS",
    "CLOUD_MODEL_SUFFIX",
    "DEFAULT_ADAPTER_KIND",
    "ESSENTIAL_CAPABILITIES",
    "OPENCODE_CONSOLE_MODELS_URL",
    "OPTIONAL_CAPABILITIES",
    "PROVIDERS_SETTINGS_PATH",
    "SURFACE_PROVIDER_KEYS",
    "THINKING_VALUES",
    "VALID_LIFECYCLES",
    "VALID_THINKING_PARAMS",
    "AdapterContext",
    "CachedThinkingResolver",
    "CapabilitiesSpec",
    "Degradation",
    "InventoryError",
    "InventoryResult",
    "ModelDescriptor",
    "ModelSpec",
    "ProviderAdapter",
    "ProviderCatalog",
    "ProviderConfigError",
    "ProviderExplanation",
    "ProviderFactory",
    "ProviderRuntime",
    "ProviderSpec",
    "ProviderUnavailableError",
    "ThinkingDecision",
    "ThinkingSpec",
    "explain_providers_config",
    "fallback_thinking_value",
    "get_adapter",
    "list_upstream_models",
    "load_providers_config",
    "normalize_thinking_value",
    "probe_capacity",
    "probe_loaded_model",
    "probe_models",
    "probe_ready",
    "probe_thinking",
    "register_adapter",
    "registered_kinds",
    "release_ollama_models",
    "resolve_capabilities",
    "resolve_local",
    "resolve_thinking",
    "resolve_thinking_application",
    "resolve_thinking_descriptor",
    "select_upstream_model",
    "sort_thinking_values",
    "switch_polystrata_model",
    "thinking_from_opencode_entry",
    "thinking_payload",
    "thinking_to_dict",
    "update_default_inference",
    "write_text_atomic",
]


@dataclass(frozen=True)
class Degradation:
    """Capacité optionnelle non supportée, omise pour un couple (provider, modèle).

    Attributes:
        provider: identifiant du provider.
        model: identifiant du modèle.
        capability: nom de la capacité omise (``seed``, ``temperature``,
            ``thinking``).
        agents: handles des agents concernés (dédupliqués, ordre d'apparition).
    """

    provider: str
    model: str
    capability: str
    agents: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        """Forme sérialisable (rapport JSON / audit).

        Returns:
            Dict ``{provider, model, capability, agents}``.
        """
        return {
            "provider": self.provider,
            "model": self.model,
            "capability": self.capability,
            "agents": list(self.agents),
        }


class ProviderRuntime:
    """Runtime d'un provider utilisé dans un run : envoi normalisé + disponibilité.

    Attributes:
        spec: déclaration validée du provider.
    """

    def __init__(self, spec: ProviderSpec) -> None:
        """Initialise le runtime d'un provider (aucun contact à la construction)."""
        self.spec = spec
        self._ensured = False
        self._lifecycle: Any = None

    def stream(
        self,
        session: Any,
        user_text: str | None,
        *,
        images: list[Any] | None = None,
    ) -> Iterator[Any]:
        """Envoi normalisé délégué à l'adaptateur du provider (``kind``).

        Args:
            session: session de chat de l'agent.
            user_text: message utilisateur, ou ``None`` (continuation).
            images: pièces jointes image détectées (optionnel).

        Returns:
            Générateur d'événements de stream.
        """
        adapter = get_adapter(self.spec)
        return adapter.stream(self.spec, session, user_text, images=images)

    def send(self, session: Any, user_text: str | None) -> None:
        """Adaptateur ``SendFn`` : draine le flux normalisé sans rendu.

        Args:
            session: session de chat de l'agent.
            user_text: message utilisateur, ou ``None`` (continuation).
        """
        for _event in self.stream(session, user_text):
            pass

    @property
    def ensured(self) -> bool:
        """Vrai si la disponibilité du provider a déjà été assurée."""
        return self._ensured

    @property
    def owned_lifecycle(self) -> Any | None:
        """Cycle de vie du serveur possédé par ce runtime (``None`` sinon)."""
        lifecycle = self._lifecycle
        if lifecycle is None:
            return None
        if getattr(lifecycle, "owns_server", False):
            return lifecycle
        return None

    def mark_ready(self) -> None:
        """Marque le provider disponible sans lancement possédé (serveur déjà là)."""
        self._ensured = True

    def launch_with_settings(self, settings: ServerSettings) -> None:
        """Lance le serveur local avec les réglages donnés et attend sa readiness.

        Utilisé par la sélection de run config upstream (polystrata) : délègue la
        mécanique de lancement/possession à :class:`ServerLifecycle`.

        Args:
            settings: commande + répertoire de lancement.

        Raises:
            ProviderUnavailableError: lancement ou readiness impossible.
        """
        if self._ensured:
            return
        lifecycle = ServerLifecycle(self.spec.chat_url, settings)
        if not lifecycle.ensure():
            raise ProviderUnavailableError(
                f"provider {self.spec.provider_id!r} : lancement de "
                f"{self.spec.chat_url} impossible ou readiness non atteinte"
            )
        self._lifecycle = lifecycle
        self._ensured = True

    def start_managed(self, settings: ServerSettings) -> None:
        """Démarre un serveur local ``managed`` possédé (ou réutilise l'existant).

        Args:
            settings: commande + répertoire de lancement du provider.

        Raises:
            ProviderUnavailableError: lancement ou readiness impossible.
        """
        if self._ensured:
            return
        lifecycle = ServerLifecycle(self.spec.chat_url, settings)
        if not lifecycle.ensure():
            raise ProviderUnavailableError(
                f"provider {self.spec.provider_id!r} indisponible et lancement "
                f"impossible ({self.spec.chat_url}) — déclarer command/directory "
                f"dans [providers.{self.spec.provider_id}]"
            )
        self._lifecycle = lifecycle
        self._ensured = True

    def stop(self) -> None:
        """Arrête le serveur possédé par ce runtime (jamais un serveur préexistant)."""
        lifecycle = self._lifecycle
        self._lifecycle = None
        self._ensured = False
        if lifecycle is not None:
            lifecycle.stop()


def probe_capacity(capacity_url: str, timeout: float = 2.0) -> int | None:
    """Sonde la capacité de requêtes simultanées d'un provider (``total_slots``).

    Args:
        capacity_url: URL de sonde (ex. ``http://127.0.0.1:8080/props``).
        timeout: délai du GET, en secondes.

    Returns:
        ``total_slots`` s'il est lisible et > 0, sinon ``None`` (jamais d'exception).
    """
    payload = request_json(capacity_url, timeout=timeout)
    slots = payload.get("total_slots") if isinstance(payload, dict) else None
    return int(slots) if isinstance(slots, int) and slots > 0 else None


def probe_models(
    models_url: str, token: str | None = None, timeout: float = 2.0
) -> list[str] | None:
    """Liste les identifiants de modèles d'un provider (inventaire OpenAI/Ollama).

    Args:
        models_url: URL du catalogue (ex. ``http://127.0.0.1:11434/v1/models``).
        token: jeton Bearer optionnel.
        timeout: délai du GET, en secondes.

    Returns:
        Liste des identifiants de modèles, ou ``None`` si l'inventaire est
        illisible/injoignable (jamais d'exception).
    """
    payload = request_json(models_url, token=token, timeout=timeout)
    if payload is None:
        return None
    entries = payload.get("data")
    if not isinstance(entries, list):
        entries = payload.get("models")
    if not isinstance(entries, list):
        return None
    ids: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        ident = entry.get("id", entry.get("name"))
        if isinstance(ident, str) and ident.strip():
            ids.append(ident.strip())
    return ids


def probe_loaded_model(
    models_url: str, token: str | None = None, timeout: float = 2.0
) -> str | None:
    """Résout le modèle effectivement chargé d'un serveur local (alias).

    Lit ``GET {models_url}`` et rend l'identifiant du modèle marqué ``loaded``
    (forme polystrata : ``status.value == "loaded"``) ou, à défaut, l'unique modèle
    exposé. ``None`` si l'inventaire est illisible ou ambigu (ex. catalogue
    multi-modèles) — aucune exception.

    Args:
        models_url: URL du catalogue (ex. ``http://127.0.0.1:8080/v1/models``).
        token: jeton Bearer optionnel.
        timeout: délai du GET, en secondes.

    Returns:
        L'identifiant du modèle chargé, ou ``None``.
    """
    payload = request_json(models_url, token=token, timeout=timeout)
    if payload is None:
        return None
    entries = payload.get("data")
    if not isinstance(entries, list):
        return None
    ids: list[str] = []
    loaded: str | None = None
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        ident = entry.get("id")
        if not isinstance(ident, str) or not ident.strip():
            continue
        ids.append(ident.strip())
        status = entry.get("status")
        status_value = status.get("value") if isinstance(status, dict) else status
        if status_value == "loaded":
            loaded = ident.strip()
    if loaded is not None:
        return loaded
    if len(ids) == 1:
        return ids[0]
    return None


def probe_ready(url: str, timeout: float = 0.5) -> bool:
    """Sonde de disponibilité publique (réponse HTTP obtenue = joignable).

    Args:
        url: URL de sonde (``/health``, ``/api/tags``, ``/models``…).
        timeout: délai du GET, en secondes.

    Returns:
        ``True`` si le serveur répond (y compris une erreur HTTP), ``False`` sinon.
    """
    return _probe_ok(url, timeout=timeout)


def _probe_ok(url: str, timeout: float = 2.0) -> bool:
    """Sonde de disponibilité : vrai si une réponse HTTP est obtenue."""
    return probe_ok(url, timeout=timeout)


class ProviderFactory:
    """Fabrique de sessions d'inférence : résolution, capacités, concurrence.

    Une instance de :class:`ProviderRuntime` par provider utilisé, partagée entre
    agents. Les particularités (URL, clé, champ omis, plafond de concurrence,
    disponibilité) sont absorbées ici ; ``ChatSession`` reste inchangée.

    Args:
        catalog: catalogue validé des providers.
        default_model: modèle par défaut du run (quand la fiche agent n'en fixe pas).
        require_api_keys: exiger la présence de la clé des providers ``remote``
            (``False`` en dry-run).
        env: environnement injectable (défaut : ``os.environ`` après ``.env``).
        capacity_probe: sonde de capacité injectable (défaut : :func:`probe_capacity`).
        token_overrides: jetons explicites par identifiant de provider (surcharges
            CLI historiques), prioritaires sur la variable d'environnement.
        model_override: modèle explicite de surcharge du run (``--model`` CLI),
            prioritaire sur le ``default_model`` d'un provider (mais pas sur le
            ``model`` déclaré par un agent).
        models_probe: sonde d'inventaire des modèles injectable
            (défaut : :func:`probe_models`).
        loaded_model_probe: sonde du modèle chargé d'un serveur local injectable
            (défaut : :func:`probe_loaded_model`).
        thinking_probe: sonde thinking injectable (défaut : adaptateur du provider).
        probe_thinking_enabled: désactiver toute sonde thinking (tests/dry-run).
        fetch_json: GET/POST JSON injectable pour les adaptateurs (défaut :
            :func:`providers_http.request_json`).
        upstream_list: inventaire amont injectable (défaut :
            :func:`core.providers_upstream.list_upstream_models`).
    """

    def __init__(
        self,
        catalog: ProviderCatalog,
        *,
        default_model: str,
        require_api_keys: bool = True,
        env: Mapping[str, str] | None = None,
        capacity_probe: Callable[[str], int | None] | None = None,
        token_overrides: Mapping[str, str] | None = None,
        model_override: str | None = None,
        models_probe: Callable[[str, str | None], list[str] | None] | None = None,
        loaded_model_probe: Callable[[str, str | None], str | None] | None = None,
        thinking_probe: Callable[[ProviderSpec, str, str | None], ThinkingSpec | None]
        | None = None,
        probe_thinking_enabled: bool = True,
        fetch_json: Callable[..., dict[str, Any] | None] | None = None,
        upstream_list: Callable[[str], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.catalog = catalog
        self.default_model = default_model
        self.require_api_keys = require_api_keys
        self._env = dict(env) if env is not None else None
        self._capacity_probe = capacity_probe or probe_capacity
        self._token_overrides = dict(token_overrides or {})
        self._model_override = (model_override or "").strip() or None
        self._models_probe: Callable[[str, str | None], list[str] | None] = (
            models_probe
            if models_probe is not None
            else (lambda url, token: probe_models(url, token))
        )
        self._loaded_model_probe: Callable[[str, str | None], str | None] = (
            loaded_model_probe
            if loaded_model_probe is not None
            else (lambda url, token: probe_loaded_model(url, token))
        )
        self._effective_models: dict[tuple[str, str], str] = {}
        self._runtimes: dict[str, ProviderRuntime] = {}
        self._limits: dict[str, int] = {}
        self._tokens: dict[str, str | None] = {}
        self._thinking: dict[tuple[str, str], ThinkingSpec] = {}
        self._probe_thinking_enabled = probe_thinking_enabled
        self._thinking_probe = thinking_probe
        self._fetch_json: Callable[..., dict[str, Any] | None] = (
            fetch_json if fetch_json is not None else request_json
        )
        self._degradations: dict[tuple[str, str, str], list[str]] = {}
        self._adapter_ctx = AdapterContext(
            token_for=self._token_for,
            probe_ok=lambda url: _probe_ok(url),
            request_json=self._fetch_json,
            models_probe=self._models_probe,
            loaded_model_probe=self._loaded_model_probe,
            capacity_probe=self._capacity_probe,
            upstream_list=(
                upstream_list
                if upstream_list is not None
                else (lambda directory: list_upstream_models(directory))
            ),
            release_local_models=lambda spec: release_ollama_models(spec.base_url),
            release_competing=self._release_competing_local_resources,
            record_effective_model=lambda provider_id, model_id, loaded: (
                self._effective_models.__setitem__((provider_id, model_id), loaded)
            ),
            model_override=self._model_override,
        )

    # --- résolution ---

    def runtime(self, provider_id: str) -> ProviderRuntime:
        """Runtime du provider (créé à la demande, mis en cache).

        Args:
            provider_id: identifiant du provider.

        Returns:
            Le :class:`ProviderRuntime` partagé.

        Raises:
            ProviderConfigError: provider inconnu du catalogue.
        """
        runtime = self._runtimes.get(provider_id)
        if runtime is None:
            runtime = ProviderRuntime(self.catalog.get(provider_id))
            self._runtimes[provider_id] = runtime
        return runtime

    def resolve(self, *, provider: str | None, model: str | None) -> tuple[str, str]:
        """Résout le couple (provider, modèle) effectif d'un agent.

        Ordre de résolution du modèle : ``model`` de l'agent → surcharge explicite du
        run (``--model``) → ``default_model`` du provider → modèle global du run
        (paramètre ``default_model`` de la fabrique, vide par défaut).

        Args:
            provider: provider déclaré par la fiche agent (``None`` = défaut).
            model: modèle déclaré par la fiche agent (``None`` = défaut).

        Returns:
            ``(provider_id, model_id)``.

        Raises:
            ProviderConfigError: provider inconnu ou modèle vide.
        """
        provider_id = provider if provider is not None else self.catalog.default
        spec = self.catalog.get(provider_id)  # valide l'identifiant (erreur explicite)
        model_id = (
            (model or "").strip()
            or (self._model_override or "")
            or (spec.default_model or "").strip()
            or self.default_model.strip()
        )
        if not model_id:
            raise ProviderConfigError(
                f"modèle vide pour le provider {provider_id!r} (agent sans model, "
                "pas de default_model déclaré, et modèle par défaut du run absent)"
            )
        return provider_id, model_id

    def resolve_effective_models(
        self, assignments: Mapping[str, tuple[str, str]]
    ) -> None:
        """Résout les alias de modèles côté serveur local (providers ``managed``).

        Pour un serveur local qui expose le modèle réellement chargé (``/v1/models``
        — polystrata : ``qwen4-35b-a3b-ud-iq4_xs`` alors que l'agent demande l'alias
        ``polystrata``), enregistre la correspondance ``(provider, alias) → modèle
        chargé`` pour l'affichage/traçabilité (:meth:`effective_model`). Best-effort :
        une sonde illisible ou ambiguë laisse le modèle demandé inchangé, et les
        providers non ``managed`` ne sont pas sondés.

        Args:
            assignments: affectations ``handle -> (provider_id, model_id)``.
        """
        per_provider: dict[str, set[str]] = {}
        for provider_id, model_id in assignments.values():
            per_provider.setdefault(provider_id, set()).add(model_id)
        for provider_id, models in per_provider.items():
            spec = self.catalog.get(provider_id)
            if spec.lifecycle != "managed":
                continue
            loaded = get_adapter(spec).probe_loaded_model(
                spec, self._token_for(spec), self._adapter_ctx
            )
            if loaded is None:
                continue
            for model_id in models:
                if model_id != loaded:
                    self._effective_models[(provider_id, model_id)] = loaded

    def effective_model(self, provider_id: str, model_id: str) -> str:
        """Modèle effectif d'un couple (provider, modèle) après résolution d'alias.

        Args:
            provider_id: identifiant du provider.
            model_id: modèle demandé (éventuellement un alias).

        Returns:
            Le modèle chargé résolu s'il existe, sinon ``model_id``.
        """
        return self._effective_models.get((provider_id, model_id), model_id)

    def inventory_models(self, provider_id: str) -> InventoryResult:
        """Inventaire normalisé des modèles d'un provider (adaptateur).

        Args:
            provider_id: identifiant du provider déclaré.

        Returns:
            :class:`InventoryResult` (modèles + erreur structurée éventuelle).

        Raises:
            ProviderConfigError: provider inconnu ou clé API absente (``remote``).
        """
        spec = self.catalog.get(provider_id)
        self._token_for(spec)
        return get_adapter(spec).list_models(spec, self._adapter_ctx)

    def list_models(self, provider_id: str) -> list[ModelDescriptor]:
        """Liste les modèles disponibles d'un provider (descripteurs normalisés).

        Inventaire **sans démarrer de serveur** via l'adaptateur du provider
        (amont, Ollama, OpenCode, catalogue OpenAI).

        Args:
            provider_id: identifiant du provider déclaré.

        Returns:
            Descripteurs de modèles (ordre de l'inventaire, dédupliqués).

        Raises:
            ProviderConfigError: provider inconnu ou clé API absente (``remote``).
            ProviderUnavailableError: inventaire injoignable/illisible ou vide.
        """
        result = self.inventory_models(provider_id)
        if result.error is not None:
            raise ProviderUnavailableError(result.error.message)
        return list(result.models)

    def describe_model(self, provider_id: str, model_id: str) -> ModelDescriptor:
        """Description normalisée d'un modèle (inventaire puis config).

        Args:
            provider_id: identifiant du provider déclaré.
            model_id: identifiant exact du modèle.

        Returns:
            Le :class:`ModelDescriptor`.

        Raises:
            ProviderConfigError: provider inconnu ou clé API absente (``remote``).
        """
        spec = self.catalog.get(provider_id)
        self._token_for(spec)
        return get_adapter(spec).describe_model(spec, model_id, self._adapter_ctx)

    def apply_thinking(
        self,
        session: Any,
        provider_id: str,
        model_id: str,
        *,
        thinking: bool | str | None = None,
    ) -> str | None:
        """Applique une valeur canonique de thinking à une session existante.

        Réutilise le descripteur/sondage et la validation de la fabrique : une
        valeur non supportée lève :class:`ProviderConfigError` (listant les valeurs
        possibles), jamais de repli silencieux.

        Args:
            session: session de chat à mettre à jour (``think``/
                ``reasoning_effort``/``thinking_control``/``thinking``).
            provider_id: identifiant du provider.
            model_id: identifiant du modèle.
            thinking: valeur canonique demandée (``off``/``on``/niveau).

        Returns:
            La valeur canonique appliquée, ou ``None`` si non supportée.
        """
        decision = self.thinking_decision_for(provider_id, model_id, thinking=thinking)
        if decision.degraded:
            self._record_degradation(provider_id, model_id, "thinking", "chatbot")
        session.reasoning_effort = None
        session.think = None
        session.thinking_control = None
        session.thinking = None
        applied = decision.applied
        if applied is not None:
            if decision.param == "think":
                wire = decision.value
                session.think = wire if isinstance(wire, bool) else str(wire)
            elif decision.param == "thinking":
                session.thinking_control = (
                    dict(decision.value) if isinstance(decision.value, dict) else None
                )
            else:
                session.reasoning_effort = str(decision.value)
        session.thinking = applied
        return applied

    # --- clés d'API ---

    def _get_env(self) -> Mapping[str, str]:
        if self._env is not None:
            return self._env
        load_dotenv()
        return os.environ

    def _token_for(self, spec: ProviderSpec) -> str | None:
        if spec.provider_id in self._tokens:
            return self._tokens[spec.provider_id]
        override = self._token_overrides.get(spec.provider_id)
        token: str | None = None
        if override is not None and override.strip():
            token = override.strip()
        elif spec.api_key_env is not None:
            raw = self._get_env().get(spec.api_key_env, "")
            token = raw.strip() or None
        if (
            token is None
            and self.require_api_keys
            and spec.lifecycle == "remote"
            and spec.api_key_env is not None
        ):
            raise ProviderConfigError(
                f"clé API absente : variable {spec.api_key_env} requise pour le "
                f"provider {spec.provider_id!r}"
            )
        self._tokens[spec.provider_id] = token
        return token

    # --- dégradations ---

    def _record_degradation(
        self, provider_id: str, model: str, capability: str, handle: str
    ) -> None:
        key = (provider_id, model, capability)
        agents = self._degradations.setdefault(key, [])
        if handle and handle not in agents:
            agents.append(handle)

    def degradations(self) -> list[Degradation]:
        """Dégradations collectées (dédupliquées, ordre d'apparition).

        Returns:
            Liste des :class:`Degradation` (une par couple provider/modèle/capacité).
        """
        return [
            Degradation(
                provider=provider,
                model=model,
                capability=capability,
                agents=tuple(agents),
            )
            for (provider, model, capability), agents in self._degradations.items()
        ]

    # --- sessions ---

    def build_session(
        self,
        handle: str,
        *,
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
        max_history: int = DEFAULT_MAX_HISTORY,
        temperature: float | None = None,
        seed: int | None = None,
        max_tokens: int | None = None,
        thinking: bool | str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        """Construit la ``ChatSession`` d'un agent, particularités uniformisées.

        Les capacités optionnelles non supportées sont **omises** du payload (champ
        mis à ``None``) et consignées en dégradation ; les capacités essentielles
        sont vérifiées ; la clé est lue par variable d'environnement nommée (jamais
        exposée).

        Args:
            handle: handle de l'agent (pour la traçabilité des dégradations).
            provider: provider déclaré (``None`` = défaut du catalogue).
            model: modèle déclaré (``None`` = modèle par défaut du run).
            system_prompt: prompt système de l'agent.
            max_history: fenêtre d'historique (``ChatSession.max_history``).
            temperature: température demandée (``None`` = non envoyée).
            seed: graine demandée (``None`` = non envoyée).
            max_tokens: plafond de tokens générés par requête.
            thinking: valeur canonique de thinking demandée (booléen ou niveau) ;
                ``None`` = aucun réglage explicite (défaut serveur, sauf
                ``default_thinking`` du provider pour son modèle par défaut).
            tools: payload OpenAI ``tools`` de l'agent.

        Returns:
            La ``ChatSession`` prête à l'emploi.

        Raises:
            ProviderConfigError: provider inconnu, modèle vide, capacité essentielle
                absente, clé API absente (provider ``remote``).
        """
        provider_id, model_id = self.resolve(provider=provider, model=model)
        effective_model_id = self.effective_model(provider_id, model_id)
        spec = self.catalog.get(provider_id)
        caps = resolve_capabilities(spec, model_id)
        missing = [name for name in ESSENTIAL_CAPABILITIES if not getattr(caps, name)]
        if missing:
            raise ProviderConfigError(
                f"capacité(s) essentielle(s) absente(s) pour {provider_id}/{model_id} : "
                f"{missing}"
            )
        token = self._token_for(spec)
        extra_headers: dict[str, str] = {}
        if spec.session_header:
            extra_headers[spec.session_header] = f"ses_{uuid.uuid4().hex}"
        eff_temperature = temperature
        if temperature is not None and not caps.temperature:
            self._record_degradation(provider_id, model_id, "temperature", handle)
            eff_temperature = None
        eff_seed = seed
        if seed is not None and not caps.seed:
            self._record_degradation(provider_id, model_id, "seed", handle)
            eff_seed = None
        want_effort: str | None = None
        want_think: bool | str | None = None
        want_thinking_control: dict[str, str] | None = None
        canonical_thinking: str | None = None
        decision = self.thinking_decision_for(provider_id, model_id, thinking=thinking)
        if decision.degraded:
            self._record_degradation(provider_id, model_id, "thinking", handle)
        if decision.applied is not None:
            canonical_thinking = decision.applied
            if decision.param == "think":
                wire = decision.value
                want_think = wire if isinstance(wire, bool) else str(wire)
            elif decision.param == "thinking":
                want_thinking_control = (
                    dict(decision.value) if isinstance(decision.value, dict) else None
                )
            else:
                want_effort = str(decision.value)
        elif not decision.descriptor.supported:
            self._record_degradation(provider_id, model_id, "thinking", handle)
        return ChatSession(
            url=spec.chat_url,
            model=effective_model_id,
            token=token,
            system_prompt=system_prompt,
            max_history=max_history,
            temperature=eff_temperature,
            seed=eff_seed,
            max_tokens=max_tokens,
            reasoning_effort=want_effort,
            think=want_think,
            thinking=canonical_thinking,
            thinking_control=want_thinking_control,
            tools=list(tools) if tools else [],
            extra_headers=extra_headers,
        )

    # --- envoi normalisé ---

    def stream_fn(self, provider_id: str) -> Callable[..., Iterator[Any]]:
        """Fonction de flux normalisée du provider (pour ``make_guarded_send``).

        Args:
            provider_id: identifiant du provider.

        Returns:
            Callable ``(session, user_text) -> générateur d'événements``.
        """
        return self.runtime(provider_id).stream

    def send_fn(self, provider_id: str) -> Callable[[Any, str | None], None]:
        """Adaptateur ``SendFn`` normalisé du provider.

        Args:
            provider_id: identifiant du provider.

        Returns:
            Callable ``(session, user_text) -> None``.
        """
        return self.runtime(provider_id).send

    def default_model_for(self, provider_id: str) -> str:
        """Modèle par défaut effectif d'un provider (déclaré, sinon défaut du run)."""
        spec = self.catalog.get(provider_id)
        declared = (spec.default_model or "").strip()
        if declared:
            return declared
        override = (self._model_override or "").strip()
        if override:
            return override
        return self.default_model.strip()

    def thinking_decision_for(
        self,
        provider_id: str,
        model_id: str,
        *,
        thinking: bool | str | None = None,
    ) -> ThinkingDecision:
        """Décision thinking complète d'un couple provider/modèle (sonde + défaut)."""
        spec = self.catalog.get(provider_id)
        is_default_model = bool(
            model_id and model_id == self.default_model_for(provider_id)
        )
        allow_probe = thinking is not None or is_default_model
        descriptor = self.thinking_for(provider_id, model_id, allow_probe=allow_probe)
        default_thinking = spec.default_thinking if is_default_model else None
        return resolve_thinking_application(
            descriptor,
            requested=thinking,
            default_thinking=default_thinking,
            is_default_model=is_default_model,
        )

    def thinking_for(
        self, provider_id: str, model_id: str, *, allow_probe: bool = True
    ) -> ThinkingSpec:
        """Descripteur thinking du couple provider/modèle (sonde + cache + fallback)."""
        key = (provider_id, model_id)
        cached = self._thinking.get(key)
        if cached is not None:
            return cached
        spec = self.catalog.get(provider_id)
        adapter = get_adapter(spec)
        result: ThinkingSpec | None = None
        if allow_probe and self._probe_thinking_enabled:
            if self._thinking_probe is not None:
                result = self._thinking_probe(spec, model_id, self._token_for(spec))
            else:
                result = adapter.probe_thinking(spec, model_id, self._token_for(spec))
        if result is None:
            result = adapter.describe_thinking(spec, model_id)
        self._thinking[key] = result
        return result

    # --- concurrence ---

    def concurrency_limit(self, provider_id: str) -> int:
        """Plafond **client** de requêtes simultanées vers un provider.

        ``max_concurrent`` (plafond client déclaré) prioritaire ; sinon sonde
        ``capacity_url`` (résultat positif) ; sinon défaut prudent ``1``. Le
        résultat est mis en cache. À ne pas confondre avec ``parallel`` (slots du
        serveur local lançable, transmis au lancement upstream ``polystrata``).

        Args:
            provider_id: identifiant du provider.

        Returns:
            Le plafond de requêtes en vol (≥ 1).
        """
        if provider_id in self._limits:
            return self._limits[provider_id]
        spec = self.catalog.get(provider_id)
        limit: int | None = spec.max_concurrent
        if limit is None and spec.capacity_url is not None:
            slots = get_adapter(spec).probe_capacity(spec, self._adapter_ctx)
            if slots is not None and slots > 0:
                limit = slots
        value = limit if limit is not None else 1
        self._limits[provider_id] = value
        return value

    def _release_competing_local_resources(self, target_provider_id: str) -> None:
        """Libère les ressources locales concurrentes avant un lancement ``managed``."""
        for provider_id, spec in self.catalog.providers.items():
            if provider_id == target_provider_id:
                continue
            get_adapter(spec).release_competing_resources(spec, self._adapter_ctx)

    # --- garde-fou matériel ---

    def check_local_exclusivity(
        self, assignments: Mapping[str, tuple[str, str]]
    ) -> None:
        """Garde-fou : au plus un couple (provider, modèle) local distinct par run.

        Args:
            assignments: affectations ``handle -> (provider_id, model_id)``.

        Raises:
            ProviderConfigError: plus d'un couple local distinct (y compris deux
                serveurs locaux), avec la liste des couples et agents fautifs.
        """
        local_pairs: dict[tuple[str, str], list[str]] = {}
        for handle, (provider_id, model_id) in assignments.items():
            spec = self.catalog.get(provider_id)
            if resolve_local(spec, model_id):
                local_pairs.setdefault((provider_id, model_id), []).append(handle)
        if len(local_pairs) > 1:
            details = "; ".join(
                f"{provider_id}/{model_id} ({', '.join(agents)})"
                for (provider_id, model_id), agents in sorted(local_pairs.items())
            )
            raise ProviderConfigError(
                "plus d'un couple local distinct dans le run (un seul autorisé, "
                f"fournisseur par défaut compris) : {details}"
            )

    # --- inventaire des modèles ---

    def check_models(self, assignments: Mapping[str, tuple[str, str]]) -> None:
        """Vérifie que chaque modèle demandé existe dans l'inventaire du provider.

        À appeler au démarrage live (après :meth:`ensure_ready`, jamais en dry-run).
        Interroge ``GET {base_url}/models`` (sauf providers ``check_models = false``).
        Un modèle absent lève une erreur explicite invitant à définir un model
        d'agent ou un ``default_model`` présent dans l'inventaire (ex. ``ollama
        list`` pour Ollama).

        Args:
            assignments: affectations ``handle -> (provider_id, model_id)``.

        Raises:
            ProviderUnavailableError: inventaire illisible/injoignable.
            ProviderConfigError: modèle(s) demandé(s) absent(s) de l'inventaire.
        """
        per_provider: dict[str, set[str]] = {}
        for provider_id, model_id in assignments.values():
            per_provider.setdefault(provider_id, set()).add(model_id)
        for provider_id, models in per_provider.items():
            spec = self.catalog.get(provider_id)
            if not spec.check_models:
                continue
            url = _models_url(spec.base_url)
            inventory = self._models_probe(url, self._token_for(spec))
            if inventory is None:
                raise ProviderUnavailableError(
                    f"impossible de lister les modèles du provider {provider_id!r} "
                    f"(GET {url}) — vérifier sa disponibilité ou déclarer "
                    "check_models = false"
                )
            available = set(inventory)
            missing = sorted(m for m in models if m not in available)
            if missing:
                shown = sorted(available)
                preview = ", ".join(shown[:20]) + ("…" if len(shown) > 20 else "")
                raise ProviderConfigError(
                    f"modèle(s) absent(s) du provider {provider_id!r} : {missing} — "
                    f"disponibles : [{preview}] ; définir un model d'agent ou un "
                    "default_model présent dans l'inventaire du provider "
                    "(ex. `ollama list` pour Ollama)"
                )

    # --- disponibilité ---

    def ensure_ready(
        self,
        provider_ids: Iterable[str],
        *,
        models_by_provider: Mapping[str, str] | None = None,
        allow_model_switch: bool = False,
    ) -> None:
        """Assure la disponibilité des providers utilisés (délègue aux adaptateurs).

        Args:
            provider_ids: identifiants des providers utilisés (défaut + agents) ;
                chaque provider est traité une seule fois.
            models_by_provider: modèle demandé par provider (issu des affectations
                du run) — sert p. ex. au choix du run config upstream.
            allow_model_switch: autorise la bascule à chaud (``/api/models/load``)
                d'un serveur local déjà lancé et possédé par l'appelant.

        Raises:
            ProviderConfigError: provider inconnu, clé API absente (``remote``),
                ``default_model`` manquant, modèle absent de l'inventaire ou
                incohérent après lancement.
            ProviderUnavailableError: provider injoignable / lancement impossible /
                inventaire amont indisponible.
        """
        desired_models: Mapping[str, str] = models_by_provider or {}
        for provider_id in dict.fromkeys(provider_ids):
            spec = self.catalog.get(provider_id)
            if spec.api_key_env is not None and self.require_api_keys:
                self._token_for(spec)
            runtime = self.runtime(provider_id)
            get_adapter(spec).ensure_ready(
                spec,
                runtime,
                desired_model=desired_models.get(provider_id),
                allow_model_switch=allow_model_switch,
                ctx=self._adapter_ctx,
            )

    def stop(self) -> None:
        """Arrête les serveurs possédés par les runtimes (idempotent, sûr)."""
        for runtime in self._runtimes.values():
            runtime.stop()
