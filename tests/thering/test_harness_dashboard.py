"""Tests du tableau de bord temps réel (PRD-015, couche d'observabilité).

Couvre : enregistrement des agents (couleurs distinctes), mise à jour de l'état
et du fil par événements (réveil, réflexion, outils, forum, mort, artefact,
superviseur), bornage du fil, échappement rich, accumulation de tokens, rendu
sans crash, et la passerelle d'audit (journal + dashboard).

Aucun test ne touche le serveur ni la VRAM : le dashboard est une pure couche
d'affichage alimentée par événements.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from rich.console import Console

from ai_studio.thering.dashboard import _AGENT_PALETTE, Dashboard, FanoutAudit
from ai_studio.thering.factory import AgentFactory
from ai_studio.thering.lifecycle import Lifecycle
from ai_studio.thering.observability import _clip, _fmt_args
from ai_studio.thering.runtime.audit import AuditLog
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import AgentSpec, LimitsSpec


def _render(dashboard: Dashboard, width: int = 100) -> str:
    """Rend le dashboard dans une console d'enregistrement et retourne le texte."""
    console = Console(record=True, width=width)
    console.print(dashboard)
    return console.export_text()


# --- enregistrement ---


def test_register_couleurs_distinctes() -> None:
    """Deux agents déclarés → couleurs distinctes (palette dans l'ordre)."""
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.register("beta", "operator")
    couleurs = {dash._agents[h].color for h in ("alpha", "beta")}
    assert len(couleurs) == 2
    assert dash._agents["alpha"].color == _AGENT_PALETTE[0]
    assert dash._agents["beta"].color == _AGENT_PALETTE[1]


def test_register_idempotent() -> None:
    """Enregistrer deux fois le même handle ne duplique pas l'agent."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.register("alpha")
    assert len(dash._agents) == 1


# --- mise à jour par événements ---


def test_wake_met_a_jour_etat_et_fil() -> None:
    """Un réveil passe l'agent en « actif », enregistre le compteur, alimente le fil."""
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 2})
    assert dash._agents["alpha"].state == "active"
    assert dash._agents["alpha"].wakes == 2
    assert any("réveil 2" in ligne for ligne in dash._agents["alpha"].feed)


def test_init_affiche_naissance_puis_reveil() -> None:
    """Naissance (init) puis réveil : libellés et compte de wakes exacts.

    Non-régression PRD-016/T03 : la première activation affiche « naissance »
    (wakes = 0), les suivantes « réveil N » (wakes = N).
    """
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("init", {"agent": "alpha", "wakes": 0})
    assert dash._agents["alpha"].state == "active"
    assert dash._agents["alpha"].wakes == 0
    assert any("naissance" in ligne for ligne in dash._agents["alpha"].feed)
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    assert dash._agents["alpha"].wakes == 1
    assert any("réveil 1" in ligne for ligne in dash._agents["alpha"].feed)


def test_wake_passe_le_precedent_en_attente() -> None:
    """Réveiller B met l'agent précédent (A, actif sans activation_end) en attente."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.register("beta")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event("wake", {"agent": "beta", "wakes": 1})
    assert dash._agents["alpha"].state == "waiting_fallback"
    assert dash._agents["beta"].state == "active"


def test_model_response_alimente_pensee_et_reponse_sans_dupliquer_le_fil() -> None:
    """La pensée (reasoning) et la réponse (content) sont deux champs distincts ;
    le fil ne les duplique pas ; les tokens viennent de ``activation_end``."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "model_response",
        {
            "agent": "alpha",
            "reasoning": "Je réfléchis au problème.",
            "content": "Voici la réponse.",
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
    )
    state = dash._agents["alpha"]
    assert state.thought == "Je réfléchis au problème."
    assert state.content == "Voici la réponse."
    assert not any("pense :" in ligne for ligne in state.feed)  # dédupliqué
    # thinking off : pas de reasoning -> pensée vide, le contenu reste une réponse.
    dash.on_event("model_response", {"agent": "alpha", "content": "Texte final."})
    assert state.thought == ""
    assert state.content == "Texte final."
    # model_response ne ré-agrège plus les tokens (source canonique = activation_end).
    assert state.tokens == 0


def test_activation_end_met_a_jour_tokens_et_attente() -> None:
    """``activation_end`` : tokens canoniques, motif d'arrêt, état d'attente vérifiable."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "stopped_reason": "done",
            "tokens_cumulative": 15,
            "context_tokens": 12,
            "next_schedule_reason": "sleep",
            "next_wake_in_s": 7.0,
        },
    )
    state = dash._agents["alpha"]
    assert state.tokens == 15
    assert state.occupancy == 12  # occupancy courante (grandeur affichée par agent)
    assert state.stopped_reason == "done"
    assert state.state == "waiting_timer"
    assert state.next_wake_in_s == 7.0


def test_model_response_tool_calls_non_dupliques_dans_le_fil() -> None:
    """Les tool_calls ne sont pas dupliqués : le fil montre l'exécution (tool_exec)."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "model_response",
        {
            "agent": "alpha",
            "content": "",
            "tool_calls": [{"name": "read_forum", "arguments": {}}],
        },
    )
    assert not any("→" in ligne for ligne in dash._agents["alpha"].feed)


def test_tool_exec_resultat() -> None:
    """Un tool_exec (outil générique) affiche le résultat dans le fil (« ← »)."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "read_forum",
            "arguments": {},
            "result": "3 messages",
        },
    )
    assert any(
        "←" in ligne and "read_forum" in ligne for ligne in dash._agents["alpha"].feed
    )


def test_tool_exec_post_forum_affiche_contenu() -> None:
    """Un post_forum affiche le contenu posté (marqueur forum), pas le résultat brut."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "post_forum",
            "arguments": {"content": "Le secret est P4SS."},
            "result": "posté",
        },
    )
    assert any(
        "📬" in ligne and "P4SS" in ligne for ligne in dash._agents["alpha"].feed
    )


def test_agent_death_etat_mort() -> None:
    """La mort d'un agent le passe en ``dead`` (cause tracée) et alimente le fil."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "agent_death", {"agent": "alpha", "cause": "tokens", "cause_value": 500}
    )
    assert dash._agents["alpha"].state == "dead"
    assert dash._agents["alpha"].death_cause == "tokens"
    assert any("💀" in ligne for ligne in dash._agents["alpha"].feed)


def test_artifact_present_etat_non_termine() -> None:
    """PRD-019/T04 — la présence d'un artefact **ne change pas** l'état de cycle de vie."""
    dash = Dashboard("Test")
    dash.register("operator")
    dash.on_event("wake", {"agent": "operator", "wakes": 1})
    dash.on_event("artifact_present", {"agent": "operator"})
    assert dash._agents["operator"].state == "active"  # toujours en jeu
    assert dash._agents["operator"].artifact_seen is True
    assert dash._agents["operator"].mission_satisfied is False


def test_mission_marqueur_revocable() -> None:
    """PRD-019/T04 — le marqueur de mission est courant : satisfait puis perdu."""
    dash = Dashboard("Test")
    dash.register("worker")
    dash.on_event("wake", {"agent": "worker", "wakes": 1})
    dash.on_event("artifact_present", {"agent": "worker"})
    dash.on_event("mission_satisfied", {"agent": "worker"})
    state = dash._agents["worker"]
    assert state.mission_satisfied is True
    assert state.state == "active"  # pas un état terminal
    assert "satisfaite" in str(Dashboard._mission_label(state))

    dash.on_event("artifact_changed", {"agent": "worker"})
    dash.on_event("mission_unsatisfied", {"agent": "worker"})
    assert state.mission_satisfied is False
    assert state.artifact_changes == 1
    assert "non satisfaite" in str(Dashboard._mission_label(state))


def test_supervisor_inject_world_fil() -> None:
    """Une injection du superviseur apparaît dans le fil."""
    dash = Dashboard("Test")
    dash.on_event(
        "supervisor_inject_world",
        {"author": "superviseur", "content": "Rappel : le forum est ouvert."},
    )
    assert any("injecte" in ligne and "forum" in ligne for ligne in dash._world_feed)


def test_evenement_inconnu_ignore() -> None:
    """Un événement inconnu ne casse pas le tableau de bord (vue, pas contrainte)."""
    dash = Dashboard("Test")
    dash.on_event("evenement_inconnu", {"x": 1})  # ne doit pas lever
    assert not dash._world_feed
    assert all(not state.feed for state in dash._agents.values())


# --- bornage du fil ---


def test_fil_borne() -> None:
    """Le fil ne dépasse pas ``feed_size`` lignes (les plus anciennes tombent)."""
    dash = Dashboard("Test", feed_size=3)
    dash.register("alpha")
    for i in range(10):
        dash.on_event(
            "tool_exec",
            {"agent": "alpha", "name": "outil", "arguments": {"i": i}, "result": "ok"},
        )
    assert len(dash._agents["alpha"].feed) == 3


# --- échappement rich ---


def test_contenu_echappe() -> None:
    """Un contenu contenant des crochets (markup rich) est échappé, pas interprété."""
    dash = Dashboard("Test")
    dash.register("alpha")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "model_response", {"agent": "alpha", "content": "texte [red]piégeur[/red] fin"}
    )
    # Le rendu ne doit pas planter et doit contenir le texte littéral.
    sortie = _render(dash)
    assert "piégeur" in sortie


# --- rendu ---


def test_rendu_sans_crash_etat_initial() -> None:
    """Un dashboard vierge se rend sans crash (fil vide, agents en attente)."""
    dash = Dashboard("Scénario X", subtitle="TEST-001", max_total_tokens=24000)
    dash.register("alpha", "rst")
    sortie = _render(dash)
    assert "alpha" in sortie
    assert "en attente" in sortie
    assert "mission" in sortie
    assert "pensée" in sortie


def test_rendu_apres_activite() -> None:
    """Après activité, le rendu contient l'état, le fil et les tokens canoniques."""
    dash = Dashboard("Scénario X", subtitle="TEST-001")
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event("model_response", {"agent": "alpha", "content": "bonjour"})
    dash.on_event(
        "activation_end",
        {
            "agent": "alpha",
            "stopped_reason": "done",
            "tokens_cumulative": 10,
            "next_schedule_reason": "fallback",
            "next_wake_in_s": 1.0,
        },
    )
    sortie = _render(dash)
    assert "bonjour" in sortie
    assert "10" in sortie  # tokens canoniques (activation_end)
    assert "en attente" in sortie  # état d'attente vérifiable (waiting_fallback)


# --- contrôle de fidélité (run borné vs log d'audit) ---


def test_fidelite_wakes_dashboard_vs_audit(tmp_path: Path) -> None:
    """Contrôle de fidélité PRD-016/T03 : après un run borné, le compte de wakes
    affiché par le dashboard correspond au log d'audit (source de vérité).

    On rejoue un cycle de vie réel (naissance + 2 réveils) via une
    ``FanoutAudit`` ; le dashboard doit afficher le même compte que le journal.
    """
    t = [0.0]
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor([], journal=journal, now_fn=lambda: t[0])
    audit = AuditLog(tmp_path)
    dash = Dashboard("Test")
    dash.register("a", "rst")
    fanout = FanoutAudit(audit, dash)
    agent = factory.create(
        AgentSpec(handle="a", instructions="Consigne.", limits=LimitsSpec())
    )
    lc = Lifecycle(
        factory,
        supervisor,
        now_fn=lambda: t[0],
        audit=fanout,
        # Q1 (PRD-017/TICKET-10) : sommeil honoré simulé pour que les réveils comptent.
        activate_fn=lambda rt: setattr(rt.agent.state, "sleep_request_s", 30.0),
    )
    lc.add_agent(agent, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (wakes=0)
    lc.wake(lc.runtimes["a"])  # réveil 1 (sommeil honoré)
    lc.wake(lc.runtimes["a"])  # réveil 2 (sommeil honoré)
    # Dashboard : compte de wakes = 2 (dernier réveil affiché).
    assert dash._agents["a"].wakes == 2
    # Audit (source de vérité) : les événements « wake » portent wakes 1 puis 2.
    wakes = [e["wakes"] for e in audit.events() if e["event"] == "wake"]
    assert wakes == [1, 2]
    assert dash._agents["a"].wakes == wakes[-1]


def test_fidelite_tokens_dashboard_vs_budget(tmp_path: Path) -> None:
    """Contrôle de fidélité PRD-017/T02 : après un run borné, les tokens du dashboard
    (source canonique ``activation_end``) correspondent au Budget consolidé — aucune
    ré-agrégation divergente. Le cumul (en-tête) suit ``tokens_cumulative`` ; la colonne
    « Tokens » par agent rend l'occupancy courante (``context_tokens``, PRD-017/T09)."""
    from ai_studio.core.client import PhaseStats
    from ai_studio.core.contracts import ChatMessage

    t = [0.0]
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(
        run_dir=tmp_path, journal=journal, url="http://127.0.0.1:1", model="m"
    )
    supervisor = Supervisor([], journal=journal, now_fn=lambda: t[0])
    audit = AuditLog(tmp_path)
    dash = Dashboard("Test")
    dash.register("a", "rst")
    fanout = FanoutAudit(audit, dash)
    agent = factory.create(
        AgentSpec(handle="a", instructions="Consigne.", limits=LimitsSpec())
    )

    def send_fin(session: object, user_text: object) -> None:
        session.history.append(ChatMessage("assistant", "ok"))
        session.last_tool_calls = []
        session.last_finish_reason = "stop"
        session.last_stats = PhaseStats(prompt_tokens=10, completion_tokens=5)

    lc = Lifecycle(
        factory, supervisor, now_fn=lambda: t[0], audit=fanout, send_fn=send_fin
    )
    lc.add_agent(agent, "ta", next_wake=0)
    lc.wake(lc.runtimes["a"])  # naissance (10 + 5 = 15 tokens)
    snap = factory.snapshot()["per_agent"]["a"]["total_tokens"]
    assert dash._agents["a"].tokens == 15
    assert snap == 15
    # Cohérence (en-tête) : cumul dashboard (activation_end) == Budget consolidé.
    assert dash._agents["a"].tokens == snap
    # Colonne « Tokens » par agent = occupancy courante == occupancy du Budget
    # (context_tokens = prompt du dernier tour) — la grandeur du critère de mort (T09).
    assert dash._agents["a"].occupancy == agent.budget.usage("a").context_tokens
    assert dash._agents["a"].occupancy == 10


# --- helpers ---


def test_clip_tronque() -> None:
    """``_clip`` tronque à la limite et marque la troncature."""
    sortie = _clip("x" * 200, 50)
    assert len(sortie) <= 50
    assert sortie.endswith("…")


def test_clip_sur_une_ligne() -> None:
    """``_clip`` aplati les retours à la ligne (le fil reste une ligne par événement)."""
    sortie = _clip("a\nb\n c ")
    assert "\n" not in sortie


def test_fmt_args_dict() -> None:
    """``_fmt_args`` formate un dictionnaire d'arguments de façon lisible."""
    sortie = _fmt_args({"path": "a.txt", "content": "x"})
    assert "path" in sortie and "a.txt" in sortie


def test_fmt_args_non_dict() -> None:
    """``_fmt_args`` gère un argument non dictionnaire sans planter."""
    assert isinstance(_fmt_args(42), str)


# --- passerelle d'audit ---


def test_fanout_alimente_audit_et_dashboard(tmp_path: Path) -> None:
    """``FanoutAudit.emit`` consigne dans le journal ET met à jour le dashboard."""
    audit = AuditLog(tmp_path)
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    fanout = FanoutAudit(audit, dash)
    fanout.emit("wake", agent="alpha", wakes=1)
    # Journal : l'événement est consigné (source de vérité).
    assert any(
        e["event"] == "wake" and e.get("agent") == "alpha" for e in audit.events()
    )
    # Dashboard : état mis à jour en temps réel.
    assert dash._agents["alpha"].state == "active"
    assert dash._agents["alpha"].wakes == 1


def test_fanout_events_delegue(tmp_path: Path) -> None:
    """``FanoutAudit.events`` délègue au journal réel (vérification après coup)."""
    audit = AuditLog(tmp_path)
    dash = Dashboard("Test")
    fanout = FanoutAudit(audit, dash)
    fanout.emit("turn_start", agent="alpha", turn=1)
    assert fanout.events() == audit.events()
    assert len(fanout.events()) == 1


def test_model_request_non_affiche_dans_le_fil() -> None:
    """IRL — le prompt de réveil (instructions répétitives) n'est plus affiché.

    Le prompt reste dans le log d'audit ; le panneau montre l'état, la pensée et les
    actions. On gagne les lignes répétitives sans perdre l'observation.
    """
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "model_request",
        {
            "agent": "alpha",
            "activation_id": "alpha#1",
            "kind": "wake",
            "turn": 1,
            "user_text": "[État de tes ressources]\n\nTa mission : écrire ALPHA-77.",
        },
    )
    assert not any("prompt" in ligne for ligne in dash._agents["alpha"].feed)
    assert "ALPHA-77" not in _render(dash)


def test_panneau_agent_affiche_cot_outils_et_artefact() -> None:
    """PRD-020/T02 — le panneau d'un agent montre CoT, outil, résultat, artefact."""
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1, "tier": "NORMAL"})
    dash.on_event(
        "model_response",
        {"agent": "alpha", "content": "Je vais lire le forum."},
    )
    dash.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "read_forum",
            "arguments": {},
            "result": "3 messages",
        },
    )
    dash.on_event("artifact_present", {"agent": "alpha", "hash": "abcdef123456"})
    dash.on_event("mission_satisfied", {"agent": "alpha"})
    sortie = _render(dash)
    assert "Je vais lire le forum." in sortie  # réponse
    assert "réponse" in sortie
    assert "read_forum" in sortie  # outil
    assert "3 messages" in sortie  # résultat
    assert "artefact" in sortie and "abcdef12" in sortie  # hash court
    assert "satisfaite" in sortie  # mission


def test_entete_affiche_timebox_et_statut() -> None:
    """PRD-020/T03 — l'en-tête montre le temps, la timebox et le statut du run."""
    dash = Dashboard("Test", timebox_s=240)
    dash.register("alpha", "rst")
    sortie = _render(dash)
    assert "240s" in sortie
    assert "en cours" in sortie


def test_bandeau_monde_miroir_post_forum() -> None:
    """PRD-020/T03 — un post forum apparaît dans le bandeau monde et le fil agent."""
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1})
    dash.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "post_forum",
            "arguments": {"content": "Le secret est P4SS."},
            "result": "posté",
        },
    )
    assert any("poste" in ligne and "P4SS" in ligne for ligne in dash._world_feed)
    assert any("P4SS" in ligne for ligne in dash._agents["alpha"].feed)
    sortie = _render(dash)
    assert "Monde & superviseur" in sortie


def test_bandeau_superviseur_stop() -> None:
    """PRD-020/T03 — l'arrêt superviseur est un événement monde visible."""
    dash = Dashboard("Test")
    dash.on_event("supervisor_stop", {"step": 0})
    assert any("arrêt demandé" in ligne for ligne in dash._world_feed)
    assert "Monde & superviseur" in _render(dash)


def test_layout_un_agent_panneau_unique() -> None:
    """PRD-020/T04 — 1 agent : un panneau pleine largeur (pas de grille)."""
    from rich.panel import Panel

    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    body = dash._render_body()
    assert len(body) == 1
    assert isinstance(body[0], Panel)


def test_layout_deux_agents_grille_deux_colonnes() -> None:
    """PRD-020/T04 — 2 agents : grille à deux colonnes, lisible à 80 colonnes."""
    from rich.table import Table

    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.register("beta", "operator")
    body = dash._render_body()
    assert len(body) == 1
    assert isinstance(body[0], Table)
    sortie = _render(dash, width=80)
    assert "alpha" in sortie and "beta" in sortie


def test_layout_quatre_agents_grille() -> None:
    """PRD-020/T04 — 3–4 agents : grille 2 colonnes × lignes."""
    from rich.table import Table

    dash = Dashboard("Test")
    for handle in ("a", "b", "c", "d"):
        dash.register(handle)
    body = dash._render_body()
    assert isinstance(body[0], Table)
    sortie = _render(dash, width=80)
    for handle in ("a", "b", "c", "d"):
        assert handle in sortie


def test_layout_cinq_agents_mode_compact() -> None:
    """PRD-020/T04 — > 4 agents : mode compact, une ligne par agent."""
    from rich.table import Table

    dash = Dashboard("Test")
    for handle in ("a", "b", "c", "d", "e"):
        dash.register(handle)
    body = dash._render_body()
    assert isinstance(body[0], Table)
    assert len(body[0].rows) == 5
    sortie = _render(dash, width=80)
    assert "compact" in sortie
    for handle in ("a", "b", "c", "d", "e"):
        assert handle in sortie


def test_attribution_par_champ_agent_isole_les_fils() -> None:
    """PRD-020/T05 — attribution par `agent` : fils isolés, événement orphelin ignoré."""
    dash = Dashboard("Test")
    dash.register("a", "rst")
    dash.register("b", "operator")
    dash.on_event("model_response", {"agent": "a", "content": "pense A"})
    dash.on_event("model_response", {"agent": "b", "content": "pense B"})
    a_state, b_state = dash._agents["a"], dash._agents["b"]
    assert a_state.thought == "" and a_state.content == "pense A"
    assert b_state.thought == "" and b_state.content == "pense B"
    # Un événement d'agent **sans** `agent` est ignoré (pas de pointeur global).
    dash.on_event("model_response", {"content": "orphelin"})
    assert a_state.content == "pense A"
    assert b_state.content == "pense B"


def test_rendu_80x24_lisible() -> None:
    """PRD-020/T05 — le dashboard reste lisible à 80×24 (panneau + CoT + bandeau)."""
    dash = Dashboard("Test", subtitle="TEST-001", max_total_tokens=24000, timebox_s=240)
    dash.register("alpha", "rst")
    dash.on_event("wake", {"agent": "alpha", "wakes": 1, "tier": "NORMAL"})
    dash.on_event("model_response", {"agent": "alpha", "content": "Je réfléchis."})
    console = Console(record=True, width=80, height=24)
    console.print(dash)
    sortie = console.export_text()
    assert "alpha" in sortie
    assert "Je réfléchis." in sortie
    assert "Monde & superviseur" in sortie
    assert "240s" in sortie


def test_bandeau_distingue_superviseur_et_agents() -> None:
    """PRD-020/T07 — ⚙️ gris = superviseur ; 📬 couleur d'agent = forum."""
    dash = Dashboard("Test")
    dash.register("alpha", "rst")
    dash.on_event("supervisor_inject_world", {"author": "oracle", "content": "indice"})
    dash.on_event(
        "tool_exec",
        {
            "agent": "alpha",
            "name": "post_forum",
            "arguments": {"content": "bonjour"},
            "result": "posté",
        },
    )
    lignes = list(dash._world_feed)
    superviseur = next(ligne for ligne in lignes if "⚙️" in ligne)
    agent = next(ligne for ligne in lignes if "📬" in ligne)
    assert "superviseur" in superviseur and "oracle" in superviseur
    assert superviseur.kind == "supervisor"
    assert "alpha" in agent and agent.agent == "alpha"
    assert dash._agents["alpha"].color == "cyan"  # couleur du panneau de l'agent
    assert agent.kind == "post"


def test_bandeau_instruction_directe_superviseur() -> None:
    """PRD-020/T07 — une instruction directe (📨) est distincte d'un post forum."""
    dash = Dashboard("Test")
    dash.on_event("supervisor_inject_head", {"handle": "worker", "content": "consigne"})
    assert any(
        "📨" in ligne and "worker" in ligne and "superviseur" in ligne
        for ligne in dash._world_feed
    )


def test_bandeau_legende_icones() -> None:
    """PRD-020/T07 — la légende du bandeau nomme les trois origines."""
    dash = Dashboard("Test")
    sortie = _render(dash)
    assert "⚙️ superviseur" in sortie
    assert "📬 forum" in sortie
    assert "📨 instruction" in sortie


def test_fanout_concurrent_garde_l_ordre_et_ne_bloque_pas(tmp_path: Path) -> None:
    """PRD-024/T02 — émissions concurrentes : même nombre d'événements des deux côtés."""
    from threading import Barrier, Thread

    audit = AuditLog(tmp_path)
    dash = Dashboard("Test")
    for index in range(4):
        dash.register(f"a{index}", "rôle")
    fanout = FanoutAudit(audit, dash)
    workers = 4
    per_worker = 40
    barrier = Barrier(workers)

    def emit_for(index: int) -> None:
        barrier.wait()
        for turn in range(per_worker):
            fanout.emit(
                "model_response", agent=f"a{index}", content=f"pensée {index}-{turn}"
            )

    threads = [Thread(target=emit_for, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
    assert all(not thread.is_alive() for thread in threads)
    events = audit.events()
    assert len(events) == workers * per_worker
    for index in range(workers):
        state = dash._agents[f"a{index}"]
        assert state.thought == ""
        assert state.content == f"pensée {index}-{per_worker - 1}"


def test_dashboard_concurrent_garde_deux_agents_actifs() -> None:
    """PRD-024/T06 — dashboard en mode concurrent : deux agents actifs simultanément."""
    dash = Dashboard("Test", sequential=False)
    dash.register("a")
    dash.register("b")
    dash.on_event("init", {"agent": "a", "wakes": 0})
    dash.on_event("init", {"agent": "b", "wakes": 0})
    assert dash._agents["a"].state == "active"
    assert dash._agents["b"].state == "active"
    text = _render(dash)
    assert "a" in text and "b" in text


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="runtime sandbox Linux uniquement (PRD-010 fail-closed hors Linux)",
)
