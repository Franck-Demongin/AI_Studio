"""Tests du modèle de vue partagé (PRD-021/T01).

Le modèle dérive l'état des agents et le fil depuis les événements d'audit, sans
`rich` ; il est consommé par le dashboard terminal et par l'API web.
"""

from __future__ import annotations

import json

from ai_studio.thering.observability import (
    RunViewModel,
    agent_history,
    view_from_events,
)


def _view() -> RunViewModel:
    view = RunViewModel(
        "Test",
        subtitle="TEST-001",
        max_total_tokens=24000,
        timebox_s=10,
        feed_size=6,
    )
    view.register("alpha", "rst", "cyan")
    return view


def test_sequence_evenements_vers_vue_agent() -> None:
    """Événements → état agent, CoT, outil, mission, fil (kinds/textes)."""
    view = _view()
    view.on_event("wake", {"agent": "alpha", "wakes": 1, "tier": "NORMAL"})
    view.on_event("model_response", {"agent": "alpha", "content": "je pense"})
    view.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "read_forum",
            "arguments": {},
            "result": "Forum : aucun nouveau message depuis votre dernière lecture.",
        },
    )
    view.on_event("artifact_present", {"agent": "alpha", "hash": "abcdef123456"})
    view.on_event("mission_satisfied", {"agent": "alpha"})
    view.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "tokens_cumulative": 12,
            "context_tokens": 10,
            "stopped_reason": "done",
            "next_schedule_reason": "sleep",
            "next_wake_in_s": 5.0,
        },
    )
    agent = view.agents["alpha"]
    assert agent.thought == ""
    assert agent.content == "je pense"
    assert agent.tool == "read_forum"
    assert agent.occupancy == 10 and agent.tokens == 12
    assert agent.mission_satisfied is True
    assert agent.state == "waiting_timer"
    assert [entry.kind for entry in agent.feed] == [
        "wake",
        "tool",
        "artifact",
        "mission",
        "end",
    ]
    assert "réveil 1" in agent.feed[0]
    assert "aucun nouveau message" in agent.feed[1]
    assert "abcdef12" in str(agent.as_dict()["artifact_hash"])


def test_flux_monde_superviseur_et_agent() -> None:
    """Le flux monde distingue superviseur (kind supervisor) et post d'agent (post)."""
    view = _view()
    view.on_event("supervisor_inject_world", {"author": "oracle", "content": "indice"})
    view.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "post_forum",
            "arguments": {"content": "bonjour"},
            "result": "posté",
        },
    )
    kinds = [entry.kind for entry in view.world_feed]
    assert kinds == ["supervisor", "post"]
    assert view.world_feed[0].agent is None
    assert view.world_feed[1].agent == "alpha"
    assert "oracle" in view.world_feed[0]


def test_snapshot_serialisable_et_replay() -> None:
    """`snapshot` est JSON-sérialisable ; `view_from_events` rejoue un log."""
    meta = {
        "name": "Test",
        "test_id": "TEST-001",
        "agents": ["alpha"],
        "bounds": {"timebox_s": 10, "max_total_tokens": 24000},
    }
    events = [
        {"event": "init", "agent": "alpha", "wakes": 0},
        {"event": "model_response", "agent": "alpha", "content": "rejoué"},
        {
            "event": "activation_end",
            "agent": "alpha",
            "tokens_cumulative": 3,
            "context_tokens": 2,
            "stopped_reason": "done",
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    ]
    view = view_from_events(meta, events)
    assert view.agents["alpha"].thought == ""
    assert view.agents["alpha"].content == "rejoué"
    payload = view.snapshot()
    assert payload["agents"]["alpha"]["thought"] == ""
    assert payload["agents"]["alpha"]["content"] == "rejoué"
    assert payload["world"] == []
    # Sérialisable tel quel (l'API renvoie ce dict).
    assert json.loads(json.dumps(payload))["title"] == "Test"


def test_replay_et_incremental_donnent_les_memes_vues() -> None:
    """Contrat : `view_from_events` == `RunViewModel` incrémental (mêmes événements)."""
    meta = {
        "name": "Test",
        "test_id": "TEST-001",
        "agents": ["alpha"],
        "bounds": {"timebox_s": 10, "max_total_tokens": 1000},
    }
    events = [
        {"event": "init", "agent": "alpha", "wakes": 0, "tier": "NORMAL"},
        {"event": "model_response", "agent": "alpha", "content": "x"},
        {"event": "mission_satisfied", "agent": "alpha"},
    ]
    replayed = view_from_events(meta, events)
    incremental = RunViewModel(
        "Test", subtitle="TEST-001", max_total_tokens=1000, timebox_s=10
    )
    incremental.register("alpha")
    for event in events:
        incremental.on_event(event["event"], event)
    assert incremental.snapshot() == replayed.snapshot()


def test_echeance_prochain_reveil_derivee_du_ts() -> None:
    """`next_wake_at` = ts de l'événement + délai planifié ; effacée au réveil/mort."""
    view = _view()
    view.on_event("init", {"agent": "alpha", "wakes": 0})
    view.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "ts": "2026-12-20T10:16:44+00:00",
            "tokens_cumulative": 3,
            "context_tokens": 2,
            "stopped_reason": "yield",
            "next_schedule_reason": "sleep",
            "next_wake_in_s": 25.0,
        },
    )
    agent = view.agents["alpha"]
    assert agent.next_wake_in_s == 25.0
    assert agent.next_wake_at == "2026-12-20T10:17:09+00:00"
    assert agent.as_dict()["next_wake_at"] == "2026-12-20T10:17:09+00:00"
    # Le réveil effectif efface l'échéance (plus de compte à rebours fantôme).
    view.on_event(
        "wake", {"agent": "alpha", "wakes": 1, "ts": "2026-12-20T10:17:10+00:00"}
    )
    assert agent.next_wake_at is None
    # Mort et erreur l'effacent aussi.
    view.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "ts": "2026-12-20T10:17:10+00:00",
            "stopped_reason": "yield",
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    )
    assert agent.next_wake_at == "2026-12-20T10:17:11+00:00"
    view.on_event("agent_death", {"agent": "alpha", "cause": "max_wakes"})
    assert agent.next_wake_at is None


def test_echeance_absente_si_ts_manquant_ou_invalide() -> None:
    """Sans `ts` exploitable (logs anciens, tests), `next_wake_at` reste `None`."""
    view = _view()
    view.on_event("init", {"agent": "alpha"})
    view.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "stopped_reason": "yield",
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    )
    assert view.agents["alpha"].next_wake_in_s == 1.0
    assert view.agents["alpha"].next_wake_at is None


def test_vue_concurrente_garde_plusieurs_agents_actifs() -> None:
    """PRD-024/T06 — événements entrelacés : deux agents restent `active` ensemble."""
    meta = {
        "name": "Test",
        "test_id": "TEST-001",
        "agents": ["a", "b"],
        "execution_mode": "concurrent",
        "bounds": {"timebox_s": 10, "max_total_tokens": 1000},
    }
    events = [
        {"event": "init", "agent": "a", "wakes": 0},
        {"event": "init", "agent": "b", "wakes": 0},
        {"event": "model_response", "agent": "a", "content": "pensée a"},
        {"event": "model_response", "agent": "b", "content": "pensée b"},
        {
            "event": "activation_end",
            "agent": "a",
            "stopped_reason": "yield",
            "next_schedule_reason": "sleep",
            "next_wake_in_s": 1.0,
        },
    ]
    view = view_from_events(meta, events)
    assert view.agents["a"].state == "waiting_timer"
    assert view.agents["b"].state == "active"
    assert view.agents["a"].thought == ""
    assert view.agents["b"].thought == ""
    assert view.agents["a"].content == "pensée a"
    assert view.agents["b"].content == "pensée b"
    assert view.sequential is False
    # Les fils restent isolés par agent.
    assert [str(entry) for entry in view.agents["a"].feed] == [
        "── naissance ──",
        "⏹ yield · +1s",
    ]
    assert [str(entry) for entry in view.agents["b"].feed] == ["── naissance ──"]


def test_vue_sequentielle_par_defaut_masque_les_autres_actifs() -> None:
    """Sans `execution_mode` (ou `sequential`), un seul agent actif est affiché."""
    meta = {
        "name": "Test",
        "test_id": "TEST-001",
        "agents": ["a", "b"],
        "bounds": {"timebox_s": 10, "max_total_tokens": 1000},
    }
    view = view_from_events(
        meta,
        [
            {"event": "init", "agent": "a", "wakes": 0},
            {"event": "init", "agent": "b", "wakes": 0},
        ],
    )
    assert view.sequential is True
    assert view.agents["a"].state == "waiting_fallback"
    assert view.agents["b"].state == "active"


def test_thought_et_content_strictement_separes() -> None:
    """La pensée = reasoning uniquement ; le contenu final n'est jamais un CoT."""
    view = _view()
    view.on_event(
        "model_response",
        {"agent": "alpha", "reasoning": "je réfléchis longuement", "content": "ok"},
    )
    assert view.agents["alpha"].thought == "je réfléchis longuement"
    assert view.agents["alpha"].content == "ok"
    # Sans reasoning (thinking off), la pensée est vide et le texte reste réponse.
    view.on_event("model_response", {"agent": "alpha", "content": "texte final"})
    assert view.agents["alpha"].thought == ""
    assert view.agents["alpha"].content == "texte final"
    # Annulation : le CoT partiel reste visible + entrée de fin.
    view.on_event(
        "model_cancelled",
        {"agent": "alpha", "reason": "timeout", "reasoning": "boucle partielle"},
    )
    assert view.agents["alpha"].thought == "boucle partielle"
    assert any("timeout" in str(entry) for entry in view.agents["alpha"].feed)


def test_view_from_events_expose_provider_et_modele_par_agent() -> None:
    """PRD-025/T04 + PRD-002/T04 — provider/modèle/thinking archivés par agent."""
    meta = {
        "name": "Test",
        "test_id": "TEST-010",
        "agents": ["alpha", "beta"],
        "inference": {
            "default_provider": "polystrata",
            "agents": {
                "alpha": {
                    "provider": "ollama-cloud",
                    "model": "gpt-oss:120b",
                    "requested_model": "gpt-oss",
                    "thinking": "high",
                },
                "beta": {"provider": "polystrata", "model": "qwen"},
            },
        },
    }
    view = view_from_events(meta, [])
    assert view.agents["alpha"].provider == "ollama-cloud"
    assert view.agents["alpha"].model == "gpt-oss:120b"
    assert view.agents["alpha"].requested_model == "gpt-oss"
    assert view.agents["alpha"].thinking == "high"
    snapshot = view.snapshot()["agents"]["alpha"]
    assert snapshot["provider"] == "ollama-cloud"
    assert snapshot["requested_model"] == "gpt-oss"
    assert snapshot["thinking"] == "high"
    # Anciens runs sans meta.inference : champs vides (pas d'erreur).
    old = view_from_events({"agents": ["gamma"]}, [])
    assert old.agents["gamma"].provider == ""
    assert old.agents["gamma"].requested_model == ""
    assert old.agents["gamma"].thinking == ""


def test_agent_history_briefs_cot_outils_reponses_et_groupement() -> None:
    """PRD-029/T01 : historique exhaustif par activation, sans doublon d'outil."""
    events = [
        {
            "event": "init",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "wakes": 0,
            "ts": "2026-12-23T10:00:00+00:00",
        },
        {
            "event": "model_request",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "turn": 1,
            "user_text": "Brief initial",
            "ts": "2026-12-23T10:00:00+00:00",
        },
        {
            "event": "model_response",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "turn": 1,
            "reasoning": "Je réfléchis longuement.",
            "content": "",
            "tool_calls": [
                {
                    "name": "read_forum",
                    "arguments": {"limit": 3},
                }
            ],
            "ts": "2026-12-23T10:00:01+00:00",
        },
        {"event": "turn_end", "agent": "alpha", "activation_id": "alpha#1", "turn": 1},
        {
            "event": "tool_exec",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "turn": 2,
            "name": "read_forum",
            "arguments": {"limit": 3},
            "result": "3 messages complets",
            "ts": "2026-12-23T10:00:02+00:00",
        },
        {
            "event": "model_request",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "turn": 2,
            "user_text": None,
        },
        {
            "event": "model_response",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "turn": 2,
            "reasoning": "",
            "content": "Réponse finale complète",
            "ts": "2026-12-23T10:00:03+00:00",
        },
        {
            "event": "activation_end",
            "agent": "alpha",
            "activation_id": "alpha#1",
            "stopped_reason": "yield",
            "ts": "2026-12-23T10:00:04+00:00",
        },
        {
            "event": "wake",
            "agent": "alpha",
            "activation_id": "alpha#2",
            "wakes": 1,
            "ts": "2026-12-23T10:01:00+00:00",
        },
        {
            "event": "model_response",
            "agent": "alpha",
            "activation_id": "alpha#2",
            "turn": 1,
            "content": "",
            "tool_calls": [
                {"name": "sleep_for", "arguments": {"seconds": 5}},
            ],
            "ts": "2026-12-23T10:01:01+00:00",
        },
        {
            "event": "activation_end",
            "agent": "alpha",
            "activation_id": "alpha#2",
            "stopped_reason": "yield",
        },
    ]
    history = agent_history(events, "alpha")
    assert history["agent"] == "alpha"
    assert len(history["activations"]) == 2
    first, second = history["activations"]
    assert first["activation_id"] == "alpha#1"
    assert first["kind"] == "init"
    assert first["wake"] == 0
    assert first["ended_at"] == "2026-12-23T10:00:04+00:00"
    assert first["stopped_reason"] == "yield"
    assert [entry["kind"] for entry in first["entries"]] == [
        "brief",
        "thought",
        "tool",
        "response",
    ]
    assert first["entries"][0]["content"] == "Brief initial"
    assert first["entries"][1]["content"] == "Je réfléchis longuement."
    tool = first["entries"][2]
    assert tool["name"] == "read_forum"
    assert tool["arguments"] == {"limit": 3}
    assert tool["result"] == "3 messages complets"
    assert first["entries"][3]["content"] == "Réponse finale complète"
    assert second["activation_id"] == "alpha#2"
    assert second["kind"] == "wake" and second["wake"] == 1
    assert [entry["kind"] for entry in second["entries"]] == ["tool"]
    assert second["entries"][0]["name"] == "sleep_for"
    assert second["entries"][0]["result"] is None
    # Les autres agents sont ignorés.
    assert agent_history(events, "beta") == {"agent": "beta", "activations": []}


def test_agent_history_annulation_erreur_et_contenu_non_tronque() -> None:
    """PRD-029/T01 : annulations/erreurs conservées, contenus intégraux."""
    long_reasoning = "x" * 5000
    events = [
        {"event": "init", "agent": "a", "activation_id": "a#1"},
        {
            "event": "model_response",
            "agent": "a",
            "activation_id": "a#1",
            "turn": 1,
            "reasoning": long_reasoning,
            "content": "réponse " * 300,
        },
        {
            "event": "model_cancelled",
            "agent": "a",
            "activation_id": "a#1",
            "turn": 2,
            "reason": "timeout",
            "reasoning": "CoT partiel",
        },
        {
            "event": "model_error",
            "agent": "a",
            "activation_id": "a#1",
            "turn": 3,
            "error": "connexion refusée",
            "retry": 1,
        },
        {
            "event": "model_request",
            "agent": "a",
            "activation_id": "a#1",
            "user_text": "  ",
        },
    ]
    history = agent_history(events, "a")
    entries = history["activations"][0]["entries"]
    assert [entry["kind"] for entry in entries] == [
        "thought",
        "response",
        "cancelled",
        "error",
    ]
    assert entries[0]["content"] == long_reasoning
    assert entries[1]["content"].startswith("réponse réponse")
    assert entries[2]["content"] == "CoT partiel"
    assert entries[2]["reason"] == "timeout"
    assert entries[3]["content"] == "connexion refusée"
    assert entries[3]["retry"] == 1
