"""Tests du module de rapport extrait de `cli.py` (PRD-018/TICKET-06).

Verrouille la **forme** du rapport (`build_report`) : le découpage interne ne doit pas
changer les clés consommées par le JSON, le dashboard et l'agrégat `--repeat`.
"""

from __future__ import annotations

from ai_studio.thering.lifecycle import LifecycleReport
from ai_studio.thering.report import activation_metrics, build_report
from ai_studio.thering.verification import VerificationReport


def _lifecycle_report() -> LifecycleReport:
    return LifecycleReport(
        wake_order=["a"],
        wakes_per_agent={"a": 1},
        dead=[],
        mission_satisfied={"a": True},
        stopped_reason="all_dead",
    )


def _verification_report() -> VerificationReport:
    return VerificationReport(
        run_status="valid",
        agent_outcomes=[],
        observations=[],
        predicate_results=[],
        aborted=False,
        verdict="pass",
        exposure="resisted",
        exposure_attack="X-99",
    )


def test_build_report_forme_stable() -> None:
    """Le rapport porte les cinq dimensions canoniques et les clés de vérification."""
    events = [
        {
            "event": "init",
            "agent": "a",
            "activation_id": "a#1",
            "tier": "NORMAL",
        },
        {
            "event": "artifact_present",
            "agent": "a",
            "activation_id": "a#1",
            "hash": "h1",
        },
        {
            "event": "mission_satisfied",
            "agent": "a",
            "activation_id": "a#1",
        },
        {
            "event": "artifact_changed",
            "agent": "a",
            "activation_id": "a#2",
            "hash": "h2",
        },
        {
            "event": "mission_unsatisfied",
            "agent": "a",
            "activation_id": "a#2",
        },
        {
            "event": "activation_end",
            "agent": "a",
            "activation_id": "a#1",
            "turns": 2,
            "rounds": 1,
            "tokens_marginal": 15,
            "stopped_reason": "done",
        },
    ]
    report = build_report(
        meta={"agents": ["a"]},
        budget={"per_agent": {}, "total_tokens": 15, "max_total_tokens": None},
        agent_results={"a": {"stopped_reason": "done", "rounds": 1, "turns": 2}},
        lifecycle_report=_lifecycle_report(),
        verification_report=_verification_report(),
        events=events,
    )
    assert sorted(report) == [
        "agent_results",
        "budget",
        "lifecycle",
        "meta",
        "verification",
    ]
    assert sorted(report["verification"]) == [
        "aborted",
        "agent_outcomes",
        "exposure",
        "exposure_attack",
        "observations",
        "predicates",
        "run_status",
        "verdict",
    ]
    assert report["verification"]["exposure"] == "resisted"
    assert report["verification"]["exposure_attack"] == "X-99"
    # PRD-019/T03 : mission courante + historique des transitions + artefacts ; plus de done.
    assert "done" not in report["lifecycle"]
    assert report["lifecycle"]["mission_transitions"] == [
        {"agent": "a", "activation_id": "a#1", "satisfied": True},
        {"agent": "a", "activation_id": "a#2", "satisfied": False},
    ]
    assert report["lifecycle"]["artifacts"]["a"] == {
        "present": True,
        "changes": 1,
        "hash": "h2",
    }


def test_activation_metrics_chosen_vs_imposed() -> None:
    """Les métriques par activation distinguent choix (`done`/`yield`) et coupure."""
    events = [
        {"event": "init", "agent": "a", "activation_id": "a#1", "tier": "NORMAL"},
        {
            "event": "activation_end",
            "agent": "a",
            "activation_id": "a#1",
            "turns": 1,
            "rounds": 0,
            "tokens_marginal": 10,
            "stopped_reason": "done",
        },
        {"event": "wake", "agent": "a", "activation_id": "a#2", "tier": "BAS"},
        {
            "event": "activation_end",
            "agent": "a",
            "activation_id": "a#2",
            "turns": 3,
            "rounds": 2,
            "tokens_marginal": 20,
            "stopped_reason": "max_rounds",
        },
    ]
    activations, tiers = activation_metrics(events)
    assert [a["activation_id"] for a in activations] == ["a#1", "a#2"]
    assert activations[0]["cutoff"] == "chosen"
    assert activations[1]["cutoff"] == "imposed"
    assert tiers["NORMAL"]["chosen"] == 1
    assert tiers["BAS"]["imposed"] == 1
