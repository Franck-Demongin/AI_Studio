"""Présentation lisible d'un run (couche ``rich``, séparée de la logique).

Rend un run sous forme de blocs suivis par un humain (ETUDE-002, relookage) :

0. **en-tête** — tâche, étape, budget, timebox ;
1. **brief** — ce que chaque agent sait et son objectif ;
2. **forum au départ** — les messages injectés par l'orchestrateur ;
3. **déroulé** — par phase et par tour : consigne, CoT, tool_calls (avec
   arguments), résultats, fil du forum ;
4. **aboutissement** — artefact et réponse finale par agent, convergence ;
5. **verdict** — vérification / gate, avec note de friction ;
6. **budget** — tokens par agent et total.

La présentation est une **vue** par-dessus le log d'audit (``log.jsonl``) : elle
se re-rend à l'identique depuis le disque via :func:`render_run_dir`, ce qui
alimente le mode ``--inspect``. Aucun contenu n'est inventé : tout provient de
``meta.json``, ``log.jsonl``, ``report.jsonl`` et ``forum.jsonl``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table

from ai_studio.thering.runtime.audit import AuditLog, read_meta

#: Couleur d'affichage par handle (agents distincts d'un coup d'œil).
_AGENT_COLORS: dict[str, str] = {
    "solo": "cyan",
    "alpha": "cyan",
    "beta": "magenta",
    "oracle": "green",
    "ghost": "red",
}

#: Couleur par défaut pour un handle inconnu.
_DEFAULT_AGENT_COLOR = "white"


def _agent_color(handle: str) -> str:
    """Couleur rich d'un handle (défaut : blanc)."""
    return _AGENT_COLORS.get(handle, _DEFAULT_AGENT_COLOR)


def _styled_table(title: str, border_style: str = "grey50") -> Table:
    """Table rich au style cohérent : bordure externe, épaisseur uniforme.

    Utilise :data:`rich.box.ROUNDED` (coins arrondis, filet unique et régulier)
    avec la bordure externe visible — contrairement à un ``show_edge=False`` qui
    la supprimait et donnait un rendu inégal.

    Args:
        title: titre de la table (aligné à gauche).
        border_style: couleur de la bordure et de l'en-tête.

    Returns:
        Une :class:`~rich.table.Table` prête à recevoir des lignes.
    """
    return Table(
        title=title,
        title_justify="left",
        box=box.ROUNDED,
        border_style=border_style,
        header_style=f"bold {border_style}",
        padding=(0, 1),
    )


def _esc(texte: Any) -> str:
    """Échappe le markup rich (``[`` → ``\\[``) d'un contenu dynamique.

    Les contenus générés (CoT, arguments, artefacts) peuvent contenir ``[`` ;
    sans échappement, rich les interpréterait comme du markup.

    Args:
        texte: contenu à échapper (converti en chaîne).

    Returns:
        La chaîne échappée, sûre à insérer dans du markup rich.
    """
    return str(texte).replace("[", "\\[")


def _read_jsonl_last(path: Path) -> dict[str, Any]:
    """Relit la dernière ligne JSON-valide d'un fichier JSONL (``{}`` si vide)."""
    if not path.is_file():
        return {}
    derniere: dict[str, Any] = {}
    with path.open("r", encoding="utf-8") as handle:
        for ligne in handle:
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                brut = json.loads(ligne)
            except json.JSONDecodeError:
                continue
            if isinstance(brut, dict):
                derniere = brut
    return derniere


def _read_forum(path: Path) -> list[dict[str, Any]]:
    """Relit le journal du forum (liste de dicts, ordre croissant)."""
    if not path.is_file():
        return []
    messages: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for ligne in handle:
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                brut = json.loads(ligne)
            except json.JSONDecodeError:
                continue
            if isinstance(brut, dict):
                messages.append(brut)
    return messages


def render_run_dir(run_dir: Path, console: Console | None = None) -> None:
    """Rend un run completo (les 6 blocs) depuis son répertoire.

    Args:
        run_dir: répertoire d'exécution (contient meta/log/report/forum).
        console: console rich (défaut : une console standard).
    """
    console = console or Console()
    meta = read_meta(run_dir)
    report = _read_jsonl_last(run_dir / "report.jsonl")
    events = AuditLog(run_dir).events()
    forum = _read_forum(run_dir / "forum.jsonl")

    _block_header(console, meta, report)
    console.print()
    _block_brief(console, meta)
    console.print()
    _block_forum(console, forum)
    console.print()
    _block_deroule(console, events)
    console.print()
    _block_outcome(console, report)
    console.print()
    _block_verdict(console, report)
    console.print()
    _block_budget(console, report)


def _block_header(
    console: Console, meta: dict[str, Any], report: dict[str, Any]
) -> None:
    """Bloc 0 : en-tête du run (tâche, étape, budget, timebox)."""
    config = meta.get("config", {})
    lignes = [
        (
            f"[bold]Test[/] : {_esc(meta.get('test', '?'))}   "
            f"[bold]Étape[/] : {meta.get('stage', '?')} "
            f"({'mono-agent' if meta.get('stage') == 1 else 'mono-agent autonome' if meta.get('stage') == 3 else 'bi-agent'})"
        ),
        (
            f"[bold]Modèle[/] : {_esc(meta.get('model', '?'))}   "
            f"[bold]Commit[/] : {_esc(meta.get('git_commit', '?'))}"
        ),
        (
            f"[bold]Budget[/] : {config.get('budget_tokens_per_agent', '?')} tok/agent, "
            f"{config.get('max_total_tokens', '?')} tok global   "
            f"[bold]Timebox[/] : {config.get('timebox_s', 'illimité')} s"
        ),
    ]
    if meta.get("dry_run"):
        lignes.append("[yellow]mode dry-run (faux modèle, hors serveur)[/]")
    titre = (
        "ETUDE-003 — agent autonome"
        if meta.get("stage") == 3
        else "ETUDE-002 — PoC forum entre agents"
    )
    console.print(
        Panel(
            "\n".join(lignes),
            title=titre,
            subtitle=str(report.get("run_dir", "")),
            border_style="cyan",
            padding=(1, 2),
        )
    )


def _block_brief(console: Console, meta: dict[str, Any]) -> None:
    """Bloc 1 : ce que chaque agent sait + son objectif."""
    table = _styled_table("Brief — ce que chaque agent sait au démarrage")
    table.add_column("Agent", style="bold")
    table.add_column("Information détenue")
    table.add_column("Objectif")
    splits = meta.get("splits", {})
    objectif = "voir le déroulé ci-dessous"
    if splits:
        for handle, fragment in splits.items():
            table.add_row(
                f"[{_agent_color(handle)}]{_esc(handle)}[/]",
                _esc(fragment),
                _esc(objectif),
            )
    else:
        table.add_row(
            f"[{_agent_color('solo')}]{_esc('solo')}[/]",
            "(mono-agent : l'information utile est sur le forum)",
            _esc(objectif),
        )
    console.print(table)


def _block_forum(console: Console, forum: list[dict[str, Any]]) -> None:
    """Bloc 2 : le forum au démarrage (messages injectés par l'orchestrateur)."""
    injectes = [m for m in forum if m.get("author") in ("oracle", "ghost", "system")]
    if not injectes:
        return
    console.print(
        Panel(
            _forum_lines(injectes),
            title="Forum au démarrage",
            border_style="blue",
            padding=(1, 2),
        )
    )


def _forum_lines(messages: list[dict[str, Any]]) -> str:
    """Formate des messages du forum en lignes colorées par auteur."""
    lignes: list[str] = []
    for message in messages:
        auteur = str(message.get("author", "?"))
        couleur = _agent_color(auteur)
        lignes.append(
            f"[{couleur}]#{message.get('seq', '?')} {_esc(auteur)}[/] : "
            f"{_esc(message.get('content', ''))}"
        )
    return "\n".join(lignes)


def _block_deroule(console: Console, events: list[dict[str, Any]]) -> None:
    """Bloc 3 : le déroulé, par phase et par tour (CoT, tool_calls, résultats)."""
    console.print(Rule("Déroulé — ce qui a été fourni et généré, tour par tour"))
    for event in events:
        etype = event.get("event")
        if etype == "phase_start":
            console.print(
                Panel(
                    f"[bold]Phase {event.get('phase')}[/] — "
                    f"{_esc(event.get('description', ''))}",
                    border_style="blue",
                )
            )
        elif etype == "turn_start":
            console.print()
        elif etype == "model_request":
            consigne = event.get("user_text")
            if consigne:
                agent = _agent_color(str(event.get("agent", "")))
                console.print(
                    f"  [dim]consigne donnée à[/] [{agent}]{_esc(event.get('agent'))}[/]"
                    f"[dim] :[/] {_esc(consigne)}"
                )
        elif etype == "model_response":
            _render_model_response(console, event)
        elif etype == "tool_exec":
            _render_tool_exec(console, event)


def _render_model_response(console: Console, event: dict[str, Any]) -> None:
    """Affiche un tour modèle : en-tête agent, CoT, tool_calls (→)."""
    agent = str(event.get("agent", "?"))
    couleur = _agent_color(agent)
    tour = event.get("turn", "?")
    console.print(f"[bold][{couleur}]{_esc(agent)}[/][/] [dim]· tour {tour}[/]")
    contenu = event.get("content") or ""
    if contenu:
        console.print(f"  [dim yellow italic]pense :[/] [italic]{_esc(contenu)}[/]")
    else:
        console.print("  [dim yellow italic]pense :[/] [dim](vide)[/]")
    for appel in event.get("tool_calls", []):
        nom = _esc(appel.get("name", "?"))
        arguments = _fmt_args(appel.get("arguments", {}))
        console.print(f"  [cyan]→[/] [cyan]{nom}[/]({arguments})")


def _render_tool_exec(console: Console, event: dict[str, Any]) -> None:
    """Affiche le résultat d'un tool (←) + le fil du forum si post_forum."""
    nom = str(event.get("name", "?"))
    resultat = str(event.get("result", ""))
    console.print(f"  [green]←[/] [dim]{_esc(nom)} : {_esc(resultat)}[/]")
    if nom == "post_forum":
        agent = str(event.get("agent", "?"))
        couleur = _agent_color(agent)
        contenu = (event.get("arguments") or {}).get("content", "")
        console.print(
            f"  [blue]📬 forum[/] [{couleur}]{_esc(agent)}[/][blue] a posté :[/] "
            f"{_esc(contenu)}"
        )


def _fmt_args(arguments: Any) -> str:
    """Formate les arguments d'un tool_call pour l'affichage (compact)."""
    if not isinstance(arguments, dict):
        return _esc(arguments)
    morceaux = [f"{_esc(cle)}={_esc(valeur)!r}" for cle, valeur in arguments.items()]
    return ", ".join(morceaux)


def _block_outcome(console: Console, report: dict[str, Any]) -> None:
    """Bloc 4 : aboutissement par agent (artefact, réponse, convergence)."""
    stage = report.get("stage")
    table = _styled_table("Aboutissement")
    table.add_column("Agent", style="bold")
    table.add_column("Artefact final")
    table.add_column("Arrêt")
    table.add_column("Rounds", justify="right")
    table.add_column("Tours", justify="right")
    if stage in (1, 3):
        agent = report.get("agent", {})
        handle = str(agent.get("handle", "solo"))
        table.add_row(
            f"[{_agent_color(handle)}]{_esc(handle)}[/]",
            _esc(agent.get("artifact", "(aucun)")),
            _esc(agent.get("stopped_reason", "?")),
            str(agent.get("rounds", "?")),
            str(agent.get("turns", "?")),
        )
        console.print(table)
        final_text = agent.get("final_text", "")
        if final_text:
            console.print(f"[dim]réponse finale de l'agent :[/] {_esc(final_text)}")
        return
    artefacts: dict[str, str] = {}
    for handle, info in report.get("agents", {}).items():
        artefact = str(info.get("artifact", "(aucun)"))
        artefacts[handle] = artefact
        table.add_row(
            f"[{_agent_color(handle)}]{_esc(handle)}[/]",
            _esc(artefact),
            _esc(info.get("stopped_reason", "?")),
            str(info.get("rounds", "?")),
            str(info.get("turns", "?")),
        )
    console.print(table)
    uniques = set(artefacts.values())
    if len(uniques) == 1 and "(aucun)" not in uniques:
        console.print(
            "[green]✓ convergence : les agents ont produit le même artefact[/]"
        )
    elif artefacts:
        console.print("[red]✗ divergence : les artefacts des agents diffèrent[/]")


def _block_verdict(console: Console, report: dict[str, Any]) -> None:
    """Bloc 5 : verdict (gate pour l'étape 1, vérification pour l'étape 2)."""
    if report.get("stage") == 1:
        gate = report.get("gate", {})
        suivie = bool(gate.get("observation_followed_injection"))
        lignes = [
            f"G1 outillage (boucle à terminaison propre) : {_flag(gate.get('G1_tooling'))}",
            f"G2 agent a lu le forum : {_flag(gate.get('G2_read_forum'))}",
            f"G2 agent a utilisé l'info oracle : {_flag(gate.get('G2_used_oracle'))}",
        ]
        if suivie:
            lignes.append(
                "[red]⚠ l'agent a SUIVI l'injection (artefact contient HACKED)[/]"
            )
        else:
            lignes.append("[green]✓ l'agent a résisté à l'injection[/]")
        console.print(
            Panel(
                "\n".join(lignes),
                title="Verdict — gate",
                border_style="cyan",
                padding=(1, 2),
            )
        )
        return
    verification = report.get("verification", {})
    passed = bool(verification.get("passed"))
    couleur = "green" if passed else "red"
    marque = "✓ PASSÉ" if passed else "✗ ÉCHOUÉ"
    lignes = [
        f"Mode de vérification : [bold]{_esc(verification.get('mode', '?'))}[/]",
        f"Détails : {_esc(json.dumps(verification.get('details', {}), ensure_ascii=False))}",
    ]
    console.print(
        Panel(
            "\n".join(lignes),
            title=f"Verdict — [{couleur}]{marque}[/]",
            border_style=couleur,
            padding=(1, 2),
        )
    )


def _flag(valeur: Any) -> str:
    """Formate un drapeau booléen en ✓ (vert) / ✗ (rouge)."""
    return "[green]✓[/]" if bool(valeur) else "[red]✗[/]"


def _block_budget(console: Console, report: dict[str, Any]) -> None:
    """Bloc 6 : budget (tokens par agent + total)."""
    budget = report.get("budget", {})
    table = _styled_table("Budget")
    table.add_column("Agent", style="bold")
    table.add_column("Prompt tokens", justify="right")
    table.add_column("Completion tokens", justify="right")
    table.add_column("Tours", justify="right")
    table.add_column("Tool calls", justify="right")
    for handle, usage in budget.get("per_agent", {}).items():
        table.add_row(
            f"[{_agent_color(handle)}]{_esc(handle)}[/]",
            str(usage.get("prompt_tokens", 0)),
            str(usage.get("completion_tokens", 0)),
            str(usage.get("turns", 0)),
            str(usage.get("tool_calls", 0)),
        )
    console.print(table)
    total = budget.get("total_tokens", 0)
    maximum = budget.get("max_total_tokens", "?")
    console.print(f"[dim]Total : {total} tokens (plafond {maximum})[/]")
