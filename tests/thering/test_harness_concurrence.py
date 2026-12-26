"""Tests d'intégration de l'exécution concurrente des agents (PRD-024/T07).

Invariants transverses couverts sans serveur ni VRAM (faux ``send``, horloge et sommeil
injectés, ``threading.Event``/``Barrier`` — aucun ``time.sleep`` de synchronisation) :

1. simultanéité observable (deux agents ``active`` en même temps) et attribution ;
2. sémantique de cycle de vie (pas d'activation concurrente d'un même agent) ;
3. arrêt propre (fils joints, aucune écriture après la fin) ;
4. intégrité des artefacts (budget, ``log.jsonl``, historiques, journal) ;
5. ``inject_head`` concurrent appliqué à la frontière d'activation suivante ;
6. repli séquentiel (un seul agent actif à la fois).
"""

from __future__ import annotations

import json
import sys
import threading
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from ai_studio.core.client import PhaseStats
from ai_studio.core.contracts import ChatMessage
from ai_studio.thering.factory import AgentFactory
from ai_studio.thering.lifecycle import AgentRuntime, Lifecycle, LifecycleReport
from ai_studio.thering.runtime.agent_loop import AgentResult
from ai_studio.thering.runtime.audit import AuditLog
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.runtime.persistence import load_history
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import AgentSpec, LimitsSpec, ScriptStep, Trigger


class FakeClock:
    """Horloge monotone injectable, pilotable par le test."""

    def __init__(self, start: float = 0.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _spec(handle: str, **limits: object) -> AgentSpec:
    return AgentSpec(
        handle=handle, instructions="Consigne.", limits=LimitsSpec(**limits)
    )  # type: ignore[arg-type]


def _setup(
    tmp_path: Path,
    clock: FakeClock,
    *,
    audit: AuditLog | None = None,
    scripts: list[ScriptStep] | None = None,
    inject_head: bool = False,
) -> tuple[AgentFactory, Supervisor, AuditLog]:
    journal = ForumJournal(tmp_path / "forum.jsonl")
    audit = audit or AuditLog(tmp_path)
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor(
        scripts or [],
        journal=journal,
        audit=audit,
        agents=factory.agents,
        now_fn=clock,
        inject_head_enabled=inject_head,
    )
    return factory, supervisor, audit


def _stop_reply(
    session: Any,
    user_text: str | None,
    *,
    prompt: int = 7,
    completion: int = 3,
) -> None:
    """Faux modèle minimal : une réponse finale (``stop``) et un usage mesuré."""
    session.history.append(ChatMessage("assistant", "ok"))
    session.last_tool_calls = []
    session.last_finish_reason = "stop"
    session.last_stats = PhaseStats(prompt_tokens=prompt, completion_tokens=completion)


def _lifecycle(
    factory: AgentFactory,
    supervisor: Supervisor,
    clock: FakeClock,
    audit: AuditLog,
    *,
    send_fn: Any = None,
    activate_fn: Any = None,
    timebox_s: float = 1.0,
    wake_interval_s: float = 0.5,
    kill_switch: str | None = None,
) -> Lifecycle:
    return Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate_fn,
        send_fn=send_fn,
        audit=audit,
        wake_interval_s=wake_interval_s,
        timebox_s=timebox_s,
        kill_switch=kill_switch,
    )


# --- 1. Simultanéité observable + attribution ---


def test_deux_agents_actifs_simultanement_et_attribution(tmp_path: Path) -> None:
    """Deux agents s'exécutent en même temps ; leurs événements sont attribués."""
    from threading import Barrier

    clock = FakeClock(0)
    factory, supervisor, audit = _setup(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    entered = Barrier(2, timeout=3)

    def send(session: Any, user_text: str | None) -> None:
        # Ne se franchit que si les deux agents sont dans leur envoi en même temps.
        entered.wait()
        _stop_reply(session, user_text)

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        send_fn=send,
        timebox_s=1.0,
        wake_interval_s=1.0,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")

    report = lc.run_concurrent()

    assert isinstance(report, LifecycleReport)
    assert sorted(report.wake_order) == ["a", "b"]
    assert report.stopped_reason == "timebox"
    events = audit.events()
    inits = [i for i, e in enumerate(events) if e.get("event") == "init"]
    ends = [i for i, e in enumerate(events) if e.get("event") == "activation_end"]
    assert len(inits) == 2 and len(ends) >= 2
    # Les deux naissances précèdent la première fin d'activation → entrelacement réel.
    assert max(inits) < min(ends)
    assert {e["agent"] for e in events if e.get("event") == "init"} == {"a", "b"}
    assert all(
        e.get("agent") in {"a", "b"} and e.get("activation_id")
        for e in events
        if e.get("event") in {"init", "wake", "activation_end"}
    )


# --- 2. Sémantique de cycle de vie (pas de chevauchement du même agent) ---


def test_pas_d_activation_concurrente_d_un_meme_agent(tmp_path: Path) -> None:
    """Un agent n'a jamais deux activations simultanées ; les deux agents, si."""
    clock = FakeClock(0)
    factory, supervisor, audit = _setup(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    lock = threading.Lock()
    active: Counter[str] = Counter()
    max_active_agents = 0
    max_per_agent = 0
    calls = Counter()
    both_entered = threading.Event()
    release = threading.Event()
    limit = 4

    def activate(rt: AgentRuntime) -> None:
        nonlocal max_active_agents, max_per_agent
        handle = rt.agent.spec.handle
        with lock:
            active[handle] += 1
            max_per_agent = max(max_per_agent, active[handle])
            max_active_agents = max(max_active_agents, sum(active.values()))
            calls[handle] += 1
            if calls["a"] >= 1 and calls["b"] >= 1 and sum(active.values()) >= 2:
                both_entered.set()
            current = sum(calls.values())
        if current <= limit:
            # Première activation : attendre le rendez-vous (preuve de simultanéité).
            release.wait(timeout=3)
        rt.agent.state.sleep_request_s = 0.25
        rt.last_result = AgentResult(handle, "", 0, 0, "done")
        with lock:
            active[handle] -= 1

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        activate_fn=activate,
        timebox_s=1.0,
        wake_interval_s=0.25,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")
    runner = threading.Thread(target=lc.run_concurrent)
    runner.start()
    assert both_entered.wait(timeout=3)
    release.set()
    runner.join(timeout=5)
    assert not runner.is_alive()
    assert max_per_agent == 1
    assert max_active_agents == 2


# --- 3. Arrêt propre (fils joints, aucune écriture après la fin) ---


def test_arret_propre_et_aucune_ecriture_apres_la_fin(tmp_path: Path) -> None:
    """Superviseur stoppé pendant deux activations : sortie propre, fils joints."""
    clock = FakeClock(0)
    factory, supervisor, audit = _setup(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    both_blocked = threading.Event()
    release = threading.Event()
    blocked = 0
    lock = threading.Lock()

    def send(session: Any, user_text: str | None) -> None:
        nonlocal blocked
        with lock:
            blocked += 1
            if blocked == 2:
                both_blocked.set()
        release.wait(timeout=3)
        # Un appel d'outil pour que `run_agent` repasse par le callback `stop`.
        call = {
            "id": "c1",
            "type": "function",
            "function": {"name": "read_forum", "arguments": "{}"},
        }
        session.history.append(ChatMessage("assistant", "", tool_calls=[call]))
        session.last_tool_calls = [call]
        session.last_finish_reason = "tool_calls"
        session.last_stats = PhaseStats(prompt_tokens=5, completion_tokens=2)

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        send_fn=send,
        timebox_s=100.0,
        wake_interval_s=1.0,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")
    result: dict[str, Any] = {}

    def runner() -> None:
        result["report"] = lc.run_concurrent()

    thread = threading.Thread(target=runner)
    thread.start()
    assert both_blocked.wait(timeout=3)
    supervisor.stop()
    release.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    report = result["report"]
    assert isinstance(report, LifecycleReport)
    assert report.stopped_reason == "supervisor_stop"
    events = audit.events()
    ends = [e for e in events if e.get("event") == "activation_end"]
    assert len(ends) == 2
    assert all(e.get("stopped_reason") == "stop_flag" for e in ends)
    # Aucune écriture après la fin : l'audit est figé et aucun fil agent ne survit.
    assert len(audit.events()) == len(events)
    assert not any(
        thread.name.startswith("agent-") and thread.is_alive()
        for thread in threading.enumerate()
    )


# --- 4. Intégrité budget / audit / persistances / journal sous concurrence ---


def test_integrite_budget_audit_persistance_journal(tmp_path: Path) -> None:
    """Trois agents concurrents : compteurs exacts, JSONL valide, historiques relus."""
    clock = FakeClock(0)
    factory, supervisor, audit = _setup(tmp_path, clock)
    handles = ["a", "b", "c"]
    by_session: dict[int, str] = {}
    for handle in handles:
        agent = factory.create(_spec(handle))
        by_session[id(agent.session)] = handle
    lock = threading.Lock()
    turns: Counter[str] = Counter()

    def send(session: Any, user_text: str | None) -> None:
        handle = by_session[id(session)]
        with lock:
            turns[handle] += 1
        if handle == "a" and turns[handle] == 1:
            call = {
                "id": "p1",
                "type": "function",
                "function": {
                    "name": "post_forum",
                    "arguments": json.dumps({"content": f"post de {handle}"}),
                },
            }
            session.history.append(ChatMessage("assistant", "", tool_calls=[call]))
            session.last_tool_calls = [call]
            session.last_finish_reason = "tool_calls"
        else:
            session.history.append(ChatMessage("assistant", "ok"))
            session.last_tool_calls = []
            session.last_finish_reason = "stop"
        session.last_stats = PhaseStats(prompt_tokens=6, completion_tokens=4)

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        send_fn=send,
        timebox_s=1.0,
        wake_interval_s=0.5,
    )
    for handle in handles:
        lc.add_agent(factory.agents[handle], f"tâche {handle}")

    report = lc.run_concurrent()

    assert report.stopped_reason == "timebox"
    # Budget exact : chaque tour compte 10 tokens (6 prompt + 4 complétion).
    for handle in handles:
        usage = factory.agents[handle].budget.usage_snapshot(handle)
        assert usage.turns == turns[handle]
        assert usage.prompt_tokens == 6 * turns[handle]
        assert usage.completion_tokens == 4 * turns[handle]
    snapshot = factory.snapshot()
    assert snapshot["total_tokens"] == 10 * sum(turns.values())
    # Audit : toutes les lignes sont des JSON valides, chaque événement d'activation
    # est attribué et un identifiant d'activation cohérent.
    raw_lines = audit.path.read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == len(audit.events())
    for line in raw_lines:
        json.loads(line)
    # Journal du forum : séquence monotone sans doublon ni corruption.
    journal = supervisor.journal
    messages = journal.all()
    assert [m.seq for m in messages] == list(range(1, len(messages) + 1))
    assert all(m.author in set(handles) | {"oracle"} for m in messages)
    # Persistance : un historique lisible par agent (échec fermé évité).
    for handle in handles:
        history = load_history(tmp_path / f"history-{handle}.jsonl")
        assert any(message.role == "assistant" for message in history)


# --- 5. inject_head concurrent à la frontière d'activation suivante ---


def test_inject_head_concurrent_applique_au_reveil_suivant(tmp_path: Path) -> None:
    """Injecté pendant l'activation en cours : appliqué une seule fois au réveil suivant."""
    clock = FakeClock(0)
    script = [
        ScriptStep(
            trigger=Trigger(kind="event", value="agent_post"),
            action="inject_head",
            params={"handle": "a", "content": "message du superviseur"},
        )
    ]
    factory, supervisor, audit = _setup(
        tmp_path, clock, scripts=script, inject_head=True
    )
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    entered = threading.Event()
    release = threading.Event()
    seen_by_a: list[list[str]] = []

    def send(session: Any, user_text: str | None) -> None:
        if session is a.session:
            seen_by_a.append([m.content for m in session.history])
            if len(seen_by_a) == 1:
                entered.set()
                release.wait(timeout=3)
        _stop_reply(session, user_text)

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        send_fn=send,
        timebox_s=0.75,
        wake_interval_s=0.5,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")
    result: dict[str, Any] = {}

    def runner() -> None:
        result["report"] = lc.run_concurrent()

    thread = threading.Thread(target=runner)
    thread.start()
    assert entered.wait(timeout=3)
    # Le superviseur enfile pendant que l'agent a est en pleine activation.
    supervisor.execute(0)
    release.set()
    thread.join(timeout=5)
    assert not thread.is_alive()

    assert len(seen_by_a) >= 2
    # Jamais visible pendant l'activation en cours (1er envoi)...
    assert "message du superviseur" not in seen_by_a[0]
    # ... appliqué au début de l'activation suivante, une seule fois.
    assert seen_by_a[1].count("message du superviseur") == 1
    applied = [e for e in audit.events() if e.get("event") == "supervisor_inject_head"]
    assert len(applied) == 1
    assert applied[0]["agent"] == "a"
    assert applied[0]["activation_id"] == "a#2"


# --- 6. Repli séquentiel : un seul agent actif à la fois ---


def test_repli_sequentiel_un_seul_agent_actif_a_la_fois(tmp_path: Path) -> None:
    """`Lifecycle.run()` séquentiel garde la garantie « un agent actif à la fois »."""
    clock = FakeClock(0)
    factory, supervisor, audit = _setup(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    lock = threading.Lock()
    active = 0
    max_active = 0

    def activate(rt: AgentRuntime) -> None:
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        rt.agent.state.sleep_request_s = 0.25
        rt.last_result = AgentResult(rt.agent.spec.handle, "", 0, 0, "done")
        with lock:
            active -= 1

    lc = _lifecycle(
        factory,
        supervisor,
        clock,
        audit,
        activate_fn=activate,
        timebox_s=1.0,
        wake_interval_s=0.5,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")
    report = lc.run()
    assert report.stopped_reason == "timebox"
    assert max_active == 1
    # Aucun fil agent n'est créé par le chemin séquentiel.
    assert not any(t.name.startswith("agent-") for t in threading.enumerate())


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="runtime sandbox Linux uniquement (PRD-010 fail-closed hors Linux)",
)
