"""Tableau de bord terminal en temps réel (couche d'observabilité, PRD-015/PRD-020/021).

Rend un run **vivant**, **centré agents** : chaque agent a son état propre (cycle de
vie, mission, ressources, réflexion/CoT, outils, artefact) et son **fil local** ;
le monde et le superviseur disposent d'un flux séparé. C'est une **vue**, pas une
contrainte : aucun handler ne modifie le run.

**Modèle partagé** (PRD-021/T01) : la dérivation événement → état vit dans
:mod:`ai_studio.thering.observability` et est consommée par ce dashboard **et** par l'API web.
Ce module ne garde que le **rendu rich** (couleurs, layout) et la politique d'affichage
séquentiel est portée par le modèle (`sequential=True`).

Sûreté thread : :meth:`Dashboard.on_event` (thread principal) et
``__rich_console__`` (thread de refresh rich) accèdent à l'état partagé ; un
:class:`threading.RLock` sépare les mutations des lectures.
"""

from __future__ import annotations

import threading
from collections import deque
from datetime import UTC, datetime
from typing import Any

from rich import box
from rich.console import Console, ConsoleOptions, RenderResult
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ai_studio.thering.observability import (
    AgentView,
    FeedEntry,
    RunViewModel,
    _clip,
    _compact_tool_result,
)
from ai_studio.thering.runtime.audit import AuditLog

#: Palette de couleurs par agent, attribuée dans l'ordre de déclaration.
_AGENT_PALETTE: list[str] = [
    "cyan",
    "magenta",
    "green",
    "yellow",
    "blue",
    "red",
    "bright_cyan",
    "bright_yellow",
    "bright_magenta",
    "bright_green",
]

#: Couleur du superviseur (acteur neutre, distinct des agents).
_SUPERVISOR_COLOR = "grey58"

#: Libellé + style par état de cycle de vie vérifiable (PRD-017/T02).
_STATE_DISPLAY: dict[str, tuple[str, str]] = {
    "attente": ("⏳ en attente", "dim"),
    "active": ("🤔 actif", "yellow"),
    "waiting_timer": ("⏰ réveil programmé", "blue"),
    "waiting_fallback": ("⏳ en attente", "dim"),
    "dead": ("💀 mort", "red"),
    "error": ("⚠️ erreur", "red"),
}

#: Style terminal par kind d'entrée de fil (le texte du modèle est brut).
_FEED_STYLES: dict[str, str] = {
    "wake": "dim",
    "tool": "cyan",
    "post": "blue",
    "end": "dim",
    "error": "red",
    "death": "red",
    "artifact": "cyan",
    "mission": "green",
    "mission_lost": "yellow",
    "supervisor": _SUPERVISOR_COLOR,
}


class Dashboard:
    """Tableau de bord temps réel (renderable rich, sûr pour les threads).

    Args:
        title: nom du test (en-tête).
        subtitle: identifiant du test (en-tête, dim).
        max_total_tokens: plafond global de tokens (affiché dans l'en-tête).
        timebox_s: borne temporelle du run (affichée dans l'en-tête).
        feed_size: nombre de lignes maximum conservées dans le fil **par agent** (et
            dans le flux monde/superviseur).
    """

    def __init__(
        self,
        title: str,
        *,
        subtitle: str = "",
        max_total_tokens: int | None = None,
        timebox_s: float | None = None,
        feed_size: int = 4,
        sequential: bool = True,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._max_total_tokens = max_total_tokens
        self._timebox_s = timebox_s
        self._view = RunViewModel(
            title,
            subtitle=subtitle,
            max_total_tokens=max_total_tokens,
            timebox_s=timebox_s,
            feed_size=feed_size,
            sequential=sequential,
        )
        self._lock = threading.RLock()
        self._started = datetime.now(UTC)

    # --- accès (compatibilité des tests / consommateurs) ---

    @property
    def _agents(self) -> dict[str, AgentView]:
        return self._view.agents

    @property
    def _world_feed(self) -> deque[FeedEntry]:
        return self._view.world_feed

    def register(self, handle: str, role: str = "") -> None:
        """Enregistre un agent (couleur attribuée dans l'ordre de déclaration)."""
        with self._lock:
            if handle in self._view.agents:
                return
            color = _AGENT_PALETTE[len(self._view.agents) % len(_AGENT_PALETTE)]
            self._view.register(handle, role, color)

    def on_event(self, event: str, fields: dict[str, Any]) -> None:
        """Applique un événement d'audit au modèle (vue, pas contrainte)."""
        with self._lock:
            self._view.on_event(event, fields)

    # --- rendu (thread de refresh rich) ---

    @staticmethod
    def _mission_label(state: AgentView) -> Text:
        """Marqueur de mission **courant** (✅ satisfaite / ⚠️ non satisfaite / —)."""
        if not state.artifact_seen:
            return Text("—", style="dim")
        if state.mission_satisfied:
            return Text("✅ satisfaite", style="green")
        return Text("⚠️ non satisfaite", style="yellow")

    @staticmethod
    def _feed_text(feed: deque[FeedEntry]) -> Text:
        """Rend un fil local : une ligne par entrée, style par kind."""
        texte = Text()
        for index, entry in enumerate(feed):
            if index:
                texte.append("\n")
            texte.append(str(entry), style=_FEED_STYLES.get(entry.kind, ""))
        if not feed:
            texte.append("(en attente)", style="dim")
        return texte

    def _render_agent_panel(self, state: AgentView) -> Panel:
        """Panneau d'un agent : état, mission, ressources, **CoT**, outils, fil local."""
        libelle, style = _STATE_DISPLAY.get(state.state, (state.state, ""))
        grid = Table.grid(padding=(0, 1), expand=True)
        grid.add_column(style="dim", no_wrap=True)
        grid.add_column(ratio=1)
        etat = Text()
        etat.append(libelle, style=style)
        etat.append(" · mission ", style="dim")
        if not state.artifact_seen:
            etat.append("—", style="dim")
        elif state.mission_satisfied:
            etat.append("✅ satisfaite", style="green")
        else:
            etat.append("⚠️ non satisfaite", style="yellow")
        if state.artifact_seen:
            etat.append(
                f" · artefact ({state.artifact_changes} changement(s))", style="dim"
            )
            hash_court = (state.artifact_hash or "")[:8]
            if hash_court:
                etat.append(f" · {hash_court}", style="dim")
        grid.add_row("état", etat)
        palier = state.tier or "—"
        grid.add_row(
            "ress.",
            Text(
                f"contexte {state.occupancy} · palier {palier} · "
                f"réveils {state.wakes} · cumul {state.tokens}",
                style="dim",
            ),
        )
        pensee = state.thought[:300] or "(aucune réflexion pour l'instant)"
        if len(state.thought) > 300:
            pensee += "…"
        grid.add_row("pensée", Text(pensee, style="italic"))
        reponse = (state.content or "")[:300] or "—"
        if len(state.content or "") > 300:
            reponse += "…"
        grid.add_row("réponse", Text(reponse))
        if state.tool:
            outil = Text()
            outil.append(state.tool, style="cyan")
            outil.append(
                f" → {_compact_tool_result(state.tool, state.result)}", style="dim"
            )
            grid.add_row("outil", outil)
        else:
            grid.add_row("outil", Text("—", style="dim"))
        grid.add_row("fil", self._feed_text(state.feed))
        titre = f"{state.handle} · {state.role}" if state.role else state.handle
        return Panel(
            grid,
            title=titre,
            title_align="left",
            border_style=state.color,
            box=box.ROUNDED,
            expand=True,
        )

    def _render_compact(self, states: list[AgentView]) -> Table:
        """Mode compact (> 4 agents) : une ligne par agent."""
        table = Table(
            title="Agents (compact)",
            title_justify="left",
            box=box.ROUNDED,
            border_style="cyan",
            header_style="bold cyan",
            padding=(0, 1),
            expand=True,
        )
        table.add_column("Agent")
        table.add_column("État")
        table.add_column("Mission")
        table.add_column("Ressources")
        table.add_column("Dernière action")
        for state in states:
            libelle, style = _STATE_DISPLAY.get(state.state, (state.state, ""))
            palier = state.tier or "—"
            table.add_row(
                Text(state.handle, style=state.color),
                Text(libelle, style=style),
                self._mission_label(state),
                Text(
                    f"ctx {state.occupancy} · {palier} · {state.wakes} rév.",
                    style="dim",
                ),
                Text(_clip(state.last_action or "—", 80), style="dim"),
            )
        return table

    def _render_body(self) -> list[Any]:
        """Corps responsive : 1 panneau, grille 2 colonnes (≤ 4), compact (> 4)."""
        states = list(self._view.agents.values())
        if not states:
            return [
                Panel(
                    Text("(aucun agent enregistré)", style="dim"),
                    border_style="grey50",
                    box=box.ROUNDED,
                    expand=True,
                )
            ]
        if len(states) > 4:
            return [self._render_compact(states)]
        if len(states) == 1:
            return [self._render_agent_panel(states[0])]
        grid = Table.grid(padding=(0, 1), expand=True)
        grid.add_column(ratio=1)
        grid.add_column(ratio=1)
        for index in range(0, len(states), 2):
            ligne: list[Any] = [
                self._render_agent_panel(state) for state in states[index : index + 2]
            ]
            if len(ligne) == 1:
                ligne.append(Text(""))
            grid.add_row(*ligne)
        return [grid]

    def _render_world(self) -> Text:
        """Bandeau monde : agent en couleur de son panneau, superviseur en gris."""
        if not self._world_feed:
            return Text("(aucun événement monde pour l'instant)", style="dim")
        texte = Text()
        for index, entry in enumerate(self._world_feed):
            if index:
                texte.append("\n")
            if entry.kind == "post" and entry.agent:
                color = self._view.agents.get(entry.agent)
                style = f"bold {color.color}" if color is not None else "bold"
            else:
                style = f"bold {_SUPERVISOR_COLOR}"
            texte.append(str(entry), style=style)
        return texte

    def _run_status(self, elapsed: float) -> tuple[str, str]:
        """Statut lisible du run : en cours / tous morts / timebox / en attente."""
        if not self._view.agents:
            return "en attente", "dim"
        if all(state.state == "dead" for state in self._view.agents.values()):
            return "tous morts", "red"
        if self._timebox_s is not None and elapsed >= self._timebox_s:
            return "timebox", "yellow"
        return "en cours", "green"

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        with self._lock:
            elapsed = datetime.now(UTC) - self._started
            minutes, seconds = divmod(int(elapsed.total_seconds()), 60)
            total = sum(state.tokens for state in self._view.agents.values())

            entete = Text()
            entete.append(self._title, style="bold")
            if self._subtitle:
                entete.append(f"  ·  {self._subtitle}", style="dim")
            entete.append(f"  ·  {minutes:02d}:{seconds:02d}", style="cyan")
            if self._timebox_s is not None:
                entete.append(f" / {self._timebox_s:g}s", style="dim")
            jetons = f"{total:,}".replace(",", " ") + " tokens"
            if self._max_total_tokens:
                plafond = f"{self._max_total_tokens:,}".replace(",", " ")
                jetons += f" / {plafond}"
            entete.append(f"  ·  {jetons}", style="dim")
            statut, statut_style = self._run_status(elapsed.total_seconds())
            entete.append(f"  ·  {statut}", style=statut_style)
            yield Panel(entete, border_style="blue", box=box.ROUNDED, expand=True)

            yield from self._render_body()

            yield Panel(
                self._render_world(),
                title="Monde & superviseur — ⚙️ superviseur · 📬 forum · 📨 instruction",
                title_align="left",
                border_style="grey50",
                box=box.ROUNDED,
                expand=True,
            )


class FanoutAudit:
    """Passerelle d'audit : journalise **et** alimente le tableau de bord.

    Remplace :class:`~ai_studio.thering.runtime.audit.AuditLog` auprès du lifecycle et du superviseur :
    chaque :meth:`emit` consigne la ligne JSONL (source de vérité) **et** notifie le
    tableau de bord en temps réel. L'interface (``emit``, ``events``, ``path``) est
    compatible avec l'usage existant.
    """

    def __init__(self, audit: AuditLog, dashboard: Dashboard) -> None:
        self._audit = audit
        self._dashboard = dashboard
        self.path = audit.path
        # PRD-024/T02 : ordre identique journal ↔ dashboard sous concurrence (les
        # deux verrous sont acquis séquentiellement, jamais imbriqués).
        self._lock = threading.Lock()

    def emit(self, event: str, **fields: Any) -> None:
        with self._lock:
            self._audit.emit(event, **fields)
            self._dashboard.on_event(event, dict(fields))

    def events(self) -> list[dict[str, Any]]:
        return self._audit.events()
