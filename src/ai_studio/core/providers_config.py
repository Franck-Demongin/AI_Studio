"""Configuration, types et persistance des providers (PRD-025, PRD-028/T06).

Extrait de ``core.providers`` : constantes, modèles de données, validation TOML,
persistance atomique et helpers de résolution de configuration. ``core.providers``
ré-exporte l'API publique historique.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ai_studio.core.providers_http import derive_url
from ai_studio.core.server_lifecycle import health_url
from ai_studio.core.settings import (
    THINKING_VALUES,
    SettingsError,
    require_settings_file,
    settings_path,
)

#: Chemin par défaut du fichier de settings utilisateur (XDG, cf.
#: :func:`ai_studio.core.settings.settings_path` ; aucun fallback legacy).
PROVIDERS_SETTINGS_PATH = settings_path()

#: Stratégies de cycle de vie d'un provider (ETUDE-008 §3.1).
VALID_LIFECYCLES = ("managed", "external", "remote")

#: Familles d'API supportées (PRD-032) — allowlist du champ ``kind``.
ADAPTER_KINDS = (
    "openai-chat",
    "ollama-native",
    "polystrata",
    "opencode",
    "anthropic-messages",
)

#: Kind par défaut d'un provider (OpenAI Chat Completions générique).
DEFAULT_ADAPTER_KIND = "openai-chat"

#: Capacités essentielles : absentes → refus au chargement (PRD-025 §5.2).
ESSENTIAL_CAPABILITIES = ("streaming", "tools", "usage")

#: Capacités optionnelles : absentes → dégradation signalée dans le bilan du run.
OPTIONAL_CAPABILITIES = ("seed", "temperature")

#: Suffixe (sans tiret obligatoire, en fin de nom) des modèles cloud Ollama.
CLOUD_MODEL_SUFFIX = "cloud"

#: URL du catalogue console OpenCode (source des métadonnées thinking/modèles).
OPENCODE_CONSOLE_MODELS_URL = "https://opencode.ai/console/api/v1/models"

#: Clés connues d'une déclaration ``[providers.<id>]`` (fail-fast sur l'inconnue).
_PROVIDER_KEYS = frozenset(
    {
        "kind",
        "base_url",
        "api_key_env",
        "max_concurrent",
        "parallel",
        "capacity_url",
        "probe_url",
        "lifecycle",
        "command",
        "directory",
        "local",
        "default_model",
        "default_thinking",
        "check_models",
        "session_header",
        "capabilities",
        "models",
    }
)

#: Surface utilisateur d'une déclaration ``[providers.<id>]`` (PRD-033) : ce que
#: l'utilisateur connaît et renseigne (URL, clé, modèle, options simples).
SURFACE_PROVIDER_KEYS = frozenset(
    {
        "kind",
        "base_url",
        "api_key_env",
        "default_model",
        "default_thinking",
        "max_concurrent",
        "parallel",
        "directory",
        "command",
    }
)

#: Overrides avancés (dérivés par défaut du ``kind`` ; surcharge exceptionnelle).
ADVANCED_PROVIDER_KEYS = _PROVIDER_KEYS - SURFACE_PROVIDER_KEYS

#: Clés connues d'une table ``capabilities`` (provider ou modèle).
_CAPABILITY_KEYS = (
    frozenset(ESSENTIAL_CAPABILITIES)
    | frozenset(OPTIONAL_CAPABILITIES)
    | frozenset({"thinking"})
)

#: Clés connues d'une table ``thinking`` (descripteur configurable).
_THINKING_KEYS = frozenset(
    {"supported", "values", "default", "request_param", "response_field"}
)

#: Clés connues d'une surcharge ``[providers.<id>.models.<nom>]``.
_MODEL_KEYS = frozenset({"local", "capabilities"})


class ProviderConfigError(Exception):
    """Configuration de providers invalide (échec explicite au chargement)."""


class ProviderUnavailableError(Exception):
    """Provider indisponible au démarrage (clé absente, sonde, lancement)."""


#: Dialectes de requête supportés pour le thinking.
VALID_THINKING_PARAMS = ("think", "reasoning_effort", "thinking")


@dataclass(frozen=True)
class CapabilitiesSpec:
    """Capacités d'un provider (ou d'un modèle) vis-à-vis du contrat OpenAI.

    Attributes:
        streaming: streaming SSE supporté (essentiel).
        tools: appels d'outils ``tool_calls`` supportés (essentiel).
        usage: compteurs de tokens ``usage`` renvoyés (essentiel).
        seed: graine de génération supportée (optionnel).
        temperature: température de génération supportée (optionnel).
        thinking: descripteur unique du raisonnement (``None`` = non supporté).
    """

    streaming: bool = True
    tools: bool = True
    usage: bool = True
    seed: bool = False
    temperature: bool = True
    thinking: ThinkingSpec | None = None


def normalize_thinking_value(value: Any) -> str | None:
    """Normalise une valeur de thinking (booléen ou texte) en valeur canonique."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if not isinstance(value, str):
        return None
    key = value.strip().lower()
    if not key:
        return None
    if key in ("off", "none", "false", "disabled", "0"):
        return "off"
    if key in ("on", "true", "enabled", "1"):
        return "on"
    return key if key in THINKING_VALUES else None


def sort_thinking_values(values: Any) -> tuple[str, ...]:
    """Trie les valeurs canoniques de thinking dans l'ordre d'affichage stable.

    L'ordre canonique est ``off``, ``on``, ``minimal``, ``low``, ``medium``,
    ``high``, ``xhigh``, ``max`` : un modèle booléen affiche ``désactivé`` puis
    ``activé``, un modèle à niveaux affiche les paliers croissants quel que soit
    l'ordre renvoyé par la sonde/le catalogue.
    """
    known = {str(value) for value in values}
    return tuple(value for value in THINKING_VALUES if value in known)


@dataclass(frozen=True)
class ThinkingSpec:
    """Descripteur normalisé du thinking d'un modèle (PRD-027/TICKET-01).

    Attributes:
        supported: le modèle raisonne-t-il (thinking) ; ``values`` vide signifie
            « raisonnement non réglable » (aucun niveau déclaré).
        values: valeurs canoniques acceptées (``off``/``on`` ou niveaux).
        default: valeur par défaut du modèle (canonique), si connue.
        request_param: champ de requête à utiliser (``think``, ``reasoning_effort``
            ou ``thinking`` pour un objet ``{"type": "disabled"/"enabled"}``).
        response_field: champ de réponse portant le CoT (``reasoning_content``/``reasoning``).
        source: provenance (``probe``, ``config`` ou ``default``).
    """

    supported: bool = False
    values: tuple[str, ...] = ()
    default: str | None = None
    request_param: str | None = None
    response_field: str | None = None
    source: str = "default"


def fallback_thinking_value(spec: ThinkingSpec) -> str | None:
    """Valeur par défaut affichable/appliquée quand le modèle n'en déclare pas.

    Choisit le premier niveau non-``off`` (pour ne pas désactiver silencieusement
    un modèle à interrupteur), sinon ``off``, sinon ``None`` si aucun réglage.
    """
    if not spec.supported or not spec.values:
        return None
    for value in spec.values:
        if value != "off":
            return value
    return spec.values[0]


def thinking_to_dict(spec: ThinkingSpec) -> dict[str, Any]:
    """Sérialise un :class:`ThinkingSpec` pour l'API/le catalogue."""
    return {
        "supported": spec.supported,
        "values": list(spec.values),
        "default": spec.default,
        "request_param": spec.request_param,
        "response_field": spec.response_field,
        "source": spec.source,
    }


@dataclass(frozen=True)
class ModelSpec:
    """Surcharges d'un modèle déclaré (``models.<nom>``).

    Attributes:
        local: localité explicite du modèle (``None`` = non déclarée, résolue par
            ``resolve_local``).
        capabilities: capacités effectives du modèle (déjà fusionnées avec celles du
            provider).
    """

    local: bool | None = None
    capabilities: CapabilitiesSpec = field(default_factory=CapabilitiesSpec)


@dataclass(frozen=True)
class ProviderSpec:
    """Déclaration complète d'un provider d'inférence.

    Attributes:
        provider_id: identifiant de la déclaration (clé ``[providers.<id>]``).
        base_url: URL racine de l'API OpenAI (ex. ``https://ollama.com/v1``) ou URL
            complète historique ``…/chat/completions``.
        kind: famille d'API / adaptateur (``openai-chat`` par défaut, allowlist
            :data:`ADAPTER_KINDS`).
        lifecycle: stratégie de cycle de vie (``managed`` | ``external`` | ``remote``).
        api_key_env: nom de la variable d'environnement portant la clé Bearer
            (``None`` = pas de clé déclarée).
        max_concurrent: plafond **client** de requêtes simultanées vers ce provider
            (``None`` = non fixé : sonde de capacité ou 1).
        parallel: nombre de slots du **serveur local lançable** (argument
            ``--parallel N`` du lancement upstream, réservé à ``kind = "polystrata"``
            et ``lifecycle = "managed"`` ; ``None`` = valeur du run config).
        capacity_url: URL de sonde de capacité (ex. ``/props`` de polystrata).
        probe_url: URL de sonde de disponibilité.
        command: commande de lancement (stratégie ``managed``).
        directory: répertoire de lancement (stratégie ``managed``).
        local: localité par défaut du provider (``None`` = non déclarée).
        default_model: modèle par défaut du provider (``None`` = modèle global du run).
        default_thinking: valeur canonique de thinking pour le modèle par défaut
            (``None`` = défaut serveur / ne rien envoyer).
        check_models: vérifier au démarrage live la présence des modèles demandés
            dans l'inventaire du provider (``GET {base_url}/models``) ; ``False``
            pour les providers dont l'inventaire OpenAI est incomplet (polystrata :
            ``/v1/models`` ne liste que le modèle chargé, C-001).
        session_header: nom d'un en-tête dans lequel la fabrique place un ID de
            session stable par conversation (ex. ``x-opencode-session`` requis par
            OpenCode Go ; ``None`` = aucun en-tête de session).
        capabilities: capacités par défaut du provider.
        models: surcharges déclarées par nom de modèle.
    """

    provider_id: str
    base_url: str
    lifecycle: str
    kind: str = DEFAULT_ADAPTER_KIND
    api_key_env: str | None = None
    max_concurrent: int | None = None
    parallel: int | None = None
    capacity_url: str | None = None
    probe_url: str | None = None
    command: tuple[str, ...] | None = None
    directory: str | None = None
    local: bool | None = None
    default_model: str | None = None
    default_thinking: str | None = None
    check_models: bool = True
    session_header: str | None = None
    capabilities: CapabilitiesSpec = field(default_factory=CapabilitiesSpec)
    models: Mapping[str, ModelSpec] = field(default_factory=dict)

    @property
    def chat_url(self) -> str:
        """URL complète du endpoint ``/chat/completions`` du provider.

        Une ``base_url`` racine (ex. ``https://ollama.com/v1``) reçoit le chemin
        ``/chat/completions`` ; une URL complète se terminant par
        ``/chat/completions`` est conservée telle quelle.

        Returns:
            URL du endpoint chat/completions.
        """
        return _chat_url(self.base_url)

    @property
    def models_url(self) -> str:
        """URL d'inventaire OpenAI ``/models`` du provider (dérivée de ``base_url``)."""
        return _models_url(self.base_url)

    def with_base_url(self, base_url: str) -> ProviderSpec:
        """Copie de la déclaration avec une nouvelle ``base_url`` (surcharge CLI).

        Les sondes dérivées (``probe_url`` ``/health`` et ``capacity_url``
        ``/props``) sont recalculées depuis la nouvelle URL.

        Args:
            base_url: nouvelle URL racine (ou URL complète chat/completions).

        Returns:
            La déclaration mise à jour.
        """
        chat = _chat_url(base_url)
        return replace(
            self,
            base_url=base_url,
            probe_url=health_url(chat),
            capacity_url=_props_url(chat),
        )


@dataclass(frozen=True)
class ProviderCatalog:
    """Catalogue validé des providers déclarés + provider par défaut.

    Attributes:
        default: identifiant du provider par défaut du run.
        providers: déclarations indexées par identifiant.
    """

    default: str
    providers: Mapping[str, ProviderSpec]

    def get(self, provider_id: str) -> ProviderSpec:
        """Rend la déclaration d'un provider.

        Args:
            provider_id: identifiant du provider demandé.

        Returns:
            La déclaration correspondante.

        Raises:
            ProviderConfigError: identifiant inconnu du catalogue.
        """
        try:
            return self.providers[provider_id]
        except KeyError:
            raise ProviderConfigError(
                f"provider inconnu : {provider_id!r} "
                f"(déclarés : {sorted(self.providers)})"
            ) from None

    @property
    def default_provider(self) -> ProviderSpec:
        """Déclaration du provider par défaut.

        Returns:
            Le :class:`ProviderSpec` désigné par ``default``.
        """
        return self.get(self.default)


def resolve_capabilities(provider: ProviderSpec, model: str) -> CapabilitiesSpec:
    """Capacités effectives d'un couple (provider, modèle).

    Args:
        provider: déclaration du provider.
        model: identifiant du modèle.

    Returns:
        Les capacités déclarées pour ce modèle si une surcharge existe, sinon les
        capacités par défaut du provider.
    """
    model_spec = provider.models.get(model)
    if model_spec is not None:
        return model_spec.capabilities
    return provider.capabilities


def resolve_local(provider: ProviderSpec, model: str) -> bool:
    """Localité d'un couple (provider, modèle) — décision PRD-025 §5.4.

    Ordre de résolution : attribut ``local`` explicite du modèle déclaré → suffixe
    ``cloud`` en fin de nom (→ cloud, non local) → attribut ``local`` du provider →
    défaut prudent ``True`` (un provider inconnu consomme le slot local).

    Args:
        provider: déclaration du provider.
        model: identifiant du modèle.

    Returns:
        ``True`` si le couple consomme l'unique slot de modèle local du run.
    """
    model_spec = provider.models.get(model)
    if model_spec is not None and model_spec.local is not None:
        return model_spec.local
    if model.endswith(CLOUD_MODEL_SUFFIX):
        return False
    if provider.local is not None:
        return provider.local
    return True


def _providers_example() -> str:
    """Exemple minimal de section ``[providers]`` pour les messages d'erreur."""
    return (
        '[providers]\ndefault = "ollama"\n\n'
        "[providers.ollama]\n"
        'kind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'default_model = "gemma4:e4b"\n\n'
        "[providers.polystrata]\n"
        'kind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'directory = "/chemin/vers/PolyStrata"\n'
        'default_model = "qwen4-35b-a3b-ud-iq4_xs"'
    )


def load_providers_config(
    path: Path = PROVIDERS_SETTINGS_PATH,
    *,
    env: Mapping[str, str] | None = None,
) -> ProviderCatalog:
    """Charge et valide la section ``[providers]`` d'un fichier de settings TOML.

    La section ``[providers]`` est **obligatoire** et doit déclarer au moins un
    provider ; chaque déclaration ``[providers.<id>]`` exige ``kind`` (allowlist
    :data:`ADAPTER_KINDS`). Les défauts de la famille d'API (``base_url`` éventuel,
    ``lifecycle``, sondes dérivées, ``check_models``, ``local``,
    ``session_header``, capacités) viennent de l'adaptateur du ``kind`` et sont
    surchargés par les clés déclarées. ``[providers].default`` est requis s'il y
    a plusieurs providers ; il est auto-sélectionné s'il n'y en a qu'un. Toute
    clé inconnue, valeur de mauvais type, ``kind`` manquant/inconnu, capacité
    essentielle absente ou ``default`` inconnu lève :class:`ProviderConfigError`.

    Args:
        path: chemin du fichier ``settings.toml``.
        env: environnement injectable (conservé pour compatibilité d'appel ;
            aucune configuration provider n'est lue dans l'environnement).

    Returns:
        Le catalogue validé (au moins un provider).

    Raises:
        ProviderConfigError: fichier absent/illisible, ``[providers]`` absente ou
            vide, déclaration invalide, ``kind`` manquant/inconnu ou ``default``
            inconnu/ambigu.
    """
    _ = env  # aucune configuration provider lue dans l'environnement
    try:
        path = require_settings_file(path)
    except SettingsError as exc:
        raise ProviderConfigError(
            f"{exc}\nla section [providers] est obligatoire, "
            f"par exemple :\n{_providers_example()}"
        ) from exc
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise ProviderConfigError(f"settings illisible ({path}) : {exc}") from exc
    legacy_server = isinstance(data.get("server"), dict)
    table = data.get("providers")
    if table is None:
        hint = (
            " (la clé legacy [server] n'est plus prise en charge)"
            if legacy_server
            else ""
        )
        raise ProviderConfigError(
            f"section [providers] absente de {path}{hint} — déclarer les providers, "
            f"par exemple :\n{_providers_example()}"
        )
    if not isinstance(table, dict):
        raise ProviderConfigError(
            f"[providers] : table attendue (reçu {type(table).__name__})"
        )
    declared_default: str | None = None
    if "default" in table:
        declared_default = _expect_str(table["default"], "providers.default")
    providers: dict[str, ProviderSpec] = {}
    for provider_id, provider_table in table.items():
        if provider_id == "default":
            continue
        pid = str(provider_id)
        providers[pid] = _parse_provider_table(
            pid, provider_table, context=f"providers.{provider_id}"
        )
    if not providers:
        raise ProviderConfigError(
            f"[providers] : aucun provider déclaré dans {path} — ajouter au moins "
            f"une déclaration, par exemple :\n{_providers_example()}"
        )
    if declared_default is not None:
        default = declared_default
    elif len(providers) == 1:
        default = next(iter(providers))
    else:
        raise ProviderConfigError(
            "[providers].default : clé requise quand plusieurs providers sont "
            f"déclarés (déclarés : {sorted(providers)})"
        )
    if default not in providers:
        raise ProviderConfigError(
            f"providers.default : provider inconnu {default!r} "
            f"(déclarés : {sorted(providers)})"
        )
    return ProviderCatalog(default=default, providers=providers)


@dataclass(frozen=True)
class ProviderExplanation:
    """Configuration résolue d'un provider + source de chaque valeur.

    Attributes:
        provider_id: identifiant déclaré.
        is_default: provider par défaut du catalogue.
        spec: déclaration résolue (défauts du ``kind`` inclus).
        sources: champ → source lisible (``settings.toml``, ``défaut kind``,
            ``dérivé kind``, ``défaut (suffixe cloud)`` ou ``—``).
    """

    provider_id: str
    is_default: bool
    spec: ProviderSpec
    sources: Mapping[str, str]


def explain_providers_config(
    path: Path = PROVIDERS_SETTINGS_PATH,
    *,
    env: Mapping[str, str] | None = None,
) -> list[ProviderExplanation]:
    """Configuration résolue des providers + source de chaque valeur (sans réseau).

    Args:
        path: chemin du fichier ``settings.toml``.
        env: environnement injectable (transmis au chargement).

    Returns:
        Une :class:`ProviderExplanation` par provider déclaré (ordre du fichier,
        défaut signalé).

    Raises:
        ProviderConfigError: configuration invalide (cf. :func:`load_providers_config`).
    """
    from ai_studio.core.providers_adapters import adapter_defaults

    catalog = load_providers_config(path, env=env)
    raw_table: Mapping[str, Any] = {}
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
        raw_providers = data.get("providers")
        if isinstance(raw_providers, dict):
            raw_table = raw_providers
    except (tomllib.TOMLDecodeError, OSError):
        raw_table = {}

    def source(
        table: Mapping[str, Any],
        user_key: str,
        *,
        default_kind: bool = False,
        derived_kind: bool = False,
        fallback: str = "—",
    ) -> str:
        if user_key in table:
            return "settings.toml"
        if derived_kind:
            return "dérivé kind"
        if default_kind:
            return "défaut kind"
        return fallback

    explanations: list[ProviderExplanation] = []
    for provider_id, spec in catalog.providers.items():
        table_raw = raw_table.get(provider_id)
        table: Mapping[str, Any] = table_raw if isinstance(table_raw, dict) else {}
        defaults = adapter_defaults(spec.kind)
        has_models = (
            bool(table.get("models"))
            if isinstance(table.get("models"), dict)
            else "models" in table
        )
        sources: dict[str, str] = {
            "kind": source(table, "kind", fallback="settings.toml"),
            "base_url": source(
                table, "base_url", default_kind=defaults.base_url is not None
            ),
            "lifecycle": source(table, "lifecycle", default_kind=True),
            "api_key_env": source(table, "api_key_env"),
            "default_model": source(table, "default_model"),
            "default_thinking": source(table, "default_thinking"),
            "max_concurrent": source(table, "max_concurrent"),
            "parallel": source(table, "parallel"),
            "directory": source(table, "directory"),
            "command": source(table, "command"),
            "probe_url": source(
                table, "probe_url", derived_kind=defaults.probe_path is not None
            ),
            "capacity_url": source(
                table,
                "capacity_url",
                derived_kind=defaults.capacity_path is not None,
            ),
            "check_models": source(table, "check_models", default_kind=True),
            "local": source(
                table,
                "local",
                default_kind=defaults.local is not None,
                fallback="défaut (suffixe cloud)",
            ),
            "session_header": source(
                table,
                "session_header",
                default_kind=defaults.session_header is not None,
            ),
            "capabilities": "settings.toml"
            if "capabilities" in table
            else "défaut kind",
            "models": "settings.toml" if has_models else "—",
        }
        explanations.append(
            ProviderExplanation(
                provider_id=provider_id,
                is_default=provider_id == catalog.default,
                spec=spec,
                sources=sources,
            )
        )
    return explanations


def _chat_url(base_url: str) -> str:
    """Normalise une ``base_url`` en URL ``/chat/completions``."""
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _props_url(chat_url: str) -> str:
    """Dérive l'URL de capacité ``/props`` (llama.cpp) de l'URL chat."""
    return derive_url(chat_url, "/props")


def _models_url(base_url: str) -> str:
    """Dérive l'URL d'inventaire OpenAI ``/models`` depuis la ``base_url``."""
    base = base_url.strip().rstrip("/").removesuffix("/chat/completions")
    return f"{base}/models"


def _toml_key(key: str) -> str:
    """Clé TOML nue si possible, sinon chaîne entre guillemets."""
    if re.fullmatch(r"[A-Za-z0-9_-]+", key):
        return key
    return json.dumps(key, ensure_ascii=False)


def _header_keys(line: str) -> tuple[str, ...] | None:
    """Clés d'un en-tête de table TOML (``[providers.polystrata]``)."""
    stripped = line.strip()
    if not stripped.startswith("[") or stripped.startswith("[["):
        return None
    try:
        parsed = tomllib.loads(stripped)
    except tomllib.TOMLDecodeError:
        return None
    keys: list[str] = []
    node: object = parsed
    while isinstance(node, dict) and len(node) == 1:
        key, node = next(iter(node.items()))
        keys.append(str(key))
    return tuple(keys) if keys else None


def _set_table_value(
    lines: list[str], table: tuple[str, ...], key: str, value: str
) -> list[str]:
    """Remplace/insère une clé dans une table TOML sans réécrire le reste."""
    headers: list[tuple[int, tuple[str, ...]]] = []
    for index, line in enumerate(lines):
        keys = _header_keys(line)
        if keys is not None:
            headers.append((index, keys))
    target_header: int | None = None
    start = -1
    end = len(lines)
    for pos, (index, keys) in enumerate(headers):
        if keys == table:
            target_header = index
            start = index + 1
            end = headers[pos + 1][0] if pos + 1 < len(headers) else len(lines)
            break
    escaped = json.dumps(value, ensure_ascii=False)
    if target_header is None:
        if lines and lines[-1].strip():
            lines = [*lines, ""]
        header = (
            "[providers]"
            if table == ("providers",)
            else (f"[providers.{_toml_key(table[1])}]")
        )
        return [*lines, header, f"{key} = {escaped}"]
    key_re = re.compile(rf"^\s*{re.escape(key)}\s*=")
    for index in range(start, end):
        if key_re.match(lines[index]):
            indent = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
            lines[index] = f"{indent}{key} = {escaped}"
            return lines
    insert_at = start
    lines.insert(insert_at, f"{key} = {escaped}")
    return lines


def _remove_table_value(
    lines: list[str], table: tuple[str, ...], key: str
) -> list[str]:
    """Supprime une clé d'une table TOML si présente."""
    headers: list[tuple[int, tuple[str, ...]]] = []
    for index, line in enumerate(lines):
        keys = _header_keys(line)
        if keys is not None:
            headers.append((index, keys))
    for pos, (index, keys) in enumerate(headers):
        if keys != table:
            continue
        start = index + 1
        end = headers[pos + 1][0] if pos + 1 < len(headers) else len(lines)
        key_re = re.compile(rf"^\s*{re.escape(key)}\s*=")
        for line_index in range(start, end):
            if key_re.match(lines[line_index]):
                del lines[line_index]
                return lines
        return lines
    return lines


def _table_has_value(lines: list[str], table: tuple[str, ...], key: str) -> bool:
    """Vrai si ``key`` est déjà présente dans la table TOML ``table``."""
    headers: list[tuple[int, tuple[str, ...]]] = []
    for index, line in enumerate(lines):
        keys = _header_keys(line)
        if keys is not None:
            headers.append((index, keys))
    for pos, (index, keys) in enumerate(headers):
        if keys != table:
            continue
        end = headers[pos + 1][0] if pos + 1 < len(headers) else len(lines)
        key_re = re.compile(rf"^\s*{re.escape(key)}\s*=")
        return any(key_re.match(lines[i]) for i in range(index + 1, end))
    return False


def update_default_inference(
    provider_id: str,
    model_id: str,
    *,
    kind: str | None = None,
    path: Path = PROVIDERS_SETTINGS_PATH,
    default_thinking: str | None = None,
    update_thinking: bool = False,
) -> None:
    """Écrit ``[providers].default`` et ``default_model`` du provider atomiquement.

    Les autres sections/clés et commentaires du fichier sont préservés ; le résultat
    est validé avant remplacement. En cas d'échec, le fichier d'origine reste intact.

    Args:
        provider_id: identifiant du provider déclaré.
        model_id: modèle par défaut du provider.
        kind: kind à écrire si la déclaration n'en a pas encore (défaut
            ``openai-chat`` pour une création ; un kind existant est préservé).
        path: chemin de ``settings.toml``.
        default_thinking: valeur canonique de thinking à écrire (si
            ``update_thinking``).
        update_thinking: mettre à jour/supprimer ``default_thinking`` du provider.

    Raises:
        ProviderConfigError: valeurs invalides ou résultat TOML/config invalide.
    """
    provider_id = provider_id.strip()
    model_id = model_id.strip()
    if not provider_id or not model_id:
        raise ProviderConfigError("provider et modèle par défaut non vides requis")
    if path.exists():
        try:
            original = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ProviderConfigError(f"settings illisible ({path}) : {exc}") from exc
    else:
        original = ""
    lines = _set_table_value(
        original.splitlines(), ("providers",), "default", provider_id
    )
    if kind is not None or not _table_has_value(
        lines, ("providers", provider_id), "kind"
    ):
        lines = _set_table_value(
            lines,
            ("providers", provider_id),
            "kind",
            kind or "openai-chat",
        )
    lines = _set_table_value(
        lines, ("providers", provider_id), "default_model", model_id
    )
    if update_thinking:
        if default_thinking is None:
            lines = _remove_table_value(
                lines, ("providers", provider_id), "default_thinking"
            )
        else:
            lines = _set_table_value(
                lines,
                ("providers", provider_id),
                "default_thinking",
                default_thinking,
            )
    new_text = "\n".join(lines).rstrip() + "\n"
    try:
        tomllib.loads(new_text)
    except tomllib.TOMLDecodeError as exc:
        raise ProviderConfigError(f"settings produit invalide : {exc}") from exc
    write_text_atomic(path, new_text, validate=load_providers_config)


def write_text_atomic(
    path: Path,
    text: str,
    *,
    validate: Callable[[Path], object] | None = None,
) -> None:
    """Écrit un fichier texte atomiquement (temp + fsync + validation + remplacement).

    Args:
        path: chemin cible.
        text: contenu complet à écrire.
        validate: validation optionnelle appelée sur le fichier temporaire avant
            remplacement.

    Raises:
        ProviderConfigError: validation en échec ou écriture/remplacement impossible.
    """
    temp_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if validate is not None:
            validate(temp_path)
        try:
            os.chmod(temp_path, path.stat().st_mode)
        except OSError:
            pass
        os.replace(temp_path, path)
    except ProviderConfigError:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise ProviderConfigError(f"écriture settings impossible : {exc}") from exc


def _expect_str(value: Any, context: str) -> str:
    """Valide une chaîne non vide (espaces retirés)."""
    if not isinstance(value, str) or not value.strip():
        raise ProviderConfigError(
            f"{context} : chaîne non vide attendue (reçu {value!r})"
        )
    return value.strip()


def _expect_bool(value: Any, context: str) -> bool:
    """Valide un booléen strict."""
    if not isinstance(value, bool):
        raise ProviderConfigError(f"{context} : booléen attendu (reçu {value!r})")
    return value


def _expect_positive_int(value: Any, context: str) -> int:
    """Valide un entier strictement positif (booléens refusés)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ProviderConfigError(f"{context} : entier ≥ 1 attendu (reçu {value!r})")
    return value


def _expect_parallel(value: Any, context: str) -> int:
    """Valide un nombre de slots parallèles (entier 1..1024)."""
    parsed = _expect_positive_int(value, context)
    if parsed > 1024:
        raise ProviderConfigError(f"{context} : entier dans 1..1024 attendu")
    return parsed


def _reject_unknown(
    table: Mapping[str, Any], known: frozenset[str], context: str
) -> None:
    """Refuse toute clé inconnue d'une table (fail-fast, aucun ignor silencieux)."""
    unknown = sorted(set(table) - known)
    if unknown:
        raise ProviderConfigError(
            f"{context} : clé(s) inconnue(s) {unknown} — attendues : {sorted(known)}"
        )


def _parse_thinking(
    table: Any, context: str, *, base: ThinkingSpec | None = None
) -> ThinkingSpec | None:
    """Valide une table ``thinking`` (descripteur configurable, fallback)."""
    if table is None:
        return base
    if not isinstance(table, dict):
        raise ProviderConfigError(
            f"{context} : table attendue (reçu {type(table).__name__})"
        )
    _reject_unknown(table, _THINKING_KEYS, context)
    supported = (
        _expect_bool(table["supported"], f"{context}.supported")
        if "supported" in table
        else (base.supported if base is not None else True)
    )
    raw_values = table.get("values")
    if raw_values is None:
        values = base.values if base is not None else ()
    else:
        if not isinstance(raw_values, list) or not raw_values:
            raise ProviderConfigError(f"{context}.values : liste non vide attendue")
        normalized_values: list[str] = []
        for raw in raw_values:
            normalized = normalize_thinking_value(raw)
            if normalized is None:
                raise ProviderConfigError(
                    f"{context}.values : valeur de thinking invalide {raw!r}"
                )
            if normalized not in normalized_values:
                normalized_values.append(normalized)
        values = sort_thinking_values(normalized_values)
    if supported and not values:
        raise ProviderConfigError(
            f"{context}.values : valeurs requises quand supported = true"
        )
    if not supported:
        values = ()
    default_raw = table.get("default", base.default if base is not None else None)
    default = normalize_thinking_value(default_raw) if default_raw is not None else None
    if default is not None and default not in values:
        raise ProviderConfigError(
            f"{context}.default : {default!r} absent de values {list(values)}"
        )
    request_param = (
        _expect_str(table["request_param"], f"{context}.request_param")
        if "request_param" in table
        else (base.request_param if base is not None else "reasoning_effort")
    )
    if request_param is not None and request_param not in VALID_THINKING_PARAMS:
        raise ProviderConfigError(
            f"{context}.request_param : {request_param!r} invalide — "
            f"attendus : {list(VALID_THINKING_PARAMS)}"
        )
    response_field = (
        _expect_str(table["response_field"], f"{context}.response_field")
        if "response_field" in table
        else (base.response_field if base is not None else "reasoning_content")
    )
    return ThinkingSpec(
        supported=supported,
        values=values,
        default=default,
        request_param=request_param,
        response_field=response_field,
        source="config",
    )


def _parse_capabilities(
    table: Any,
    context: str,
    *,
    base: CapabilitiesSpec | None = None,
) -> CapabilitiesSpec:
    """Valide une table ``capabilities`` (fusionnée sur ``base``).

    Args:
        table: table TOML (``None`` = absente → ``base`` inchangée).
        context: préfixe lisible pour les messages d'erreur.
        base: capacités de départ (défaut : ``CapabilitiesSpec()``).

    Returns:
        Les capacités effectives.

    Raises:
        ProviderConfigError: table malformée, clé inconnue, non-booléen ou capacité
            essentielle déclarée ``False``.
    """
    base_spec = CapabilitiesSpec() if base is None else base
    if table is None:
        return base_spec
    if not isinstance(table, dict):
        raise ProviderConfigError(
            f"{context} : table attendue (reçu {type(table).__name__})"
        )
    legacy = sorted(key for key in table if key in ("reasoning", "reasoning_effort"))
    if legacy:
        raise ProviderConfigError(
            f"{context} : clé(s) legacy supprimée(s) {legacy} — déclarer à la "
            "place un descripteur thinking, par exemple :\n"
            f"[{context.replace('.', '.')}.thinking]\n"
            "supported = true\n"
            'values = ["off", "low", "medium", "high"]\n'
            'request_param = "reasoning_effort"\n'
            'response_field = "reasoning_content"'
        )
    _reject_unknown(table, _CAPABILITY_KEYS, context)
    values: dict[str, bool] = {
        "streaming": base_spec.streaming,
        "tools": base_spec.tools,
        "usage": base_spec.usage,
        "seed": base_spec.seed,
        "temperature": base_spec.temperature,
    }
    thinking = base_spec.thinking
    for key, raw in table.items():
        if key == "thinking":
            thinking = _parse_thinking(raw, f"{context}.thinking", base=thinking)
            continue
        values[key] = _expect_bool(raw, f"{context}.{key}")
    spec = CapabilitiesSpec(
        streaming=values["streaming"],
        tools=values["tools"],
        usage=values["usage"],
        seed=values["seed"],
        temperature=values["temperature"],
        thinking=thinking,
    )
    missing = [name for name in ESSENTIAL_CAPABILITIES if not getattr(spec, name)]
    if missing:
        raise ProviderConfigError(
            f"{context} : capacité(s) essentielle(s) absente(s) {missing} — "
            f"un provider doit supporter {list(ESSENTIAL_CAPABILITIES)}"
        )
    return spec


def _parse_models(
    table: Any,
    context: str,
    provider_capabilities: CapabilitiesSpec,
) -> dict[str, ModelSpec]:
    """Valide la table ``models`` d'un provider (surcharges par modèle)."""
    if table is None:
        return {}
    if not isinstance(table, dict):
        raise ProviderConfigError(
            f"{context}.models : table attendue (reçu {type(table).__name__})"
        )
    models: dict[str, ModelSpec] = {}
    for model_name, model_table in table.items():
        model_context = f"{context}.models.{model_name}"
        if not isinstance(model_table, dict):
            raise ProviderConfigError(
                f"{model_context} : table attendue (reçu {type(model_table).__name__})"
            )
        _reject_unknown(model_table, _MODEL_KEYS, model_context)
        local = (
            _expect_bool(model_table["local"], f"{model_context}.local")
            if "local" in model_table
            else None
        )
        capabilities = _parse_capabilities(
            model_table.get("capabilities"),
            f"{model_context}.capabilities",
            base=provider_capabilities,
        )
        models[str(model_name)] = ModelSpec(local=local, capabilities=capabilities)
    return models


def _parse_provider_table(
    provider_id: str,
    table: Any,
    *,
    context: str,
) -> ProviderSpec:
    """Valide une déclaration provider : défauts du ``kind`` ← surcharges TOML.

    Args:
        provider_id: identifiant déclaré (``[providers.<id>]``).
        table: table TOML brute de la déclaration.
        context: préfixe lisible pour les messages d'erreur.

    Returns:
        La déclaration résolue (défauts du kind fusionnés avec les surcharges).

    Raises:
        ProviderConfigError: clé inconnue, ``kind`` manquant/inconnu, champ requis
            absent (``base_url`` sans défaut kind) ou valeur invalide.
    """
    from ai_studio.core.providers_adapters import adapter_defaults

    if not isinstance(table, dict):
        raise ProviderConfigError(
            f"{context} : table attendue (reçu {type(table).__name__})"
        )
    _reject_unknown(table, _PROVIDER_KEYS, context)
    if "kind" not in table:
        raise ProviderConfigError(
            f"{context} : clé requise manquante « kind » — attendus : "
            f"{list(ADAPTER_KINDS)}"
        )
    kind = _expect_str(table["kind"], f"{context}.kind")
    if kind not in ADAPTER_KINDS:
        raise ProviderConfigError(
            f"{context}.kind : {kind!r} inconnu — attendus : {list(ADAPTER_KINDS)}"
        )
    defaults = adapter_defaults(kind)
    if "base_url" in table:
        base_url = _expect_str(table["base_url"], f"{context}.base_url")
    elif defaults.base_url:
        base_url = defaults.base_url
    else:
        raise ProviderConfigError(
            f"{context} : clé requise manquante « base_url » pour le kind {kind!r}"
        )
    lifecycle = (
        _expect_str(table["lifecycle"], f"{context}.lifecycle")
        if "lifecycle" in table
        else defaults.lifecycle
    )
    if lifecycle not in VALID_LIFECYCLES:
        raise ProviderConfigError(
            f"{context}.lifecycle : {lifecycle!r} invalide — "
            f"attendus : {list(VALID_LIFECYCLES)}"
        )
    api_key_env = (
        _expect_str(table["api_key_env"], f"{context}.api_key_env")
        if "api_key_env" in table
        else None
    )
    max_concurrent = (
        _expect_positive_int(table["max_concurrent"], f"{context}.max_concurrent")
        if "max_concurrent" in table
        else None
    )
    parallel = (
        _expect_parallel(table["parallel"], f"{context}.parallel")
        if "parallel" in table
        else None
    )
    if "probe_url" in table:
        probe_url: str | None = _expect_str(table["probe_url"], f"{context}.probe_url")
    elif defaults.probe_path:
        derived = derive_url(base_url, defaults.probe_path)
        probe_url = derived or None
    else:
        probe_url = None
    if "capacity_url" in table:
        capacity_url: str | None = _expect_str(
            table["capacity_url"], f"{context}.capacity_url"
        )
    elif defaults.capacity_path:
        derived_capacity = derive_url(base_url, defaults.capacity_path)
        capacity_url = derived_capacity or None
    else:
        capacity_url = None
    directory = (
        _expect_str(table["directory"], f"{context}.directory")
        if "directory" in table
        else None
    )
    local = (
        _expect_bool(table["local"], f"{context}.local")
        if "local" in table
        else defaults.local
    )
    default_model = (
        _expect_str(table["default_model"], f"{context}.default_model")
        if "default_model" in table
        else None
    )
    if "default_thinking" in table:
        default_thinking = normalize_thinking_value(table["default_thinking"])
        if default_thinking is None:
            raise ProviderConfigError(
                f"{context}.default_thinking : valeur de thinking invalide"
            )
    else:
        default_thinking = None
    check_models = (
        _expect_bool(table["check_models"], f"{context}.check_models")
        if "check_models" in table
        else defaults.check_models
    )
    session_header = (
        _expect_str(table["session_header"], f"{context}.session_header")
        if "session_header" in table
        else defaults.session_header
    )
    if "command" in table:
        raw_command = table["command"]
        if (
            not isinstance(raw_command, list)
            or not raw_command
            or not all(isinstance(item, str) and item.strip() for item in raw_command)
        ):
            raise ProviderConfigError(
                f"{context}.command : liste non vide de chaînes attendue "
                f"(reçu {raw_command!r})"
            )
        command: tuple[str, ...] | None = tuple(str(item) for item in raw_command)
    else:
        command = None
    if lifecycle != "managed" and (command is not None or directory is not None):
        raise ProviderConfigError(
            f'{context} : `command`/`directory` réservés à lifecycle = "managed" '
            f"(reçu lifecycle = {lifecycle!r})"
        )
    if parallel is not None and not (lifecycle == "managed" and kind == "polystrata"):
        raise ProviderConfigError(
            f'{context}.parallel : réservé à un provider kind = "polystrata" et '
            'lifecycle = "managed" (slots du serveur local lançable)'
        )
    capabilities = _parse_capabilities(
        table.get("capabilities"),
        f"{context}.capabilities",
        base=defaults.capabilities,
    )
    models = _parse_models(table.get("models"), context, capabilities)
    return ProviderSpec(
        provider_id=provider_id,
        base_url=base_url,
        lifecycle=lifecycle,
        kind=kind,
        api_key_env=api_key_env,
        max_concurrent=max_concurrent,
        parallel=parallel,
        capacity_url=capacity_url,
        probe_url=probe_url,
        command=command,
        directory=directory,
        local=local,
        default_model=default_model,
        default_thinking=default_thinking,
        check_models=check_models,
        session_header=session_header,
        capabilities=capabilities,
        models=models,
    )
