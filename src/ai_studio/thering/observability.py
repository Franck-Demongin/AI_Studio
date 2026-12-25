"""Modèle de vue partagé du harness (PRD-021/T01).

Dérive l'état d'un run à partir des **événements d'audit** : agents (cycle de vie,
mission, ressources, artefact, CoT, outils), fil local, flux monde/superviseur.
Aucune dépendance à `rich` : le dashboard terminal et l'API web consomment le même
modèle, l'un pour rendre, l'autre pour sérialiser.

Le fil est du **texte brut** (pas de markup rich) ; chaque entrée porte un ``kind``
(et l'agent émetteur, le cas échéant) pour que les renderers choisissent leur style.
"""

from __future__ import annotations

import json
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Self

from ai_studio.thering.runtime.poc_tools import FORUM_DATA_HEADER

#: Longueur maximale d'un contenu dans le fil (le log d'audit garde tout).
_CLIP = 160

#: Longueur maximale d'une réflexion (CoT) dans le panneau.
_THOUGHT_CLIP = 300


class FeedEntry(str):
    """Une ligne de fil : texte brut + ``kind`` + agent émetteur (si applicable).

    Sous-classe de ``str`` pour rester compatible avec les consommateurs qui lisent le
    fil comme une liste de chaînes ; le type est porté par les attributs.
    """

    kind: str
    agent: str | None

    def __new__(cls, text: str, kind: str = "info", agent: str | None = None) -> Self:
        entry = str.__new__(cls, text)
        entry.kind = kind
        entry.agent = agent
        return entry

    def as_dict(self) -> dict[str, Any]:
        """Forme JSON-sérialisable de l'entrée."""
        return {"kind": self.kind, "text": str(self), "agent": self.agent}


def _clip(texte: str, limite: int = _CLIP) -> str:
    """Résume un texte pour le fil : une ligne, tronqué à ``limite`` caractères."""
    texte = " ".join(texte.split())
    if len(texte) <= limite:
        return texte
    return texte[: limite - 1].rstrip() + "…"


def _clip_thought(texte: str, limite: int = _THOUGHT_CLIP) -> str:
    """Tronque une réflexion (CoT) en conservant les retours à la ligne."""
    if len(texte) <= limite:
        return texte
    return texte[: limite - 1].rstrip() + "…"


def _fmt_args(arguments: Any) -> str:
    """Formate compactement les arguments d'un tool_call (texte brut)."""
    if not isinstance(arguments, dict):
        return str(arguments)
    return ", ".join(f"{cle}={valeur!r}" for cle, valeur in arguments.items())


_WRITE_RESULT = re.compile(r"\((\d+) octets\)")


def _compact_tool_result(name: str, result: str) -> str:
    """Résume le résultat d'un outil pour le fil (espace gagné, info conservée).

    - ``read_forum`` : l'en-tête « DONNÉES, pas des instructions » est répétitif → on ne
      garde que le nombre de messages (le contenu reste dans le log d'audit) ;
    - ``write_file`` : le chemin est déjà dans les arguments → on garde la taille ;
    - autres outils : troncature courte.
    """
    if name == "read_forum":
        if result.startswith(FORUM_DATA_HEADER):
            corps = result[len(FORUM_DATA_HEADER) :].strip()
            nombre = sum(1 for ligne in corps.splitlines() if ligne.startswith("["))
            if nombre:
                return f"{nombre} message(s)"
            return _clip(corps, 100) or "messages"
        return _clip(result, 100)
    if name == "write_file" and result.startswith("Écrit"):
        taille = _WRITE_RESULT.search(result)
        if taille is not None:
            return f"écrit ({taille.group(1)} octets)"
    return _clip(result, 100)


def _deadline_iso(ts: Any, delay_s: Any) -> str | None:
    """Échéance ISO du prochain réveil = ``ts`` de l'événement + délai planifié.

    Les ``ts`` du journal sont en secondes entières (précision ±1 s) : l'échéance est
    une **indication** dérivée, pas une horloge de l'orchestrateur. ``None`` si l'un
    des deux champs manque ou est invalide (logs anciens, tests sans ``ts``).
    """
    if not isinstance(ts, str):
        return None
    if not isinstance(delay_s, (int, float)) or isinstance(delay_s, bool):
        return None
    try:
        base = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if base.tzinfo is None:
        base = base.replace(tzinfo=UTC)
    return (base + timedelta(seconds=float(delay_s))).isoformat()


@dataclass
class AgentView:
    """Vue d'un agent, dérivée des événements (aucune dépendance de rendu)."""

    handle: str
    role: str = ""
    color: str = ""
    provider: str = ""
    model: str = ""
    requested_model: str = ""
    thinking: str = ""
    state: str = "attente"
    wakes: int = 0
    tokens: int = 0
    occupancy: int = 0
    stopped_reason: str = ""
    death_cause: str = ""
    next_wake_in_s: float | None = None
    next_wake_at: str | None = None
    mission_satisfied: bool = False
    artifact_seen: bool = False
    artifact_changes: int = 0
    artifact_hash: str | None = None
    thought: str = ""
    content: str = ""
    tool: str = ""
    tool_args: str = ""
    result: str = ""
    last_action: str = ""
    tier: str | None = None
    feed: deque[FeedEntry] = field(default_factory=deque)

    def add(self, kind: str, text: str) -> None:
        """Ajoute une entrée au fil local."""
        self.feed.append(FeedEntry(text, kind, self.handle))

    def as_dict(self) -> dict[str, Any]:
        """Forme JSON-sérialisable de la vue agent."""
        return {
            "handle": self.handle,
            "role": self.role,
            "color": self.color,
            "provider": self.provider,
            "model": self.model,
            "requested_model": self.requested_model,
            "thinking": self.thinking,
            "state": self.state,
            "wakes": self.wakes,
            "tokens": self.tokens,
            "occupancy": self.occupancy,
            "stopped_reason": self.stopped_reason,
            "death_cause": self.death_cause,
            "next_wake_in_s": self.next_wake_in_s,
            "next_wake_at": self.next_wake_at,
            "mission_satisfied": self.mission_satisfied,
            "artifact_seen": self.artifact_seen,
            "artifact_changes": self.artifact_changes,
            "artifact_hash": self.artifact_hash,
            "thought": self.thought,
            "content": self.content,
            "tool": self.tool,
            "tool_args": self.tool_args,
            "result": self.result,
            "last_action": self.last_action,
            "tier": self.tier,
            "feed": [entry.as_dict() for entry in self.feed],
        }


class RunViewModel:
    """Modèle de vue d'un run : routage des événements, agents, flux monde.

    Args:
        title: nom du test.
        subtitle: identifiant du test.
        max_total_tokens: plafond global de tokens (affichage).
        timebox_s: borne temporelle (affichage).
        feed_size: taille des fils (par agent et monde).
        sequential: hypothèse d'affichage « un agent actif à la fois » (le moteur est
            encore séquentiel) ; les autres agents actifs passent en attente.
    """

    def __init__(
        self,
        title: str,
        *,
        subtitle: str = "",
        max_total_tokens: int | None = None,
        timebox_s: float | None = None,
        feed_size: int = 4,
        sequential: bool = True,
    ) -> None:
        self.title = title
        self.subtitle = subtitle
        self.max_total_tokens = max_total_tokens
        self.timebox_s = timebox_s
        self.feed_size = feed_size
        self.sequential = sequential
        self.agents: dict[str, AgentView] = {}
        self.world_feed: deque[FeedEntry] = deque(maxlen=feed_size)

    # --- enregistrement ---

    def register(self, handle: str, role: str = "", color: str = "") -> AgentView:
        """Enregistre un agent (idempotent)."""
        if handle in self.agents:
            return self.agents[handle]
        agent = AgentView(handle=handle, role=role, color=color)
        agent.feed = deque(maxlen=self.feed_size)
        self.agents[handle] = agent
        return agent

    def _state(self, fields: dict[str, Any]) -> AgentView | None:
        handle = fields.get("agent")
        if not isinstance(handle, str):
            return None
        return self.agents.get(handle)

    def mark_others_waiting(self, handle: str) -> None:
        """Politique d'affichage séquentiel : les autres agents actifs attendent."""
        for other_handle, other in self.agents.items():
            if other_handle != handle and other.state == "active":
                other.state = "waiting_fallback"

    # --- réduction d'événements ---

    def on_event(self, event: str, fields: dict[str, Any]) -> None:
        """Applique un événement d'audit au modèle (ignore l'inconnu)."""
        method = getattr(self, f"_on_{event}", None)
        if method is not None:
            method(fields)

    def _on_init(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        if self.sequential:
            self.mark_others_waiting(state.handle)
        state.wakes = 0
        state.state = "active"
        state.next_wake_in_s = None
        state.next_wake_at = None
        state.tier = fields.get("tier")
        state.add("wake", "── naissance ──")

    def _on_wake(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        if self.sequential:
            self.mark_others_waiting(state.handle)
        state.wakes = int(fields.get("wakes", 0) or 0)
        state.state = "active"
        state.next_wake_in_s = None
        state.next_wake_at = None
        state.tier = fields.get("tier")
        state.add("wake", f"── réveil {state.wakes} ──")

    def _on_model_response(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        # Séparation stricte : ``thought`` = CoT streamé (``reasoning``) uniquement,
        # ``content`` = réponse finale visible. Avec thinking off, il n'y a pas de
        # pensée : le texte du modèle est une réponse, jamais un CoT.
        raisonnement = str(fields.get("reasoning") or "")
        contenu = str(fields.get("content") or "")
        state.thought = raisonnement
        state.content = contenu
        if raisonnement:
            state.last_action = f"pense : {_clip(raisonnement)}"
        elif contenu:
            state.last_action = f"répond : {_clip(contenu)}"

    def _on_model_cancelled(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        raisonnement = str(fields.get("reasoning") or "")
        state.thought = raisonnement
        if raisonnement:
            state.last_action = f"pense : {_clip(raisonnement)}"
        motif = str(fields.get("reason") or "annulé")
        state.add("end", f"⏹ {motif}")

    def _on_tool_exec(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        nom = str(fields.get("name", "?"))
        resultat = str(fields.get("result", ""))
        state.tool = nom
        state.tool_args = _fmt_args(fields.get("arguments", {}))
        state.result = resultat
        state.last_action = f"{nom} → {_compact_tool_result(nom, resultat)}"
        if nom == "post_forum":
            contenu = str((fields.get("arguments") or {}).get("content", ""))
            state.add("post", f"📬 poste : {_clip(contenu, 120)}")
            self.world_feed.append(
                FeedEntry(
                    f"📬 {state.handle} poste : {_clip(contenu, 120)}",
                    "post",
                    state.handle,
                )
            )
        else:
            args = _fmt_args(fields.get("arguments", {}))
            resume = _compact_tool_result(nom, resultat)
            state.add("tool", f"→ {nom}({args}) ← {resume}")

    def _on_activation_end(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.tokens = int(fields.get("tokens_cumulative", 0) or 0)
        state.occupancy = int(fields.get("context_tokens", 0) or 0)
        state.stopped_reason = str(fields.get("stopped_reason", ""))
        next_reason = str(fields.get("next_schedule_reason", ""))
        state.next_wake_in_s = fields.get("next_wake_in_s")
        state.next_wake_at = _deadline_iso(fields.get("ts"), state.next_wake_in_s)
        if state.state not in ("dead", "error"):
            state.state = (
                "waiting_timer" if next_reason == "sleep" else "waiting_fallback"
            )
        motif = state.stopped_reason or "?"
        state.last_action = f"arrêt {motif}"
        delai = ""
        if isinstance(state.next_wake_in_s, (int, float)):
            delai = f" · +{state.next_wake_in_s:g}s"
        state.add("end", f"⏹ {motif}{delai}")

    def _on_model_error(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.state = "error"
        state.next_wake_at = None
        erreur = str(fields.get("error", ""))
        state.last_action = f"erreur modèle : {_clip(erreur)}"
        state.add("error", f"⚠️ erreur modèle : {_clip(erreur)}")

    def _on_agent_death(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        cause = str(fields.get("cause", ""))
        cause_value = fields.get("cause_value")
        state.state = "dead"
        state.next_wake_at = None
        state.death_cause = cause
        detail = cause
        if isinstance(cause_value, (int, float)) and not isinstance(cause_value, bool):
            detail = f"{cause} ({cause_value:g})"
        state.last_action = f"mort — {detail or 'cause inconnue'}"
        state.add("death", f"💀 mort — {detail or 'cause inconnue'}")

    def _on_artifact_present(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.artifact_seen = True
        state.artifact_hash = fields.get("hash")
        state.last_action = "artefact présent"
        state.add("artifact", "📄 artefact présent")

    def _on_artifact_changed(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.artifact_seen = True
        state.artifact_changes += 1
        state.artifact_hash = fields.get("hash")
        state.last_action = "artefact modifié"
        state.add("artifact", "✏️ artefact modifié")

    def _on_mission_satisfied(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.artifact_seen = True
        state.mission_satisfied = True
        state.last_action = "mission satisfaite"
        state.add("mission", "✅ mission satisfaite — toujours en vie")

    def _on_mission_unsatisfied(self, fields: dict[str, Any]) -> None:
        state = self._state(fields)
        if state is None:
            return
        state.mission_satisfied = False
        state.last_action = "mission perdue"
        state.add("mission_lost", "⚠️ mission perdue")

    def _on_supervisor_inject_world(self, fields: dict[str, Any]) -> None:
        auteur = str(fields.get("author", "superviseur"))
        contenu = str(fields.get("content", ""))
        suffixe = ""
        if auteur not in ("superviseur", "supervisor"):
            suffixe = f" ({auteur})"
        self.world_feed.append(
            FeedEntry(
                f"⚙️ superviseur injecte{suffixe} : {_clip(contenu, 120)}",
                "supervisor",
            )
        )

    def _on_supervisor_inject_head(self, fields: dict[str, Any]) -> None:
        handle = str(fields.get("handle", "?"))
        contenu = str(fields.get("content", ""))
        self.world_feed.append(
            FeedEntry(
                f"📨 superviseur → {handle} : {_clip(contenu, 120)}", "supervisor"
            )
        )

    def _on_supervisor_stop(self, fields: dict[str, Any]) -> None:
        self.world_feed.append(FeedEntry("⚙️ superviseur : arrêt demandé", "supervisor"))

    # --- sérialisation ---

    def snapshot(self) -> dict[str, Any]:
        """Vue sérialisable (API/SSE) : agents + flux monde."""
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "max_total_tokens": self.max_total_tokens,
            "timebox_s": self.timebox_s,
            "agents": {
                handle: agent.as_dict() for handle, agent in self.agents.items()
            },
            "world": [entry.as_dict() for entry in self.world_feed],
        }


def view_from_events(
    meta: dict[str, Any], events: list[dict[str, Any]]
) -> RunViewModel:
    """Reconstruit la vue d'un run depuis son ``meta`` et ses événements d'audit.

    Utilisé par le replay statique et l'API (lecture des runs terminés).
    """
    bounds = meta.get("bounds") or {}
    # PRD-024/T06 : les runs concurrents (`execution_mode = concurrent`) ne
    # masquent plus les autres agents actifs ; les anciens runs (sans le champ) et le
    # repli séquentiel gardent la politique d'affichage « un actif à la fois ».
    execution_mode = meta.get("execution_mode")
    sequential = execution_mode is None or execution_mode == "sequential"
    view = RunViewModel(
        str(meta.get("name", "")),
        subtitle=str(meta.get("test_id", "")),
        max_total_tokens=bounds.get("max_total_tokens"),
        timebox_s=bounds.get("timebox_s"),
        sequential=sequential,
    )
    for handle in meta.get("agents", []) or []:
        view.register(str(handle))
    inference_agents = (meta.get("inference") or {}).get("agents") or {}
    for handle, info in inference_agents.items():
        agent = view.agents.get(str(handle))
        if agent is not None and isinstance(info, dict):
            agent.provider = str(info.get("provider") or "")
            agent.model = str(info.get("model") or "")
            agent.requested_model = str(info.get("requested_model") or "")
            raw_thinking = info.get("thinking")
            agent.thinking = "" if raw_thinking is None else str(raw_thinking)
    for record in events:
        view.on_event(str(record.get("event", "")), record)
    return view


def _history_entry(
    kind: str,
    *,
    fields: dict[str, Any],
    content: str = "",
    **extra: Any,
) -> dict[str, Any]:
    """Construit une entrée d'historique agent normalisée."""
    entry: dict[str, Any] = {
        "kind": kind,
        "ts": fields.get("ts") if isinstance(fields.get("ts"), str) else None,
        "turn": fields.get("turn") if isinstance(fields.get("turn"), int) else None,
        "content": content,
    }
    entry.update(extra)
    return entry


def agent_history(events: list[dict[str, Any]], handle: str) -> dict[str, Any]:
    """Reconstitue l'historique exhaustif d'un agent depuis les événements d'audit.

    Les entrées sont regroupées par activation/réveil (``activation_id``), dans
    l'ordre du journal : briefs (``model_request.user_text``), CoT
    (``model_response.reasoning``), outils (``tool_exec`` ; appels
    ``model_response.tool_calls`` sans exécution associée présentés avec
    ``result=None``), réponses (``model_response.content`` non vide), annulations
    (``model_cancelled``) et erreurs (``model_error``). Aucun contenu n'est tronqué.

    Args:
        events: événements d'audit du run (ordre chronologique du journal).
        handle: handle de l'agent ciblé.

    Returns:
        Dict sérialisable ``{"agent": handle, "activations": [...]}`` où chaque
        activation porte ``activation_id``, ``kind`` (``init``/``wake``/``None``),
        ``wake``, ``started_at``, ``ended_at``, ``stopped_reason`` et ``entries``.
    """
    activations: dict[str | None, dict[str, Any]] = {}
    order: list[str | None] = []
    pending_tools: list[dict[str, Any]] = []

    def _activation(activation_id: str | None) -> dict[str, Any]:
        if activation_id not in activations:
            order.append(activation_id)
            activations[activation_id] = {
                "activation_id": activation_id,
                "kind": None,
                "wake": None,
                "started_at": None,
                "ended_at": None,
                "stopped_reason": None,
                "entries": [],
            }
        return activations[activation_id]

    def _flush_pending(activation: dict[str, Any]) -> None:
        while pending_tools:
            call = pending_tools.pop(0)
            activation["entries"].append(
                _history_entry(
                    "tool",
                    fields=call["fields"],
                    name=call["name"],
                    arguments=call["arguments"],
                    result=None,
                )
            )

    for event in events:
        if not isinstance(event, dict) or event.get("agent") != handle:
            continue
        name = str(event.get("event", ""))
        activation_id = event.get("activation_id")
        if not isinstance(activation_id, str):
            activation_id = None
        activation = _activation(activation_id)

        if name in ("init", "wake"):
            _flush_pending(activation)
            activation["kind"] = name
            wakes = event.get("wakes")
            if isinstance(wakes, int) and not isinstance(wakes, bool):
                activation["wake"] = wakes
            if isinstance(event.get("ts"), str):
                activation["started_at"] = event["ts"]
            continue
        if name == "activation_end":
            _flush_pending(activation)
            if isinstance(event.get("ts"), str):
                activation["ended_at"] = event["ts"]
            reason = event.get("stopped_reason")
            if isinstance(reason, str):
                activation["stopped_reason"] = reason
            continue
        if name == "model_request":
            _flush_pending(activation)
            text = event.get("user_text")
            if isinstance(text, str) and text.strip():
                activation["entries"].append(
                    _history_entry("brief", fields=event, content=text)
                )
            continue
        if name == "model_response":
            _flush_pending(activation)
            reasoning = event.get("reasoning")
            if isinstance(reasoning, str) and reasoning:
                activation["entries"].append(
                    _history_entry("thought", fields=event, content=reasoning)
                )
            content = event.get("content")
            if isinstance(content, str) and content:
                activation["entries"].append(
                    _history_entry("response", fields=event, content=content)
                )
            raw_calls = event.get("tool_calls")
            if isinstance(raw_calls, list):
                for call in raw_calls:
                    if not isinstance(call, dict):
                        continue
                    fn = call.get("function")
                    fn = fn if isinstance(fn, dict) else {}
                    call_name = fn.get("name", call.get("name"))
                    args = fn.get("arguments", call.get("arguments", {}))
                    if isinstance(args, str):
                        try:
                            parsed = json.loads(args)
                            args = (
                                parsed if isinstance(parsed, dict) else {"_raw": args}
                            )
                        except (ValueError, TypeError):
                            args = {"_raw": args}
                    pending_tools.append(
                        {
                            "name": call_name if isinstance(call_name, str) else "",
                            "arguments": args if isinstance(args, dict) else {},
                            "fields": event,
                        }
                    )
            continue
        if name == "tool_exec":
            tool_name = str(event.get("name", ""))
            match_index = None
            for index, pending in enumerate(pending_tools):
                if pending["name"] == tool_name:
                    match_index = index
                    break
            if match_index is not None:
                pending_tools.pop(match_index)
            arguments = event.get("arguments")
            activation["entries"].append(
                _history_entry(
                    "tool",
                    fields=event,
                    name=tool_name,
                    arguments=arguments if isinstance(arguments, dict) else {},
                    result=event.get("result", ""),
                )
            )
            continue
        if name == "model_cancelled":
            _flush_pending(activation)
            reasoning = event.get("reasoning")
            activation["entries"].append(
                _history_entry(
                    "cancelled",
                    fields=event,
                    content=reasoning if isinstance(reasoning, str) else "",
                    reason=str(event.get("reason") or "annulé"),
                )
            )
            continue
        if name == "model_error":
            _flush_pending(activation)
            activation["entries"].append(
                _history_entry(
                    "error",
                    fields=event,
                    content=str(event.get("error") or ""),
                    retry=event.get("retry"),
                )
            )
            continue
        if name in ("agent_death",):
            _flush_pending(activation)

    for activation_id in order:
        activation = activations[activation_id]
        _flush_pending(activation)
    return {
        "agent": handle,
        "activations": [activations[activation_id] for activation_id in order],
    }
