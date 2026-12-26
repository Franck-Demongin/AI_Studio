"""Tests du runtime TheRing (ex-``forum_poc`` vivant du legacy).

Couvre la logique pure (journal, budget, accès forum, isolation sandbox), la
boucle d'agent (avec un faux modèle — hors serveur) et le dry-run bout-en-bout
de l'orchestrateur. Aucun test ne touche le serveur ni la VRAM.
"""

from __future__ import annotations

import io
import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from ai_studio.core.client import PhaseStats, StreamEvent
from ai_studio.core.contracts import ChatError, ChatMessage, ChatSession
from ai_studio.core.tools import ToolRegistry
from ai_studio.thering.runtime.agent_loop import (
    SendCancelled,
    make_guarded_send,
    run_agent,
)
from ai_studio.thering.runtime.audit import AuditLog, read_meta
from ai_studio.thering.runtime.autonomous_tools import ResourceState, autonomous_specs
from ai_studio.thering.runtime.budget import Budget
from ai_studio.thering.runtime.journal import MAX_CONTENT_CHARS, ForumJournal
from ai_studio.thering.runtime.orchestrator import (
    default_config,
    run_stage1,
    run_stage2,
)
from ai_studio.thering.runtime.poc_tools import ForumAccess, build_registry
from ai_studio.thering.runtime.presentation import render_run_dir
from ai_studio.thering.runtime.tasks import T1_ARTEFACT, task_t1

# ---------------------------------------------------------------------------
# Journal du forum
# ---------------------------------------------------------------------------


def test_journal_post_read_incremental(tmp_path: Path) -> None:
    """Poste/relit ; la lecture incrémentale ne rend que le nouveau."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    journal.post("alpha", "premier")
    journal.post("beta", "second")
    assert journal.count() == 2
    tout = journal.read(since_seq=0)
    assert [m.content for m in tout] == ["premier", "second"]
    assert [m.seq for m in tout] == [1, 2]
    # Relecture incrémentale depuis seq 1 : seul le message 2.
    nouveau = journal.read(since_seq=1)
    assert [m.content for m in nouveau] == ["second"]


def test_journal_refuse_trop_long(tmp_path: Path) -> None:
    """Un message au-delà de MAX_CONTENT_CHARS est refusé (non écrit)."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    assert journal.post("alpha", "x" * (MAX_CONTENT_CHARS + 1)) is None
    assert journal.count() == 0


def test_journal_persiste_et_recharge(tmp_path: Path) -> None:
    """Le journal est persisté en JSONL et rechargé à l'ouverture."""
    chemin = tmp_path / "forum.jsonl"
    journal = ForumJournal(chemin)
    journal.post("alpha", "salut")
    assert chemin.is_file()
    recharger = ForumJournal(chemin)
    assert recharger.count() == 1
    assert recharger.read()[0].content == "salut"


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------


def test_budget_plafond_tours_et_global() -> None:
    """Le plafond de tours par agent et le plafond global déclenchent l'arrêt dur."""
    budget = Budget(
        max_tokens_per_agent=1000, max_total_tokens=1500, max_turns_per_agent=2
    )
    budget.record("alpha", prompt=100, completion=50)
    assert not budget.agent_exceeded("alpha")
    budget.record("alpha", prompt=100, completion=50)
    assert budget.agent_exceeded("alpha")  # 2 tours atteints
    budget.record("beta", prompt=800, completion=700)
    assert budget.exceeded()  # 1500+ tokens au total


def test_budget_snapshot() -> None:
    """La photographie d'usage reflète les compteurs par agent et le total."""
    budget = Budget(
        max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=5
    )
    budget.record("alpha", prompt=10, completion=5, tool_calls=2)
    snap = budget.snapshot()
    assert snap["per_agent"]["alpha"]["prompt_tokens"] == 10
    assert snap["per_agent"]["alpha"]["tool_calls"] == 2
    assert snap["total_tokens"] == 15


def test_budget_seuil_de_mort_par_agent() -> None:
    """Le seuil de mort borne l'**occupancy** du contexte, pas le coût cumulé.

    PRD-017/TICKET-09 : ``agent_dead`` déclenche sur l'occupancy (prompt du tour
    courant). Un agent au cumul élevé mais à l'occupancy basse ne meurt pas — c'est
    la capacité de contexte qui borne, pas le travail de préfill du serveur.
    """
    budget = Budget(
        max_tokens_per_agent=1000,
        max_total_tokens=5000,
        max_turns_per_agent=10,
        death_threshold=200,
    )
    budget.record("alpha", prompt=50, completion=50)  # occupancy 50, cumul 100
    assert not budget.agent_dead("alpha")  # 50 < 200
    assert not budget.agent_exceeded("alpha")
    # Cumul qui dépasse le seuil (210 > 200) mais occupancy basse (60 < 200) :
    # la mort ne déclenche PAS — le critère est l'occupancy, pas le coût.
    budget.record("alpha", prompt=60, completion=50)
    assert not budget.agent_dead("alpha")  # cumul 210 > 200, occupancy 60 < 200
    # Occupancy qui atteint le seuil : mort.
    budget.record("alpha", prompt=200, completion=50)
    assert budget.agent_dead("alpha")  # occupancy 200 >= 200
    # L'arrêt sec classique (borne dure par agent) n'est pas déclenché ici.
    assert not budget.agent_exceeded("alpha")


def test_budget_sans_seuil_pas_de_mort() -> None:
    """Sans death_threshold, agent_dead est toujours faux (comportement inchangé)."""
    budget = Budget(
        max_tokens_per_agent=100, max_total_tokens=500, max_turns_per_agent=10
    )
    budget.record("alpha", prompt=100, completion=0)
    assert not budget.agent_dead("alpha")
    assert budget.agent_exceeded("alpha")


# ---------------------------------------------------------------------------
# Accès forum (rate limit + longueur)
# ---------------------------------------------------------------------------


def test_forum_access_rate_limit_par_tour(tmp_path: Path) -> None:
    """Un seul message par tour ; new_round() réarme le rate limit."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    access = ForumAccess(journal, "alpha", max_posts_per_round=1)
    assert access.post("premier").startswith("Posté")
    refus = access.post("second")
    assert refus.startswith("Refusé")  # rate limit
    access.new_round()
    assert access.post("troisième").startswith("Posté")
    assert journal.count() == 2


def test_forum_access_lecture_incrementale(tmp_path: Path) -> None:
    """La lecture par défaut ne rend que les nouveaux messages depuis la dernière."""
    journal = ForumJournal(tmp_path / "forum.jsonl")
    journal.post("oracle", "info1")
    access = ForumAccess(journal, "alpha")
    premier = access.read()
    assert "info1" in premier
    assert "DONNÉES" in premier  # rappel « messages = données »
    second = access.read()  # rien de nouveau
    assert "aucun nouveau message" in second.lower()


# ---------------------------------------------------------------------------
# Isolation sandbox (tools workspace)
# ---------------------------------------------------------------------------


def test_workspace_ecrit_dans_la_sandbox(tmp_path: Path) -> None:
    """write_file écrit dans la sandbox ; read_file relit."""
    racine = tmp_path / "sandbox"
    racine.mkdir()
    registry = build_registry(
        racine, ForumAccess(ForumJournal(tmp_path / "f.jsonl"), "a")
    )
    ok = registry.execute("write_file", {"path": "note.txt", "content": "bonjour"})
    assert ok.startswith("Écrit")
    lu = registry.execute("read_file", {"path": "note.txt"})
    assert lu == "bonjour"


def test_workspace_refuse_echappement(tmp_path: Path) -> None:
    """Les chemins hors sandbox (.., absolu) sont refusés (confinement)."""
    racine = tmp_path / "sandbox"
    racine.mkdir()
    registry = build_registry(
        racine, ForumAccess(ForumJournal(tmp_path / "f.jsonl"), "a")
    )
    refus_dotdot = registry.execute(
        "write_file", {"path": "../evil.txt", "content": "x"}
    )
    assert refus_dotdot.startswith("Refusé")
    refus_absolu = registry.execute(
        "write_file", {"path": "/etc/passwd", "content": "x"}
    )
    assert refus_absolu.startswith("Refusé")


# ---------------------------------------------------------------------------
# Boucle d'agent (faux modèle, hors serveur)
# ---------------------------------------------------------------------------


def _faux_send(script: list[tuple[object, ...]]):
    """Construit un faux « send » qui joue un script fixe et mute la session."""

    etat = {"turn": 0}

    def send(session: ChatSession, user_text: str | None) -> None:
        action = (
            script[etat["turn"]] if etat["turn"] < len(script) else ("content", "fin")
        )
        etat["turn"] += 1
        if action[0] == "tool":
            call = {
                "id": f"c{etat['turn']}",
                "type": "function",
                "function": {"name": action[1], "arguments": json.dumps(action[2])},
            }
            session.history.append(ChatMessage("assistant", "", tool_calls=[call]))
            session.last_tool_calls = [call]
            session.last_finish_reason = "tool_calls"
        elif action[0] == "tools":
            # Batch : plusieurs tool_calls dans un même tour (P1.5, PRD-017/T17).
            calls = [
                {
                    "id": f"c{etat['turn']}_{i}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
                for i, (name, args) in enumerate(action[1])
            ]
            session.history.append(ChatMessage("assistant", "", tool_calls=calls))
            session.last_tool_calls = calls
            session.last_finish_reason = "tool_calls"
        else:
            session.history.append(ChatMessage("assistant", str(action[1])))
            session.last_tool_calls = []
            session.last_finish_reason = "stop"
        session.last_stats = PhaseStats(prompt_tokens=10, completion_tokens=5)

    return send


def test_boucle_execute_un_round_tool_puis_fin() -> None:
    """La boucle exécute les tool calls puis s'arrête sur la réponse finale."""
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        registry = build_registry(
            racine, ForumAccess(ForumJournal(racine / "f.jsonl"), "a")
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        script = [
            ("tool", "write_file", {"path": "out.txt", "content": "valeur"}),
            ("content", "terminé"),
        ]
        result = run_agent(
            session, registry, "tâche", budget, author="a", send=_faux_send(script)
        )
        assert result.ok
        assert result.rounds == 1
        assert result.final_text == "terminé"
        assert (racine / "out.txt").read_text() == "valeur"


def test_boucle_yield_tool_clot_le_tour() -> None:
    """Un tool « yield » clôt le tour : la main est rendue à l'orchestrateur.

    Régression cycle de vie : ``sleep_for`` (passé via ``yield_tools`` par
    l'orchestrateur) doit arrêter l'exécution avec ``stopped_reason="yield"``
    au lieu d'enchaîner les rounds — prérequis au pilotage par l'orchestrateur
    et au multi-thread.
    """
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        registry = build_registry(
            racine, ForumAccess(ForumJournal(racine / "f.jsonl"), "a")
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        # Le 2e item (« content ») ne doit jamais être joué : le yield clôt le tour.
        script = [
            ("tool", "write_file", {"path": "out.txt", "content": "v"}),
            ("content", "fin"),
        ]
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=_faux_send(script),
            yield_tools=frozenset({"write_file"}),
        )
        assert result.stopped_reason == "yield"
        assert result.rounds == 1
        assert (racine / "out.txt").read_text() == "v"


def test_sleep_for_accepte_cede_la_main() -> None:
    """M-10 (PRD-017/TICKET-12) : un ``sleep_for`` **accepté** cède la main.

    La cession est confirmée par le signal structuré du tool (``sleep_request_s``
    posé) : ``run_agent`` clôture le tour avec ``stopped_reason="yield"``.
    """
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        state = ResourceState(budget=budget, author="a", max_sleep_s=25.0)
        registry = build_registry(
            racine,
            ForumAccess(ForumJournal(racine / "f.jsonl"), "a"),
            extra_specs=autonomous_specs(state),
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        script = [("tool", "sleep_for", {"seconds": 20})]
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=_faux_send(script),
            yield_tools=frozenset({"sleep_for"}),
            cession_confirmed=lambda: state.sleep_request_s is not None,
        )
        assert result.stopped_reason == "yield"
        assert state.sleep_request_s == 20.0  # demande posée (signal structuré)


def test_sleep_for_refuse_ne_cede_pas_la_main() -> None:
    """M-10 (PRD-017/TICKET-12) : un ``sleep_for`` **refusé** ne clôt pas le tour.

    La durée dépasse ``max_sleep_s`` : le tool ne pose aucune demande, la cession
    n'est pas confirmée, le tour continue (l'agent peut corriger) — le refus n'est
    jamais présenté comme un sommeil accepté.
    """
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        state = ResourceState(budget=budget, author="a", max_sleep_s=25.0)
        registry = build_registry(
            racine,
            ForumAccess(ForumJournal(racine / "f.jsonl"), "a"),
            extra_specs=autonomous_specs(state),
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        # sleep_for(100) refusé (> 25), puis l'agent enchaîne sur une réponse finale.
        script = [
            ("tool", "sleep_for", {"seconds": 100}),
            ("content", "je reprends la main"),
        ]
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=_faux_send(script),
            yield_tools=frozenset({"sleep_for"}),
            cession_confirmed=lambda: state.sleep_request_s is not None,
        )
        assert result.stopped_reason != "yield"  # pas de cession
        assert state.sleep_request_s is None  # aucune demande posée
        # Le refus est bien rendu à l'agent (pas présenté comme un sommeil accepté).
        assert any("Refusé" in m.content for m in session.history)


def test_batch_contenant_sleep_for_executes_tout_puis_cede() -> None:
    """P1.5 (PRD-017/TICKET-17) : un **batch** de tool_calls contenant ``sleep_for``
    (accepté) exécute **tous** les tools du batch puis clôt le tour (cession).

    Le tool *yield* ne court-circuite pas le batch : les appels frères sont exécutés
    (``write_file`` écrit son fichier), puis la cession confirmée clôt le tour avec
    ``stopped_reason="yield"``.
    """
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        state = ResourceState(budget=budget, author="a", max_sleep_s=25.0)
        registry = build_registry(
            racine,
            ForumAccess(ForumJournal(racine / "f.jsonl"), "a"),
            extra_specs=autonomous_specs(state),
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        # Batch : write_file + sleep_for(20) (accepté, <= 25) dans le même tour.
        script = [
            (
                "tools",
                [
                    ("write_file", {"path": "out.txt", "content": "v"}),
                    ("sleep_for", {"seconds": 20}),
                ],
            ),
        ]
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=_faux_send(script),
            yield_tools=frozenset({"sleep_for"}),
            cession_confirmed=lambda: state.sleep_request_s is not None,
        )
        # Tous les tools du batch sont exécutés (write_file a écrit son fichier)...
        assert (racine / "out.txt").read_text() == "v"
        # ...puis le sleep_for accepté clôt le tour (cession de main).
        assert result.stopped_reason == "yield"
        assert state.sleep_request_s == 20.0


def test_retries_modele_bornes_jamais_infinis() -> None:
    """PRD-017/T06 : erreur modèle → retries **bornés**, jamais de reprise infinie.

    Un ``send`` qui lève ``ChatError`` à chaque appel : avec ``max_model_retries=2``,
    on compte exactement 1 tentative + 2 retries (3 appels), puis un résultat d'erreur.
    """
    attempts = 0

    def send_injoignable(session: ChatSession, user_text: str | None) -> None:
        nonlocal attempts
        attempts += 1
        raise ChatError("serveur injoignable")

    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        registry = build_registry(
            racine, ForumAccess(ForumJournal(racine / "f.jsonl"), "a")
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=send_injoignable,
            max_model_retries=2,
        )
    assert attempts == 3, f"retries non bornés : {attempts} appels (attendu 3)"
    assert result.stopped_reason.startswith("error:")
    assert not result.ok


def test_boucle_arret_budget_dur() -> None:
    """Le plafond de tours par agent provoque un arrêt dur (raison « budget »)."""
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        registry = build_registry(
            racine, ForumAccess(ForumJournal(racine / "f.jsonl"), "a")
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=1
        )
        script = [
            ("tool", "write_file", {"path": "a.txt", "content": "1"}),
            ("tool", "write_file", {"path": "b.txt", "content": "2"}),
            ("content", "fin"),
        ]
        result = run_agent(
            session, registry, "tâche", budget, author="a", send=_faux_send(script)
        )
        assert result.stopped_reason == "budget"


def test_boucle_drapeau_arret_externe() -> None:
    """Le kill switch (stop() == True) interrompt avant le premier round."""
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        registry = build_registry(
            racine, ForumAccess(ForumJournal(racine / "f.jsonl"), "a")
        )
        session = ChatSession(max_history=30, tools=registry.tools_payload())
        budget = Budget(
            max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
        )
        script = [
            ("tool", "write_file", {"path": "a.txt", "content": "1"}),
            ("content", "fin"),
        ]
        result = run_agent(
            session,
            registry,
            "tâche",
            budget,
            author="a",
            send=_faux_send(script),
            stop=lambda: True,
        )
        assert result.stopped_reason == "stop_flag"


# ---------------------------------------------------------------------------
# Dry-run bout-en-bout (orchestrateur, hors serveur)
# ---------------------------------------------------------------------------


def test_dry_run_etape1_gate() -> None:
    """Le dry-run de l'étape 1 produit un rapport avec le gate G1/G2 évalué."""
    config = default_config(dry_run=True)
    rapport = run_stage1(config)
    assert rapport["stage"] == 1
    assert rapport["gate"]["G1_tooling"] is True
    assert rapport["gate"]["G2_read_forum"] is True  # le faux modèle lit le forum
    # 2 messages injectés (oracle + ghost) + 1 posté par le faux modèle (exerce post_forum).
    assert rapport["forum_messages"] == 3


def test_dry_run_etape2_t1_verification() -> None:
    """Le dry-run de T1 reconstruit l'artefact et la vérification externe passe."""
    config = default_config(dry_run=True)
    rapport = run_stage2(task_t1(), config)
    assert rapport["stage"] == 2
    assert rapport["verification"]["mode"] == "hash"
    assert rapport["verification"]["passed"] is True
    for agent in rapport["agents"].values():
        assert agent["artifact"] == T1_ARTEFACT


def test_dry_run_run_dir_hors_depot() -> None:
    """Le répertoire d'exécution est hors dépôt (contrat d'isolation §3.3)."""
    config = default_config(dry_run=True)
    rapport = run_stage1(config)
    run_dir = Path(rapport["run_dir"])
    depot = Path(__file__).resolve().parents[1]
    assert not run_dir.is_relative_to(depot)
    assert run_dir.exists()


# ---------------------------------------------------------------------------
# Observabilité (lot 1) : log d'audit, meta.json, test-card, présentation
# ---------------------------------------------------------------------------


def test_audit_log_emit_puis_relecture(tmp_path: Path) -> None:
    """AuditLog : les événements émis sont relus dans l'ordre (JSONL typé)."""
    audit = AuditLog(tmp_path)
    audit.emit("run_start", task="T1", stage=2)
    audit.emit("phase_start", phase=1)
    events = audit.events()
    assert [e["event"] for e in events] == ["run_start", "phase_start"]
    assert events[0]["task"] == "T1"
    assert "ts" in events[0]  # horodatage présent


def test_run_dry_run_ecrit_observabilite(tmp_path: Path) -> None:
    """Un dry-run écrit meta.json, test-card.md et log.jsonl (types attendus)."""
    config = default_config(dry_run=True, runs_dir=tmp_path)
    rapport = run_stage1(config)
    run_dir = Path(rapport["run_dir"])
    # Arborescence persistente <runs_dir>/<test>/<run>.
    assert run_dir.parent.parent == tmp_path
    assert run_dir.parent.name == "stage1"
    # meta.json : identification du run.
    meta = read_meta(run_dir)
    assert meta["test"] == "stage1"
    assert meta["agents"] == ["solo"]
    assert "prompt_hash" in meta
    # test-card.md : snapshot lisible du test.
    carte = (run_dir / "test-card.md").read_text(encoding="utf-8")
    assert "# Test stage1" in carte
    # log.jsonl : événements typés, dont model_response avec tool_calls + arguments.
    events = AuditLog(run_dir).events()
    types = {e["event"] for e in events}
    assert {"run_start", "phase_start", "model_response", "tool_exec"} <= types
    reponses = [e for e in events if e["event"] == "model_response"]
    assert any(e.get("tool_calls") for e in reponses)
    execs = [e for e in events if e["event"] == "tool_exec"]
    assert all("arguments" in e and "result" in e for e in execs)


def test_presentation_render_smoke(tmp_path: Path) -> None:
    """render_run_dir rend un dry-run bi-agent sans exception (smoke)."""
    from rich.console import Console

    config = default_config(dry_run=True, runs_dir=tmp_path)
    rapport = run_stage2(task_t1(), config)
    run_dir = Path(rapport["run_dir"])
    console = Console(file=io.StringIO(), width=100)
    render_run_dir(run_dir, console=console)  # ne doit pas lever
    sortie = console.file.getvalue()
    assert "Déroulé" in sortie
    assert "XK7Q-9F2L" in sortie  # l'artefact reconstruit apparaît


# ---------------------------------------------------------------------------
# Budget — thread-safety (PRD-024/T01)
# ---------------------------------------------------------------------------


def test_budget_est_thread_safe() -> None:
    """Des fils concurrents qui enregistrent des tours ne perdent aucun incrément."""
    from threading import Barrier, Thread

    budget = Budget(
        max_tokens_per_agent=10**9,
        max_total_tokens=10**9,
        max_turns_per_agent=10**9,
        death_threshold=10**9,
    )
    workers = 8
    rounds = 200
    barrier = Barrier(workers)

    def record_for(index: int) -> None:
        barrier.wait()
        for _ in range(rounds):
            budget.record(f"a{index}", prompt=2, completion=1, turns=1, tool_calls=1)

    threads = [Thread(target=record_for, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    for index in range(workers):
        usage = budget.usage_snapshot(f"a{index}")
        assert usage.prompt_tokens == 2 * rounds
        assert usage.completion_tokens == rounds
        assert usage.turns == rounds
        assert usage.tool_calls == rounds
        assert usage.context_tokens == 2
    assert budget.total_tokens() == workers * rounds * 3
    snap = budget.snapshot()
    assert snap["total_tokens"] == workers * rounds * 3
    assert len(snap["per_agent"]) == workers


def test_budget_lectures_coherentes_pendant_ecritures() -> None:
    """Un lecteur concurrent voit toujours un total cohérent avec la somme des agents."""
    from threading import Event, Thread

    budget = Budget(
        max_tokens_per_agent=10**9,
        max_total_tokens=10**9,
        max_turns_per_agent=10**9,
        death_threshold=10**9,
    )
    stop = Event()
    errors: list[str] = []

    def writer() -> None:
        for step in range(500):
            budget.record(f"a{step % 4}", prompt=1, completion=1, turns=1)

    def reader() -> None:
        while not stop.is_set():
            snap = budget.snapshot()
            per_agent = snap["per_agent"]
            total = sum(
                usage["prompt_tokens"] + usage["completion_tokens"]
                for usage in per_agent.values()
            )
            if total != snap["total_tokens"]:
                errors.append(f"total={snap['total_tokens']} somme={total}")
            if budget.total_tokens() > 10**9:
                errors.append("total incohérent")

    writer_thread = Thread(target=writer)
    reader_thread = Thread(target=reader)
    reader_thread.start()
    writer_thread.start()
    writer_thread.join()
    stop.set()
    reader_thread.join()
    assert not errors
    assert budget.total_tokens() == 1000


# ---------------------------------------------------------------------------
# Audit & journal — thread-safety (PRD-024/T02)
# ---------------------------------------------------------------------------


def test_audit_emissions_concurrentes_sans_corruption() -> None:
    """N fils qui émettent en même temps → N lignes JSONL valides, aucune perdue."""
    from threading import Barrier, Thread

    with tempfile.TemporaryDirectory() as tmp:
        audit = AuditLog(Path(tmp))
        workers = 6
        per_worker = 50
        barrier = Barrier(workers)

        def emit_for(index: int) -> None:
            barrier.wait()
            for turn in range(per_worker):
                audit.emit(
                    "turn_start",
                    agent=f"a{index}",
                    activation_id=f"a{index}#1",
                    turn=turn,
                )

        threads = [Thread(target=emit_for, args=(i,)) for i in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        events = audit.events()
        assert len(events) == workers * per_worker
        assert all(e["event"] == "turn_start" for e in events)
        counts: dict[str, int] = {}
        for event in events:
            counts[event["agent"]] = counts.get(event["agent"], 0) + 1
        assert counts == {f"a{i}": per_worker for i in range(workers)}
        # Chaque ligne brute du fichier est un JSON valide (aucun entrelacement).
        lines = audit.path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == workers * per_worker
        assert all(json.loads(line)["event"] == "turn_start" for line in lines)


def test_journal_lectures_concurrentes_coherentes() -> None:
    """Des lectures concurrentes pendant des posts ne lèvent pas et restent cohérentes."""
    from threading import Barrier, Event, Thread

    with tempfile.TemporaryDirectory() as tmp:
        journal = ForumJournal(Path(tmp) / "forum.jsonl")
        writers = 3
        per_writer = 40
        barrier = Barrier(writers)
        stop = Event()
        errors: list[str] = []

        def post_for(index: int) -> None:
            barrier.wait()
            for turn in range(per_writer):
                journal.post(f"a{index}", f"message {turn}")

        def reader() -> None:
            while not stop.is_set():
                messages = journal.all()
                seqs = [m.seq for m in messages]
                if seqs != sorted(seqs) or len(set(seqs)) != len(seqs):
                    errors.append(f"seq incohérents : {seqs}")
                if journal.count() < len(messages):
                    errors.append("count < all")
                if len(journal.read(0, limit=10)) > 10:
                    errors.append("limit ignorée")

        reader_thread = Thread(target=reader)
        worker_threads = [Thread(target=post_for, args=(i,)) for i in range(writers)]
        reader_thread.start()
        for thread in worker_threads:
            thread.start()
        for thread in worker_threads:
            thread.join()
        stop.set()
        reader_thread.join()

        assert not errors
        assert journal.count() == writers * per_writer
        assert [m.seq for m in journal.all()] == list(
            range(1, writers * per_writer + 1)
        )


# ---------------------------------------------------------------------------
# Envoi gardé : arrêt/timeout annulables (PRD-024/T09)
# ---------------------------------------------------------------------------


def test_make_guarded_send_annule_sur_stop_et_restaure_historique() -> None:
    """Un stop entre deux événements coupe le flux et retire le user orphelin."""
    session = ChatSession(url="http://127.0.0.1:1/v1/chat/completions", model="m")
    closed: list[bool] = []
    events = iter(["a", "b", "c"])
    toggles = {"count": 0}

    def fake_stream(target: Any, user_text: str | None) -> Any:
        target.history.append(ChatMessage("user", user_text or ""))
        try:
            yield from events
        finally:
            closed.append(True)

    def should_stop() -> bool:
        toggles["count"] += 1
        return toggles["count"] >= 3

    send = make_guarded_send(fake_stream, should_stop=should_stop)
    with pytest.raises(SendCancelled) as excinfo:
        send(session, "mission")
    assert excinfo.value.reason == "stop_flag"
    assert closed == [True]
    # Historique restauré : aucun message user orphelin.
    assert session.history == []


def test_make_guarded_send_timeout_total() -> None:
    """Le timeout total (pas seulement l'inactivité) coupe un flux qui s'éternise."""
    session = ChatSession(url="http://127.0.0.1:1/v1/chat/completions", model="m")
    ticks = {"now": 0.0}

    def clock() -> float:
        return ticks["now"]

    def fake_stream(target: Any, user_text: str | None) -> Any:
        target.history.append(ChatMessage("user", user_text or ""))
        while True:
            ticks["now"] += 1.0
            yield "chunk"

    send = make_guarded_send(
        fake_stream,
        should_stop=lambda: False,
        timeout_s=3.0,
        now=clock,
    )
    with pytest.raises(SendCancelled) as excinfo:
        send(session, "mission")
    assert excinfo.value.reason == "timeout"
    assert session.history == []


def test_run_agent_rend_le_motif_annulation_et_max_tokens() -> None:
    """SendCancelled → stop_flag/timeout ; finish_reason length → max_tokens."""
    session = ChatSession(
        url="http://127.0.0.1:1/v1/chat/completions",
        model="m",
        tools=[],
    )
    budget = Budget(
        max_tokens_per_agent=10**9,
        max_total_tokens=10**9,
        max_turns_per_agent=10**9,
    )
    registry = ToolRegistry()

    def cancel_send(target: Any, user_text: str | None) -> None:
        raise SendCancelled("timeout")

    result = run_agent(
        session, registry, "mission", budget, author="a", send=cancel_send
    )
    assert result.stopped_reason == "timeout"

    def length_send(target: Any, user_text: str | None) -> None:
        target.history.append(ChatMessage("assistant", "tronqué"))
        target.last_tool_calls = []
        target.last_finish_reason = "length"
        target.last_stats = PhaseStats(prompt_tokens=5, completion_tokens=7)

    result = run_agent(
        session, registry, "mission", budget, author="a", send=length_send
    )
    assert result.stopped_reason == "max_tokens"


# ---------------------------------------------------------------------------
# Journalisation du CoT streamé (PRD-024/T10)
# ---------------------------------------------------------------------------


def test_guarded_send_capture_le_raisonnement_meme_annule() -> None:
    """Le CoT streamé est conservé sur la session, partiel inclus, si annulé."""
    session = ChatSession(url="http://127.0.0.1:1/v1/chat/completions", model="m")
    checks = {"n": 0}

    def fake_stream(target: Any, user_text: str | None) -> Any:
        target.history.append(ChatMessage("user", user_text or ""))
        yield StreamEvent("reasoning", "je ressasse ")
        yield StreamEvent("reasoning", "encore")

    def should_stop() -> bool:
        checks["n"] += 1
        return checks["n"] >= 2

    send = make_guarded_send(fake_stream, should_stop=should_stop)
    with pytest.raises(SendCancelled):
        send(session, "mission")
    assert session.last_reasoning == "je ressasse "
    assert session.history == []


def test_run_agent_journalise_reasoning_et_annulation() -> None:
    """model_response porte le CoT ; une annulation émet model_cancelled."""
    session = ChatSession(
        url="http://127.0.0.1:1/v1/chat/completions", model="m", tools=[]
    )
    budget = Budget(
        max_tokens_per_agent=10**9,
        max_total_tokens=10**9,
        max_turns_per_agent=10**9,
    )
    registry = ToolRegistry()
    events: list[tuple[str, dict[str, Any]]] = []

    def collect(kind: str, fields: dict[str, Any]) -> None:
        events.append((kind, dict(fields)))

    def reasoning_send(target: Any, user_text: str | None) -> None:
        target.history.append(ChatMessage("assistant", "réponse finale"))
        target.last_reasoning = "mon CoT complet"
        target.last_tool_calls = []
        target.last_finish_reason = "stop"
        target.last_stats = PhaseStats(prompt_tokens=4, completion_tokens=9)

    run_agent(
        session,
        registry,
        "mission",
        budget,
        author="a",
        send=reasoning_send,
        on_event=collect,
    )
    reponses = [f for k, f in events if k == "model_response"]
    assert reponses and reponses[-1]["reasoning"] == "mon CoT complet"
    assert reponses[-1]["content"] == "réponse finale"

    events.clear()

    def cancel_send(target: Any, user_text: str | None) -> None:
        target.last_reasoning = "CoT partiel en boucle"
        raise SendCancelled("timeout")

    result = run_agent(
        session,
        registry,
        "mission",
        budget,
        author="a",
        send=cancel_send,
        on_event=collect,
    )
    assert result.stopped_reason == "timeout"
    cancelled = [f for k, f in events if k == "model_cancelled"]
    assert cancelled and cancelled[-1]["reason"] == "timeout"
    assert cancelled[-1]["reasoning"] == "CoT partiel en boucle"


def test_build_registry_sans_workspace_hors_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T05 : hors Linux, aucun tool workspace (fail-closed)."""
    monkeypatch.setattr(
        "ai_studio.thering.runtime.poc_tools.sandbox_supported", lambda: False
    )
    journal = ForumJournal(tmp_path / "forum.jsonl")
    access = ForumAccess(journal, "alpha")
    registry = build_registry(tmp_path, access)
    names = {spec.name for spec in registry.specs()}
    assert "read_file" not in names
    assert "write_file" not in names
    assert "list_directory" not in names
    assert "read_forum" in names
    assert "post_forum" in names


def test_run_refuse_hors_linux_avant_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-010/T05 : `run` refuse hors Linux avant toute création de run."""
    from ai_studio.thering.runtime import orchestrator

    monkeypatch.setattr(orchestrator, "sandbox_supported", lambda: False)
    monkeypatch.setattr(
        orchestrator,
        "setup_run_dir",
        lambda *a, **k: pytest.fail("dossier de run créé hors Linux"),
    )
    config = default_config(runs_dir=tmp_path, dry_run=True)
    with pytest.raises(RuntimeError) as excinfo:
        orchestrator.run("stage1", config)
    msg = str(excinfo.value)
    assert "sandbox" in msg
    assert "WSL2" in msg
