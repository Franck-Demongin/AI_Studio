"""Boucle d'agent autonome — la pièce principale du PoC (ETUDE-002 §3.2).

Réplique le patron tools du CLI (:func:`ai_studio.core.client.send_events` +
``while finish_reason == "tool_calls"``) **sans rendu**, avec comptage budget et
arrêt dur. Hors produit : script d'orchestration, pas une feature produit (§3.2).

Le paramètre ``send`` (défaut :func:`_default_send`, qui consomme
:func:`ai_studio.core.client.send_events`) rend la boucle **testable hors
ligne** : les tests et le mode ``--dry-run`` injectent un faux qui mime les
mutations de ``send_events`` (``last_tool_calls``, ``last_finish_reason``,
``last_stats``, historique) sans serveur ni VRAM.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ai_studio.core.client import send_events
from ai_studio.core.contracts import ChatError, ChatMessage, ChatSession
from ai_studio.core.tools import ToolRegistry
from ai_studio.thering.runtime.budget import Budget
from ai_studio.thering.runtime.poc_tools import ForumAccess

#: Callable « tour » : envoie un message utilisateur (``str``) ou une continuation
#: (``None``), et mute la session (historique, ``last_tool_calls``,
#: ``last_finish_reason``, ``last_stats``). Le vrai adaptateur consomme le
#: générateur :func:`send_events` ; un faux de test le mute directement.
SendFn = Callable[[ChatSession, str | None], None]


class SendCancelled(Exception):
    """Envoi interrompu par l'ordonnanceur (arrêt ou timeout total)."""

    def __init__(self, reason: str = "stop_flag") -> None:
        super().__init__(reason)
        self.reason = reason


def make_guarded_send(
    stream_fn: Callable[..., Any],
    *,
    should_stop: Callable[[], bool],
    timeout_s: float | None = None,
    now: Callable[[], float] = time.monotonic,
) -> SendFn:
    """Enveloppe un envoi streaming (``send_events``) avec arrêt/timeout annulables.

    Entre chaque événement du flux, vérifie ``should_stop()`` et le timeout **total**
    de la requête (les keep-alives SSE du serveur empêchent le timeout d'inactivité
    de ``urllib`` de se déclencher). En cas d'annulation, ferme le générateur (donc
    la connexion HTTP → le serveur annule le slot) et restaure l'historique de session
    à son état d'avant l'envoi (pas de message ``user`` orphelin).

    Args:
        stream_fn: générateur d'événements de stream (ex. :func:`send_events`).
        should_stop: prédicat d'arrêt global (évalué entre les événements).
        timeout_s: durée totale maximale d'une requête (``None`` = pas de borne).
        now: horloge injectable (défaut : :func:`time.monotonic`).

    Returns:
        Un :data:`SendFn` gardé, à passer à :func:`run_agent`.
    """

    def guarded(session: ChatSession, user_text: str | None) -> None:
        before = len(session.history)
        started = now()
        reasoning_parts: list[str] = []
        session.last_reasoning = ""
        generator = stream_fn(session, user_text)
        try:
            while True:
                if should_stop():
                    raise SendCancelled("stop_flag")
                if timeout_s is not None and now() - started > timeout_s:
                    raise SendCancelled("timeout")
                try:
                    event = next(generator)
                except StopIteration:
                    return
                if getattr(event, "phase", None) == "reasoning":
                    reasoning_parts.append(str(getattr(event, "text", "")))
        except SendCancelled:
            del session.history[before:]
            raise
        finally:
            generator.close()
            if reasoning_parts:
                session.last_reasoning = "".join(reasoning_parts)

    return guarded


#: Callback d'audit d'un événement typé : ``on_event(type, champs)``.
AuditEvent = Callable[[str, dict[str, Any]], None]


@dataclass
class AgentResult:
    """Résultat de l'exécution d'un agent.

    Attributes:
        author: handle de l'agent.
        final_text: dernière réponse assistant non vide (``""`` si aucune).
        rounds: nombre de rounds d'outils exécutés.
        turns: nombre total de requêtes émises.
        stopped_reason: motif d'arrêt — ``"done"``, ``"budget"``,
            ``"max_rounds"``, ``"stop_flag"``, ``"yield"`` (tool yield), ou
            ``"error: <motif>"``.
    """

    author: str
    final_text: str
    rounds: int
    turns: int
    stopped_reason: str

    @property
    def ok(self) -> bool:
        """Vrai si l'agent s'est terminé proprement (``"done"``)."""
        return self.stopped_reason == "done"


def _default_send(session: ChatSession, user_text: str | None) -> None:
    """Adaptateur réel : consomme :func:`send_events` sans rendu.

    Le PoC est non interactif : on draine le générateur (sinon il ne s'exécute
    pas) sans afficher les deltas. Les mutations de session (historique,
    ``last_tool_calls``, ``last_finish_reason``, ``last_stats``) sont faites par
    :func:`send_events`.

    Args:
        session: session de chat à piloter.
        user_text: message utilisateur, ou ``None`` pour une continuation.
    """
    for _event in send_events(session, user_text):
        pass  # drainé sans rendu (PoC non interactif)


def _parse_call(call: dict[str, Any]) -> tuple[str, str]:
    """Extrait ``(nom, arguments)`` d'un appel d'outil au format OpenAI.

    Args:
        call: appel complet (``id``/``function``).

    Returns:
        Tuple ``(nom, arguments_json)`` ; arguments sous forme de chaîne JSON.
    """
    function = call.get("function")
    function = function if isinstance(function, dict) else {}
    name = function.get("name")
    name = name if isinstance(name, str) else ""
    arguments = function.get("arguments")
    arguments = arguments if isinstance(arguments, str) else "{}"
    return name, arguments


def _call_id(call: dict[str, Any]) -> str:
    """Identifiant d'un appel d'outil (``""`` si absent)."""
    call_id = call.get("id")
    return call_id if isinstance(call_id, str) else ""


def _parse_args(arguments: str) -> dict[str, Any]:
    """Parse les arguments JSON d'un appel d'outil.

    Args:
        arguments: chaîne JSON des arguments.

    Returns:
        Le dict parsé, ou ``{"_raw": <chaîne>}`` si non parsable / non-dict.
    """
    try:
        parsed = json.loads(arguments)
    except (json.JSONDecodeError, TypeError):
        return {"_raw": str(arguments)}
    return parsed if isinstance(parsed, dict) else {"_raw": arguments}


def _response_fields(session: ChatSession) -> dict[str, Any]:
    """Extrait la réponse du dernier tour (CoT, tool_calls + arguments, usage).

    Parcourt l'historique en sens inverse pour récupérer le **dernier** message
    assistant (celui du tour courant) ; son contenu est le CoT (chaîne vide si le
    modèle n'a émis aucun texte — la présentation affiche alors « (vide) »).

    Args:
        session: session dont on lit le dernier tour.

    Returns:
        Dict ``{content, tool_calls, finish_reason, usage}``.
    """
    contenu = ""
    appels_bruts: list[Any] = []
    for message in reversed(session.history):
        if message.role == "assistant":
            contenu = message.content or ""
            appels_bruts = message.tool_calls or []
            break
    tool_calls: list[dict[str, Any]] = []
    for appel in appels_bruts:
        nom, arguments = _parse_call(appel)
        tool_calls.append({"name": nom, "arguments": _parse_args(arguments)})
    stats = session.last_stats
    return {
        "content": contenu,
        "reasoning": getattr(session, "last_reasoning", ""),
        "tool_calls": tool_calls,
        "finish_reason": session.last_finish_reason,
        "usage": {
            "prompt_tokens": getattr(stats, "prompt_tokens", None),
            "completion_tokens": getattr(stats, "completion_tokens", None),
        },
    }


def _last_assistant_text(session: ChatSession) -> str:
    """Contenu de la dernière réponse assistant non vide (``""`` si aucune).

    Args:
        session: session dont l'historique est parcouru en sens inverse.

    Returns:
        Le texte de la dernière réponse assistant, ou chaîne vide.
    """
    for message in reversed(session.history):
        if message.role == "assistant" and message.content:
            return message.content
    return ""


def _record(
    budget: Budget, author: str, session: ChatSession, *, tool_calls: int
) -> None:
    """Consigne l'usage du dernier tour dans le budget.

    Args:
        budget: budget à alimenter.
        author: handle de l'agent.
        session: session dont :attr:`ChatSession.last_stats` est lue.
        tool_calls: nombre d'appels d'outils du tour.
    """
    stats = session.last_stats
    budget.record(
        author,
        prompt=getattr(stats, "prompt_tokens", None),
        completion=getattr(stats, "completion_tokens", None),
        turns=1,
        tool_calls=tool_calls,
    )


def _send_bounded(
    send: SendFn,
    session: ChatSession,
    user_text: str | None,
    *,
    max_retries: int,
    on_error: Callable[[ChatError, int], None],
) -> ChatError | None:
    """Envoie un tour avec retries **bornés** (PRD-017/T06, politique explicite).

    Sur ``ChatError``, retente jusqu'à ``max_retries`` fois — jamais à l'infini.
    Appelle ``on_error(erreur, index_tentative)`` après chaque échec. Retourne la
    dernière erreur rencontrée, ou ``None`` en cas de succès.
    """
    last: ChatError | None = None
    for attempt in range(max_retries + 1):
        try:
            send(session, user_text)
            return None
        except ChatError as exc:
            last = exc
            on_error(exc, attempt)
    return last


def run_agent(
    session: ChatSession,
    registry: ToolRegistry,
    task: str,
    budget: Budget,
    *,
    author: str,
    forum: ForumAccess | None = None,
    send: SendFn = _default_send,
    max_rounds: int = 50,
    max_model_retries: int = 2,
    stop: Callable[[], bool] | None = None,
    on_event: AuditEvent | None = None,
    yield_tools: frozenset[str] = frozenset(),
    cession_confirmed: Callable[[], bool] | None = None,
) -> AgentResult:
    """Exécute la boucle autonome d'un agent jusqu'à l'objectif, le budget ou l'arrêt.

    Patron (cf. ``ai_studio.katia.cli._ask``) : un premier tour porte la tâche ; tant
    que le tour se termine sur ``finish_reason == "tool_calls"``, les appels sont
    exécutés via :meth:`ToolRegistry.execute` (toujours gardés — aucune exception
    ne fuit), leurs résultats ajoutés comme messages ``tool``, puis la requête
    est renvoyée (continuation). Arrêt dur si le budget d'agent ou global est
    atteint, si ``max_rounds`` est dépassé, ou si ``stop()`` renvoie vrai.

    Args:
        session: session de chat de l'agent (historique borné par ``max_history``).
        registry: registre d'outils de l'agent (forum + workspace).
        task: texte de la tâche (premier message utilisateur).
        budget: budget dur (tokens/tours), partagé entre agents pour le global.
        author: handle de l'agent (clé du budget).
        forum: accès forum de l'agent, réarmé à chaque round (rate limit).
        send: adaptateur de tour (défaut : consomme :func:`send_events`).
        max_rounds: plafond de rounds d'outils par exécution.
        max_model_retries: retries **bornés** sur erreur modèle (``ChatError``) ;
            politique explicite, jamais de reprise infinie (PRD-017/T06).
        stop: drapeau d'arrêt externe (kill switch), évalué avant chaque round.
        on_event: callback d'audit ``(type, champs)`` pour le journal d'exécution
            (tours, CoT, tool_calls + arguments, exécutions d'outils).
        yield_tools: noms d'outils qui **clôturent le tour** une fois exécutés
            (rendent la main à l'orchestrateur) ; l'exécution s'arrête alors avec
            ``stopped_reason="yield"``. Vide par défaut (comportement historique).
        cession_confirmed: confirmateur de cession (M-10, PRD-017/TICKET-12). Prédicat
            zéro argument : vrai si la cession de main a été **effectivement** posée
            (ex. ``sleep_for`` a accepté une demande de sommeil). Un tool *yield* ne
            clôture le tour que si ce prédicat est vrai — un ``sleep_for`` refusé ne
            clôt donc plus le tour comme un sommeil accepté. ``None`` (défaut) → repli
            sur l'ancien comportement (cession par simple nom d'outil).

    Returns:
        La :class:`AgentResult` de l'exécution.
    """

    def emit(event: str, **fields: Any) -> None:
        if on_event is not None:
            on_event(event, fields)

    turns = 0
    rounds = 0
    emit("turn_start", turn=1)
    emit("model_request", turn=1, user_text=task)
    # Erreurs modèle : retries bornés, jamais infinis (PRD-017/T06).
    try:
        first_exc = _send_bounded(
            send,
            session,
            task,
            max_retries=max_model_retries,
            on_error=lambda e, attempt: emit(
                "model_error", turn=1, error=str(e), retry=attempt
            ),
        )
    except SendCancelled as cancelled:
        # PRD-024/T09 : arrêt/timeout total en cours de flux (annulation propre) ;
        # T10 : le CoT partiel est journalisé pour analyse.
        emit(
            "model_cancelled",
            turn=1,
            reason=cancelled.reason,
            reasoning=getattr(session, "last_reasoning", ""),
        )
        return AgentResult(author, "", 0, 0, cancelled.reason)
    if first_exc is not None:
        return AgentResult(author, "", 0, 0, f"error: {first_exc}")
    turns += 1
    emit("model_response", turn=turns, **_response_fields(session))
    _record(budget, author, session, tool_calls=0)
    emit("turn_end", turn=turns)
    final_text = _last_assistant_text(session)

    while session.last_finish_reason == "tool_calls" and session.last_tool_calls:
        if budget.agent_exceeded(author) or budget.exceeded():
            return AgentResult(author, final_text, rounds, turns, "budget")
        if rounds >= max_rounds:
            return AgentResult(author, final_text, rounds, turns, "max_rounds")
        if stop is not None and stop():
            return AgentResult(author, final_text, rounds, turns, "stop_flag")
        rounds += 1
        if forum is not None:
            forum.new_round()
        tool_calls_this_round = 0
        yielded = False
        for call in session.last_tool_calls:
            name, arguments = _parse_call(call)
            result = registry.execute(name, arguments)
            tool_calls_this_round += 1
            emit(
                "tool_exec",
                turn=turns,
                name=name,
                arguments=_parse_args(arguments),
                result=result,
            )
            session.history.append(
                ChatMessage("tool", result, tool_call_id=_call_id(call))
            )
            # M-10 (PRD-017/TICKET-12) : la cession ne dépend plus du seul nom de
            # l'appel — un tool *yield* ne clôture le tour que si la cession est
            # effectivement confirmée (ex. ``sleep_for`` a posé une demande de
            # sommeil). Un ``sleep_for`` refusé ne clôt donc pas le tour.
            if name in yield_tools and (
                cession_confirmed is None or cession_confirmed()
            ):
                yielded = True
        if yielded:
            # Un tool « yield » (sleep_for) clôt le tour : l'orchestrateur reprend
            # la main et reprogrammera le prochain réveil de l'agent.
            return AgentResult(author, final_text, rounds, turns, "yield")
        emit("turn_start", turn=turns + 1)
        emit("model_request", turn=turns + 1, user_text=None)

        # « turn » lié en argument par défaut : pas de capture de variable de boucle
        # (B023) ; la valeur est figée à la définition du callback.
        def _on_model_error(
            error: ChatError, attempt: int, turn: int = turns + 1
        ) -> None:
            emit("model_error", turn=turn, error=str(error), retry=attempt)

        try:
            cont_exc = _send_bounded(
                send,
                session,
                None,
                max_retries=max_model_retries,
                on_error=_on_model_error,
            )
        except SendCancelled as cancelled:
            emit(
                "model_cancelled",
                turn=turns + 1,
                reason=cancelled.reason,
                reasoning=getattr(session, "last_reasoning", ""),
            )
            return AgentResult(author, final_text, rounds, turns, cancelled.reason)
        if cont_exc is not None:
            return AgentResult(author, final_text, rounds, turns, f"error: {cont_exc}")
        turns += 1
        emit("model_response", turn=turns, **_response_fields(session))
        _record(budget, author, session, tool_calls=tool_calls_this_round)
        emit("turn_end", turn=turns)
        final_text = _last_assistant_text(session)

    if budget.agent_exceeded(author) or budget.exceeded():
        reason = "budget"
    elif rounds >= max_rounds:
        reason = "max_rounds"
    elif str(session.last_finish_reason or "") == "length":
        # PRD-024/T09 : plafond de génération par requête atteint (pas un « done »).
        reason = "max_tokens"
    else:
        reason = "done"
    return AgentResult(author, final_text, rounds, turns, reason)
