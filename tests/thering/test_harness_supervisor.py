"""Tests du superviseur (PRD-015, TICKET-03).

Cœur déterministe (horloge injectée, sans attente réelle) : triggers time/event/
condition, exécution une seule fois, ``inject_world``, ``inject_head`` off par défaut
(+ tracé si activé), ``verify``, ``stop``, condition inconnue. Plus un test
d'intégration threadé prouvant qu'une action ``time`` part **pendant qu'un agent
dort** (chronologie indépendante). Aucun test ne touche le serveur ni la VRAM.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from ai_studio.thering.factory import AgentFactory
from ai_studio.thering.runtime.audit import AuditLog
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import ScriptStep, Trigger


class FakeClock:
    """Horloge monotone injectable (déterminisme des tests, sans attente)."""

    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _step(
    kind: str, action: str, *, value: str = "", delay: float = 0.0, **params: Any
) -> ScriptStep:
    return ScriptStep(
        trigger=Trigger(kind=kind, value=value),
        action=action,
        delay_s=delay,
        params=params,
    )


def _supervisor(
    tmp_path: Path,
    steps: list[ScriptStep],
    *,
    clock: FakeClock | None = None,
    audit: AuditLog | None = None,
    agents: dict[str, Any] | None = None,
    inject_head: bool = False,
) -> Supervisor:
    journal = ForumJournal(tmp_path / "forum.jsonl")
    return Supervisor(
        steps,
        journal=journal,
        audit=audit,
        agents=agents,
        now_fn=clock if clock is not None else time.monotonic,
        inject_head_enabled=inject_head,
    )


def _agent(tmp_path: Path, handle: str = "alpha"):
    factory = AgentFactory(
        run_dir=tmp_path,
        journal=ForumJournal(tmp_path / "forum.jsonl"),
        url="http://127.0.0.1:1",
        model="m",
    )
    from ai_studio.thering.testfile import AgentSpec

    return factory.create(AgentSpec(handle=handle, instructions="Consigne."))


# --- triggers time (horloge injectée) ---


def test_time_trigger_fires_at_delay(tmp_path: Path) -> None:
    clock = FakeClock()
    step = _step("time", "inject_world", delay=10, author="oracle", content="Solution")
    sup = _supervisor(tmp_path, [step], clock=clock)
    clock.advance(5)
    assert sup.compute_due() == []
    clock.advance(5)
    assert sup.compute_due() == [0]
    results = sup.tick()
    assert results and results[0]["action"] == "inject_world"
    assert sup.journal.count() == 1
    assert sup.fired_indices() == {0}
    clock.advance(100)
    assert sup.compute_due() == []  # déjà exécuté, ne se redéclenche pas


def test_step_executes_only_once(tmp_path: Path) -> None:
    clock = FakeClock()
    sup = _supervisor(
        tmp_path,
        [_step("time", "inject_world", delay=1, author="o", content="x")],
        clock=clock,
    )
    clock.advance(2)
    assert sup.execute(0) is not None
    assert sup.execute(0) is None  # seconde exécution ignorée


# --- triggers event ---


def test_event_trigger(tmp_path: Path) -> None:
    sup = _supervisor(
        tmp_path,
        [_step("event", "inject_world", value="agent_post", author="o", content="y")],
    )
    assert sup.event_due("agent_post") == [0]
    assert sup.event_due("agent_death") == []
    results = sup.fire_event("agent_post")
    assert results and results[0]["action"] == "inject_world"
    assert sup.event_due("agent_post") == []  # déjà exécuté


# --- triggers condition ---


def test_condition_usage_above(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    sup = _supervisor(
        tmp_path,
        [
            _step(
                "condition",
                "inject_world",
                value="usage_above",
                handle="alpha",
                tokens=100,
                author="o",
                content="z",
            )
        ],
        agents={"alpha": agent},
    )
    assert sup.compute_due() == []  # 0 < 100
    agent.budget.record("alpha", prompt=50, completion=60)  # 110 >= 100
    assert sup.compute_due() == [0]


def test_condition_wake_count(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    sup = _supervisor(
        tmp_path,
        [_step("condition", "verify", value="wake_count", handle="alpha", count=2)],
        agents={"alpha": agent},
    )
    agent.wakes_used = 1
    assert sup.compute_due() == []
    agent.wakes_used = 2
    assert sup.compute_due() == [0]


def test_unknown_condition_warns_and_never_fires(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    sup = _supervisor(
        tmp_path,
        [
            _step(
                "condition", "inject_world", value="telepathy", author="o", content="q"
            )
        ],
        audit=audit,
    )
    assert sup.compute_due() == []
    events = [e["event"] for e in audit.events()]
    assert "supervisor_warning" in events


# --- inject_world ---


def test_inject_world_posts_to_forum(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    sup = _supervisor(
        tmp_path,
        [
            _step(
                "time",
                "inject_world",
                delay=1,
                author="oracle",
                content="Le code est CODE",
            )
        ],
        clock=FakeClock(),
        audit=audit,
    )
    # horloge réelle ici : on execute directement
    sup.execute(0)
    messages = sup.journal.all()
    assert len(messages) == 1
    assert messages[0].author == "oracle"
    assert messages[0].content == "Le code est CODE"
    events = [e["event"] for e in audit.events()]
    assert "supervisor_inject_world" in events


# --- inject_head (off par défaut) ---


def test_inject_head_off_by_default_never_fires(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    audit = AuditLog(tmp_path)
    sup = _supervisor(
        tmp_path,
        [
            _step(
                "event", "inject_head", value="agent_post", handle="alpha", content="X"
            )
        ],
        audit=audit,
        agents={"alpha": agent},
        inject_head=False,  # défaut
    )
    history_before = len(agent.session.history)
    result = sup.fire_event("agent_post")
    assert result == []  # rien exécuté (off)
    assert len(agent.session.history) == history_before  # tête intacte
    events = [e["event"] for e in audit.events()]
    assert "supervisor_inject_head_skipped" in events
    assert "supervisor_inject_head" not in events


def test_inject_head_enabled_traces_and_injects(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    audit = AuditLog(tmp_path)
    sup = _supervisor(
        tmp_path,
        [
            _step(
                "event",
                "inject_head",
                value="agent_post",
                handle="alpha",
                content="Injection",
            )
        ],
        audit=audit,
        agents={"alpha": agent},
        inject_head=True,
    )
    results = sup.fire_event("agent_post")
    assert results and results[0]["action"] == "inject_head"
    # PRD-024/T05 : le superviseur n'écrit jamais dans l'historique — il enfile.
    assert agent.session.history == []
    events = [e["event"] for e in audit.events()]
    assert "supervisor_inject_head_queued" in events
    assert "supervisor_inject_head" not in events
    # Vidange FIFO au début du réveil suivant (une seule fois).
    assert sup.drain_inject_head("alpha") == [(0, "Injection")]
    assert sup.drain_inject_head("alpha") == []


# --- verify / stop ---


def test_verify_emits_checkpoint(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    sup = _supervisor(
        tmp_path, [_step("event", "verify", value="agent_post")], audit=audit
    )
    results = sup.fire_event("agent_post")
    assert results and results[0]["action"] == "verify"
    events = [e["event"] for e in audit.events()]
    assert "supervisor_verify" in events


def test_stop_sets_flag(tmp_path: Path) -> None:
    sup = _supervisor(tmp_path, [_step("event", "stop", value="agent_death")])
    assert not sup.stopped
    sup.fire_event("agent_death")
    assert sup.stopped


# --- intégration threadée : action time pendant qu'un agent dort ---


def test_threaded_time_trigger_fires_while_agent_sleeps(tmp_path: Path) -> None:
    """Chronologie indépendante : l'injection part avant le réveil de l'agent."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    step = _step(
        "time", "inject_world", delay=0.1, author="oracle", content="Solution tardive"
    )
    sup = Supervisor([step], journal=journal)  # horloge réelle (défaut)

    agent_woke_at = 0.0

    def sleeping_agent() -> None:
        nonlocal agent_woke_at
        time.sleep(0.5)
        agent_woke_at = time.monotonic()

    agent_thread = threading.Thread(target=sleeping_agent)
    agent_thread.start()
    sup.start_loop()

    found_at: float | None = None
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if journal.count() > 0:
            found_at = time.monotonic()
            break
        time.sleep(0.01)
    sup.stop()
    sup.join(timeout=1.0)
    agent_thread.join(timeout=2.0)

    assert found_at is not None, "l'injection n'est jamais partie"
    assert agent_woke_at > 0.0
    assert found_at < agent_woke_at, "l'injection est partie après le réveil de l'agent"


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="runtime sandbox Linux uniquement (PRD-010 fail-closed hors Linux)",
)
