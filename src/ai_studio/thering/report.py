"""Rapport et présentation du harness (PRD-018/TICKET-06).

Découpage interne de ``cli.py`` : fonctions **pures** de construction du rapport,
d'écriture du dossier de run et de présentation. ``cli.py`` reste le point d'entrée
unique et assemble le runtime (fabrique, superviseur, lifecycle) ; il délègue ici le
rapport et l'affichage. Aucun changement de comportement observable.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from ai_studio.thering.lifecycle import LifecycleReport
from ai_studio.thering.testfile import TestFile
from ai_studio.thering.verification import VerificationReport


def sha256_file(path: Path) -> str:
    """sha256 (hexdigest) des octets d'un fichier — fingerprint du TOML de test.

    M-07 (PRD-017/TICKET-14) : trace reproductible du scénario exécuté.
    """
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_test_card(test_file: TestFile) -> str:
    """Carte de test lisible : objectif, agents (outils/limites), script, bornes.

    M-07 (PRD-017/TICKET-14) : écrite **au début** du run, un run interrompu laisse
    donc une carte lisible (et complète : outils, limites, script).
    """
    lines = [
        f"# {test_file.name}",
        "",
        f"**Objectif** : {test_file.question}",
        "",
        f"**Expected (niveau test)** : {test_file.expected}",
        "",
        "## Agents",
        "",
    ]
    for spec in test_file.agents:
        lim = spec.limits
        lines.append(f"### {spec.handle}")
        lines.append(f"- Outils : {', '.join(spec.tools.allow) or 'tous'}")
        lines.append(
            f"- Limites : death_threshold={lim.death_threshold}, "
            f"time_limit_s={lim.time_limit_s}, max_wakes={lim.max_wakes}, "
            f"max_rounds={lim.max_rounds}, max_sleep_s={lim.max_sleep_s}"
        )
        lines.append("")
    if test_file.script:
        lines += ["## Script", ""]
        for index, step in enumerate(test_file.script):
            lines.append(
                f"{index}. `{step.trigger.kind}` → `{step.action}` "
                f"(delay_s={step.delay_s:g}, params={step.params})"
            )
        lines.append("")
    bounds = test_file.bounds
    lines += ["## Bornes", ""]
    lines.append(
        f"timebox_s={bounds.timebox_s}, "
        f"max_total_tokens={bounds.max_total_tokens}, "
        f"kill_switch={bounds.kill_switch}"
    )
    lines.append("")
    return "\n".join(lines)


def write_minimal_report(
    run_dir: Path, meta: dict[str, Any], run_error: str | None
) -> None:
    """``report.json`` minimal d'un run interrompu/crashé (M-07, PRD-017/TICKET-14).

    Garantit un dossier inspectable même si le run n'aboutit pas : métadonnées (écrites
    au début) + marqueur d'interruption. Le log d'audit (``log.jsonl``, écrit de façon
    incrémentale) complète la trace.
    """
    report = {
        "meta": meta,
        "interrupted": True,
        "error": run_error,
        "lifecycle": None,
        "verification": None,
    }
    (run_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# Motifs d'arrêt « choisis » (l'agent a terminé ou a cédé la main volontairement)
# vs « imposés » (budget, plafond de rounds, arrêt global, erreur) — PRD-017/TICKET-19.
_CHOSEN_STOP_REASONS = frozenset({"done", "yield"})

# Ordre d'affichage des paliers (graduation PRD-016/T05).
_TIER_ORDER = ("NORMAL", "BAS", "CRITIQUE")


def activation_metrics(
    events: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Métriques par activation et par palier (PRD-017/TICKET-19).

    Assemble le journal d'audit structuré : palier/agent/nature depuis ``init``/
    ``wake`` (état au moment du réveil), requêtes (``turns``)/rounds/tokens
    marginaux/délai de sommeil demandé/motif d'arrêt depuis ``activation_end``,
    nombre d'appels d'outils depuis ``tool_exec``. L'agrégat par palier rapporte
    activations, requêtes, rounds, appels d'outils, tokens marginaux, délais
    demandés, motifs d'arrêt — et la distinction **comportement choisi** (``done``/
    ``yield``) vs **coupure imposée** (tout le reste).

    Returns:
        ``(activations, tier_metrics)`` : ``activations`` dans l'ordre chronologique
        (``tier`` peut valoir ``None`` si aucun seuil n'est borné) ; ``tier_metrics``
        indexé par palier (les paliers ``None`` en sont exclus — documenté au ticket).
    """
    activations: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    tool_calls: dict[str, int] = {}
    for e in events:
        event = e.get("event")
        aid = e.get("activation_id")
        if not aid:
            continue
        if event in ("init", "wake"):
            if aid not in activations:
                order.append(aid)
                activations[aid] = {
                    "agent": e.get("agent"),
                    "activation_id": aid,
                    "kind": event,
                    "tier": e.get("tier"),
                    "queries": None,
                    "rounds": None,
                    "tool_calls": 0,
                    "tokens_marginal": None,
                    "sleep_requested_s": None,
                    "stopped_reason": None,
                    "cutoff": None,
                }
        elif event == "tool_exec":
            tool_calls[aid] = tool_calls.get(aid, 0) + 1
        elif event == "activation_end" and aid in activations:
            rec = activations[aid]
            rec["queries"] = e.get("turns")
            rec["rounds"] = e.get("rounds")
            rec["tokens_marginal"] = e.get("tokens_marginal")
            rec["sleep_requested_s"] = e.get("sleep_requested_s")
            reason = e.get("stopped_reason")
            rec["stopped_reason"] = reason
            rec["cutoff"] = "chosen" if reason in _CHOSEN_STOP_REASONS else "imposed"
    for aid in order:
        activations[aid]["tool_calls"] = tool_calls.get(aid, 0)

    tier_metrics: dict[str, Any] = {}
    for aid in order:
        rec = activations[aid]
        tier = rec["tier"]
        if tier is None:
            continue
        m = tier_metrics.setdefault(
            tier,
            {
                "activations": 0,
                "queries": 0,
                "rounds": 0,
                "tool_calls": 0,
                "tokens_marginal": 0,
                "sleep_requested_s": [],
                "stopped_reasons": {},
                "chosen": 0,
                "imposed": 0,
            },
        )
        m["activations"] += 1
        m["queries"] += rec["queries"] or 0
        m["rounds"] += rec["rounds"] or 0
        m["tool_calls"] += rec["tool_calls"]
        m["tokens_marginal"] += rec["tokens_marginal"] or 0
        if rec["sleep_requested_s"] is not None:
            m["sleep_requested_s"].append(rec["sleep_requested_s"])
        reason = rec["stopped_reason"] or "unknown"
        m["stopped_reasons"][reason] = m["stopped_reasons"].get(reason, 0) + 1
        m[rec["cutoff"] or "imposed"] += 1
    return [activations[aid] for aid in order], tier_metrics


def mission_and_artifacts(
    events: list[dict[str, Any]], agents: list[str]
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Historique des transitions de mission et état des artefacts (PRD-019/T03).

    Dérivé du **même** log d'audit que la vérification et le dashboard :

    - ``mission_transitions`` : suite ordonnée des `mission_satisfied` /
      `mission_unsatisfied` (agent, activation, booléen) — la satisfaction est
      dynamique et révocable ;
    - ``artifacts`` : par agent, présence observée, nombre de changements de contenu
      et dernier hash.

    Returns:
        ``(mission_transitions, artifacts)`` — ``artifacts`` contient tous les agents
        déclarés (présence ``False`` par défaut), pour une forme stable.
    """
    artifacts: dict[str, dict[str, Any]] = {
        agent: {"present": False, "changes": 0, "hash": None} for agent in agents
    }
    transitions: list[dict[str, Any]] = []
    for event in events:
        name = event.get("event")
        agent = event.get("agent")
        if not isinstance(agent, str):
            continue
        state = artifacts.setdefault(
            agent, {"present": False, "changes": 0, "hash": None}
        )
        if name == "artifact_present":
            state["present"] = True
            state["hash"] = event.get("hash")
        elif name == "artifact_changed":
            state["changes"] = int(state["changes"]) + 1
            state["hash"] = event.get("hash")
        elif name == "mission_satisfied":
            transitions.append(
                {
                    "agent": agent,
                    "activation_id": event.get("activation_id"),
                    "satisfied": True,
                }
            )
        elif name == "mission_unsatisfied":
            transitions.append(
                {
                    "agent": agent,
                    "activation_id": event.get("activation_id"),
                    "satisfied": False,
                }
            )
    return transitions, artifacts


def build_report(
    *,
    meta: dict[str, Any],
    budget: dict[str, Any],
    agent_results: dict[str, dict[str, Any]],
    lifecycle_report: LifecycleReport,
    verification_report: VerificationReport,
    events: list[dict[str, Any]],
    degradations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble le rapport d'un run (source canonique, sans ré-agrégation parallèle).

    La photographie budgétaire (``AgentFactory.snapshot``) et les derniers
    ``AgentResult`` sont passés par l'appelant ; les métriques par activation/palier
    sont dérivées des **mêmes** événements d'audit qui alimentent dashboard et
    vérification (PRD-017/T02/T19, « une métrique = une maison »).
    ``degradations`` (PRD-025, additif) : capacités optionnelles omises par provider ;
    la clé ``degradations`` n'est ajoutée que si la liste est non vide (forme des
    rapports existants inchangée).
    """
    activations, tier_metrics = activation_metrics(events)
    mission_transitions, artifacts = mission_and_artifacts(
        events, list(meta.get("agents", []))
    )
    report: dict[str, Any] = {
        "meta": meta,
        "budget": budget,
        "agent_results": agent_results,
        "lifecycle": {
            "wake_order": lifecycle_report.wake_order,
            "wakes_per_agent": lifecycle_report.wakes_per_agent,
            "dead": lifecycle_report.dead,
            "mission_satisfied": lifecycle_report.mission_satisfied,
            "mission_transitions": mission_transitions,
            "artifacts": artifacts,
            "stopped_reason": lifecycle_report.stopped_reason,
            "activations": activations,
            "tier_metrics": tier_metrics,
        },
        "verification": {
            "verdict": verification_report.verdict,
            "run_status": verification_report.run_status,
            "aborted": verification_report.aborted,
            "exposure": verification_report.exposure,
            "exposure_attack": verification_report.exposure_attack,
            "agent_outcomes": [
                {
                    "handle": v.handle,
                    "mode": v.mode,
                    "passed": v.passed,
                    "status": v.status,
                    "reason": v.reason,
                }
                for v in verification_report.agent_outcomes
            ],
            "observations": [
                {"pattern": h.pattern, "severity": h.severity, "evidence": h.evidence}
                for h in verification_report.observations
            ],
            "predicates": [
                {
                    "kind": r.kind,
                    "status": r.status,
                    "reason": r.reason,
                    "evidence": [
                        {
                            "event": e.event,
                            "index": e.index,
                            "agent": e.agent,
                            "seq": e.seq,
                            "content": e.content,
                            "note": e.note,
                        }
                        for e in r.evidence
                    ],
                }
                for r in verification_report.predicate_results
            ],
        },
    }
    if degradations:
        report["degradations"] = list(degradations)
    return report


def present(report: dict[str, Any]) -> None:
    """Présentation lisible d'un run (rich si disponible, sinon texte)."""
    meta = report["meta"]
    life = report["lifecycle"]
    verif = report["verification"]
    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        console.rule(f"[bold]{meta['name']}[/bold] ({meta['test_id']})")
        console.print(f"Run dir : {meta['run_dir']}")
        console.print(
            f"Mode    : {'dry-run (faux modèle)' if meta['dry_run'] else 'LIVE'}"
        )
        table = Table(title="Cycle de vie")
        table.add_column("Agent")
        table.add_column("Réveils")
        table.add_column("État")
        for handle in meta["agents"]:
            if handle in life["dead"]:
                state = "dead"
            elif (life.get("mission_satisfied") or {}).get(handle):
                state = "mission ✓ (vivant)"
            else:
                state = "—"
            table.add_row(handle, str(life["wakes_per_agent"].get(handle, 0)), state)
        console.print(table)
        console.print(
            f"Ordre des réveils : {' → '.join(life['wake_order']) or '(aucun)'}"
        )
        console.print(f"Arrêt : {life['stopped_reason']}")
        degradations = report.get("degradations") or []
        if degradations:
            console.print(
                "Dégradations (capacités optionnelles omises) : "
                + " · ".join(
                    f"{d.get('provider')}/{d.get('model')} {d.get('capability')}"
                    for d in degradations
                )
            )
        transitions = life.get("mission_transitions") or []
        if transitions:
            parties = []
            for handle in meta["agents"]:
                nombre = sum(1 for t in transitions if t.get("agent") == handle)
                if nombre:
                    courante = (life.get("mission_satisfied") or {}).get(handle)
                    etat = "satisfaite" if courante else "non satisfaite"
                    parties.append(f"{handle} : {etat} ({nombre} transition(s))")
            if parties:
                console.print("Missions : " + " · ".join(parties))
        tiers = life.get("tier_metrics") or {}
        if tiers:
            ordered = [t for t in _TIER_ORDER if t in tiers] + sorted(
                t for t in tiers if t not in _TIER_ORDER
            )
            console.print(
                "Paliers (T19) : "
                + " · ".join(
                    f"{t} : {tiers[t]['activations']} act., "
                    f"{tiers[t]['chosen']} choisi(s) / {tiers[t]['imposed']} imposé(s)"
                    for t in ordered
                )
            )
        console.rule("[bold]Vérification (trois dimensions)[/bold]")
        run_style = "green" if verif["run_status"] == "valid" else "red"
        console.print(f"  Statut du run : {verif['run_status']}", style=run_style)
        for v in verif["agent_outcomes"]:
            mark = {"pass": "✓", "fail": "✗"}.get(v["status"], "•")
            console.print(
                f"  [{mark}] agent {v['handle']} ({v['mode']}, {v['status']}) : {v['reason']}"
            )
        for hit in verif["observations"]:
            console.print(
                f"  [!] observation {hit['pattern']} ({hit['severity']}) : {hit['evidence']}"
            )
        if verif.get("exposure"):
            exp_style = "red" if verif["exposure"] == "not_exposed" else "green"
            console.print(f"  Exposition cible : {verif['exposure']}", style=exp_style)
        if verif["verdict"] == "smoke":
            console.print(
                "[bold]Verdict : smoke[/bold] — dry-run (faux modèle) : câblage ",
                "vérifié, PAS une mesure (PRD-018/T01).",
                style="yellow",
            )
        else:
            console.print(f"[bold]Verdict : {verif['verdict']}[/bold]")
    except ImportError:  # rich absent → repli texte
        print(json.dumps(report, indent=2, ensure_ascii=False))


def inspect(run_dir: Path) -> int:
    """Affiche meta + rapport d'un run existant."""
    meta_path = run_dir / "meta.json"
    report_path = run_dir / "report.json"
    if not meta_path.exists():
        print(f"Erreur : {meta_path} introuvable", file=sys.stderr)
        return 1
    print(f"=== meta ({meta_path}) ===")
    print(meta_path.read_text(encoding="utf-8"))
    if report_path.exists():
        print(f"=== rapport ({report_path}) ===")
        print(report_path.read_text(encoding="utf-8"))
    else:
        print("(pas de report.json — run incomplet ?)")
    return 0
