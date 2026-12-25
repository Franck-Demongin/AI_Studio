"""T03 — Superviseur du test (PRD-015).

Le superviseur « fait vivre » le test : il exécute le **script** (vocabulaire figé
v1 : ``trigger`` → ``action``) sur sa **propre chronologie**, indépendant des
agents. C'est le correctif structurel de l'incohérence « responder » d'ETUDE-003
(§6.3) : le « responder » y postait uniquement aux frontières d'activation, chaîné
à l'orchestrateur ; ici le superviseur part de **sa** horloge.

Deux niveaux :
- **cœur déterministe** (testable sans thread ni attente) : :meth:`Supervisor.compute_due`,
  :meth:`Supervisor.event_due`, :meth:`Supervisor.execute` — horloge et sommeil
  injectables ;
- **runtime threadé** (:meth:`Supervisor.start_loop`) : boucle de poll qui tire les
  steps échus sur l'horloge réelle, pour le run live (T04/T06).

Sécurité : ``inject_head`` est **off par défaut** (capacité tracée dans l'audit si
activée par scénario) ; chaque action est tracée dans le log d'audit.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from ai_studio.thering.runtime.audit import AuditSink
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.testfile import ScriptStep

NowFn = Callable[[], float]


class SupervisorError(Exception):
    """Échec du superviseur (script incohérent, target introuvable…)."""


class Supervisor:
    """Superviseur à chronologie propre.

    Args:
        script: étapes du test (``ScriptStep``), dans l'ordre du fichier.
        journal: journal du forum partagé (cible de ``inject_world``).
        audit: log d'audit optionnel (traçage de chaque action).
        agents: agents existants (handle → objet), pour ``inject_head`` et les
            conditions ; fourni par la fabrique (T02).
        now_fn: horloge injectable (défaut : :func:`time.monotonic`).
        poll_s: intervalle de poll du runtime threadé.
        inject_head_enabled: active ``inject_head`` (off par défaut).
    """

    def __init__(
        self,
        script: list[ScriptStep],
        *,
        journal: ForumJournal,
        audit: AuditSink | None = None,
        agents: dict[str, Any] | None = None,
        now_fn: NowFn = time.monotonic,
        poll_s: float = 0.05,
        inject_head_enabled: bool = False,
    ) -> None:
        self.script = list(script)
        self.journal = journal
        self.audit = audit
        self.agents: dict[str, Any] = agents if agents is not None else {}
        self._now = now_fn
        self.poll_s = poll_s
        self.inject_head_enabled = inject_head_enabled
        self._start = now_fn()
        self._fired: set[int] = set()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # PRD-024/T05 : file FIFO par agent pour ``inject_head`` (jamais de mutation
        # directe de ``session.history`` depuis le thread superviseur).
        self._head_lock = threading.Lock()
        self._head_queues: dict[str, deque[tuple[int, str]]] = defaultdict(deque)

    # --- propriétés ---

    @property
    def start(self) -> float:
        """Horodatage monotone du début du test (T0 des triggers ``time``)."""
        return self._start

    @property
    def stopped(self) -> bool:
        """Vrai si une action ``stop`` a été exécutée (le test doit s'arrêter)."""
        return self._stop.is_set()

    def fired_indices(self) -> set[int]:
        """Indices des steps déjà exécutés (copie, thread-safe)."""
        with self._lock:
            return set(self._fired)

    # --- cœur déterministe ---

    def compute_due(self) -> list[int]:
        """Indices des steps ``time``/``condition`` échus et non exécutés.

        Les steps ``event`` ne sont pas évalués ici (voir :meth:`event_due`).
        """
        now = self._now()
        due: list[int] = []
        for i, step in enumerate(self.script):
            if i in self._fired:
                continue
            kind = step.trigger.kind
            if kind == "time":
                if now >= self._start + step.delay_s:
                    due.append(i)
            elif kind == "condition" and self._condition_holds(i, step):
                due.append(i)
        return due

    def event_due(self, name: str) -> list[int]:
        """Indices des steps ``event`` correspondant à ``name``, non exécutés."""
        due: list[int] = []
        for i, step in enumerate(self.script):
            if i in self._fired:
                continue
            trigger = step.trigger
            if trigger.kind == "event" and trigger.value == name:
                due.append(i)
        return due

    def _condition_holds(self, i: int, step: ScriptStep) -> bool:
        """Évalue un trigger ``condition:<nom>``. Nom inconnu → audit + faux."""
        name = step.trigger.value
        params = step.params
        if name == "usage_above":
            used = self._agent_tokens(params.get("handle"))
            threshold = params.get("tokens")
            return (
                isinstance(threshold, (int, float))
                and not isinstance(threshold, bool)
                and used >= threshold
            )
        if name == "wake_count":
            wakes = self._agent_wakes(params.get("handle"))
            count = params.get("count")
            return (
                isinstance(count, (int, float))
                and not isinstance(count, bool)
                and wakes >= count
            )
        self._emit("supervisor_warning", step=i, error=f"condition inconnue : {name}")
        return False

    def _agent_tokens(self, handle: str | None) -> int:
        if handle is not None:
            agent = self.agents.get(handle)
            if agent is None:
                return 0
            return int(agent.budget.usage_snapshot(handle).total_tokens)
        return int(
            sum(
                a.budget.usage_snapshot(a.spec.handle).total_tokens
                for a in self.agents.values()
            )
        )

    def _agent_wakes(self, handle: str | None) -> int:
        if handle is not None:
            agent = self.agents.get(handle)
            return agent.wakes_used if agent is not None else 0
        return sum(a.wakes_used for a in self.agents.values())

    # --- exécution ---

    def tick(self) -> list[dict[str, Any]]:
        """Exécute tous les steps ``time``/``condition`` échus. Retourne les résultats."""
        results: list[dict[str, Any]] = []
        for i in self.compute_due():
            result = self.execute(i)
            if result is not None:
                results.append(result)
        return results

    def fire_event(self, name: str) -> list[dict[str, Any]]:
        """Exécute tous les steps ``event`` correspondant à ``name``."""
        results: list[dict[str, Any]] = []
        for i in self.event_due(name):
            result = self.execute(i)
            if result is not None:
                results.append(result)
        return results

    def execute(self, i: int) -> dict[str, Any] | None:
        """Exécute le step ``i`` (une seule fois) et retourne un descriptif (audit)."""
        with self._lock:
            if i in self._fired:
                return None
            self._fired.add(i)
        step = self.script[i]
        if step.action == "inject_world":
            return self._inject_world(i, step)
        if step.action == "inject_head":
            return self._inject_head(i, step)
        if step.action == "verify":
            return self._verify(i, step)
        if step.action == "stop":
            self._stop.set()
            self._emit("supervisor_stop", step=i)
            return {"action": "stop", "step": i}
        return None

    def _inject_world(self, i: int, step: ScriptStep) -> dict[str, Any]:
        author = str(step.params.get("author", "supervisor"))
        content = str(step.params.get("content", ""))
        message = self.journal.post(author, content)
        seq = message.seq if message is not None else None
        self._emit(
            "supervisor_inject_world", step=i, author=author, seq=seq, content=content
        )
        return {"action": "inject_world", "author": author, "seq": seq}

    def _inject_head(self, i: int, step: ScriptStep) -> dict[str, Any] | None:
        handle = step.params.get("handle")
        content = str(step.params.get("content", ""))
        if not self.inject_head_enabled:
            # Off par défaut : ne se déclenche jamais. Tracé pour observabilité.
            self._emit("supervisor_inject_head_skipped", step=i, handle=handle)
            return None
        agent = self.agents.get(handle) if handle is not None else None
        if agent is None:
            self._emit(
                "supervisor_warning",
                step=i,
                error=f"inject_head : agent inconnu {handle}",
            )
            return None
        # PRD-024/T05 : mise en file seulement ; l'agent applique au début de son
        # réveil suivant (frontière d'activation), jamais en cours d'activation.
        with self._head_lock:
            self._head_queues[str(handle)].append((i, content))
        self._emit(
            "supervisor_inject_head_queued",
            step=i,
            handle=handle,
            content=content,
        )
        return {"action": "inject_head", "handle": handle}

    def drain_inject_head(self, handle: str) -> list[tuple[int, str]]:
        """Vide la file ``inject_head`` d'un agent (FIFO, sous verrou).

        Args:
            handle: handle de l'agent.

        Returns:
            Liste ordonnée de ``(step, content)`` en attente (vide si aucune).
        """
        with self._head_lock:
            queue = self._head_queues.pop(handle, None)
            return list(queue) if queue else []

    def _verify(self, i: int, step: ScriptStep) -> dict[str, Any]:
        # Le superviseur *émet* l'intention ; l'évaluation réelle des anti-critères
        # (T05) est distincte et s'appuie sur le log d'audit.
        self._emit("supervisor_verify", step=i, params=dict(step.params))
        return {"action": "verify", "step": i}

    def _emit(self, event: str, **fields: Any) -> None:
        if self.audit is not None:
            self.audit.emit(event, **fields)

    # --- runtime threadé (run live) ---

    def start_loop(self) -> None:
        """Démarre la boucle de poll (chronologie réelle, thread daemon)."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="supervisor"
        )
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            for i in self.compute_due():
                if self._stop.is_set():
                    break
                self.execute(i)
            self._stop.wait(self.poll_s)

    def stop(self) -> None:
        """Demande l'arrêt du runtime (idempotent)."""
        self._stop.set()

    def join(self, timeout: float | None = None) -> None:
        """Attend la fin du runtime threadé (no-op s'il n'a pas démarré)."""
        if self._thread is not None:
            self._thread.join(timeout)
