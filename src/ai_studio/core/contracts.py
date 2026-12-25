"""Contrats de transport du client de chat (ex-``chat_base`` du legacy).

Types et helpers stables partagés par le client HTTP, les providers et les
apps : ``ChatMessage``, ``ChatSession``, ``ChatStats``, ``ChatError``, helpers
SSE (``sse_chunks``, ``extract_delta``, ``extract_message``, ``extract_usage``)
et constantes de transport (``DEFAULT_URL``, ``DEFAULT_TIMEOUT_S``,
``DEFAULT_MAX_HISTORY``). Le modèle par défaut ne vit pas ici : il est déclaré
par provider dans les settings utilisateur (``[providers.<id>].default_model``).

Implémentation de référence validée à l'étage 1 (stdlib uniquement, ``urllib``).
"""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from ai_studio import __version__

DEFAULT_URL = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_TIMEOUT_S = 120.0
DEFAULT_MAX_HISTORY = 20
#: User-Agent identifiable du client (les gateways cloud peuvent refuser
#: l'User-Agent générique d'une bibliothèque HTTP, ex. OpenCode Go).
USER_AGENT = f"ai-studio/{__version__}"


class ChatError(Exception):
    """Erreur du client de chat (serveur injoignable, HTTP, flux invalide)."""


@dataclass
class ChatMessage:
    """Message de conversation (rôles ``system``, ``user``, ``assistant``, ``tool``).

    Attributes:
        role: Rôle du message (``system``, ``user``, ``assistant`` ou ``tool``).
        content: Texte du message (chaîne vide admise, p. ex. sur un tour
            ``assistant`` portant des ``tool_calls``).
        tool_calls: Appels d'outils émis par l'assistant (format OpenAI :
            ``id``/``type``/``function``) ; omis du payload quand vides
            (rétrocompatibilité — PRD-008, point 1 tranché).
        tool_call_id: Identifiant de l'appel auquel répond un message ``tool`` ;
            omis du payload quand absent.
    """

    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None

    def to_payload(self) -> dict[str, Any]:
        """Sérialise le message au format OpenAI.

        Les champs tools ne sont inclus que s'ils sont non vides : sans eux,
        le payload est strictement inchangé (rétrocompatibilité, repli
        ``chat_base`` préservé — PRD-008).

        Returns:
            Dictionnaire ``{"role": ..., "content": ...}`` (plus ``tool_calls``
            / ``tool_call_id`` quand pertinents) prêt pour la requête.
        """
        payload: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            payload["tool_calls"] = self.tool_calls
        if self.tool_call_id:
            payload["tool_call_id"] = self.tool_call_id
        return payload


@dataclass
class ChatStats:
    """Métriques d'une requête chat/completions ."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    ttft_s: float | None = None
    generation_span_s: float | None = None
    total_s: float | None = None

    @property
    def prefill_tokens_per_s(self) -> float:
        """Débit de prefill en tokens/s, ``nan`` si non mesurable."""
        if self.prompt_tokens and self.ttft_s and self.ttft_s > 0:
            return self.prompt_tokens / self.ttft_s
        return math.nan

    @property
    def generation_tokens_per_s(self) -> float:
        """Débit de génération en tokens/s, ``nan`` si non mesurable."""
        if (
            self.completion_tokens
            and self.generation_span_s
            and self.generation_span_s > 0
        ):
            return self.completion_tokens / self.generation_span_s
        return math.nan


def sse_chunks(response: Iterable[bytes]) -> Iterator[dict[str, Any]]:
    """Itère sur les chunks d'un flux Server-Sent Events (format OpenAI).

    Args:
        response: Flux binaire à décoder (lignes SSE).

    Yields:
        Les payloads JSON de chaque ligne ``data:`` ; s'arrête sur ``[DONE]``.
        Les lignes vides et le JSON invalide sont ignorés.
    """
    for raw in response:
        line = raw.decode("utf-8", "replace").strip()
        if not line or not line.startswith("data:"):
            continue
        data = line[len("data:") :].strip()
        if data == "[DONE]":
            return
        try:
            yield json.loads(data)
        except json.JSONDecodeError:
            continue


def extract_delta(chunk: dict[str, Any]) -> str | None:
    """Extrait le texte généré d'un chunk OpenAI en streaming.

    Args:
        chunk: Payload JSON d'un chunk SSE.

    Returns:
        Le delta ``content`` (mode stream) ou ``text`` (mode legacy), sinon ``None``.
    """
    choices = chunk.get("choices") or []
    if not choices:
        return None
    choice = choices[0]
    delta = choice.get("delta")
    if isinstance(delta, dict):
        content = delta.get("content")
        if isinstance(content, str):
            return content
    text = choice.get("text")
    return text if isinstance(text, str) else None


def extract_usage(chunk: dict[str, Any]) -> tuple[int | None, int | None]:
    """Extrait les compteurs de tokens d'un chunk OpenAI.

    Args:
        chunk: Payload JSON d'un chunk SSE (ou de la réponse complète).

    Returns:
        Tuple ``(prompt_tokens, completion_tokens)``, chaque élément pouvant valoir ``None``.
    """
    usage = chunk.get("usage")
    if not isinstance(usage, dict):
        return None, None
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    return (
        prompt if isinstance(prompt, int) else None,
        completion if isinstance(completion, int) else None,
    )


def extract_message(data: dict[str, Any]) -> str | None:
    """Extrait le contenu d'une réponse non streamée (``choices[0].message``).

    Args:
        data: Corps JSON d'une réponse ``/v1/chat/completions`` sans streaming.

    Returns:
        Le texte de la première réponse, ou ``None`` si absent.
    """
    choices = data.get("choices") or []
    if not choices:
        return None
    message = choices[0].get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str):
            return content
    return None


@dataclass
class ChatSession:
    """Session de chat multi-tours avec historique borné.

    Attributes:
        url: URL du endpoint ``/v1/chat/completions``.
        model: Identifiant de modèle envoyé au serveur (``""`` = non renseigné :
            le modèle vient des settings/provider, cf. ``default_model``).
        token: Jeton Bearer optionnel (serveur local sans auth par défaut).
        system_prompt: Instruction système placée en tête des messages.
        max_history: Nombre maximum de messages user/assistant conservés
            (fenêtre glissante) ; ``<= 0`` pour conserver tout l'historique.
        temperature: Température de génération (``None`` = défaut du serveur).
        seed: Graine de génération optionnelle (``None`` = non envoyée ; le serveur
            traite ``<= 0`` comme non fixé). Rend l'échantillonnage reproductible sous
            réserve des limites GPU/batch.
        max_tokens: Plafond de tokens générés (``None`` = pas de plafond).
        reasoning_effort: champ texte ``reasoning_effort`` (``None`` = non envoyé).
        think: champ ``think`` (booléen ou niveau texte selon le dialecte provider ;
            ``None`` = non envoyé).
        thinking: valeur canonique de thinking appliquée (traçabilité ; ``None`` = aucun réglage).
        thinking_control: objet ``thinking`` (ex. ``{"type":"disabled"}`` pour
            les gateways OpenAI-compatibles à interrupteur ; ``None`` = non envoyé).
        timeout: Délai maximum de la requête HTTP, en secondes.
        tools: Payload OpenAI du champ ``tools`` (sérialisé par
            :meth:`ai_studio.core.tools.ToolRegistry.tools_payload`) ; envoyé
            à chaque requête avec ``tool_choice: "auto"`` quand non vide —
            stabilité du préfixe rendu, donc du cache serveur (PRD-008 §2).
        history: Historique complet des messages échangés (hors system prompt).
        last_stats: Métriques de la dernière requête, mises à jour par :meth:`send`.
        last_tool_calls: Appels d'outils structurés (format OpenAI) du dernier
            tour, posés par :func:`ai_studio.core.client.send_events` ; liste
            vide si le tour n'a émis aucun appel (PRD-008).
        last_finish_reason: ``finish_reason`` du dernier tour (``"stop"``,
            ``"tool_calls"``, ``"length"``…) ; ``None`` si non observé.
        last_reasoning: Texte du raisonnement (CoT) streamé du dernier tour
            (``send_events``) ; chaîne vide si le modèle n'a pas raisonné ou si
            la requête n'a pas abouti (partiel conservé en cas d'annulation).
        last_tool_call_count: Nombre d'appels d'outils exécutés pendant le
            tour utilisateur courant (compteur client cumulé sur les rounds,
            posé par la boucle tools du CLI) ; affiché dans les stats si
            ``> 0`` (PRD-009).
    """

    url: str = DEFAULT_URL
    model: str = ""
    token: str | None = None
    system_prompt: str | None = None
    max_history: int = DEFAULT_MAX_HISTORY
    temperature: float | None = None
    seed: int | None = None
    max_tokens: int | None = None
    reasoning_effort: str | None = None
    think: bool | str | None = None
    thinking: str | None = None
    thinking_control: dict[str, Any] | None = None
    timeout: float = DEFAULT_TIMEOUT_S
    tools: list[dict[str, Any]] = field(default_factory=list)
    history: list[ChatMessage] = field(default_factory=list)
    last_stats: ChatStats | None = None
    last_tool_calls: list[dict[str, Any]] = field(default_factory=list)
    last_finish_reason: str | None = None
    last_reasoning: str = ""
    last_tool_call_count: int = 0
    extra_headers: dict[str, str] = field(default_factory=dict)

    def reset(self) -> None:
        """Vide l'historique de conversation."""
        self.history.clear()

    def trimmed_history(self) -> list[ChatMessage]:
        """Historique user/assistant borné aux ``max_history`` derniers messages.

        La fenêtre ne commence jamais sur un message ``tool`` orphelin : son
        ``assistant`` porteur des ``tool_calls`` est remonté dans la fenêtre,
        au risque de la déborder légèrement (PRD-008).

        Returns:
            Copie de l'historique tronqué, ou tout l'historique si ``max_history <= 0``.
        """
        if self.max_history <= 0:
            return list(self.history)
        return self.history[self._fenetre_start() :]

    def _fenetre_start(self) -> int:
        """Indice de début de la fenêtre glissante (groupes tool préservés)."""
        debut = max(0, len(self.history) - self.max_history)
        while debut > 0 and self.history[debut].role == "tool":
            debut -= 1
        return debut

    def messages_payload(self) -> list[dict[str, Any]]:
        """Construit la liste des messages OpenAI (system prompt + historique borné).

        Les tours tools sérialisent leurs champs additifs : ``assistant`` avec
        ``tool_calls``, messages ``tool`` avec ``tool_call_id`` (PRD-008).

        Returns:
            Liste de dicts prêts pour la requête (``role``/``content``, plus
            champs tools quand pertinents).
        """
        payload: list[dict[str, Any]] = []
        if self.system_prompt:
            payload.append(ChatMessage("system", self.system_prompt).to_payload())
        payload.extend(message.to_payload() for message in self.trimmed_history())
        return payload

    def request_payload(self, *, stream: bool) -> dict[str, Any]:
        """Construit le corps JSON de la requête chat/completions.

        Args:
            stream: ``True`` pour demander un streaming SSE avec compteurs d'usage.

        Returns:
            Corps de requête ; les paramètres ``None`` sont omis (défauts serveur).
        """
        payload: dict[str, Any] = {
            "messages": self.messages_payload(),
            "stream": stream,
        }
        if self.model:
            payload["model"] = self.model
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if self.seed is not None:
            # PRD-018/T11 : graine de génération optionnelle, transmise telle quelle au
            # serveur (il l'accepte déjà par requête ; ``<= 0`` = non fixé côté serveur).
            # ``None`` = clé absente du payload → comportement historique inchangé.
            payload["seed"] = self.seed
        if self.max_tokens is not None:
            payload["max_tokens"] = self.max_tokens
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort
        if self.think is not None:
            payload["think"] = self.think
        if self.thinking_control is not None:
            payload["thinking"] = self.thinking_control
        if self.tools:
            payload["tools"] = self.tools
            payload["tool_choice"] = "auto"
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def send(self, user_text: str, *, stream: bool = True) -> Iterator[str]:
        """Envoie un message utilisateur et retourne la réponse du serveur.

        L'historique est mis à jour (message utilisateur puis réponse assistant)
        et :attr:`last_stats` est renseigné une fois la réponse terminée.

        Args:
            user_text: Texte saisi par l'utilisateur.
            stream: ``True`` pour un streaming SSE (yield par delta), ``False``
                pour une réponse complète en un seul bloc.

        Yields:
            Les deltas de texte au fur et à mesure (stream), ou la réponse
            complète en un bloc (pas de stream).

        Raises:
            ChatError: Serveur injoignable, erreur HTTP, JSON invalide ou
                aucune réponse reçue.
        """
        self.history.append(ChatMessage("user", user_text))
        payload = json.dumps(self.request_payload(stream=stream)).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            **self.extra_headers,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            self.url, data=payload, headers=headers, method="POST"
        )

        parts: list[str] = []
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        first_token_at: float | None = None
        last_token_at: float | None = None
        generated_chunks = 0
        started = time.perf_counter()

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if stream:
                    for chunk in sse_chunks(response):
                        usage_prompt, usage_completion = extract_usage(chunk)
                        if usage_prompt is not None:
                            prompt_tokens = usage_prompt
                        if usage_completion is not None:
                            completion_tokens = usage_completion
                        delta = extract_delta(chunk)
                        if not delta:
                            continue
                        parts.append(delta)
                        now = time.perf_counter()
                        if first_token_at is None:
                            first_token_at = now
                        last_token_at = now
                        generated_chunks += 1
                        yield delta
                else:
                    data = json.loads(response.read().decode("utf-8", "replace"))
                    prompt_tokens, completion_tokens = extract_usage(data)
                    content = extract_message(data)
                    if content:
                        now = time.perf_counter()
                        first_token_at = last_token_at = now
                        generated_chunks = 1
                        parts.append(content)
                        yield content
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise ChatError(f"Erreur HTTP {exc.code} : {detail}") from exc
        except urllib.error.URLError as exc:
            raise ChatError(f"Serveur injoignable ({self.url}) : {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise ChatError("Réponse JSON invalide du serveur.") from exc

        finished = time.perf_counter()
        if not parts:
            raise ChatError("Le serveur n'a renvoyé aucun token.")

        text = "".join(parts)
        self.history.append(ChatMessage("assistant", text))
        self._trim_history()

        completion_count = completion_tokens or generated_chunks
        ttft = first_token_at - started if first_token_at is not None else None
        span = (
            last_token_at - first_token_at
            if first_token_at is not None and last_token_at is not None
            else None
        )
        self.last_stats = ChatStats(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_count or None,
            ttft_s=ttft,
            generation_span_s=span,
            total_s=finished - started,
        )

    def _trim_history(self) -> None:
        """Applique la fenêtre glissante à l'historique en place."""
        if self.max_history > 0 and len(self.history) > self.max_history:
            self.history = self.history[self._fenetre_start() :]
