"""Brique client : HTTP/API, modèles, streaming et stats (stats v3).

Domaine extrait de :mod:`ai_studio.katia.chat` (PRD-007, structure C) : endpoints
et requêtes JSON, inventaire/chargement des modèles, boucle de streaming SSE
(:func:`send_events`) et ses statistiques de phase (prefill/thinking/décode).

Dépendances internes autorisées : :mod:`ai_studio.core.contracts` (types et
extracteurs stables) et :mod:`ai_studio.core.images` (:func:`send_events`
orchestre détection/attestation/contenu multimodal — arête unidirectionnelle,
sans cycle). Ce module n'importe ni :mod:`ai_studio.katia.chat`, ni
:mod:`ai_studio.katia.cli`, ni aucune autre brique.
"""

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

from ai_studio.core.contracts import (
    USER_AGENT,
    ChatError,
    ChatMessage,
    ChatSession,
    ChatStats,
    extract_delta,
    extract_usage,
    sse_chunks,
)
from ai_studio.core.images import (
    ImageFailure,
    ImageRef,
    _build_attestation_block,
    _inject_attestation_note,
    _multimodal_content,
    detect_images,
)


@dataclass(frozen=True)
class StreamEvent:
    """Événement de :func:`send_events` : phase de génération et texte.

    Attributes:
        phase: ``"reasoning"`` (pensée du modèle), ``"tool_call"`` (delta
            d'arguments d'un appel d'outils, PRD-008) ou ``"content"``
            (réponse finale).
        text: Delta de texte de la phase.
        name: Nom du tool appelé — phase ``"tool_call"`` uniquement.
    """

    phase: str
    text: str
    name: str | None = None


@dataclass
class PhaseStats(ChatStats):
    """Métriques détaillées par phase de génération (prefill / thinking / génération).

    Attributes:
        prefill_s: Début de la requête → premier chunk (reasoning ou contenu),
            en secondes : c'est la fin correcte du prefill (le TTFT vers le
            premier contenu inclut le thinking).
        thinking_s: Premier reasoning → premier contenu, en secondes ; ``None``
            si le modèle n'a pas raisonné.
    """

    prefill_s: float | None = None
    thinking_s: float | None = None
    decode_s: float | None = None

    @property
    def prefill_tokens_per_s(self) -> float:
        """Débit de prefill sur la phase de prefill, ``nan`` si non mesurable."""
        if self.prompt_tokens and self.prefill_s and self.prefill_s > 0:
            return self.prompt_tokens / self.prefill_s
        return math.nan

    @property
    def decode_tokens_per_s(self) -> float:
        """Vélocité de décode : tokens générés / fenêtre post-prefill.

        Fenêtre = premier chunk quelconque → dernier chunk (``decode_s``) ; le
        numérateur compte tous les tokens générés (reasoning et tool calls
        compris), produits dans cette fenêtre. ``nan`` si non mesurable
        (notablement une réponse en un seul chunk, où la fenêtre est nulle).
        """
        if self.completion_tokens and self.decode_s and self.decode_s > 0:
            return self.completion_tokens / self.decode_s
        return math.nan


@dataclass(frozen=True)
class ModelInfo:
    """Modèle exposé par le serveur (``GET /v1/models``).

    Attributes:
        id: Identifiant exact du modèle (celui attendu par ``/v1/load``).
        status: Statut serveur (``loaded``, ``available``, ``loading``, ...).
    """

    id: str
    status: str
    current: bool = False


def _endpoint(chat_url: str, path: str) -> str:
    """Dérive l'URL d'un endpoint serveur depuis l'URL chat/completions.

    Args:
        chat_url: URL complète du endpoint ``/v1/chat/completions``.
        path: Chemin du endpoint cible (ex. ``/v1/models``).

    Returns:
        URL du endpoint sur le même hôte (schéma + netloc conservés).
    """
    parts = urllib.parse.urlsplit(chat_url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _get_json(url: str, token: str | None, timeout: float) -> dict[str, Any]:
    """Effectue un ``GET`` et renvoie le JSON décodé, erreurs traduites.

    Args:
        url: URL à appeler.
        token: Jeton Bearer optionnel.
        timeout: Délai maximum de la requête, en secondes.

    Returns:
        Corps JSON de la réponse.

    Raises:
        ChatError: Serveur injoignable, HTTP en erreur ou JSON invalide.
    """
    headers: dict[str, str] = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data: object = json.loads(response.read().decode("utf-8", "replace"))
            if not isinstance(data, dict):
                raise ChatError("réponse JSON invalide du serveur.")
            return data
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ChatError(f"serveur {exc.code} : {detail}") from exc
    except urllib.error.URLError as exc:
        raise ChatError(f"serveur injoignable ({url}) : {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise ChatError("réponse JSON invalide du serveur.") from exc


def list_models(
    chat_url: str, token: str | None = None, timeout: float = 10.0
) -> list[ModelInfo]:
    """Liste les modèles installés sur le serveur (``GET /api/models``).

    ``/v1/models`` (sémantique OpenAI) ne renvoie que le modèle chargé ;
    ``/api/models`` (endpoint natif) inventorier tous les modèles installés
    avec leur statut et l'indicateur ``current``.

    Args:
        chat_url: URL du endpoint chat/completions (hôte serveur partagé).
        token: Jeton Bearer optionnel.
        timeout: Délai maximum de la requête, en secondes.

    Returns:
        Liste de :class:`ModelInfo` (id + statut), dans l'ordre serveur.

    Raises:
        ChatError: Serveur injoignable, HTTP en erreur ou JSON invalide.
    """
    payload = _get_json(_endpoint(chat_url, "/api/models"), token, timeout)
    models: list[ModelInfo] = []
    entries = payload.get("models")
    if not isinstance(entries, list):
        return models
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        model_id = entry.get("id")
        status = entry.get("status")
        if isinstance(model_id, str):
            models.append(
                ModelInfo(
                    id=model_id,
                    status=status if isinstance(status, str) else "unknown",
                    current=entry.get("current") is True,
                )
            )
    return models


def current_model_id(chat_url: str, token: str | None = None) -> str | None:
    """Renvoie l'identifiant complet du modèle chargé côté serveur.

    Utile pour afficher le nom réel du modèle (et non l'alias client
    ``polystrata``). Le serveur ne charge qu'un modèle à la fois : celui dont
    ``current`` est vrai dans :func:`list_models`.

    Args:
        chat_url: URL de chat du serveur (même convention que ``list_models``).
        token: Jeton d'authentification facultatif.

    Returns:
        Identifiant du modèle chargé, ou ``None`` si aucun modèle n'est chargé.

    Raises:
        ChatError: Serveur injoignable ou erreur HTTP.
    """
    for info in list_models(chat_url, token):
        if info.current:
            return info.id
    return None


def extract_reasoning(chunk: dict[str, Any]) -> str | None:
    """Extrait le texte de raisonnement d'un chunk SSE.

    Accepte ``delta.reasoning_content`` (OpenAI/Polystrata), ``delta.reasoning``
    (Ollama) et ``delta.reasoning_details`` (OpenCode, chaîne ou liste de blocs).

    Args:
        chunk: Payload JSON d'un chunk SSE.

    Returns:
        Le delta de raisonnement, ou ``None`` si absent ou vide.
    """
    choices = chunk.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta")
    if isinstance(delta, dict):
        for key in ("reasoning_content", "reasoning"):
            thought = delta.get(key)
            if isinstance(thought, str) and thought:
                return thought
        details = delta.get("reasoning_details")
        if isinstance(details, str) and details:
            return details
        if isinstance(details, list):
            texts: list[str] = []
            for item in details:
                if isinstance(item, str) and item:
                    texts.append(item)
                elif isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str) and text:
                        texts.append(text)
            if texts:
                return "".join(texts)
    return None


def extract_finish_reason(chunk: dict[str, Any]) -> str | None:
    """Extrait le ``finish_reason`` d'un chunk SSE (``choices[0]``).

    Args:
        chunk: Payload JSON d'un chunk SSE.

    Returns:
        Le motif de fin (``"stop"``, ``"tool_calls"``, ``"length"``…), ou
        ``None`` si absent.
    """
    choices = chunk.get("choices") or []
    if not choices:
        return None
    reason = choices[0].get("finish_reason")
    return reason if isinstance(reason, str) else None


def extract_tool_calls(chunk: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Extrait les fragments d'appels d'outils d'un chunk SSE (``delta.tool_calls``).

    Les fragments arrivent découpés : le premier fragment d'un appel porte
    ``id`` et ``function.name``, les suivants n'apportent que des deltas de
    ``function.arguments`` (texte JSON cumulé). L'assemblage en appels
    complets relève de :class:`ToolCallAccumulator`.

    Args:
        chunk: Payload JSON d'un chunk SSE.

    Returns:
        Liste de fragments normalisés (``index``, ``id``, ``name``,
        ``arguments``), ou ``None`` si le chunk n'en porte pas.
    """
    choices = chunk.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta")
    if not isinstance(delta, dict):
        return None
    raw = delta.get("tool_calls")
    if not isinstance(raw, list):
        return None
    fragments: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        function = item.get("function")
        function = function if isinstance(function, dict) else {}
        index = item.get("index")
        fragment_id = item.get("id")
        name = function.get("name")
        arguments = function.get("arguments")
        fragments.append(
            {
                "index": index if isinstance(index, int) else 0,
                "id": fragment_id if isinstance(fragment_id, str) else None,
                "name": name if isinstance(name, str) else None,
                "arguments": arguments if isinstance(arguments, str) else "",
            }
        )
    return fragments or None


class ToolCallAccumulator:
    """Assemble les fragments ``delta.tool_calls`` d'un tour en appels complets.

    Un appel reconstitué suit le format OpenAI ``{"id", "type": "function",
    "function": {"name", "arguments"}}`` ; les appels multiples d'un tour sont
    conservés dans l'ordre de leur ``index`` (PRD-008).
    """

    def __init__(self) -> None:
        self._calls: dict[int, dict[str, Any]] = {}
        self._names: dict[int, str] = {}

    def add(self, fragments: list[dict[str, Any]]) -> None:
        """Intègre des fragments normalisés (voir :func:`extract_tool_calls`).

        Args:
            fragments: Fragments d'un même chunk (ou fusionnés), chacun avec
                ``index``/``id``/``name``/``arguments``.
        """
        for fragment in fragments:
            index = fragment.get("index")
            if not isinstance(index, int):
                continue
            call = self._calls.get(index)
            if call is None:
                call = {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                }
                self._calls[index] = call
            fragment_id = fragment.get("id")
            if isinstance(fragment_id, str) and fragment_id:
                call["id"] = fragment_id
            name = fragment.get("name")
            if isinstance(name, str) and name:
                self._names[index] = name
                call["function"]["name"] = name
            arguments = fragment.get("arguments")
            if isinstance(arguments, str):
                call["function"]["arguments"] += arguments

    def name_of(self, index: int) -> str:
        """Renvoie le nom de l'appel d'indice ``index`` (``""`` si inconnu).

        Args:
            index: Indice de l'appel (clé de fragment).

        Returns:
            Le nom de l'outil, ou chaîne vide.
        """
        return self._names.get(index, "")

    def completed(self) -> list[dict[str, Any]]:
        """Renvoie les appels complets, dans l'ordre de leur ``index``.

        Returns:
            Liste d'appels au format OpenAI (``id``/``type``/``function``).
        """
        return [self._calls[index] for index in sorted(self._calls)]


@dataclass
class StreamState:
    """État accumulé d'un flux de génération (partagé OpenAI/natif Ollama)."""

    parts: list[str] = field(default_factory=list)
    reasoning_parts: list[str] = field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None
    accumulator: ToolCallAccumulator = field(default_factory=ToolCallAccumulator)
    started: float = field(default_factory=time.perf_counter)
    prefill_at: float | None = None
    reasoning_at: float | None = None
    first_content_at: float | None = None
    last_content_at: float | None = None
    last_event_at: float | None = None
    events_seen: int = 0

    def set_usage(
        self, prompt_tokens: int | None, completion_tokens: int | None
    ) -> None:
        """Met à jour les compteurs d'usage si fournis."""
        if prompt_tokens is not None:
            self.prompt_tokens = prompt_tokens
        if completion_tokens is not None:
            self.completion_tokens = completion_tokens

    def mark_prefill(self, now: float) -> None:
        """Marque le premier événement du flux (fin du prefill)."""
        if self.prefill_at is None:
            self.prefill_at = now

    def mark_event(self, now: float) -> None:
        """Compte un événement émis (tool_call) et met à jour son horodatage."""
        self.events_seen += 1
        self.last_event_at = now

    def record_reasoning(self, text: str, now: float) -> None:
        """Accumule un delta de raisonnement et met à jour les jalons."""
        self.mark_prefill(now)
        if self.reasoning_at is None:
            self.reasoning_at = now
        self.reasoning_parts.append(text)
        self.mark_event(now)

    def record_content(self, text: str, now: float) -> None:
        """Accumule un delta de contenu final et met à jour les jalons."""
        self.mark_prefill(now)
        if self.first_content_at is None:
            self.first_content_at = now
        self.last_content_at = now
        self.parts.append(text)
        self.mark_event(now)

    def reasoning_text(self) -> str:
        """Texte complet du raisonnement accumulé."""
        return "".join(self.reasoning_parts)

    def finalize(
        self,
        session: ChatSession,
        *,
        images: list[ImageRef | ImageFailure],
        allow_empty: bool = False,
    ) -> None:
        """Clôt le tour : historique, champs ``last_*`` et statistiques de phase."""
        tool_calls = self.accumulator.completed()
        if not self.parts and not tool_calls and not allow_empty:
            raise ChatError("Le serveur n'a renvoyé aucun token.")
        finished = time.perf_counter()
        text = "".join(self.parts)
        if images:
            text = _build_attestation_block(images) + "\n" + text
        session.history.append(
            ChatMessage("assistant", text, tool_calls=tool_calls or None)
        )
        session.last_tool_calls = tool_calls
        session.last_finish_reason = self.finish_reason
        session._trim_history()
        session.last_stats = PhaseStats(
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            prefill_s=(
                self.prefill_at - self.started if self.prefill_at is not None else None
            ),
            thinking_s=(
                self.first_content_at - self.reasoning_at
                if self.reasoning_at is not None
                and self.first_content_at is not None
                and self.reasoning_at < self.first_content_at
                else None
            ),
            ttft_s=(
                self.first_content_at - self.started
                if self.first_content_at is not None
                else None
            ),
            generation_span_s=(
                self.last_content_at - self.first_content_at
                if self.first_content_at is not None
                and self.last_content_at is not None
                else None
            ),
            decode_s=(
                self.last_event_at - self.prefill_at
                if self.events_seen >= 2
                and self.last_event_at is not None
                and self.prefill_at is not None
                else None
            ),
            total_s=finished - self.started,
        )


def send_events(
    session: ChatSession,
    user_text: str | None = None,
    images: list[ImageRef | ImageFailure] | None = None,
) -> Generator[StreamEvent]:
    """Envoie un message et yield des événements tagués (phases de génération).

    Contrairement à :meth:`ChatSession.send`, les deltas de raisonnement ne
    sont pas jetés : ils sont émis en événements ``"reasoning"`` pour que
    l'appelant affiche les phases de génération (prefill / thinking).
    L'historique et ``last_stats`` (une :class:`PhaseStats`) sont mis à jour
    comme dans ``send``.

    Tools (PRD-008) : les fragments ``delta.tool_calls`` sont assemblés par
    :class:`ToolCallAccumulator` — événements ``"tool_call"`` (deltas
    d'arguments, nom porté) pour le rendu, message assistant portant
    ``tool_calls`` structuré dans l'historique (jamais les fragments), et
    :attr:`ChatSession.last_tool_calls` / :attr:`ChatSession.last_finish_reason`
    posés pour l'appelant — canal de la boucle agent du TICKET-05 : un tour
    ``finish_reason == "tool_calls"`` se relit depuis la session.

    Continuation (boucle agent) : ``user_text`` vaut ``None`` pour un tour de
    continuation — aucun message utilisateur n'est ajouté (l'historique se
    termine par des messages ``tool``), ``images`` est ignoré. Le champ
    ``tools`` vient de :attr:`ChatSession.tools` : même tableau à chaque
    requête (préfixe stable → cache serveur).

    Vision : si des chemins d'image valides sont détectés (ou passés via
    ``images``), le message utilisateur est transmis en contenu multimodal
    OpenAI (``image_url`` en data URI base64). Un chemin invalide ne coupe
    plus le tour (PRD-003) : le payload reste texte seul pour cette image et
    l'échec est attesté.

    Attestation (PRD-003) : la note système built-in est injectée dans le
    message ``system`` en tête de toute requête, et un bloc
    ``<image_attestation>`` (``encoded`` par image valide, ``error`` + motif
    par échec) est préfixé au ``content`` assistant **stocké** (jamais streamé)
    quand le tour porte des images.

    Args:
        session: Session de chat (historique mis à jour, ``last_stats`` posé).
        user_text: Message utilisateur, ou ``None`` pour un tour de
            continuation (boucle agent : aucun message utilisateur ajouté).
        images: Résultats de détection (valides ou échecs) fournis par
            l'appelant, sinon détection via :func:`detect_images` (ignorées
            si ``user_text`` est ``None``).

    Yields:
        Les :class:`StreamEvent` dans l'ordre d'arrivée du flux SSE.

    Raises:
        ChatError: Serveur injoignable, erreur HTTP, JSON invalide ou réponse
            vide.
    """
    if user_text is None:
        images = []
    elif images is None:
        images = detect_images(user_text)
    session.last_tool_calls = []
    session.last_finish_reason = None
    session.last_reasoning = ""
    if user_text is not None:
        session.history.append(ChatMessage("user", user_text))
    payload_obj = session.request_payload(stream=True)
    _inject_attestation_note(payload_obj)
    valid = [ref for ref in images if isinstance(ref, ImageRef)]
    if valid and user_text is not None:
        payload_obj["messages"][-1]["content"] = _multimodal_content(user_text, valid)
    payload = json.dumps(payload_obj).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        **session.extra_headers,
    }
    if session.token:
        headers["Authorization"] = f"Bearer {session.token}"
    request = urllib.request.Request(
        session.url, data=payload, headers=headers, method="POST"
    )

    state = StreamState()
    try:
        with urllib.request.urlopen(request, timeout=session.timeout) as response:
            for chunk in sse_chunks(response):
                usage_prompt, usage_completion = extract_usage(chunk)
                state.set_usage(usage_prompt, usage_completion)
                reasoning = extract_reasoning(chunk)
                content = extract_delta(chunk)
                fragments = extract_tool_calls(chunk)
                reason = extract_finish_reason(chunk)
                if reason is not None:
                    state.finish_reason = reason
                if content is not None and not content:
                    content = None  # chunk d'en-tête de rôle (content vide)
                if reasoning is None and content is None and not fragments:
                    continue
                now = time.perf_counter()
                state.mark_prefill(now)
                if reasoning is not None:
                    state.record_reasoning(reasoning, now)
                    yield StreamEvent("reasoning", reasoning)
                if fragments:
                    state.accumulator.add(fragments)
                    for fragment in fragments:
                        arguments = fragment.get("arguments")
                        if not arguments:
                            continue
                        index = fragment.get("index")
                        state.mark_event(now)
                        yield StreamEvent(
                            "tool_call",
                            arguments,
                            name=state.accumulator.name_of(
                                index if isinstance(index, int) else 0
                            ),
                        )
                if content is not None:
                    state.record_content(content, now)
                    yield StreamEvent("content", content)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ChatError(f"Erreur HTTP {exc.code} : {detail}") from exc
    except urllib.error.URLError as exc:
        raise ChatError(f"Serveur injoignable ({session.url}) : {exc.reason}") from exc
    finally:
        # Le CoT streamé est conservé sur la session (même si le flux est clos en
        # cours de route par une annulation).
        session.last_reasoning = state.reasoning_text()

    state.finalize(session, images=images)


def load_model(
    chat_url: str,
    model_id: str,
    token: str | None = None,
    timeout: float = 300.0,
) -> None:
    """Switch à chaud vers un modèle installé (``POST /api/models/load``).

    Le serveur arrête le modèle chargé puis charge le nommé (un seul modèle en
    mémoire à la fois) ; la requête peut bloquer quelques dizaines de secondes.

    Route native (celle des outils terminal amont) : matche l'``id`` exact de
    ``/api/models``. La route OpenAI ``/v1/load`` exige ``switch_on_request``
    activé (désactivé sur le serveur de référence) et répond 404 sinon.

    Args:
        chat_url: URL du endpoint chat/completions.
        model_id: Identifiant exact d'un modèle installé.
        token: Jeton Bearer optionnel.
        timeout: Délai maximum de la requête, en secondes (switch lent).

    Raises:
        ChatError: Serveur injoignable, ou HTTP en erreur (400 corps invalide,
            404 id inconnu, 409 requêtes en cours, 422 config inexploitable,
            503 modèle en échec — l'ancien est rechargé).
    """
    url = _endpoint(chat_url, "/api/models/load")
    payload = json.dumps({"model": model_id}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ChatError(f"serveur {exc.code} : {detail}") from exc
    except urllib.error.URLError as exc:
        raise ChatError(f"serveur injoignable ({url}) : {exc.reason}") from exc
