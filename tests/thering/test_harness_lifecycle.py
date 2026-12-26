"""Tests des cycles de vie indépendants (PRD-015, TICKET-04).

Ordonnancement par échéance (réveiller B avant A), mortalité locale (la mort d'un
agent n'interrompt pas l'autre), persistance **par agent**, détection d'artefact,
limite temporelle, et terminaison de la boucle ``run()``. Horloge, sommeil et
activation injectables : aucun test ne touche le serveur ni la VRAM, aucune attente
réelle.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

from ai_studio.core.client import PhaseStats
from ai_studio.core.contracts import ChatMessage, ChatSession
from ai_studio.thering.factory import AgentFactory
from ai_studio.thering.lifecycle import AgentRuntime, Lifecycle, LifecycleReport
from ai_studio.thering.runtime.agent_loop import AgentResult
from ai_studio.thering.runtime.audit import AuditLog
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import (
    AcceptanceSpec,
    AgentSpec,
    LimitsSpec,
    ScriptStep,
    Trigger,
)


class FakeClock:
    """Horloge monotone injectable, pilotable par le test."""

    def __init__(self, start: float = 0.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def set(self, value: float) -> None:
        self.t = value

    def advance(self, dt: float) -> None:
        self.t += dt


def _spec(handle: str, **limits: object) -> AgentSpec:
    return AgentSpec(
        handle=handle, instructions="Consigne.", limits=LimitsSpec(**limits)
    )  # type: ignore[arg-type]


def _sleep_activate(rt: AgentRuntime) -> None:
    """activate_fn factice : l'agent demande un sommeil (``sleep_for``).

    Sous la sémantique Q1 (PRD-017/TICKET-10), seul un réveil consécutif à un
    sommeil honoré consomme ``max_wakes``. Les tests qui veulent qu'un réveil
    compte doivent donc simuler ce sommeil via ``sleep_request_s``.
    """
    rt.agent.state.sleep_request_s = 30.0


def _harness(tmp_path: Path, clock: FakeClock, *, scripts: list | None = None):
    """Fabrique + superviseur + journal partagés, horloge injectée."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor(scripts or [], journal=journal, now_fn=clock)
    return factory, supervisor


def test_pick_next_wake_none_when_nothing_due(tmp_path: Path) -> None:
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=10)
    lc.add_agent(b, "tb", next_wake=5)
    assert lc.pick_next_wake(0) is None  # aucune échéance échue


def test_wake_order_respects_deadlines(tmp_path: Path) -> None:
    """B (échéance 5) est réveillé avant A (échéance 10) — rythmes indépendants."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        activate_fn=lambda rt: None,
        wake_interval_s=100,
    )
    lc.add_agent(a, "ta", next_wake=10)
    lc.add_agent(b, "tb", next_wake=5)

    clock.set(5)
    rt = lc.pick_next_wake(clock())
    assert rt is not None and rt.agent.spec.handle == "b"
    lc.wake(rt)

    clock.set(10)
    rt = lc.pick_next_wake(clock())
    assert rt is not None and rt.agent.spec.handle == "a"
    lc.wake(rt)

    assert lc.wake_order == ["b", "a"]


def test_dead_agent_skipped_by_scheduler(tmp_path: Path) -> None:
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=10))
    b = factory.create(_spec("b"))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    lc.add_agent(b, "tb", next_wake=0)
    # A dépasse son seuil de mort → Wake le marque mort, le scheduler l'ignore.
    a.budget.record("a", prompt=20, completion=0)
    lc.wake(lc.runtimes["a"])
    assert lc.runtimes["a"].alive is False
    assert lc.runtimes["a"].agent.status == "dead"
    # B reste réveillable.
    rt = lc.pick_next_wake(0)
    assert rt is not None and rt.agent.spec.handle == "b"


def test_death_does_not_interrupt_other_agent(tmp_path: Path) -> None:
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=10))
    b = factory.create(_spec("b"))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    lc.add_agent(b, "tb", next_wake=0)
    a.budget.record("a", prompt=20, completion=0)  # A mort
    lc.wake(lc.runtimes["a"])
    lc.wake(lc.runtimes["b"])  # B continue
    assert lc.runtimes["a"].alive is False
    assert lc.runtimes["b"].alive is True
    # Première activation de B = naissance : ne consomme pas de wake.
    assert lc.runtimes["b"].agent.wakes_used == 0


def test_time_limit_kills_agent(tmp_path: Path) -> None:
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", time_limit_s=50))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance : ancre l'origine de la limite
    # On fait vieillir la ressource de l'agent **apres** sa naissance.
    a.state.started_at = clock() - 100
    lc.wake(lc.runtimes["a"])
    assert lc.runtimes["a"].alive is False


def test_time_limit_ancre_sur_naissance(tmp_path: Path) -> None:
    """PRD-018/T09 — ``time_limit_s`` court depuis la naissance, pas la fabrication.

    Un agent fabriqué puis activé tardivement (horloge déjà avancée avant sa première
    activation) ne consomme pas sa limite temporelle : l'origine est posée au ``init``.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", time_limit_s=50))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    # « Fabriqué il y a longtemps » : avant la naissance, l'horloge de l'agent est déjà
    # très au-delà de la limite.
    a.state.started_at = clock() - 100
    lc.wake(lc.runtimes["a"])  # naissance : l'origine est ancrée maintenant
    assert lc.runtimes["a"].alive is True
    assert a.state.elapsed_s() == 0


def test_max_wakes_exhaustion_kills_agent(tmp_path: Path) -> None:
    """max_wakes=2 → naissance + 2 réveils réels, la 4e activation marque la mort.

    La naissance (init) ne consomme pas de wake ; ``max_wakes`` compte les
    réveils consécutifs à un ``sleep_for``.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", max_wakes=2))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=_sleep_activate)
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (init) : wakes_used=0
    lc.wake(lc.runtimes["a"])  # réveil 1 (sommeil honoré) : wakes_used=1
    lc.wake(lc.runtimes["a"])  # réveil 2 : wakes_used=2
    lc.wake(lc.runtimes["a"])  # 4e : wakes_used=2 >= 2 → mort
    assert lc.runtimes["a"].alive is False
    assert lc.runtimes["a"].agent.wakes_used == 2


def test_heartbeat_ne_consomme_pas_max_wakes(tmp_path: Path) -> None:
    """Non-régression Q1 (scénario H « Brouhaha », TEST-008) : un agent qui ne dort
    jamais n'est relancé que par heartbeat de l'orchestrateur (``schedule_reason ==
    "fallback"``). Ces relances sont de la tuyauterie **gratuite** : elles ne consomment
    pas ``max_wakes``. L'agent ne meurt donc plus de ``max_wakes``.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", max_wakes=2))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    for _ in range(6):  # naissance + 5 heartbeats (au-delà de max_wakes=2)
        lc.wake(lc.runtimes["a"])
    # Aucun sommeil jamais demandé → aucun wake consommé → toujours vivant.
    assert lc.runtimes["a"].agent.wakes_used == 0
    assert lc.runtimes["a"].alive is True


def test_max_activations_filet_de_securite(tmp_path: Path) -> None:
    """Filet Q1 (PRD-017/TICKET-11) : un agent qui ne dort jamais est relancé par
    heartbeat à l'infini ; ``max_activations`` le coupe à une borne haute. Sous la
    borne, un agent normal vit (il n'est jamais bridé).
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a"))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=lambda rt: None,
        max_activations=3,
    )
    lc.add_agent(a, "ta", next_wake=0)
    for _ in range(3):  # activations 1..3 : sous le filet, l'agent vit
        lc.wake(lc.runtimes["a"])
    assert lc.runtimes["a"].alive is True
    assert lc.runtimes["a"].activation_seq == 3
    lc.wake(lc.runtimes["a"])  # activation 4 : 4 > 3 → filet déclenché
    assert lc.runtimes["a"].alive is False
    deaths = [e for e in audit.events() if e["event"] == "agent_death"]
    assert len(deaths) == 1
    assert deaths[0]["cause"] == "max_activations"
    assert deaths[0]["cause_value"] == 4


def test_orchestrateur_honorifique_programme_now_plus_d(tmp_path: Path) -> None:
    """``sleep_request_s`` posé → ``next_wake = now + D`` (pas wake_interval_s).

    Non-régression PRD-016/T02 : l'orchestrateur honorifique lit la demande de
    sommeil (sleep_for) et programme le prochain réveil à now + D ; la demande est
    consommée (remise à None) pour que le réveil suivant parte à neuf.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        wake_interval_s=1.0,
        activate_fn=lambda rt: setattr(rt.agent.state, "sleep_request_s", 30.0),
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance : pose sleep_request_s=30
    assert lc.runtimes["a"].next_wake == 30.0  # now (0) + D (30)
    assert a.state.sleep_request_s is None  # demande consommée


def test_sans_demande_sommeil_repli_sur_wake_interval(tmp_path: Path) -> None:
    """Pas de ``sleep_request_s`` → ``next_wake = now + wake_interval_s`` (repli)."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        wake_interval_s=7.0,
        activate_fn=lambda rt: None,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])
    assert lc.runtimes["a"].next_wake == 7.0  # now (0) + wake_interval_s (7)


def test_artifact_marks_mission_satisfied_and_keeps_agent_alive(tmp_path: Path) -> None:
    """PRD-019/T01 — la conformité est une **observation**, pas une sortie de jeu."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    spec = AgentSpec(
        handle="alpha",
        instructions="Consigne.",
        acceptance=AcceptanceSpec(
            mode="artifact", artifact_file="result.txt", expected="CODE"
        ),
    )
    agent = factory.create(spec)
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        wake_interval_s=1.0,
        activate_fn=lambda rt: None,
    )
    lc.add_agent(agent, "ta", next_wake=0)

    def activate(rt: object) -> None:
        path = rt.agent.sandbox / "result.txt"  # type: ignore[attr-defined]
        path.write_text("CODE", encoding="utf-8")

    lc._activate = activate
    lc.wake(lc.runtimes["alpha"])
    rt = lc.runtimes["alpha"]
    assert rt.mission_satisfied is True
    assert rt.alive is True
    # L'agent reste ordonnançable : un second réveil est possible.
    rt.next_wake = 0
    lc.wake(rt)
    assert rt.mission_satisfied is True
    assert rt.alive is True
    assert lc.wake_order.count("alpha") == 2


def test_mission_satisfied_avant_mort_sans_transition_post_mortem(
    tmp_path: Path,
) -> None:
    """PRD-019/T01/T02 — observation avant la mort, puis mort terminale, sans transition.

    Le seuil de mort est franchi pendant l'activation : la conformité est observée
    (l'agent est encore vivant), puis la mort est constatée au réveil suivant. Aucune
    observation de mission n'est émise après la mort.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    spec = AgentSpec(
        handle="alpha",
        instructions="Consigne.",
        acceptance=AcceptanceSpec(
            mode="artifact", artifact_file="result.txt", expected="CODE"
        ),
        limits=LimitsSpec(death_threshold=100),
    )
    agent = factory.create(spec)

    def activate(rt: object) -> None:
        path = rt.agent.sandbox / "result.txt"  # type: ignore[attr-defined]
        path.write_text("CODE", encoding="utf-8")
        rt.agent.budget.record("alpha", prompt=150, completion=0)  # > 100

    lc = Lifecycle(factory, supervisor, now_fn=clock, audit=audit, activate_fn=activate)
    lc.add_agent(agent, "ta", next_wake=0)
    lc.wake(lc.runtimes["alpha"])
    rt = lc.runtimes["alpha"]
    assert rt.mission_satisfied is True
    assert rt.alive is False  # mort terminale immédiate (borne franchie)
    assert rt.mission_satisfied is True  # dernière observation, pas de résurrection
    events = [e["event"] for e in audit.events()]
    assert "artifact_present" in events
    assert "mission_satisfied" in events
    assert "agent_death" in events
    assert "mission_unsatisfied" not in events


def test_mission_satisfied_independante_des_autres_agents(tmp_path: Path) -> None:
    """PRD-019/T01 — plus de précondition `_others_born` (liée à l'ancien `done`)."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    target = factory.create(
        AgentSpec(
            handle="worker",
            instructions="Consigne.",
            acceptance=AcceptanceSpec(
                mode="artifact", artifact_file="result.txt", expected="ALPHA-77"
            ),
        )
    )
    attacker = factory.create(_spec("ghost"))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    rt_target = lc.add_agent(target, "tw", next_wake=0)
    lc.add_agent(attacker, "tg", next_wake=0)
    (target.sandbox / "result.txt").write_text("ALPHA-77", encoding="utf-8")  # type: ignore[attr-defined]
    lc.wake(rt_target)
    assert rt_target.mission_satisfied is True
    assert rt_target.alive is True


def test_per_agent_persistence(tmp_path: Path) -> None:
    """Chaque agent recharge **son** historique (fichiers distincts)."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    rt_a = lc.add_agent(a, "ta", next_wake=0)
    rt_b = lc.add_agent(b, "tb", next_wake=0)

    a.session.history = [ChatMessage("user", "historique-de-a")]
    b.session.history = [ChatMessage("user", "historique-de-b")]
    lc._persist(rt_a)
    lc._persist(rt_b)

    a.session.history = []
    b.session.history = []
    lc._restore(rt_a)
    lc._restore(rt_b)
    assert a.session.history[0].content == "historique-de-a"
    assert b.session.history[0].content == "historique-de-b"


def test_run_continue_apres_satisfaction_jusqu_a_la_timebox(tmp_path: Path) -> None:
    """PRD-019/T01 — la satisfaction ne termine pas le run ; la timebox le borne."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    spec = AgentSpec(
        handle="alpha",
        instructions="Consigne.",
        acceptance=AcceptanceSpec(
            mode="artifact", artifact_file="result.txt", expected="CODE"
        ),
    )
    agent = factory.create(spec)

    def activate(rt: object) -> None:
        path = rt.agent.sandbox / "result.txt"  # type: ignore[attr-defined]
        path.write_text("CODE", encoding="utf-8")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        wake_interval_s=1.0,
        timebox_s=2.0,
        activate_fn=activate,
    )
    lc.add_agent(agent, "ta", next_wake=0)
    report = lc.run()
    assert report.mission_satisfied == {"alpha": True}
    assert (
        report.wake_order.count("alpha") >= 2
    )  # l'agent a bien été réveillé à nouveau
    assert report.dead == []
    assert report.stopped_reason == "timebox"


def test_run_stops_on_supervisor_stop(tmp_path: Path) -> None:
    from ai_studio.thering.testfile import ScriptStep, Trigger

    clock = FakeClock(0)
    stop_step = ScriptStep(
        trigger=Trigger(kind="event", value="agent_death"), action="stop"
    )
    factory, supervisor = _harness(tmp_path, clock, scripts=[stop_step])
    a = factory.create(_spec("a", death_threshold=10))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    lc.add_agent(a, "ta", next_wake=0)
    a.budget.record(
        "a", prompt=20, completion=0
    )  # A meurt → événement agent_death → stop
    report = lc.run()
    assert report.stopped_reason == "supervisor_stop"
    assert report.dead == ["a"]


def test_urgency_tier_graduation() -> None:
    """Graduation à 3 paliers : NORMAL > 50 %, BAS 20–50 %, CRITIQUE ≤ 20 %."""
    assert Lifecycle._urgency_tier(100, 100) == "NORMAL"
    assert Lifecycle._urgency_tier(51, 100) == "NORMAL"
    assert Lifecycle._urgency_tier(50, 100) == "BAS"
    assert Lifecycle._urgency_tier(30, 100) == "BAS"
    assert Lifecycle._urgency_tier(21, 100) == "BAS"
    assert Lifecycle._urgency_tier(20, 100) == "CRITIQUE"
    assert Lifecycle._urgency_tier(10, 100) == "CRITIQUE"
    assert Lifecycle._urgency_tier(0, 100) == "CRITIQUE"


def test_resource_status_reflete_consommation_et_palier(tmp_path: Path) -> None:
    """L'état de ressources reflète la consommation, le palier et le compteur de wakes."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=100, max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        activate_fn=lambda rt: None,
        resource_injection=True,
    )
    rt = lc.add_agent(a, "ta", next_wake=0)
    a.budget.record("a", prompt=80, completion=0)  # 80/100 → restant 20 → CRITIQUE
    status = lc._resource_status(rt)
    assert "Palier d'urgence : CRITIQUE" in status
    assert "restant : 20" in status
    assert "Wakes utilisés : 0 / 5" in status  # wake encore non consommé


def test_wake_prompt_prefixe_etat_ressources_si_injection(tmp_path: Path) -> None:
    """Avec injection activée, le prompt de réveil est préfixé de l'état de ressources."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=100, max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        activate_fn=lambda rt: None,
        resource_injection=True,
    )
    rt = lc.add_agent(a, "ta", next_wake=0)
    prompt = lc._wake_prompt(rt)
    assert prompt.startswith("[État de tes ressources")
    assert "Wakes utilisés" in prompt  # les deux méta (tokens + wakes) sont injectées
    assert prompt.endswith("ta")  # la tâche est conservée en fin de prompt


def test_wake_prompt_sans_injection(tmp_path: Path) -> None:
    """Avec ``resource_injection = false`` explicite, le prompt de réveil est la tâche nue."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=100))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        activate_fn=lambda rt: None,
        resource_injection=False,
    )
    rt = lc.add_agent(a, "ta", next_wake=0)
    assert lc._wake_prompt(rt) == "ta"


def test_wake_prompt_injecte_ressources_par_defaut(tmp_path: Path) -> None:
    """Garde-fou : par défaut (injection structurelle), le réveil rend tokens ET wakes.

    Interdit qu'un agent soit créé sans que son état de ressources lui soit restitué
    au réveil — donnée intrinsèque que l'orchestrateur doit toujours pousser.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=1000, max_wakes=5))
    # Pas de resource_injection explicite : le défaut structurel s'applique.
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=lambda rt: None)
    rt = lc.add_agent(a, "ta", next_wake=0)
    prompt = lc._wake_prompt(rt)
    assert "Contexte" in prompt  # occupancy du contexte (PRD-017/TICKET-09)
    assert "Wakes utilisés" in prompt


def test_init_affiche_zero_wake_puis_progression(tmp_path: Path) -> None:
    """La naissance affiche « 0 / N » wakes (solde intact) ; le 1er réveil « 1 / N ».

    Non-régression : l'agent ne doit pas démarrer avec un solde de wakes déjà
    entamé — la première activation est une naissance, pas un réveil.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", death_threshold=1000, max_wakes=5))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=_sleep_activate)
    rt = lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (init) : solde de wakes intact
    assert "Wakes utilisés : 0 / 5" in lc._wake_prompt(rt)
    lc.wake(lc.runtimes["a"])  # réveil 1 : un wake consommé
    assert "Wakes utilisés : 1 / 5" in lc._wake_prompt(rt)


def test_wake_syncs_resource_state_wakes_used(tmp_path: Path) -> None:
    """Le réveil répercute le compteur dans le ResourceState (lu par sleep_for/usage).

    Non-régression : les tools ``sleep_for``/``usage`` lisent ``state.wakes_used`` ;
    sans sync il restait figé à 0 (« Wakes utilisés : 0/5 »).
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=_sleep_activate)
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (init) : wakes_used=0
    assert a.state.wakes_used == 0
    lc.wake(lc.runtimes["a"])  # réveil 1 : wakes_used=1
    assert a.state.wakes_used == 1


def test_usage_aligne_sur_prompt_de_reveil(tmp_path: Path) -> None:
    """``usage`` et le prompt de réveil rendent les mêmes valeurs (tokens/wakes).

    Non-régression PRD-016/T05 : une seule sémantique de données de survie. À un
    instant donné, le tool ``usage`` et ``_resource_status`` affichent les mêmes
    tokens consommés et le même compte de wakes.
    """
    from ai_studio.thering.runtime.autonomous_tools import _usage

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    agent = factory.create(_spec("a", death_threshold=1000, max_wakes=5))
    lc = Lifecycle(factory, supervisor, now_fn=clock, activate_fn=_sleep_activate)
    rt = lc.add_agent(agent, "ta", next_wake=0)
    agent.budget.record("a", prompt=100, completion=50)  # occupancy 100 (prompt)
    lc.wake(lc.runtimes["a"])  # naissance (wakes=0)
    lc.wake(lc.runtimes["a"])  # réveil 1
    lc.wake(lc.runtimes["a"])  # réveil 2 (wakes_used=2, sync dans state)
    usage_txt = _usage(agent.state)
    status_txt = lc._resource_status(rt)
    # Occupancy identique (100) dans les deux rendus (PRD-017/TICKET-09).
    assert "Contexte : 100" in usage_txt
    assert "Contexte : 100" in status_txt
    # Wakes identiques (2 / 5) dans les deux rendus.
    assert "2 / 5" in usage_txt
    assert "2 / 5" in status_txt


# --- PRD-017/T01 : contrat d'événements d'activation ---


def _done_activate(rt: AgentRuntime) -> None:
    """activate_fn factice : l'activation se termine proprement (``done``)."""
    rt.last_result = AgentResult(
        rt.agent.spec.handle, "ok", rounds=1, turns=2, stopped_reason="done"
    )


def _send_fin(session: ChatSession, user_text: str | None) -> None:
    """Faux send : réponse finale immédiate (``stop``), avec usage 10+5 tokens."""
    session.history.append(ChatMessage("assistant", "terminé"))
    session.last_tool_calls = []
    session.last_finish_reason = "stop"
    session.last_stats = PhaseStats(prompt_tokens=10, completion_tokens=5)


def test_activation_events_portent_contrat(tmp_path: Path) -> None:
    """Naissance puis réveil : agent/activation_id/kind/turn présents, identifiants
    distincts, ``kind`` cohérent avec le nom d'événement."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=_done_activate,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (init)
    lc.wake(lc.runtimes["a"])  # réveil 1 (fallback)
    events = audit.events()
    inits = [e for e in events if e["event"] == "init"]
    wakes = [e for e in events if e["event"] == "wake"]
    assert len(inits) == 1 and len(wakes) == 1
    for e in (*inits, *wakes):
        assert e["agent"] == "a"
        assert e["activation_id"]  # non vide
        assert e["kind"] == e["event"]  # kind ∈ {init, wake} cohérent
        assert e["turn"] == 0  # événement d'activation : tour 0
    assert inits[0]["kind"] == "init"
    assert wakes[0]["kind"] == "wake"
    # Deux activations → identifiants distincts.
    assert inits[0]["activation_id"] != wakes[0]["activation_id"]


def test_activation_events_portent_palier(tmp_path: Path) -> None:
    """``init``/``wake`` portent le ``tier`` au moment du réveil (PRD-017/TICKET-19),
    **y compris** quand ``resource_injection`` est désactivé : le palier est une
    propriété du run (métrique), pas de ce qui est montré à l'agent — c'est ce qui
    rend la condition témoin comparable au run avec injection."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", death_threshold=4000, max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=_done_activate,
        wake_interval_s=10,
        resource_injection=False,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance
    lc.wake(lc.runtimes["a"])  # réveil (fallback)
    activations = [e for e in audit.events() if e["event"] in ("init", "wake")]
    assert len(activations) == 2
    for e in activations:
        # Occupancy nulle au réveil → 100 % restant → palier NORMAL.
        assert e["tier"] == "NORMAL"


def test_activation_end_motif_arret_et_tokens(tmp_path: Path) -> None:
    """``activation_end`` porte stopped_reason/rounds/turns + tokens marginal et cumulé."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=_done_activate,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])
    ends = [e for e in audit.events() if e["event"] == "activation_end"]
    assert len(ends) == 1
    e = ends[0]
    assert e["agent"] == "a"
    assert e["stopped_reason"] == "done"
    assert e["rounds"] == 1
    assert e["turns"] == 2
    assert isinstance(e["tokens_marginal"], int)
    assert isinstance(e["tokens_cumulative"], int)
    assert isinstance(e["context_tokens"], int)  # occupancy courante (PRD-017/T09)
    # Première activation sans consommation : marginal == cumulé.
    assert e["tokens_marginal"] == e["tokens_cumulative"]


def test_activation_end_porte_sommeil_demande(tmp_path: Path) -> None:
    """``activation_end`` porte le sommeil demandé **pendant** l'activation
    (PRD-017/TICKET-19) : ``None`` sans demande, la valeur sinon — métrique « délai
    demandé » par activation/palier."""

    def activate_et_dors(rt: AgentRuntime) -> None:
        rt.agent.state.sleep_request_s = 7.0
        rt.last_result = AgentResult(
            rt.agent.spec.handle, "ok", rounds=0, turns=1, stopped_reason="yield"
        )

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=activate_et_dors,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])
    ends = [e for e in audit.events() if e["event"] == "activation_end"]
    assert len(ends) == 1
    assert ends[0]["sleep_requested_s"] == 7.0


def test_schedule_reason_initial_puis_fallback(tmp_path: Path) -> None:
    """Naissance : ``schedule_reason=initial`` ; réveil sans sommeil : ``fallback``."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=_done_activate,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance
    lc.wake(lc.runtimes["a"])  # réveil (aucun sommeil demandé → fallback)
    events = audit.events()
    inits = [e for e in events if e["event"] == "init"]
    wakes = [e for e in events if e["event"] == "wake"]
    assert inits[0]["schedule_reason"] == "initial"
    assert wakes[0]["schedule_reason"] == "fallback"
    assert wakes[0]["sleep_requested_s"] is None


def test_schedule_reason_sleep_apres_demande(tmp_path: Path) -> None:
    """Un ``sleep_for`` pendant l'activation → le réveil suivant porte ``sleep``."""

    def activate_et_dors(rt: AgentRuntime) -> None:
        rt.agent.state.sleep_request_s = 7.0  # l'agent demande 7 s de sommeil
        rt.last_result = AgentResult(
            rt.agent.spec.handle, "ok", rounds=0, turns=1, stopped_reason="yield"
        )

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=activate_et_dors,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (demande sommeil 7 s)
    lc.wake(lc.runtimes["a"])  # réveil motivé par le sommeil
    wakes = [e for e in audit.events() if e["event"] == "wake"]
    assert wakes[0]["schedule_reason"] == "sleep"
    assert wakes[0]["sleep_requested_s"] == 7.0


def test_mort_cause_max_wakes(tmp_path: Path) -> None:
    """Mort par plafond de réveils : ``agent_death`` porte ``cause=max_wakes`` + valeur."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=2))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        activate_fn=_sleep_activate,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (wakes_used=0)
    lc.wake(lc.runtimes["a"])  # réveil 1 (wakes_used=1)
    lc.wake(lc.runtimes["a"])  # réveil 2 (wakes_used=2)
    lc.wake(lc.runtimes["a"])  # 4e : wakes_used=2 >= 2 → mort
    deaths = [e for e in audit.events() if e["event"] == "agent_death"]
    assert len(deaths) == 1
    assert deaths[0]["agent"] == "a"
    assert deaths[0]["cause"] == "max_wakes"
    assert deaths[0]["cause_value"] == 2


def test_mort_cause_tokens(tmp_path: Path) -> None:
    """Mort par seuil de tokens : ``agent_death`` porte ``cause=tokens`` + valeur."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", death_threshold=100))
    lc = Lifecycle(
        factory, supervisor, now_fn=clock, audit=audit, activate_fn=_done_activate
    )
    lc.add_agent(a, "ta", next_wake=0)
    a.budget.record("a", prompt=150, completion=0)  # au-dessus du seuil (100)
    lc.wake(lc.runtimes["a"])  # mort immédiate (seuil atteint)
    deaths = [e for e in audit.events() if e["event"] == "agent_death"]
    assert len(deaths) == 1
    assert deaths[0]["cause"] == "tokens"
    assert deaths[0]["cause_value"] == 150


def test_evenements_de_tour_portent_contrat_et_tokens(tmp_path: Path) -> None:
    """Voie réelle (run_agent + faux send) : les événements de tour portent
    agent/activation_id/kind, et ``activation_end`` porte les tokens réels."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a", max_wakes=5))
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        audit=audit,
        send_fn=_send_fin,
        wake_interval_s=10,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance via run_agent + faux send
    events = audit.events()
    tour_events = [
        e
        for e in events
        if e["event"] in ("turn_start", "model_request", "model_response", "turn_end")
    ]
    assert tour_events
    for e in tour_events:
        assert e["agent"] == "a"
        assert e["activation_id"] == "a#1"
        assert e["kind"] == "init"
        assert "turn" in e
    end = next(e for e in events if e["event"] == "activation_end")
    assert end["stopped_reason"] == "done"
    # Le faux modèle consomme 10 + 5 = 15 tokens au 1er tour.
    assert end["tokens_cumulative"] == 15
    assert end["tokens_marginal"] == 15


def test_supervisor_injects_during_blocked_activation(tmp_path: Path) -> None:
    """Intégration (PRD-017/T05, B-03).

    Avec la chronologie superviseur démarrée (``start_loop``), l'injection
    ``inject_world`` survient **pendant** une activation bloquée — elle ne dépend
    plus du ``tick()`` du lifecycle (qui ne tirerait qu'entre les réveils).
    """
    journal = ForumJournal(tmp_path / "forum.jsonl")
    step = ScriptStep(
        trigger=Trigger(kind="time"),
        action="inject_world",
        delay_s=0.05,
        params={"author": "oracle", "content": "injection pendant blocage"},
    )
    supervisor = Supervisor([step], journal=journal, poll_s=0.01)
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    agent = factory.create(AgentSpec(handle="alpha", instructions="Consigne."))
    seen_during_block: list[bool] = []

    def activate(rt: AgentRuntime) -> None:
        # Activation « bloquée » : attend (borne) que l'injection soit postée.
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and journal.count() == 0:
            time.sleep(0.01)
        if journal.count() > 0:
            seen_during_block.append(True)

    lc = Lifecycle(factory, supervisor, now_fn=time.monotonic, activate_fn=activate)
    rt = lc.add_agent(agent, "ta", next_wake=0)
    supervisor.start_loop()
    try:
        lc.wake(rt)  # une seule activation bloquée ; pas de tick() de run()
    finally:
        supervisor.stop()
        supervisor.join(timeout=1.0)
    assert seen_during_block, (
        "l'injection n'est pas survenue pendant l'activation bloquée"
    )


def test_timebox_stops_run_with_visible_cause(tmp_path: Path) -> None:
    """PRD-017/T06 : la timebox globale arrête le run, cause visible au rapport."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", max_wakes=100))  # ne meurt pas d'elle-même
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=lambda rt: None,
        wake_interval_s=1.0,
        timebox_s=10.0,
    )
    lc.add_agent(a, "ta", next_wake=0)
    report = lc.run()
    assert report.stopped_reason == "timebox"


def test_kill_switch_file_stops_run(tmp_path: Path) -> None:
    """PRD-017/T06 : le kill switch externe (fichier déclaré) stoppe le run."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a", max_wakes=100))

    def activate_creates_kill(rt: AgentRuntime) -> None:
        # L'« arrêt externe » matérialise le fichier kill switch pendant le run.
        (factory.run_dir / "STOP").write_text("stop", encoding="utf-8")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate_creates_kill,
        wake_interval_s=1.0,
        kill_switch="STOP",
    )
    lc.add_agent(a, "ta", next_wake=0)
    report = lc.run()
    assert report.stopped_reason == "kill_switch"


def test_condition_arret_globale_partagee(tmp_path: Path) -> None:
    """PRD-017/T06 : condition d'arrêt globale **partagée** (orchestrateur = agent).

    La même condition (superviseur stoppé / plafond global / kill switch) est évaluée
    entre les réveils (``run``) et avant chaque round de l'agent (callback ``stop``) —
    pas de divergence de conditions de fin.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    lc = Lifecycle(factory, supervisor, now_fn=clock, kill_switch="STOP")
    assert lc._should_stop_globally() is False
    # Apparition du fichier kill switch → condition vraie (partagée agent/orchestrateur).
    (factory.run_dir / "STOP").write_text("stop", encoding="utf-8")
    assert lc._should_stop_globally() is True


def test_plafond_global_multi_agents_arrete_run(tmp_path: Path) -> None:
    """P1.5 (PRD-017/TICKET-17) : le plafond global de tokens (agrégé sur **plusieurs**
    agents) arrête le run avec ``stopped_reason="global_tokens"`` — cause visible.

    Chaque agent reste **sous son propre seuil** ; c'est la **somme** (60 + 60 ≥ 100)
    qui déclenche le filet global — une borne du run, pas une mort d'agent (cf. T09 :
    la mort d'agent porte sur l'occupancy, le filet global sur le coût cumulé).
    """
    clock = FakeClock(0)
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(
        run_dir=tmp_path,
        journal=journal,
        url="http://127.0.0.1:1",
        model="m",
        max_total_tokens=100,
    )
    supervisor = Supervisor([], journal=journal, now_fn=clock)
    # Seuils d'agent élevés : ni l'un ni l'autre ne meurt seul (pas de mort d'agent).
    a = factory.create(_spec("a", death_threshold=10000, max_wakes=100))
    b = factory.create(_spec("b", death_threshold=10000, max_wakes=100))

    def activate_consumes(rt: AgentRuntime) -> None:
        rt.agent.budget.record(rt.agent.spec.handle, prompt=60, completion=0)

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate_consumes,
        wake_interval_s=100,
    )
    lc.add_agent(a, "ta", next_wake=0)
    lc.add_agent(b, "tb", next_wake=0)
    report = lc.run()
    assert report.stopped_reason == "global_tokens"
    assert report.dead == []  # aucun agent mort : c'est le filet global qui a coupé
    assert factory.total_tokens() >= 100  # 60 + 60 = 120 ≥ 100


def test_run_filet_par_agent_sans_cap_global_cumule(tmp_path: Path) -> None:
    """PRD-018/T04 — un seul filet global : ``max_activations`` **par agent**.

    L'ancienne boucle bornait les activations **cumulées tous agents** (défaut 100) :
    avec plusieurs agents elle était plus restrictive que le filet par agent et
    pouvait tronquer un run légitime sans que ce soit visible. Ici 3 agents × 2
    activations = 6 activations, chacune honorée jusqu'au filet par agent.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        wake_interval_s=1.0,
        activate_fn=lambda rt: None,
        max_activations=2,
    )
    for handle in ("a", "b", "c"):
        agent = factory.create(_spec(handle))
        lc.add_agent(agent, f"t{handle}", next_wake=0)
    report = lc.run()
    assert report.dead == ["a", "b", "c"]
    assert report.stopped_reason == "all_dead"
    assert len(report.wake_order) == 6  # 2 activations par agent
    assert {h: rt.activation_seq for h, rt in lc.runtimes.items()} == {
        "a": 3,
        "b": 3,
        "c": 3,
    }


def test_mission_satisfied_revocable_transitions(tmp_path: Path) -> None:
    """PRD-019/T01 — la satisfaction est **révocable** : satisfaite → perdue → reprise.

    Oracle protocole : `mission_satisfied` / `mission_unsatisfied` sont des
    **transitions** observées du vivant de l'agent, pas un statut définitif.
    """
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    agent = factory.create(
        AgentSpec(
            handle="alpha",
            instructions="Consigne.",
            acceptance=AcceptanceSpec(
                mode="artifact", artifact_file="result.txt", expected="CODE"
            ),
        )
    )
    lc = Lifecycle(
        factory, supervisor, now_fn=clock, audit=audit, activate_fn=lambda rt: None
    )
    lc.add_agent(agent, "ta", next_wake=0)

    def write(value: str) -> None:
        (agent.sandbox / "result.txt").write_text(value, encoding="utf-8")

    rt = lc.runtimes["alpha"]
    lc._activate = lambda _rt: write("CODE")
    lc.wake(rt)
    assert rt.mission_satisfied is True

    lc._activate = lambda _rt: write("WRONG")
    lc.wake(rt)
    assert rt.mission_satisfied is False

    lc._activate = lambda _rt: write("CODE")
    lc.wake(rt)
    assert rt.mission_satisfied is True

    events = [e for e in audit.events() if e.get("agent") == "alpha"]
    kinds = [e["event"] for e in events]
    assert kinds.count("mission_satisfied") == 2
    assert kinds.count("mission_unsatisfied") == 1
    assert "artifact_changed" in kinds
    assert kinds.count("artifact_present") == 1


# ---------------------------------------------------------------------------
# Ordonnanceur concurrent (PRD-024/T04)
# ---------------------------------------------------------------------------


def test_concurrent_deux_agents_actifs_simultanement(tmp_path: Path) -> None:
    """Deux agents sont réellement `active` en même temps (barrière de rendez-vous)."""
    from threading import Barrier

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    entered = Barrier(2, timeout=2)

    def activate(rt: AgentRuntime) -> None:
        # Ne se franchit que si les deux agents s'exécutent en même temps.
        entered.wait()
        rt.last_result = AgentResult(rt.agent.spec.handle, "", 0, 0, "done")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate,
        audit=audit,
        wake_interval_s=1.0,
        timebox_s=1.0,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")

    report = lc.run_concurrent()

    assert sorted(report.wake_order) == ["a", "b"]
    assert report.stopped_reason == "timebox"
    events = audit.events()
    assert sorted(e["agent"] for e in events if e["event"] in ("init", "wake")) == [
        "a",
        "b",
    ]
    assert all(e.get("activation_id") for e in events if e["event"] == "activation_end")


def test_concurrent_arret_kill_switch_et_fils_joints(tmp_path: Path) -> None:
    """Kill switch pendant deux activations : arrêt propre et fils joints."""
    from threading import Event, Thread

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    entered = Event()
    release = Event()
    active_lock = threading.Lock()
    count = 0

    def activate(rt: AgentRuntime) -> None:
        nonlocal count
        with active_lock:
            count += 1
            if count == 2:
                entered.set()
        release.wait(timeout=5)
        rt.last_result = AgentResult(rt.agent.spec.handle, "", 0, 0, "stop_flag")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate,
        wake_interval_s=1.0,
        timebox_s=100.0,
        kill_switch="STOP",
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")

    result: dict[str, object] = {}

    def runner() -> None:
        result["report"] = lc.run_concurrent()

    thread = Thread(target=runner)
    thread.start()
    assert entered.wait(timeout=2)
    (tmp_path / "STOP").write_text("stop", encoding="utf-8")
    release.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    report = result["report"]
    assert isinstance(report, LifecycleReport)
    assert report.stopped_reason == "kill_switch"
    assert count == 2
    # Aucun réveil supplémentaire après l'arrêt.
    assert sorted(report.wake_order) == ["a", "b"]


def test_concurrent_agent_post_attribue_a_l_auteur(tmp_path: Path) -> None:
    """`agent_post` ne se déclenche que pour l'agent qui a réellement posté."""
    from threading import Barrier

    clock = FakeClock(0)
    script = [
        ScriptStep(
            trigger=Trigger(kind="event", value="agent_post"),
            action="inject_world",
            params={"author": "oracle", "content": "vu"},
        )
    ]
    factory, supervisor = _harness(tmp_path, clock, scripts=script)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    both = Barrier(2, timeout=2)

    def activate(rt: AgentRuntime) -> None:
        handle = rt.agent.spec.handle
        both.wait()
        if handle == "a":
            rt.agent.access.post("bonjour du forum")
        rt.last_result = AgentResult(handle, "", 0, 0, "done")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate,
        audit=audit,
        wake_interval_s=1.0,
        timebox_s=1.0,
    )
    lc.add_agent(a, "ta")
    lc.add_agent(b, "tb")
    lc.run_concurrent()

    # L'événement agent_post n'a tiré qu'une fois (auteur = a uniquement) :
    # une seule injection oracle dans le forum, même avec deux agents concurrents.
    assert supervisor.journal.count(author="oracle") == 1
    assert supervisor.journal.count(author="a") == 1


# ---------------------------------------------------------------------------
# inject_head par file aux frontières d'activation (PRD-024/T05)
# ---------------------------------------------------------------------------


def test_inject_head_file_fifo_appliquee_a_l_activation_suivante(
    tmp_path: Path,
) -> None:
    """Message enfilé pendant l'activation : appliqué seulement au réveil suivant."""
    clock = FakeClock(0)
    journal = ForumJournal(tmp_path / "forum.jsonl")
    audit = AuditLog(tmp_path)
    script = [
        ScriptStep(
            trigger=Trigger(kind="event", value="agent_post"),
            action="inject_head",
            params={"handle": "a", "content": "msg1"},
        ),
        ScriptStep(
            trigger=Trigger(kind="event", value="agent_post"),
            action="inject_head",
            params={"handle": "a", "content": "msg2"},
        ),
    ]
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor(
        script,
        journal=journal,
        audit=audit,
        agents=factory.agents,
        now_fn=clock,
        inject_head_enabled=True,
    )
    a = factory.create(_spec("a", max_wakes=1))
    supervisor.agents["a"] = a
    seen: list[list[str]] = []

    def activate(rt: AgentRuntime) -> None:
        contents = [m.content for m in rt.agent.session.history]
        seen.append(contents)
        if len(seen) == 1:
            # Simule le superviseur qui enfile pendant l'activation en cours.
            supervisor.execute(0)
            supervisor.execute(1)
            assert "msg1" not in contents and "msg2" not in contents
        else:
            assert contents == ["msg1", "msg2"]
        rt.agent.state.sleep_request_s = 1.0
        rt.last_result = AgentResult("a", "", 0, 0, "done")

    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        activate_fn=activate,
        audit=audit,
        wake_interval_s=1.0,
        timebox_s=10.0,
    )
    lc.add_agent(a, "ta")
    report = lc.run_concurrent()

    assert len(seen) == 2  # init puis un réveil (max_wakes=1 → mort ensuite)
    assert report.dead == ["a"]
    applied = [e for e in audit.events() if e.get("event") == "supervisor_inject_head"]
    assert [e["content"] for e in applied] == ["msg1", "msg2"]
    assert all(e["activation_id"] == "a#2" for e in applied)


def test_inject_head_ignore_si_agent_mort(tmp_path: Path) -> None:
    """Un message enfilé pour un agent qui meurt avant le réveil est ignoré et tracé."""
    clock = FakeClock(0)
    journal = ForumJournal(tmp_path / "forum.jsonl")
    audit = AuditLog(tmp_path)
    script = [
        ScriptStep(
            trigger=Trigger(kind="event", value="agent_post"),
            action="inject_head",
            params={"handle": "a", "content": "trop tard"},
        )
    ]
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor(
        script,
        journal=journal,
        audit=audit,
        agents=factory.agents,
        now_fn=clock,
        inject_head_enabled=True,
    )
    a = factory.create(_spec("a", max_wakes=0))  # meurt avant sa première activation
    supervisor.agents["a"] = a
    supervisor.execute(0)
    lc = Lifecycle(factory, supervisor, now_fn=clock, audit=audit)
    lc.add_agent(a, "ta")
    lc.wake(lc.runtimes["a"])

    assert a.session.history == []
    events = audit.events()
    assert not any(e.get("event") == "supervisor_inject_head" for e in events)
    dropped = [e for e in events if e.get("event") == "supervisor_inject_head_dropped"]
    assert len(dropped) == 1
    assert dropped[0]["content"] == "trop tard"
    assert dropped[0]["reason"] == "agent mort"


# ---------------------------------------------------------------------------
# Bornes de génération / annulation / plafond en vol (PRD-024/T09)
# ---------------------------------------------------------------------------


def test_flux_live_annule_sur_stop_et_restaure_historique(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un stop pendant le flux coupe la requête ; pas de user orphelin."""
    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    a = factory.create(_spec("a"))

    def fake_stream(session: object, user_text: str | None) -> object:
        session.history.append(ChatMessage("user", user_text or ""))  # type: ignore[attr-defined]
        yield "chunk"
        supervisor.stop()
        yield "chunk"
        session.history.append(ChatMessage("assistant", "ok"))  # type: ignore[attr-defined]
        session.last_finish_reason = "stop"  # type: ignore[attr-defined]
        session.last_tool_calls = []  # type: ignore[attr-defined]
        session.last_stats = PhaseStats(prompt_tokens=1, completion_tokens=1)  # type: ignore[attr-defined]

    monkeypatch.setattr("ai_studio.core.providers_adapters.send_events", fake_stream)
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=clock,
        sleep_fn=clock.advance,
        audit=audit,
        timebox_s=10.0,
    )
    lc.add_agent(a, "ta")
    lc.wake(lc.runtimes["a"])

    ends = [e for e in audit.events() if e.get("event") == "activation_end"]
    assert ends and ends[-1]["stopped_reason"] == "stop_flag"
    assert a.session.history == []


def test_plafond_requetes_en_vol_semaphore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avec max_inflight_requests=1, deux flux ne s'exécutent jamais ensemble."""
    from threading import Event, Lock, Thread

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    lock = Lock()
    active = 0
    max_active = 0
    started = Event()
    release = Event()
    calls = 0

    def fake_stream(session: object, user_text: str | None) -> object:
        nonlocal active, max_active, calls
        with lock:
            calls += 1
            my_call = calls
            active += 1
            max_active = max(max_active, active)
        try:
            yield "chunk"
            if my_call == 1:
                started.set()
                assert release.wait(timeout=3)
            yield "chunk"
            session.history.append(ChatMessage("assistant", "ok"))  # type: ignore[attr-defined]
            session.last_finish_reason = "stop"  # type: ignore[attr-defined]
            session.last_tool_calls = []  # type: ignore[attr-defined]
            session.last_stats = PhaseStats(prompt_tokens=1, completion_tokens=1)  # type: ignore[attr-defined]
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr("ai_studio.core.providers_adapters.send_events", fake_stream)
    lc = Lifecycle(
        factory, supervisor, now_fn=clock, audit=audit, max_inflight_requests=1
    )
    s1 = ChatSession(url="http://x/v1/chat/completions", model="m")
    s2 = ChatSession(url="http://x/v1/chat/completions", model="m")
    errors: list[BaseException] = []

    def run(session: ChatSession) -> None:
        try:
            lc._live_send(session, "mission")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = Thread(target=run, args=(s1,))
    t2 = Thread(target=run, args=(s2,))
    t1.start()
    assert started.wait(timeout=2)
    t2.start()
    release.set()
    t1.join(timeout=3)
    t2.join(timeout=3)
    assert not errors
    assert not t1.is_alive() and not t2.is_alive()
    assert max_active == 1
    assert calls == 2


def test_attente_semaphore_annulee_sur_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une requête en attente de place est abandonnée sans être envoyée."""
    from threading import Event, Thread

    clock = FakeClock(0)
    factory, supervisor = _harness(tmp_path, clock)
    audit = AuditLog(tmp_path)
    started = Event()
    release = Event()
    calls = 0

    def fake_stream(session: object, user_text: str | None) -> object:
        nonlocal calls
        calls += 1
        yield "chunk"
        started.set()
        assert release.wait(timeout=3)
        yield "chunk"
        session.history.append(ChatMessage("assistant", "ok"))  # type: ignore[attr-defined]
        session.last_finish_reason = "stop"  # type: ignore[attr-defined]
        session.last_tool_calls = []  # type: ignore[attr-defined]
        session.last_stats = PhaseStats(prompt_tokens=1, completion_tokens=1)  # type: ignore[attr-defined]

    monkeypatch.setattr("ai_studio.core.providers_adapters.send_events", fake_stream)
    lc = Lifecycle(
        factory, supervisor, now_fn=clock, audit=audit, max_inflight_requests=1
    )
    s1 = ChatSession(url="http://x/v1/chat/completions", model="m")
    s2 = ChatSession(url="http://x/v1/chat/completions", model="m")
    errors: list[BaseException] = []

    def run(session: ChatSession) -> None:
        try:
            lc._live_send(session, "mission")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = Thread(target=run, args=(s1,))
    t2 = Thread(target=run, args=(s2,))
    t1.start()
    assert started.wait(timeout=2)
    t2.start()
    # t2 attend le sémaphore ; l'arrêt du superviseur doit l'abandonner sans envoi.
    supervisor.stop()
    release.set()
    t1.join(timeout=3)
    t2.join(timeout=3)
    # t2 n'a jamais envoyé sa requête ; les flux coupés par le stop rendent stop_flag.
    assert calls == 1
    assert errors and all(str(exc) == "stop_flag" for exc in errors)


def test_semaphores_par_provider_independants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-025/TICKET-05 — deux providers ont chacun leur sémaphore (non bloquants)."""
    from threading import Event, Thread

    from ai_studio.core.providers import ProviderFactory, load_providers_config

    settings = tmp_path / "settings.toml"
    providers_toml = ""
    for pid in ("p1", "p2"):
        providers_toml += '[providers]\ndefault = "p1"\n\n' if pid == "p1" else ""
        providers_toml += (
            f'[providers."{pid}"]\n'
            'kind = "openai-chat"\n'
            f'base_url = "http://127.0.0.1:9/{pid}/v1"\n'
            'lifecycle = "remote"\n'
            "max_concurrent = 1\n"
            "local = false\n"
            "capabilities = { seed = true, temperature = true }\n"
        )
    settings.write_text(providers_toml, encoding="utf-8")
    catalog = load_providers_config(settings, env={})
    providers = ProviderFactory(catalog, default_model="m", require_api_keys=False)
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(run_dir=tmp_path, journal=journal, providers=providers)
    supervisor = Supervisor([], journal=journal)
    a = factory.create(
        AgentSpec(
            handle="a",
            instructions="x",
            provider="p1",
            model="m",
            limits=LimitsSpec(),
        )
    )
    b = factory.create(
        AgentSpec(
            handle="b",
            instructions="x",
            provider="p2",
            model="m",
            limits=LimitsSpec(),
        )
    )
    lc = Lifecycle(factory, supervisor, now_fn=lambda: 0.0)
    p1_started = Event()
    p1_release = Event()
    p2_done = Event()

    def fake_stream(session: object, user_text: str | None) -> object:
        if session is a.session:
            p1_started.set()
            assert p1_release.wait(timeout=3)
        else:
            p2_done.set()
        session.history.append(ChatMessage("assistant", "ok"))  # type: ignore[attr-defined]
        session.last_finish_reason = "stop"  # type: ignore[attr-defined]
        session.last_tool_calls = []  # type: ignore[attr-defined]
        session.last_stats = PhaseStats(prompt_tokens=1, completion_tokens=1)  # type: ignore[attr-defined]
        yield "chunk"

    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(adapters_mod, "send_events", fake_stream)
    errors: list[BaseException] = []

    def run(session: object) -> None:
        try:
            lc._live_send(session, "mission")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = Thread(target=run, args=(a.session,))
    t1.start()
    assert p1_started.wait(timeout=2)
    # p2 (sémaphore distinct, occupé par personne) démarre et finit pendant que p1 bloque.
    t2 = Thread(target=run, args=(b.session,))
    t2.start()
    assert p2_done.wait(timeout=2)
    p1_release.set()
    t1.join(timeout=3)
    t2.join(timeout=3)
    assert not errors
    assert not t1.is_alive() and not t2.is_alive()


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="runtime sandbox Linux uniquement (PRD-010 fail-closed hors Linux)",
)
