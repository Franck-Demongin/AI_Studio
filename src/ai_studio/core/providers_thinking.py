"""Descripteur thinking, sondes et traduction payload (PRD-027, PRD-028/T06).

Extrait de ``core.providers`` : résolution canonique, décision d'application,
cache borné, sondes Ollama/OpenCode/Polystrata et dialectes de payload.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ai_studio.core.providers_config import (
    VALID_THINKING_PARAMS,
    ProviderConfigError,
    ProviderSpec,
    ThinkingSpec,
    fallback_thinking_value,
    normalize_thinking_value,
    sort_thinking_values,
)


@dataclass(frozen=True)
class ThinkingDecision:
    """Décision d'application du thinking pour un couple provider/modèle.

    Attributes:
        descriptor: descripteur retenu (sonde, config ou défaut).
        applied: valeur canonique réellement appliquée (``None`` = rien envoyé).
        param: champ wire éventuel (``think``, ``reasoning_effort``, ``thinking``).
        value: valeur wire éventuelle (booléen, texte ou objet ``thinking``).
        degraded: un ``default_thinking`` configuré était incompatible et a été
            dégradé (aucun crash).
    """

    descriptor: ThinkingSpec
    applied: str | None = None
    param: str | None = None
    value: bool | str | dict[str, str] | None = None
    degraded: bool = False


def resolve_thinking_application(
    descriptor: ThinkingSpec,
    *,
    requested: bool | str | None = None,
    default_thinking: str | None = None,
    is_default_model: bool = False,
) -> ThinkingDecision:
    """Décide la valeur canonique thinking effectivement appliquée.

    Priorité : valeur explicitement demandée → ``default_thinking`` du provider
    (modèle par défaut uniquement) → défaut déclaré du descripteur → premier niveau
    non-``off``. Un ``default_thinking`` incompatible est dégradé (``degraded=True``)
    puis remplacé par le défaut du descripteur s'il existe. Une valeur explicitement
    demandée non supportée lève :class:`ProviderConfigError` (jamais de repli
    silencieux).
    """
    candidate: bool | str | None = requested
    from_default = False
    if candidate is None and is_default_model and default_thinking is not None:
        candidate = default_thinking
        from_default = True
    degraded = False
    if candidate is not None:
        try:
            param, value = thinking_payload(descriptor, candidate)
        except ProviderConfigError:
            if requested is not None or not from_default:
                raise
            degraded = True
        else:
            canonical = normalize_thinking_value(candidate)
            return ThinkingDecision(
                descriptor=descriptor,
                applied=canonical,
                param=param,
                value=value,
                degraded=False,
            )
    if is_default_model and descriptor.supported and descriptor.values:
        fallback = descriptor.default
        if fallback not in descriptor.values:
            fallback = fallback_thinking_value(descriptor)
        if fallback is not None and fallback in descriptor.values:
            try:
                param, value = thinking_payload(descriptor, fallback)
            except ProviderConfigError:
                pass
            else:
                return ThinkingDecision(
                    descriptor=descriptor,
                    applied=normalize_thinking_value(fallback),
                    param=param,
                    value=value,
                    degraded=degraded,
                )
    return ThinkingDecision(descriptor=descriptor, degraded=degraded)


def resolve_thinking_descriptor(
    spec: ProviderSpec,
    model: str,
    *,
    token: str | None = None,
    allow_probe: bool = True,
    probe: Callable[..., ThinkingSpec | None] | None = None,
    timeout: float = 2.0,
) -> ThinkingSpec:
    """Résout le descripteur thinking d'un modèle (sonde best-effort puis fallback)."""
    if allow_probe:
        probe_fn = probe or probe_thinking
        probed = probe_fn(spec, model, token, timeout=timeout)
        if probed is not None:
            return probed
    return resolve_thinking(spec, model)


class CachedThinkingResolver:
    """Cache borné de descripteurs thinking (console), clé config/provider/modèle.

    Args:
        ttl: durée de vie d'une entrée, en secondes.
        max_entries: nombre maximal d'entrées conservées.
        clock: horloge injectable (défaut : :func:`time.monotonic`).
    """

    def __init__(
        self,
        *,
        ttl: float = 60.0,
        max_entries: int = 128,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._entries: dict[tuple[Any, ...], tuple[float, ThinkingSpec]] = {}

    @staticmethod
    def _token_fingerprint(token: str | None) -> str:
        if not token:
            return ""
        return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]

    def descriptor(
        self,
        spec: ProviderSpec,
        model: str,
        *,
        token: str | None = None,
        allow_probe: bool = True,
        probe: Callable[..., ThinkingSpec | None] | None = None,
        timeout: float = 2.0,
        extra: Any = None,
    ) -> ThinkingSpec:
        """Rend le descripteur en cache ou le résout puis le mémorise."""
        key = (
            spec.provider_id,
            spec.base_url,
            model,
            self._token_fingerprint(token),
            extra,
        )
        now = self._clock()
        cached = self._entries.get(key)
        if cached is not None and cached[0] > now:
            return cached[1]
        result = resolve_thinking_descriptor(
            spec,
            model,
            token=token,
            allow_probe=allow_probe,
            probe=probe,
            timeout=timeout,
        )
        self._prune(now)
        if len(self._entries) >= self._max_entries and self._entries:
            oldest = min(self._entries, key=lambda item: self._entries[item][0])
            self._entries.pop(oldest, None)
        self._entries[key] = (now + self._ttl, result)
        return result

    def _prune(self, now: float) -> None:
        expired = [key for key, (expiry, _) in self._entries.items() if expiry <= now]
        for key in expired:
            self._entries.pop(key, None)

    def clear(self) -> None:
        """Vide le cache."""
        self._entries.clear()


def resolve_thinking(provider: ProviderSpec, model: str) -> ThinkingSpec:
    """Descripteur thinking déclaratif d'un modèle (délègue à l'adaptateur du kind)."""
    from ai_studio.core.providers_adapters import get_adapter

    return get_adapter(provider).describe_thinking(provider, model)


def thinking_payload(
    spec: ThinkingSpec, requested: bool | str
) -> tuple[str, bool | str | dict[str, str]]:
    """Traduit une valeur canonique vers le dialecte provider (champ, valeur)."""
    canonical = normalize_thinking_value(requested)
    values = ", ".join(spec.values) if spec.values else "aucune"
    if canonical is None:
        raise ProviderConfigError(
            f"valeur thinking invalide {requested!r} — valeurs possibles : {values}"
        )
    if not spec.supported or canonical not in spec.values:
        raise ProviderConfigError(
            f"valeur thinking {canonical!r} non supportée par ce modèle — "
            f"valeurs possibles : {values}"
        )
    param = spec.request_param or "reasoning_effort"
    if param not in VALID_THINKING_PARAMS:
        raise ProviderConfigError(
            f"dialecte thinking inconnu {param!r} — "
            f"attendus : {list(VALID_THINKING_PARAMS)}"
        )
    if param == "think":
        if canonical == "off":
            return param, False
        if canonical == "on":
            return param, True
        return param, canonical
    if param == "thinking":
        if canonical == "off":
            return param, {"type": "disabled"}
        if canonical == "on":
            return param, {"type": "enabled"}
        raise ProviderConfigError(
            f"le modèle attend un thinking à interrupteur (off/on), reçu {canonical!r}"
        )
    if canonical == "off":
        return param, "none"
    if canonical == "on":
        level = spec.default if spec.default not in (None, "off", "on") else "high"
        return param, level
    return param, canonical


def _thinking_from_ollama_show(payload: dict[str, Any]) -> ThinkingSpec | None:
    raw = payload.get("thinking")
    if not isinstance(raw, dict):
        capabilities = payload.get("capabilities")
        if isinstance(capabilities, list) and "thinking" in capabilities:
            return ThinkingSpec(
                supported=True,
                values=("off", "on"),
                request_param="think",
                response_field="reasoning",
                source="probe",
            )
        return ThinkingSpec(supported=False, source="probe")
    raw_values = raw.get("values")
    if not isinstance(raw_values, list):
        return ThinkingSpec(supported=False, source="probe")
    values: list[str] = []
    for item in raw_values:
        normalized = normalize_thinking_value(item)
        if normalized is not None and normalized not in values:
            values.append(normalized)
    ordered = sort_thinking_values(values)
    default = normalize_thinking_value(raw.get("default"))
    if default is not None and default not in ordered:
        default = None
    return ThinkingSpec(
        supported=bool(ordered),
        values=ordered,
        default=default,
        # Ollama local est appelé via son API native /api/chat : ``think`` accepte
        # un booléen (off/on) ou le niveau texte selon le modèle.
        request_param="think",
        response_field="reasoning",
        source="probe",
    )


def thinking_from_opencode_entry(entry: dict[str, Any]) -> ThinkingSpec:
    """Descripteur thinking fidèle aux métadonnées du catalogue OpenCode.

    Les valeurs proposées sont **strictement** celles déclarées par le modèle :
    ``effort`` (dont ``none`` → ``off``) et/ou ``toggle``. Aucun ``off`` n'est
    inventé pour un modèle « always-on » ; un modèle sans effort ni toggle n'a pas
    de réglage sélectionnable (``supported=False``). Le champ de réponse vient de
    ``api.chat-completions.compatibility.reasoning_field`` (défaut
    ``reasoning_content``).
    """
    api = entry.get("api")
    chat_api = api.get("chat-completions") if isinstance(api, dict) else None
    compatibility = (
        chat_api.get("compatibility") if isinstance(chat_api, dict) else None
    )
    raw_field = (
        compatibility.get("reasoning_field")
        if isinstance(compatibility, dict)
        else None
    )
    response_field = (
        raw_field if isinstance(raw_field, str) and raw_field else "reasoning_content"
    )
    raw_caps = entry.get("capabilities")
    caps = raw_caps if isinstance(raw_caps, dict) else {}
    reasoning = caps.get("reasoning")
    if not isinstance(reasoning, dict) or not reasoning.get("supported"):
        return ThinkingSpec(
            supported=False,
            request_param="reasoning_effort",
            response_field=response_field,
            source="probe",
        )
    values: list[str] = []
    raw_effort = reasoning.get("effort")
    has_effort = isinstance(raw_effort, list) and bool(raw_effort)
    if isinstance(raw_effort, list):
        for item in raw_effort:
            normalized = normalize_thinking_value(item)
            if normalized is not None and normalized not in values:
                values.append(normalized)
    toggle = reasoning.get("toggle") is True
    if toggle:
        if "off" not in values:
            values.append("off")
        if not has_effort and "on" not in values:
            values.append("on")
    if not values:
        # Le modèle raisonne mais ne déclare aucun contrôle (ni effort ni toggle) :
        # non réglable, à distinguer d'un modèle sans raisonnement.
        return ThinkingSpec(
            supported=True,
            values=(),
            request_param="reasoning_effort",
            response_field=response_field,
            source="probe",
        )
    ordered = sort_thinking_values(values)
    raw_default = reasoning.get("default")
    if isinstance(raw_default, dict):
        raw_default = raw_default.get("value")
    default = normalize_thinking_value(raw_default) if raw_default is not None else None
    if default is not None and default not in ordered:
        default = None
    # Interrupteur pur (toggle sans effort) : l'API du gateway attend l'objet
    # ``thinking: {type: disabled|enabled}`` (reasoning_effort=none n'y coupe pas).
    request_param = "thinking" if toggle and not has_effort else "reasoning_effort"
    return ThinkingSpec(
        supported=True,
        values=ordered,
        default=default,
        request_param=request_param,
        response_field=response_field,
        source="probe",
    )


def _thinking_from_polystrata_props(payload: dict[str, Any]) -> ThinkingSpec | None:
    raw = payload.get("reasoning_effort")
    if not isinstance(raw, dict):
        return None
    raw_supported = raw.get("supported_efforts")
    if not isinstance(raw_supported, list):
        return None
    values: list[str] = []
    for item in raw_supported:
        normalized = normalize_thinking_value(item)
        if normalized is not None and normalized not in values:
            values.append(normalized)
    if not values:
        return None
    ordered = sort_thinking_values(values)
    default = normalize_thinking_value(raw.get("default_effort"))
    if default is not None and default not in ordered:
        default = None
    return ThinkingSpec(
        supported=True,
        values=ordered,
        default=default,
        request_param="reasoning_effort",
        response_field="reasoning_content",
        source="probe",
    )


def probe_thinking(
    spec: ProviderSpec,
    model: str,
    token: str | None = None,
    *,
    fetch: Callable[..., dict[str, Any] | None] | None = None,
    timeout: float = 2.0,
) -> ThinkingSpec | None:
    """Sonde le descripteur thinking d'un modèle (délègue à l'adaptateur)."""
    from ai_studio.core.providers_adapters import get_adapter

    return get_adapter(spec).probe_thinking(
        spec, model, token, fetch=fetch, timeout=timeout
    )
