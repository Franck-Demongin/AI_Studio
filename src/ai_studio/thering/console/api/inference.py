"""Gestionnaire d'inférence de la console — cycle de vie porté par l'application.

(PRD-025/TICKET-08) Les serveurs locaux ``managed`` (polystrata) sont **possédés par
le process de la console** (uvicorn) et non par un run : démarrage/bascule à chaud au
premier besoin (lazy), conservation entre les runs (keep-alive), arrêt à la fermeture
de la console. Un serveur préexistant (serveur de dev) n'est jamais arrêté ni basculé :
son modèle chargé est utilisé. Les runs CLI sous-processus voient le serveur déjà
prêt et ne le possèdent pas (ils ne l'arrêtent donc jamais).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ai_studio.core.env import charger_env
from ai_studio.core.providers import (
    PROVIDERS_SETTINGS_PATH,
    ProviderCatalog,
    ProviderConfigError,
    ProviderFactory,
    ProviderSpec,
    ProviderUnavailableError,
    get_adapter,
    load_providers_config,
    probe_ready,
)
from ai_studio.core.server_lifecycle import health_url
from ai_studio.thering.testfile import load_test_file

#: Callback de progression : ``(phase, message, provider_id)``.
PhaseFn = Callable[[str, str, str | None], None]

#: Endpoint normalisé d'un serveur local (schéma, hôte, port).
Endpoint = tuple[str, str, int]


def _endpoint_key(url: str) -> Endpoint | None:
    """Normalise l'endpoint d'une URL (schéma, hôte, port) ou ``None``."""
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").strip().lower()
        if not scheme or not host:
            return None
        port = parts.port
    except ValueError:
        return None
    if host in {"localhost", "127.0.0.1", "::1"}:
        host = "127.0.0.1"
    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, host, port


def _spec_endpoint(spec: ProviderSpec) -> Endpoint | None:
    """Endpoint normalisé sondé pour un provider."""
    return _endpoint_key(spec.probe_url or health_url(spec.chat_url))


def _endpoint_label(endpoint: Endpoint) -> str:
    """Libellé lisible d'un endpoint normalisé (origine + port non implicite)."""
    scheme, host, port = endpoint
    authority = f"[{host}]" if ":" in host else host
    if port != (443 if scheme == "https" else 80):
        authority = f"{authority}:{port}"
    return f"{scheme}://{authority}"


def _preexisting_stop_supported() -> bool:
    """Indique si l'arrêt d'un serveur préexistant est supporté (Linux only).

    Fail-closed (PRD-010 AI Studio) : l'identification et l'arrêt d'un serveur
    préexistant reposent sur ``ss``, ``/proc`` et les signaux POSIX,
    indisponibles hors Linux.

    Returns:
        `True` sur Linux, `False` sur les autres plateformes.
    """
    return sys.platform == "linux"


def _listening_pids(port: int) -> set[int]:
    """PIDs qui écoutent sur ``port`` (``ss``), best-effort — Linux uniquement."""
    try:
        result = subprocess.run(
            ["ss", "-ltnpH", f"sport = :{port}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    return {int(match) for match in re.findall(r"pid=(\d+)", result.stdout)}


def stop_preexisting_server(chat_url: str, *, timeout: float = 5.0) -> None:
    """Ferme un serveur préexistant identifié sur le port de ``chat_url``.

    Refuse si le processus n'est pas reconnaissable comme serveur PolyStrata/llama
    ou si plusieurs processus écoutent sur le port. N'est appelé qu'après
    confirmation explicite de l'opérateur (PRD-026/TICKET-04). Hors Linux
    (fail-closed, PRD-010 AI Studio), échoue immédiatement avec un message
    explicite avant toute tentative ``ss``/``/proc``.

    Raises:
        ProviderUnavailableError: plateforme non supportée (hors Linux), ou
            serveur introuvable / non identifiable / non arrêté.
    """
    if not _preexisting_stop_supported():
        raise ProviderUnavailableError(
            "fermeture d'un serveur préexistant non supportée sur cette plateforme "
            "— utiliser WSL2"
        )
    parts = urlsplit(chat_url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    pids = _listening_pids(port)
    if not pids:
        raise ProviderUnavailableError(
            f"serveur préexistant introuvable sur le port {port}"
        )
    recognized: list[int] = []
    for pid in pids:
        if pid == os.getpid():
            continue
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            continue
        cmdline = raw.replace(b"\0", b" ").decode("utf-8", "replace").lower()
        if any(
            marker in cmdline
            for marker in ("strata", "polystrata", "llama", "setup.sh")
        ):
            recognized.append(pid)
    if len(recognized) != 1:
        raise ProviderUnavailableError(
            f"processus préexistant non identifié sans ambiguïté sur le port {port} "
            "— fermeture refusée"
        )
    pid = recognized[0]
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        raise ProviderUnavailableError(
            f"fermeture du serveur préexistant impossible (PID {pid}) : {exc}"
        ) from exc
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.1)
    raise ProviderUnavailableError(
        f"le serveur préexistant (PID {pid}) ne s'est pas arrêté dans le délai"
    )


class InferenceManager:
    """Possède les serveurs ``managed`` lancés par la console (keep-alive)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        #: provider_id -> ServerLifecycle possédé par la console (owns_server=True).
        self._owned: dict[str, Any] = {}

    def owned_ids(self) -> list[str]:
        """Identifiants des providers dont un serveur est possédé par la console."""
        with self._lock:
            return sorted(self._owned)

    def _stop_owned(self, provider_id: str) -> None:
        lifecycle = self._owned.pop(provider_id, None)
        if lifecycle is not None:
            lifecycle.stop()

    def _owned_state(self, catalog: ProviderCatalog) -> tuple[set[str], set[Endpoint]]:
        """Identifiants possédés et endpoints locaux couverts par ces serveurs."""
        with self._lock:
            owned_ids = set(self._owned)
        endpoints: set[Endpoint] = set()
        for provider_id in owned_ids:
            spec = catalog.providers.get(provider_id)
            if spec is None:
                continue
            endpoint = _spec_endpoint(spec)
            if endpoint is not None:
                endpoints.add(endpoint)
        return owned_ids, endpoints

    def preexisting_managed_running(
        self,
    ) -> tuple[str, ProviderSpec] | None:
        """Premier serveur ``managed`` qui répond sans être possédé par l'app.

        Un provider partageant l'endpoint d'un serveur possédé par l'application
        n'est pas un serveur préexistant : c'est le même processus local.
        """
        try:
            catalog = load_providers_config(PROVIDERS_SETTINGS_PATH)
        except ProviderConfigError:
            return None
        owned_ids, owned_endpoints = self._owned_state(catalog)
        for provider_id, spec in catalog.providers.items():
            if spec.lifecycle != "managed" or provider_id in owned_ids:
                continue
            endpoint = _spec_endpoint(spec)
            if endpoint is not None and endpoint in owned_endpoints:
                continue
            probe = spec.probe_url or health_url(spec.chat_url)
            if probe_ready(probe, timeout=0.5):
                return provider_id, spec
        return None

    def default_change_plan(self, provider_id: str, model_id: str) -> dict[str, Any]:
        """Indique si un changement de défaut requiert une confirmation (modal)."""
        try:
            catalog = load_providers_config(PROVIDERS_SETTINGS_PATH)
        except ProviderConfigError:
            return {"requires_confirmation": False}
        current = catalog.default_provider
        changed = provider_id != current.provider_id or model_id != (
            current.default_model or ""
        )
        if not changed:
            return {"requires_confirmation": False, "model_changed": changed}
        owned_ids, owned_endpoints = self._owned_state(catalog)
        target = catalog.providers.get(provider_id)
        if provider_id in owned_ids:
            return {"requires_confirmation": False, "model_changed": changed}
        target_endpoint = _spec_endpoint(target) if target is not None else None
        if target_endpoint is not None and target_endpoint in owned_endpoints:
            return {"requires_confirmation": False, "model_changed": changed}
        preexisting = self.preexisting_managed_running()
        if preexisting is not None:
            _running_id, spec = preexisting
            endpoint = _spec_endpoint(spec)
            label = (
                _endpoint_label(endpoint)
                if endpoint is not None
                else (spec.probe_url or health_url(spec.chat_url))
            )
            return {
                "requires_confirmation": True,
                "message": (
                    f"Un serveur local préexistant ({label}) n'a pas été démarré "
                    "par l'application. Confirmer sa fermeture pour utiliser "
                    f"« {provider_id} / {model_id} »."
                ),
                "model_changed": changed,
            }
        return {"requires_confirmation": False, "model_changed": changed}

    def apply_default_change(
        self,
        provider_id: str,
        model_id: str,
        *,
        confirm_close_preexisting: bool = False,
        model_changed: bool | None = None,
    ) -> None:
        """Applique le cycle de vie d'un changement de défaut (bascule/fermeture)."""
        with self._lock:
            owned_ids = sorted(self._owned)
        if owned_ids:
            if provider_id in owned_ids:
                catalog = load_providers_config(PROVIDERS_SETTINGS_PATH)
                spec = catalog.providers.get(provider_id)
                if spec is None:
                    return
                adapter = get_adapter(spec)
                switch_needed = model_changed
                if switch_needed is None:
                    current = catalog.default_provider
                    current_model = (
                        (current.default_model or "").strip()
                        if current.provider_id == provider_id
                        else ""
                    )
                    switch_needed = bool(
                        current.provider_id != provider_id
                        or not current_model
                        or current_model != model_id
                    )
                # Un changement de thinking seul (même modèle courant) ne bascule pas.
                if not switch_needed:
                    return
                if adapter.can_hot_switch:
                    token: str | None = None
                    if spec.api_key_env:
                        charger_env()
                        raw = os.environ.get(spec.api_key_env, "").strip()
                        token = raw or None
                    adapter.switch_model(spec, model_id, token)
                else:
                    with self._lock:
                        self._stop_owned(provider_id)
                return
            for owned_id in owned_ids:
                with self._lock:
                    self._stop_owned(owned_id)
            return
        if not confirm_close_preexisting:
            return
        preexisting = self.preexisting_managed_running()
        if preexisting is None:
            return
        _running_id, spec = preexisting
        stop_preexisting_server(spec.chat_url)

    def stop_all(self) -> None:
        """Arrête tous les serveurs possédés (fermeture de la console)."""
        with self._lock:
            for provider_id in list(self._owned):
                self._stop_owned(provider_id)

    def prepare_test_file(
        self, test_path: Path, *, on_phase: PhaseFn | None = None
    ) -> float:
        """Prépare les serveurs locaux nécessaires au run (démarrage/bascule).

        Relit ``settings.toml`` à chaque appel (config éditable sans redémarrer la
        console), résout les affectations des agents, arrête les serveurs possédés
        devenus inutiles, puis assure la disponibilité des providers ``managed``
        utilisés — bascule à chaud (``/api/models/load``) autorisée **uniquement**
        pour un serveur déjà possédé par la console. Mesure et retourne la latence
        de préparation (secondes), à exclure du décompte du run.

        Args:
            test_path: fichier de test TOML du run.
            on_phase: callback de progression ``(phase, message, provider_id)``.

        Returns:
            La latence de préparation des providers, en secondes.

        Raises:
            ProviderConfigError: affectation invalide (provider/modèle, garde-fou
                local), modèle absent, bascule refusée…
            ProviderUnavailableError: serveur/inventaire indisponible, lancement
                impossible.
        """
        started = time.perf_counter()
        test_file = load_test_file(test_path)
        catalog = load_providers_config(PROVIDERS_SETTINGS_PATH)
        providers = ProviderFactory(
            catalog,
            default_model="",
            require_api_keys=False,
        )
        assignments = {
            spec.handle: providers.resolve(provider=spec.provider, model=spec.model)
            for spec in test_file.agents
        }
        providers.check_local_exclusivity(assignments)
        used_ids = list(dict.fromkeys(pid for pid, _ in assignments.values()))
        models: dict[str, str] = {}
        for provider_id, model_id in assignments.values():
            models.setdefault(provider_id, model_id)
        with self._lock:
            to_stop = [
                self._owned.pop(provider_id)
                for provider_id in list(self._owned)
                if provider_id not in used_ids
            ]
        for lifecycle in to_stop:
            lifecycle.stop()
        for provider_id in used_ids:
            spec = catalog.get(provider_id)
            if spec.lifecycle != "managed":
                continue
            if on_phase is not None:
                on_phase(
                    "provider_start",
                    f"Vérification / démarrage du serveur « {provider_id} »…",
                    provider_id,
                )
            with self._lock:
                allow_switch = provider_id in self._owned
            providers.ensure_ready(
                [provider_id],
                models_by_provider=models,
                allow_model_switch=allow_switch,
            )
            owned = providers.runtime(provider_id).owned_lifecycle
            if owned is not None:
                with self._lock:
                    self._owned[provider_id] = owned
            if on_phase is not None:
                on_phase(
                    "provider_ready",
                    f"Provider « {provider_id} » prêt",
                    provider_id,
                )
        return round(time.perf_counter() - started, 3)
