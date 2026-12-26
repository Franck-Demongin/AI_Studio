"""Interface en ligne de commande de KatIA (AI Studio).

Sous-commandes :

- ``ai-studio katia chat [question]`` : chatbot KatIA. Question fournie →
  one-shot (réponse streamée + métriques) ; sans question → REPL interactif.
  Provider et modèle viennent de ``[providers]`` (``settings.toml``), surchargeables
  par ``--provider``/``--model``/``--thinking``.
- ``ai-studio katia models [--provider <id>]`` : liste les modèles disponibles d'un
  provider déclaré (inventaire sans démarrer de serveur).
- ``ai-studio katia providers`` : affiche la configuration résolue des providers et la
  source de chaque valeur (settings.toml / défaut kind / dérivé).

Exemple :

    uv run ai-studio katia chat "Quelle est la capitale de la France ?"
    uv run ai-studio katia chat --provider ollama --model gemma4:12b
    uv run ai-studio katia models --provider ollama
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.key_binding.key_processor import KeyPressEvent
from rich.cells import cell_len, chop_cells
from rich.console import Console, ConsoleDimensions
from rich.panel import Panel
from rich.status import Status
from rich.text import Text

from ai_studio import __version__
from ai_studio.core import confirm, filesystem, tavily
from ai_studio.core.providers import (
    ProviderConfigError,
    ProviderFactory,
    ProviderUnavailableError,
    explain_providers_config,
    get_adapter,
    load_providers_config,
)
from ai_studio.core.tools import default_registry
from ai_studio.katia.chat import (
    DEFAULT_MAX_HISTORY,
    ChatError,
    ChatMessage,
    ChatSession,
    ChatStats,
    ImageFailure,
    PhaseStats,
    StreamEvent,
    apply_setting,
    chat_path,
    detect_images,
    list_sessions,
    load_session,
    save_session,
    send_events,
)

#: Marge droite du rendu REPL (PRD-014 §5.3) : colonnes réservées à droite
#: pour aérer la lecture. Valeur fixe, changement autoporté et réversible
#: (une sous-classe + deux instantiations) — ajustable/cancellable après usage.
_MARGE_DROITE = 4

#: Plancher de largeur (C-002) : sous ce nombre de colonnes de terminal, la
#: marge est désactivée (pas de largeur déraisonnable sur terminal étroit).
_LARGEUR_MIN_MARGE = 40


class _ConsoleMarge(Console):
    """:class:`rich.console.Console` avec marge droite (PRD-014).

    La largeur effective est la largeur de base (terminal détecté ou
    :envvar:`COLUMNS`) moins :data:`_MARGE_DROITE`, avec plancher : sous
    :data:`_LARGEUR_MIN_MARGE` colonnes, la marge est désactivée (C-002).
    La surcharge porte sur :attr:`size` (consommé à la fois par :attr:`width`
    et par le pipeline de rendu via :attr:`options`) ; une largeur posée
    explicitement (``console.width = N``, patron des tests) sert de base à la
    marge (N → N − 4), le rendu des tests largeurs larges étant inchangé.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # rich retire legacy_windows (1) de COLUMNS dès l'init sur Windows ;
        # on restaure la largeur réellement demandée pour un calcul de marge
        # identique Linux/Windows (PRD-011).
        if self.legacy_windows and self._width is not None:
            columns = self._environ.get("COLUMNS")
            if (
                columns is not None
                and columns.isdigit()
                and self._width == int(columns) - 1
            ):
                self._width = int(columns)

    @property
    def size(self) -> ConsoleDimensions:
        base = super().size
        # Même neutralisation quand la largeur est détectée dynamiquement
        # (terminal) et non issue de COLUMNS.
        if self._width is None and self.legacy_windows:
            base = ConsoleDimensions(base.width + 1, base.height)
        if base.width <= _LARGEUR_MIN_MARGE:
            return base
        return ConsoleDimensions(base.width - _MARGE_DROITE, base.height)

    @size.setter
    def size(self, new_size: tuple[int, int]) -> None:
        width, height = new_size
        self._width = width
        self._height = height


_console: _ConsoleMarge = _ConsoleMarge()
_err_console: _ConsoleMarge = _ConsoleMarge(stderr=True)

#: Plafond d'itérations de la boucle tools par tour utilisateur (PRD-008,
#: point 3 : commencer modestement, ajuster à l'usage — les tâches ardues
#: type code demanderaient davantage).
_MAX_AGENT_ITERATIONS = 8

#: Nombre de lignes de résultat d'outil affichées en verbose on (PRD-009) :
#: au-delà, troncature + marqueur ``… [+N lignes]`` (intégralité en historique).
_TOOL_RESULT_DISPLAY_LINES = 3

#: Registre des tools de démo (PRD-008) : payload envoyé à chaque requête
#: (préfixe stable → cache serveur), exécution locale gardée (core/tools.py).
_tools = default_registry()
#: Enregistrement conditionnel des tools web (PRD-011 §2.3) : décision prise
#: une fois au démarrage — le tableau ``tools`` d'une session reste stable
#: (règle du cache préfixe, PRD-008).
_web_actifs = tavily.enregistrer_web(_tools)
#: Enregistrement conditionnel des tools filesystem (PRD-013 §3.5) : décision
#: prise une fois au démarrage (racine sandbox validée fail-closed) ; racine
#: absente/invalide → aucun tool filesystem exposé (indication discrète au REPL).
_fs_actifs = filesystem.enregistrer_fs(_tools)

# Invite du REPL : colorée, rendue nativement par prompt_toolkit (édition de ligne
# + historique ↑/↓). Le `&gt;` est l'échappement XML requis par le parseur HTML
# de prompt_toolkit.
PROMPT = HTML("<style color='cyan' bold='true'>vous&gt; </style>")


def _make_repl_key_bindings() -> KeyBindings:
    """Key bindings du REPL : Entrée valide, Alt+Entrée insère un newline.

    Saisie multiligne (PRD-014 §5.1) : Alt+Entrée arrive sous la forme
    ``ESC`` + ``CR`` dans la plupart des terminaux XTerm-compatible ; certains
    terminaux n'envoient pas le modificateur (limitation documentée au PRD).

    Returns:
        Key bindings à passer à :class:`prompt_toolkit.PromptSession`.
    """
    kb = KeyBindings()

    @kb.add("enter")
    def _valider(event: KeyPressEvent) -> None:
        event.app.current_buffer.validate_and_handle()

    @kb.add("escape", "enter")
    def _newline(event: KeyPressEvent) -> None:
        event.app.current_buffer.insert_text("\n")

    return kb


COMMANDS: dict[str, str] = {
    "/help": "Affiche cette aide.",
    "/model": "Liste les modèles du provider courant (lecture seule).",
    "/reset": "Vide l'historique de conversation.",
    "/save": "Sauvegarde la conversation en JSON : /save [nom].",
    "/set": "Règle un paramètre (temperature, thinking, max_tokens, timeout, max_history).",
    "/load": "Restaure une conversation : /load <nom|indice> ; seul : liste les sauvegardes.",
    "/stats": "Affiche les métriques de la dernière réponse.",
    "/verbose": "on|off : stats complètes sous chaque réponse (défaut : off).",
    "/extra": "on|off : afficher le raisonnement et la trace des outils ; seul : affiche l'état + le niveau thinking ; défaut : on.",
    "/tavily": "Affiche les crédits Tavily utilisés et disponibles.",
    "/quit": "Quitte le REPL (Ctrl-D et Ctrl-C font la même chose).",
}

# ASCII art du nom de l'app (fonte « slant », figlet) — codé en dur pour un rendu
# déterministe sans dépendance runtime (PRD-004). Le bloc est rendu tel quel
# (``no_wrap``) : l'alignement interne préserve le descendeur du « y » sous le « y ».
_INTRO_ART = r"""    ____        __      _____ __             __
   / __ \____  / /_  __/ ___// /__________ _/ /_____ _
  / /_/ / __ \/ / / / /\__ \/ __/ ___/ __ `/ __/ __ `/
 / ____/ /_/ / / /_/ /___/ / /_/ /  / /_/ / /_/ /_/ /
/_/    \____/_/\__, //____/\__/_/   \__,_/\__/\__,_/
              /____/"""


def _print_chat_header(
    provider_id: str, model_id: str, effective_model: str | None = None
) -> None:
    """Affiche le provider et le modèle sélectionnés sous le header (PRD-031).

    Args:
        provider_id: Identifiant du provider résolu.
        model_id: Modèle demandé (nom exact ou défaut du provider).
        effective_model: Modèle réellement chargé s'il diffère de ``model_id``.
    """
    suffix = ""
    if effective_model and effective_model != model_id:
        suffix = f" (chargé : {effective_model})"
    _console.print(
        Text(f"  provider : {provider_id} · modèle : {model_id}{suffix}", style="dim")
    )


def _print_degradations(degradations: Sequence[Any]) -> None:
    """Affiche les capacités optionnelles omises pour le provider courant.

    Args:
        degradations: Dégradations enregistrées par la fabrique
            (``ProviderFactory.degradations()``).
    """
    for degradation in degradations:
        _console.print(
            Text(
                f"  dégradation : capacité {degradation.capability} non supportée "
                f"par {degradation.provider}/{degradation.model} — omise",
                style="yellow",
            )
        )


def _intro_panel() -> Panel:
    """Panneau d'intro du REPL (PRD-004) : nom de l'app, titre version, ``/help``.

    Returns:
        Panel rich : cadre cyan, ASCII art en gras, titre (version) et subtitle
        (``/help``) en ``dim``.
    """
    return Panel(
        Text(_INTRO_ART, no_wrap=True, style="bold"),
        title=f"[dim]Chatbot - v{__version__}[/dim]",
        title_align="left",
        subtitle="[dim]/help[/dim]",
        subtitle_align="right",
        border_style="cyan",
        expand=False,
        padding=(0, 2),
    )


def _rate(value: float) -> str:
    """Formate un débit en tokens/s, ``n/a`` si non mesurable."""
    return f"{value:.1f} tok/s" if not math.isnan(value) else "n/a"


def _server_default_note(defaults: dict[str, Any] | None, key: str) -> str:
    """Parenthèse décrivant le défaut serveur pour une valeur session ``None``.

    Args:
        defaults: Défauts partagés lus depuis ``GET /settings`` ; ``None`` si
            le serveur est injoignable ou la réponse invalide.
        key: Clé du défaut attendu (ex. ``temperature``).

    Returns:
        ``(valeur)`` si le défaut est configuré, mention explicite sinon.
    """
    if defaults is None:
        return "(défauts non exposés)"
    if key in defaults:
        return f"({defaults[key]})"
    return "(aucun défaut partagé configuré)"


def format_settings(
    session: ChatSession, defaults: dict[str, Any] | None = None
) -> str:
    """Met en forme les réglages courants de la session pour le terminal.

    Args:
        session: Session de chat dont les réglages sont affichés.
        defaults: Défauts partagés serveur (``GET /settings``) ; affichés entre
            parenthèses pour les valeurs session ``None``. ``None`` (serveur
            injoignable) rendu « défauts non exposés ».

    Returns:
        Bloc texte multiline (une ligne par réglage) ; ``None`` rendu « défaut
        serveur (… ) » ou « illimité » selon le paramètre.
    """
    temperature = (
        f"défaut serveur {_server_default_note(defaults, 'temperature')}"
        if session.temperature is None
        else f"{session.temperature}"
    )
    thinking = (
        f"défaut serveur {_server_default_note(defaults, 'reasoning_effort')}"
        if session.thinking is None
        else session.thinking
    )
    max_tokens = "illimité" if session.max_tokens is None else f"{session.max_tokens}"
    return (
        f"temperature     : {temperature}\n"
        f"thinking        : {thinking}\n"
        f"max_tokens      : {max_tokens}\n"
        f"timeout         : {session.timeout} s\n"
        f"max_history     : {session.max_history}"
    )


def format_stats(stats: ChatStats | None, tool_calls: int = 0) -> str:
    """Met en forme les métriques d'une réponse pour le terminal.

    Args:
        stats: Métriques de la dernière requête, ou ``None`` si aucune.
        tool_calls: Appels d'outils exécutés pendant le tour utilisateur
            (compteur client, PRD-009) ; la ligne ``tools`` n'apparaît que
            si ``> 0``, juste après ``thinking``.

    Returns:
        Bloc texte multiline (``n/a`` pour les champs non mesurés).
    """
    if stats is None:
        return "Aucune métrique disponible."
    prompt = "n/a" if stats.prompt_tokens is None else str(stats.prompt_tokens)
    completion = (
        "n/a" if stats.completion_tokens is None else str(stats.completion_tokens)
    )
    ttft = "n/a" if stats.ttft_s is None else f"{stats.ttft_s:.3f} s"
    span = (
        "n/a" if stats.generation_span_s is None else f"{stats.generation_span_s:.3f} s"
    )
    total = "n/a" if stats.total_s is None else f"{stats.total_s:.3f} s"
    lines = [
        f"prompt tokens     : {prompt}",
        f"completion tokens : {completion}",
    ]
    if isinstance(stats, PhaseStats):
        prefill = "n/a" if stats.prefill_s is None else f"{stats.prefill_s:.3f} s"
        thinking = "aucun" if stats.thinking_s is None else f"{stats.thinking_s:.3f} s"
        lines.append(f"prefill phase     : {prefill}")
        lines.append(f"thinking          : {thinking}")
        if tool_calls > 0:
            lines.append(f"tools             : {tool_calls}")
        lines.append(f"TTFT (1er content): {ttft}")
    else:
        lines.append(f"TTFT (prefill)    : {ttft}")
    decode_rate = (
        stats.decode_tokens_per_s
        if isinstance(stats, PhaseStats)
        else stats.generation_tokens_per_s
    )
    global_rate = (
        stats.completion_tokens / stats.total_s
        if stats.completion_tokens and stats.total_s and stats.total_s > 0
        else math.nan
    )
    lines.extend(
        [
            f"génération span   : {span}",
            f"débit prefill     : {_rate(stats.prefill_tokens_per_s)}",
            f"débit décode      : {_rate(decode_rate)}",
            f"débit global      : {_rate(global_rate)}",
            f"total             : {total}",
        ]
    )
    return "\n".join(lines)


def _fmt_duration(seconds: float | None) -> str:
    """Formate une durée en ``[h:]mm:ss.dd`` (2 décimales), ``n/a`` si absente.

    Args:
        seconds: Durée en secondes, ou ``None``.

    Returns:
        Exemples : ``0:07.64`` (7,64 s), ``1:01:11.20`` (1 h 1 min 11,2 s).
    """
    if seconds is None:
        return "n/a"
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{int(hours)}:{int(minutes):02d}:{secs:05.2f}"
    return f"{int(minutes)}:{secs:05.2f}"


def format_stats_line(stats: ChatStats | None, tool_calls: int = 0) -> str:
    """Résumé condensé sur une ligne des métriques (mode discret, gris).

    Args:
        stats: Métriques de la dernière réponse, ou ``None``.
        tool_calls: Appels d'outils exécutés pendant le tour utilisateur
            (compteur client, PRD-009) ; le segment ``tools X`` n'apparaît
            que si ``> 0``, après ``thinking``.

    Returns:
        Exemple : ``0:07.64 · prefill 0:00.27 · thinking 0:00.61 · in 29 /
        out 71 tok · 10.1 tok/s``. Le ``tok/s`` est la vélocité de **décode**
        (fenêtre post-prefill, TICKET-17) : ``n/a`` si la fenêtre est non
        mesurable (réponse en un chunk). Pour une
        :class:`~ai_studio.katia.chat.PhaseStats`, les segments prefill/thinking
        sont inclus (``—`` si pas de pensée).
    """
    if stats is None:
        return "aucune métrique disponible"
    prompt = "?" if stats.prompt_tokens is None else str(stats.prompt_tokens)
    completion = (
        "?" if stats.completion_tokens is None else str(stats.completion_tokens)
    )
    # Vélocité de décode (fenêtre post-prefill) : TICKET-17 ; le débit global
    # vit dans le panneau /verbose on sous libellé explicite.
    rate = (
        stats.decode_tokens_per_s
        if isinstance(stats, PhaseStats)
        else stats.generation_tokens_per_s
    )
    speed = "n/a" if math.isnan(rate) else f"{rate:.1f} tok/s"
    parts = [_fmt_duration(stats.total_s)]
    if isinstance(stats, PhaseStats):
        parts.append(f"prefill {_fmt_duration(stats.prefill_s)}")
        thinking = "—" if stats.thinking_s is None else _fmt_duration(stats.thinking_s)
        parts.append(f"thinking {thinking}")
        if tool_calls > 0:
            parts.append(f"tools {tool_calls}")
    parts.append(f"in {prompt} / out {completion} tok")
    parts.append(speed)
    return " · ".join(parts)


def _print_stats(
    stats: ChatStats | None, *, verbose: bool, tool_calls: int = 0
) -> None:
    """Affiche les métriques : encadré complet ou ligne discrète selon ``verbose``.

    Args:
        stats: Métriques à afficher, ou ``None`` si aucune requête récente.
        verbose: ``True`` pour l'encadré complet, ``False`` pour la ligne
            condensée grise sous la réponse.
        tool_calls: Appels d'outils exécutés pendant le tour utilisateur
            (compteur client, PRD-009), transmis au rendu des stats.
    """
    if verbose:
        _console.print(
            Panel.fit(
                format_stats(stats, tool_calls=tool_calls),
                title="metrics",
                title_align="left",
                border_style="dim",
            )
        )
    else:
        _console.print(
            Text(format_stats_line(stats, tool_calls=tool_calls), style="dim")
        )


def _cmd_save(session: ChatSession, line: str) -> None:
    """Commande REPL ``/save [nom]`` : persiste la conversation en JSON.

    Args:
        session: Session de chat à persister.
        line: Ligne saisie, nom de fichier éventuel inclus.
    """
    parts = line.split(maxsplit=1)
    name = parts[1].strip() if len(parts) > 1 else None
    try:
        path = save_session(session, name=name)
    except ChatError as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return
    _console.print(
        Text(
            f"✓ Conversation sauvegardée : {path}. "
            "(Refais /load pour rafraîchir la liste.)",
            style="green",
        )
    )


#: Bloc d'attestation (tag fixe généré système) : correspondance exacte, aucun
#: faux positif possible (PRD-003).
_ATTESTATION_RE = re.compile(
    r"<image_attestation>.*?</image_attestation>\n?", re.DOTALL
)


def _strip_attestation(content: str) -> str:
    """Retire les blocs ``<image_attestation>`` d'un contenu assistant.

    Le bloc reste intact dans l'historique stocké (c'est ce qui a réellement
    été passé au modèle) ; il n'apporte aucune valeur à l'affichage et est viré
    **sans mention** (décision utilisateur 2026-12-13, PRD-003).

    Args:
        content: Contenu assistant brut (bloc éventuellement préfixé).

    Returns:
        Contenu privé des blocs d'attestation (et de leur ligne suivante).
    """
    return _ATTESTATION_RE.sub("", content)


def _recap_lines(history: list[ChatMessage]) -> list[tuple[str, str]]:
    """Retourne le dernier échange (rôle, texte intégral) pour le récap ``/load``.

    Règles : historique se terminant par un assistant → les deux derniers
    messages ; se terminant par un user sans réponse → ce message seul ;
    moins de deux messages → ce qui existe. Le texte est rendu **intégralement**
    (retours à la ligne conservés) : rich le replie sur la largeur du terminal,
    rien n'est tronqué — le récap doit permettre de savoir exactement ce qui a
    été dit. Les blocs ``<image_attestation>`` des messages assistant sont
    retirés à l'affichage (historique stocké intact, PRD-003).

    Args:
        history: Historique restauré de la session.

    Returns:
        Paires ``(étiquette, texte complet)`` pour affichage, liste vide si vide.
    """
    if not history:
        return []
    tail = history[-1:]
    if history[-1].role == "assistant" and len(history) >= 2:
        tail = history[-2:]
    labels = {
        "user": "vous>",
        "assistant": "assistant>",
        "system": "system>",
        "tool": "outil>",
    }
    lines: list[tuple[str, str]] = []
    for message in tail:
        content = (
            _strip_attestation(message.content)
            if message.role == "assistant"
            else message.content
        )
        lines.append((labels.get(message.role, message.role), content))
    return lines


def _cmd_load(
    session: ChatSession,
    line: str,
    listed: list[str],
    *,
    factory: ProviderFactory | None = None,
    provider_id: str | None = None,
) -> None:
    """Gère ``/load [nom|indice]`` : liste, ou restaure une conversation.

    Le listing est numéroté (1-based, plus récent d'abord) et mémorisé dans
    ``listed`` ; les indices entiers sont résolus contre cette liste mémorisée
    (un ``/save`` entre-temps ne décale pas les indices vus par l'utilisateur).
    Le nom exact garde la priorité sur un indice homonyme.

    Args:
        session: Session de chat mutée en cas de restauration réussie.
        line: Ligne REPL complète (commande + argument facultatif).
        listed: Noms de la dernière liste, mutés en place par le listing.
        factory: Fabrique providers (réapplique le thinking canonique restauré).
        provider_id: Provider courant (pour le modèle affiché et le thinking).
    """
    parts = line.split()
    if len(parts) == 1:
        infos = list_sessions()
        listed[:] = [info.name for info in infos]
        if not infos:
            _console.print("[yellow]Aucune conversation sauvegardée.[/]")
            return
        for index, info in enumerate(infos, start=1):
            date = info.saved_at or "date inconnue"
            _console.print(f"  [bold cyan]{index}. {info.name}[/] — {date}")
        return
    arg = parts[1]
    name: str | None = None
    try:
        if chat_path(arg).exists():
            name = arg
    except ChatError:
        name = None
    if name is None and arg.isdigit():
        if not listed:
            _err_console.print(
                Text("✗ Erreur : liste vide — fais /load d'abord.", style="bold red")
            )
            return
        index = int(arg)
        if not 1 <= index <= len(listed):
            _err_console.print(
                Text(
                    f"✗ Erreur : indice {index} hors liste ({len(listed)} disponibles).",
                    style="bold red",
                )
            )
            return
        name = listed[index - 1]
    if name is None:
        name = arg  # load_session signalera « introuvable »
    try:
        load_session(session, name)
    except ChatError as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return
    adapter = None
    spec = None
    if factory is not None and provider_id is not None:
        spec = factory.catalog.get(provider_id)
        adapter = get_adapter(spec)
    if adapter is not None and adapter.current_model_supported and spec is not None:
        try:
            current = adapter.current_model(spec, session.token)
        except ChatError:
            model_label = "inconnu (serveur injoignable)"
        else:
            model_label = current if current is not None else "aucun modèle chargé"
    else:
        model_label = session.model
    if factory is not None and provider_id and session.thinking is not None:
        try:
            factory.apply_thinking(
                session, provider_id, session.model, thinking=session.thinking
            )
        except ProviderConfigError as exc:
            _console.print(Text(f"  thinking non réappliqué : {exc}", style="yellow"))
    _console.print(
        Text(
            f"✓ Conversation « {name} » restaurée "
            f"({len(session.history)} messages, modèle {model_label}).",
            style="green",
        )
    )
    for label, text in _recap_lines(session.history):
        label_style = {
            "vous>": "bold cyan",
            "assistant>": "bold magenta",
        }.get(label, "bold yellow")
        _console.print(
            Text(f"  {label} ", style=label_style),
            Text(text, style="dim"),
            sep="",
            highlight=False,
        )


def _cmd_set(
    session: ChatSession,
    line: str,
    *,
    factory: ProviderFactory | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
) -> None:
    """Commande REPL ``/set`` : réglages de session à la volée.

    Args:
        session: Session de chat à régler (ou à afficher, sans argument).
        line: Ligne saisie, paramètre et valeur éventuels inclus.
        factory: Fabrique providers (thinking canonique via le descripteur).
        provider_id: Provider courant (``GET /settings`` réservé à ``polystrata``).
        model_id: Modèle courant (descripteur thinking).
    """
    parts = line.split()
    if len(parts) == 1:
        defaults: dict[str, Any] | None = None
        if factory is not None and provider_id is not None:
            spec = factory.catalog.get(provider_id)
            adapter = get_adapter(spec)
            if adapter.shared_defaults_supported:
                try:
                    defaults = adapter.shared_defaults(session)
                except ChatError:
                    defaults = None
        _console.print(Text(format_settings(session, defaults)))
        return
    if len(parts) != 3:
        _err_console.print(
            Text(
                "✗ Usage : /set <paramètre> <valeur> "
                "(temperature, thinking, max_tokens, timeout, max_history).",
                style="bold red",
            )
        )
        return
    name = parts[1].strip().lower()
    if name == "thinking":
        if factory is None or provider_id is None or model_id is None:
            _err_console.print(
                Text(
                    "✗ Erreur : thinking non réglable hors session provider.",
                    style="bold red",
                )
            )
            return
        try:
            applied = factory.apply_thinking(
                session, provider_id, model_id, thinking=parts[2]
            )
        except ProviderConfigError as exc:
            _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
            return
        if applied is None:
            _console.print(
                Text("✓ thinking : non supporté par ce modèle.", style="yellow")
            )
        else:
            _console.print(Text(f"✓ thinking = {applied}", style="green"))
        return
    try:
        message = apply_setting(session, parts[1], parts[2])
    except ChatError as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return
    _console.print(Text(f"✓ {message}", style="green"))


def _cmd_model(
    session: ChatSession,
    line: str,
    *,
    list_models_fn: Callable[[], list[Any]] | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
) -> None:
    """Commande REPL ``/model`` : liste les modèles du provider courant (lecture seule).

    Args:
        session: Session de chat (fournit le modèle courant).
        line: Ligne saisie, commande et cible éventuelle incluses.
        list_models_fn: Inventaire du provider courant
            (``ProviderFactory.list_models`` — descripteurs normalisés).
        provider_id: Provider courant (affiché).
        model_id: Modèle courant (affiché).
    """
    parts = line.split(maxsplit=1)
    target = parts[1].strip() if len(parts) > 1 else ""
    if target:
        _console.print(
            Text(
                "  Bascule à chaud non disponible en v1 — relancer avec "
                f"--model {target} (ou modifier default_model dans settings.toml).",
                style="yellow",
            )
        )
    if list_models_fn is None:
        _err_console.print(
            Text("✗ Erreur : provider courant inconnu.", style="bold red")
        )
        return
    try:
        models = list_models_fn()
    except (ProviderConfigError, ProviderUnavailableError) as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return
    label = provider_id or "?"
    current = model_id or session.model
    _console.print(Text(f"  provider : {label} · modèle : {current}", style="dim"))
    for entry in models:
        ident = getattr(entry, "id", str(entry))
        loaded = bool(getattr(entry, "loaded", False))
        if ident == current or loaded:
            _console.print(f"  [green]✓[/] {ident}")
        else:
            _console.print(f"    {ident}")


def _keep_partial(session: ChatSession, partial: list[str]) -> None:
    """Conserve une réponse partielle interrompue dans l'historique, marquée.

    Le message utilisateur a déjà été ajouté par :func:`send_events` au début de
    la requête ; on ajoute ici le message assistant tronqué suivi du marqueur
    ``(interrompu)``, sans doublon ni stats trompeuses.

    Args:
        session: Session de chat dont l'historique est complété.
        partial: Deltas de contenu reçus avant l'interruption (peut être vide).
    """
    text = "".join(partial).rstrip()
    marked = f"{text} (interrompu)" if text else "(interrompu)"
    session.history.append(ChatMessage("assistant", marked))
    session.last_stats = None


#: Étiquettes de bloc : leur largeur en colonnes est la colonne de départ du
#: premier delta (:class:`_BlocStream`, PRD-014).
_LABEL_ASSISTANT = "assistant> "
_LABEL_PENSEE = "pensee> "


class _BlocStream:
    """Rend un bloc streamé sans coupure de mot en milieu de mot (PRD-014).

    Les deltas arrivent par fragments arbitraires (souvent mi-mot) : rich
    replie chaque ``print(..., end="")`` indépendamment depuis la colonne 0,
    alors que le curseur du terminal est en milieu de ligne — cause des
    coupures de mots. Ici les fragments sont mis en tampon et seul le texte se
    terminant à une frontière sûre (mot suivi d'un espace/retour, ou fin de
    flux via :meth:`flush`) est imprimé ; la colonne courante est suivie
    (largeur des cellules via :func:`rich.cells.cell_len`, CJK inclus) pour
    insérer les retours à la ligne **avant** le bord droit : le terminal n'a
    jamais à replier lui-même, donc jamais à couper un mot. Seuls les mots
    plus longs que la largeur sont coupés (inévitable, PRD §5.2) ; les mots
    sont écrits seuls (sans espace final) pour que rich ne rogne jamais un
    bord de repliage.

    Attributes:
        _console: Console cible (sa ``width`` est lue dynamiquement — resize).
        _style: Style appliqué au corps du bloc (``""`` pour le contenu).
        _col: Colonne courante du curseur terminal.
        _pending: Tampon de texte en attente d'une frontière sûre.
        _plein: Ligne exactement pleine (dernier atteint) : le retour à la
            ligne est différé jusqu'à la suivante, pour ne pas dépendre du
            wrap différé (DECAWM) du terminal.
    """

    def __init__(self, console: Console, style: str, start_col: int) -> None:
        self._console = console
        self._style = style
        self._col = start_col
        self._pending = ""
        self._plein = False

    def feed(self, text: str) -> None:
        """Ajoute un delta au tampon et imprime le préfixe sûr.

        Args:
            text: Delta reçu du flux SSE (fragment arbitraire).
        """
        self._pending += text
        self._emit_complete()

    def flush(self) -> None:
        """Imprime le reste du tampon (fin de bloc, fin de tour, interruption)."""
        if self._pending:
            self._emit_wrapped(self._pending)
            self._pending = ""

    def _emit_complete(self) -> None:
        """Imprime les unités complètes, rétient le dernier mot incomplet.

        Une unité = un mot suivi de la suite d'espaces/retours qui le termine ;
        un mot en fin de tampon sans whitespace suivant est rétenu (il pourrait
        se prolonger au delta suivant).
        """
        buf = self._pending
        end = 0
        i = 0
        while i < len(buf):
            j = i
            while j < len(buf) and not buf[j].isspace():
                j += 1
            if j == len(buf):
                break  # mot incomplet en fin de tampon : attendre la suite
            k = j
            while k < len(buf) and buf[k].isspace():
                k += 1
            self._emit_unit(buf[i:k])
            i = k
            end = k
        self._pending = buf[end:]

    def _emit_unit(self, unit: str) -> None:
        """Imprime une unité (mot + espaces/retours suivants), en repliant aux bords.

        Le mot est écrit **seul** : rich ne replie ni ne rogne un texte ≤ largeur
        terminé par un caractère non-espace, donc le suivi de colonne reste exact
        (un espace final en bord de repliage serait rogner par rich — cas observé).
        Les espaces suivants sont écrits s'ils tiennent sur la ligne courante
        (un espace tient toujours tant que la ligne n'est pas exactement pleine) ;
        sur ligne exactement pleine (_plein), l'espace serait en tête de la ligne
        suivante : on le supprime (retour à la ligne explicite au mot suivant) ;
        les retours à la ligne sont émis tels quels.
        """
        i = 0
        while i < len(unit) and not unit[i].isspace():
            i += 1
        word, ws = unit[:i], unit[i:]
        if word:
            self._emit_wrapped(word)
        for ch in ws:
            if ch == "\n":
                self._newline()
            elif not self._plein and self._col + cell_len(ch) <= self._console.width:
                self._write(ch)

    def _emit_wrapped(self, text: str) -> None:
        """Écrit ``text`` en insérant un retour à la ligne s'il déborde de la ligne.

        Les textes plus longs que la largeur sont pré-découpés en morceaux
        ≤ largeur (:func:`rich.cells.chop_cells`) : rich ne replie jamais —
        sinon ses frontières de repliage (granularité de cellules, CJK)
        divergent du suivi de colonne linéaire et le rendu déborde.
        """
        width = self._console.width
        for segment in chop_cells(text, width):
            if self._plein or (self._col > 0 and self._col + cell_len(segment) > width):
                self._newline()
            self._write(segment)

    def _write(self, text: str) -> None:
        """Imprime ``text`` sans retour à la ligne et met à jour la colonne."""
        self._console.print(Text(text, style=self._style), end="", highlight=False)
        total = self._col + cell_len(text)
        self._col = total % self._console.width
        if total > 0 and total % self._console.width == 0:
            self._plein = True  # ligne exactement pleine

    def _newline(self) -> None:
        """Ferme la ligne courante et remet la colonne à zéro."""
        self._console.print()
        self._col = 0
        self._plein = False


def _render_turn(
    session: ChatSession,
    events: Iterator[StreamEvent],
    *,
    stream: bool,
    show_extra: bool,
) -> bool:
    """Rend un tour SSE par blocs (TICKET-16) ; ``True`` si interrompu (Ctrl-C).

    Chaque changement de phase ferme le bloc courant et ouvre un bloc
    étiqueté — ``pensee> `` (gras jaune, corps ``dim italic``) pour le
    raisonnement, ``assistant> `` (gras magenta) pour la réponse ; un flux
    entrelacé (r→c→r→c) produit donc deux blocs de chaque. Le rendu passe par
    :class:`_BlocStream` (PRD-014) : aucun mot n'est coupé en milieu de mot
    (sauf mot plus long que la largeur). Le spinner
    ``prefill…``/``thinking… <durée>`` ne tourne que tant qu'aucun chunk
    n'est arrivé ; si ``show_extra`` est faux, le raisonnement n'est pas
    affiché et le spinner conserve l'indication durée (T12). Les événements
    ``tool_call`` sont consommés silencieusement : les appels sont rendus
    après le tour (JSON complet — PRD-008) et le spinner s'arrête (génération
    en cours).

    Interruption : générateur fermé (connexion HTTP libérée), tampon flushé,
    réponse partielle conservée dans l'historique et marquée ``(interrompu)``.

    Args:
        session: Session de chat dont l'historique est complété en cas
            d'interruption.
        events: Générateur d'événements du tour (:func:`send_events`).
        stream: ``True`` pour afficher les deltas au fil de l'eau.
        show_extra: Affiche ou masque le raisonnement streamé.

    Returns:
        ``True`` si le tour a été interrompu par l'utilisateur.
    """
    status: Status | None = None
    if stream:
        status = _console.status(Text("prefill…", style="bold cyan"), spinner="dots")
        status.start()
    reasoning_started: float | None = None
    phase: str | None = None
    bloc: _BlocStream | None = None
    partial: list[str] = []

    def _fermer_bloc() -> None:
        """Flush le bloc ouvert éventuel puis le ferme (retour à la ligne)."""
        nonlocal bloc
        if bloc is not None:
            bloc.flush()
            _console.print()
            bloc = None

    try:
        for event in events:
            if not event.text:
                continue
            if event.phase == "tool_call":
                # Rendu après le tour (appels complets — PRD-008) ; le spinner
                # s'arrête : la génération est en cours.
                if status is not None:
                    status.stop()
                    status = None
                continue
            if event.phase != phase:
                _fermer_bloc()
                phase = event.phase
                visible = event.phase == "content" or (
                    event.phase == "reasoning" and show_extra
                )
                if visible:
                    if status is not None:
                        status.stop()
                        status = None
                    if event.phase == "reasoning":
                        label, style = _LABEL_PENSEE, "bold yellow"
                        bloc = _BlocStream(_console, "dim italic", len(label))
                    else:
                        label, style = _LABEL_ASSISTANT, "bold magenta"
                        bloc = _BlocStream(_console, "", len(label))
                    _console.print(Text(label, style=style), end="")
            if event.phase == "reasoning":
                if show_extra:
                    assert bloc is not None  # invariant : bloc ouvert juste avant
                    bloc.feed(event.text)
                elif status is not None:
                    # show_extra=False : indication durée comme en T12.
                    if reasoning_started is None:
                        reasoning_started = time.perf_counter()
                    elapsed = time.perf_counter() - reasoning_started
                    status.update(Text(f"thinking… {elapsed:.1f} s", style="bold cyan"))
                continue
            partial.append(event.text)
            assert bloc is not None  # invariant : bloc ouvert juste avant
            bloc.feed(event.text)
    except KeyboardInterrupt:
        close = getattr(events, "close", None)
        if callable(close):
            close()  # ferme le générateur : connexion HTTP libérée
        if status is not None:
            status.stop()
        if bloc is not None:
            bloc.flush()  # mot incomplet flushé avant le marqueur
        _console.print(Text(" (interrompu)", style="dim"))
        _keep_partial(session, partial)
        return True
    if status is not None:
        status.stop()
    _fermer_bloc()
    return False


def _tool_name(call: dict[str, Any]) -> str:
    """Extrait le nom de l'outil d'un appel OpenAI (``"?"`` si absent)."""
    function = call.get("function")
    function = function if isinstance(function, dict) else {}
    raw_name = function.get("name")
    return raw_name if isinstance(raw_name, str) and raw_name else "?"


def _tool_arguments(call: dict[str, Any]) -> str:
    """Extrait les arguments (texte JSON) d'un appel OpenAI (``""`` si absents)."""
    function = call.get("function")
    function = function if isinstance(function, dict) else {}
    raw_args = function.get("arguments")
    return raw_args if isinstance(raw_args, str) else ""


def _tool_spinner_label(count: int, name: str) -> str:
    """Label du spinner de phase tools : ``tool call (X): <nom>`` (PRD-009).

    Args:
        count: Compteur cumulatif d'appels du tour utilisateur.
        name: Nom de l'outil en cours d'exécution.

    Returns:
        Le label évolutif du spinner (route A, PRD-009).
    """
    return f"tool call ({count}): {name}"


def _render_tool_result(result: str) -> None:
    """Rend un résultat d'outil (gabarit ``→`` dim, troncature 3 lignes).

    Les résultats longs (plus de :data:`_TOOL_RESULT_DISPLAY_LINES` lignes)
    sont tronqués aux premières lignes + marqueur ``… [+N lignes]`` (dim) ;
    l'intégralité reste dans l'historique — la troncature est visuelle
    (PRD-009). Les erreurs gardent le gabarit ``✗`` (rouge gras). Le rendu
    est ``highlight=False`` : une sortie d'outil est une donnée, pas du code.

    Args:
        result: Résultat complet renvoyé par l'outil.
    """
    if result.startswith("Erreur"):
        condensed = " ".join(result.split())
        if len(condensed) > 100:
            condensed = condensed[:99] + "…"
        _err_console.print(Text(f"✗ {condensed}", style="bold red"))
        return
    lines = result.split("\n")
    if len(lines) <= _TOOL_RESULT_DISPLAY_LINES:
        _console.print(Text(f"→ {result}", style="dim"), highlight=False)
        return
    shown = lines[:_TOOL_RESULT_DISPLAY_LINES]
    hidden = len(lines) - _TOOL_RESULT_DISPLAY_LINES
    text = Text(style="dim")
    text.append(f"→ {shown[0]}\n")
    for line in shown[1:]:
        text.append(f"  {line}\n")
    text.append(f"  … [+{hidden} lignes]")
    _console.print(text, highlight=False)


def _prompt_confirmation(prompt: str) -> str:
    """Prompt de confirmation HITL (TICKET-04 PRD-013) — thread principal.

    Injecté à :func:`ai_studio.core.confirm.demander_confirmation`. Posé sur le
    thread principal (contrainte PRD §3.3 : jamais depuis un thread worker). Une
    entrée interrompue (Ctrl-D / Ctrl-C) est traitée comme un refus (réponse
    vide → non affirmative).

    Args:
        prompt: texte du prompt à afficher.

    Returns:
        La réponse brute de l'utilisateur (vide si entrée interrompue).
    """
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        return ""


def _arguments_dict(arguments: str) -> dict[str, Any] | None:
    """Ré-analyse les arguments JSON d'un appel pour le prédicat de confirmation.

    Le gate HITL (TICKET-04) a besoin des arguments sous forme de dict (comme
    ``ToolFunc``) alors que le dispatch les reçoit en chaîne JSON. Retourne le
    dict, ou ``None`` si les arguments ne forment pas un objet JSON — le prédicat
    est alors sauté et :meth:`ai_studio.core.tools.ToolRegistry.execute` traduira
    l'erreur le cas échéant.

    Args:
        arguments: arguments d'un appel (chaîne JSON, éventuellement vide).

    Returns:
        Le dict des arguments, ``{}`` si chaîne vide, ou ``None`` si non-analysable.
    """
    texte = arguments.strip()
    if not texte:
        return {}
    try:
        decode = json.loads(texte)
    except json.JSONDecodeError:
        return None
    return decode if isinstance(decode, dict) else None


def _run_tool_call(
    call: dict[str, Any],
    *,
    verbose: bool,
    show_extra: bool,
    spinner: Status | None = None,
) -> str:
    """Exécute un appel d'outil ; rendu couplé à ``verbose`` (PRD-009).

    Le rendu est borné par ``show_extra`` (toggle « extra ») : désactivé,
    **aucun rendu** — l'appel s'exécute quand même. Activé, le détail dépend de
    ``verbose`` : activé → ligne d'appel ``⚙ <nom>(<arguments>)`` (gabarit
    C-005/PRD-008 inchangé) + résultat via :func:`_render_tool_result`
    (troncature 3 lignes) ; désactivé → trace simplifiée ``tool> <nom>``
    (arguments et résultat omis, conservés en historique).
    L'exécution est gardée par le registre de démo (timeout, validation —
    TICKET-01 PRD-008) ; une erreur n'est jamais propagée. Un tool sensible
    (prédicat :attr:`ai_studio.core.tools.ToolSpec.confirmation`, TICKET-04
    PRD-013) déclenche un prompt explicite « Confirmer (Oui/Non) : » sur le
    thread principal **avant** exécution ; un refus utilisateur est renvoyé au
    modèle sans exécuter le tool. La valeur de retour est toujours le résultat
    **complet** (la troncature est visuelle).

    Args:
        call: Appel complet au format OpenAI (``id``/``function``).
        verbose: ``True`` pour le rendu détaillé (sinon trace simplifiée).
        show_extra: ``True`` pour rendre l'appel (toggle « extra »).
        spinner: spinner de phase tools en cours (optionnel) ; suspendu pendant
            le prompt de confirmation puis relancé — le refresh du live display
            rich parasite sinon la saisie builtin ``input()`` (prompt et réponse
            illisibles).

    Returns:
        Le résultat complet (chaîne), que l'appelant ajoutera comme message
        ``tool``.
    """
    name = _tool_name(call)
    arguments = _tool_arguments(call)
    if show_extra:
        if verbose:
            _console.print(
                Text.assemble(
                    (f"⚙ {name}(", "bold cyan"),
                    (arguments, "dim"),
                    (")", "bold cyan"),
                )
            )
        else:
            # Trace simplifiée persistante — une ligne ``tool> <nom>`` visible
            # dans le fil entre les blocs de raisonnement (arguments et résultat
            # omis, conservés en historique).
            _console.print(Text(f"tool> {name}", style="bold cyan"))
    # Gate HITL (TICKET-04 PRD-013) : un tool sensible déclare un prédicat de
    # confirmation ; la demande est posée ici, sur le thread principal, AVANT
    # l'exécution en thread worker (contrainte PRD §3.3). Un refus utilisateur
    # est renvoyé au modèle sans exécuter le tool (aucune exception ne fuit).
    spec = _tools.get(name)
    if spec is not None and spec.confirmation is not None:
        args = _arguments_dict(arguments)
        if args is not None:
            description = spec.confirmation(args)
            if description is not None:
                # Suspendre le spinner pendant le prompt : le refresh du live
                # display rich parasite la saisie builtin ``input()`` (prompt et
                # réponse illisibles). ``Status`` est ``transient`` : ``stop()``
                # efface le rendu et ``start()`` le relance sans doublon.
                if spinner is not None:
                    spinner.stop()
                try:
                    confirmed = confirm.demander_confirmation(
                        description, _prompt_confirmation
                    )
                finally:
                    if spinner is not None:
                        spinner.start()
                if not confirmed:
                    return f"Action refusée par l'utilisateur : {description}"
    result = _tools.execute(name, arguments)
    if show_extra and verbose:
        _render_tool_result(result)
    return result


def _run_tool_round(
    session: ChatSession,
    calls: list[dict[str, Any]],
    *,
    stream: bool,
    verbose: bool,
    show_extra: bool,
) -> None:
    """Exécute une round d'appels tools et ajoute les messages ``tool``.

    Rendu borné par ``show_extra`` (toggle « extra », PRD-009) : désactivé,
    **aucun rendu** des appels (ni spinner) — ils s'exécutent quand même.
    Activé, le détail dépend de ``verbose`` : activé → rendu complet par appel
    (:func:`_run_tool_call`) ; désactivé + ``stream`` → spinner de phase tools
    **dédié** (route A) au label évolutif ``tool call (X): <nom>`` (X =
    compteur cumulatif), arrêté avant le tour de continuation. Chaque appel
    incrémente :attr:`ChatSession.last_tool_call_count` et son résultat est
    ajouté comme message ``tool`` (intégral — la troncature est visuelle).

    Args:
        session: Session de chat (historique complété, compteur incrémenté).
        calls: Appels d'outils de la round (format OpenAI).
        stream: ``True`` pour le spinner de phase (comme ``_render_turn``).
        verbose: Rendu complet des appels (sinon trace simplifiée + spinner).
        show_extra: ``True`` pour rendre les appels (toggle « extra »).
    """
    tool_status: Status | None = None
    if stream and not verbose and show_extra:
        tool_status = _console.status(
            Text("tool call…", style="bold cyan"), spinner="dots"
        )
        tool_status.start()
    try:
        for call in calls:
            session.last_tool_call_count += 1
            if tool_status is not None:
                tool_status.update(
                    Text(
                        _tool_spinner_label(
                            session.last_tool_call_count, _tool_name(call)
                        ),
                        style="bold cyan",
                    )
                )
            result = _run_tool_call(
                call, verbose=verbose, show_extra=show_extra, spinner=tool_status
            )
            call_id = call.get("id")
            session.history.append(
                ChatMessage(
                    "tool",
                    result,
                    tool_call_id=call_id if isinstance(call_id, str) else "",
                )
            )
    finally:
        if tool_status is not None:
            tool_status.stop()


def _ask(
    session: ChatSession,
    question: str,
    *,
    stream: bool,
    verbose: bool = False,
    show_extra: bool = True,
    transport: Callable[..., Iterator[Any]] | None = None,
) -> None:
    """Pose une question, affiche les phases puis la réponse et les métriques.

    Rendu par **blocs** par tour (:func:`_render_turn`, TICKET-16) et boucle
    tools gardée (PRD-008) : tant que le tour se termine sur
    ``finish_reason == "tool_calls"``, les appels sont exécutés localement
    (:func:`_run_tool_round`, registre de démo — timeout, validation) avec un
    rendu borné par ``show_extra`` et détaillé selon ``verbose`` (PRD-009 :
    extra off → aucun rendu ; extra on + verbose off → trace ``tool> <nom>`` +
    spinner ; extra on + verbose on → appels complets + résultats tronqués), les
    résultats ajoutés comme messages ``tool`` et la requête renvoyée (même
    tableau ``tools`` à chaque requête — préfixe stable, cache serveur). Au-
    delà du plafond (:data:`_MAX_AGENT_ITERATIONS`), erreur dédiée et retour
    au chat (jamais de boucle non bornée, C-003). Le nombre d'appels tools
    exécutés (cumulatif sur les rounds) est transmis aux stats (PRD-009).

    Args:
        session: Session de chat à utiliser.
        question: Texte de la question.
        stream: ``True`` pour afficher les deltas au fil de l'eau.
        verbose: Stats complètes plutôt que la ligne discrète.
        show_extra: Affiche ou masque le raisonnement streamé et la trace
            des tools (toggle ``/extra``, impact au tour suivant).
        transport: Transport normalisé du provider (``ProviderRuntime.stream``) ;
            ``None`` = :func:`send_events` OpenAI-compatible (tests).

    Ctrl-C pendant la génération : réponse partielle conservée dans
    l'historique et marquée ``(interrompu)``, retour au prompt sans traceback.

    Raises:
        ChatError: Si le serveur est injoignable ou renvoie une réponse vide.
    """
    images = detect_images(question)  # PRD-003 : les échecs ne coupent plus le tour
    if images:
        described = ", ".join(f"{item.path} ({item.format})" for item in images)
        _console.print(Text(f"  image : {described}", style="dim"))
        for item in images:
            if isinstance(item, ImageFailure):
                # Canal utilisateur déterministe (PRD-003) : le motif vient du
                # résultat d'analyse, pas du texte du modèle ; gabarit d'erreur
                # existant du REPL (C-005).
                _err_console.print(Text(f"✗ Erreur : {item.reason}", style="bold red"))

    def _send(text: str | None, imgs: list[Any] | None = None) -> Iterator[StreamEvent]:
        if transport is not None:
            return transport(session, text, images=imgs)
        return send_events(session, text, images=imgs)

    events: Iterator[StreamEvent] = _send(question, images)
    if _render_turn(session, events, stream=stream, show_extra=show_extra):
        return
    # Boucle tools (PRD-008) : exécution locale gardée des appels du tour.
    rounds = 0
    session.last_tool_call_count = 0  # compteur tools du tour (PRD-009)
    while session.last_finish_reason == "tool_calls" and session.last_tool_calls:
        if rounds >= _MAX_AGENT_ITERATIONS:
            _err_console.print(
                Text(
                    f"✗ Erreur : plafond d'itérations tools atteint "
                    f"({_MAX_AGENT_ITERATIONS}) — retour au chat.",
                    style="bold red",
                )
            )
            break
        rounds += 1
        _run_tool_round(
            session,
            session.last_tool_calls,
            stream=stream,
            verbose=verbose,
            show_extra=show_extra,
        )
        # Tour de continuation : pas de nouveau message utilisateur ; le champ
        # `tools` (session) est renvoyé à l'identique (préfixe stable).
        events = _send(None)
        if _render_turn(session, events, stream=stream, show_extra=show_extra):
            return
    _print_stats(
        session.last_stats, verbose=verbose, tool_calls=session.last_tool_call_count
    )


def _cmd_extra(session: ChatSession, line: str, current: bool) -> bool:
    """Commande REPL ``/extra`` : affichage extra (raisonnement streamé + trace des tools).

    ``on``/``off`` bascule l'affichage (impact au tour suivant, aucun redessin
    de l'écran) ; sans argument, affiche l'état courant **et** le niveau de
    réflexion en cours (réglé via ``/set thinking``, conservé tel quel — le
    toggle ne modifie jamais le raisonnement du modèle).

    Args:
        session: Session de chat (niveau ``thinking`` canonique lu, non modifié).
        line: Ligne saisie, argument éventuel inclus.
        current: État d'affichage courant.

    Returns:
        Le nouvel état d'affichage.
    """
    parts = line.split()
    arg = parts[1].lower() if len(parts) > 1 else ""
    if arg == "on":
        _console.print(
            "[green]✓[/] Affichage extra activé (à partir du prochain tour)."
        )
        return True
    if arg == "off":
        _console.print(
            "[green]✓[/] Affichage extra désactivé (à partir du prochain tour)."
        )
        return False
    # État d'une option : même gabarit que /verbose (ligne jaune Usage + actuel).
    state = "on" if current else "off"
    level = session.thinking or "défaut serveur"
    _console.print(
        f"[yellow]Usage : /extra on|off (actuel : affichage {state} "
        f"· niveau thinking : {level})[/]"
    )
    return current


def _cmd_tavily() -> None:
    """Commande REPL ``/tavily`` : affiche les crédits Tavily utilisés/disponibles.

    Va chercher l'usage **à la demande** (``GET /usage``) — aucun cumul local,
    aucune vérification d'état (PRD-011 §5.5, décision utilisateur 2026-12-15).
    Pas d'option : seul l'état des crédits est affiché.

    Erreurs (clé absente, quota, réseau) traduites par le client : message
    déterministe, jamais la clé.

    Forme réelle de ``GET /usage`` (mesurée, C-001) : ``key.limit`` peut valoir
    `null` (plans sans limite propre par clé, ex. Researcher) — la référence
    utilisés/limite est alors portée par le compte (``account.plan_usage`` /
    ``account.plan_limit``) ; repli sur ce niveau dans ce cas.
    """
    try:
        reponse = tavily.usage()
    except tavily.TavilyError as exc:
        _console.print(f"[red]✗ {exc}[/]")
        return
    cle = reponse.get("key")
    if not isinstance(cle, dict):
        _console.print("[yellow]Usage Tavily indisponible (réponse inattendue).[/]")
        return
    utilises = cle.get("usage")
    limite = cle.get("limit")
    if not isinstance(utilises, int) or not isinstance(limite, int):
        # Repli niveau compte : key.limit null → plan_usage/plan_limit.
        compte = reponse.get("account")
        if isinstance(compte, dict):
            utilises = compte.get("plan_usage")
            limite = compte.get("plan_limit")
    if not isinstance(utilises, int) or not isinstance(limite, int):
        _console.print("[yellow]Usage Tavily indisponible (réponse inattendue).[/]")
        return
    restants = limite - utilises
    _console.print(
        f"[green]✓[/] Tavily : [bold]{utilises}[/] / {limite} crédits utilisés "
        f"([bold]{restants}[/] disponibles)."
    )
    # Ventilation search/extract si la réponse l'expose (TICKET-03).
    details: list[str] = []
    recherche = cle.get("search_usage")
    extraction = cle.get("extract_usage")
    if isinstance(recherche, int):
        details.append(f"recherche : {recherche}")
    if isinstance(extraction, int):
        details.append(f"extraction : {extraction}")
    if details:
        _console.print(Text("  " + " · ".join(details), style="dim"))


def _message_fs_indispo() -> str:
    """Message discret affiché au REPL quand les tools filesystem sont absents.

    Distingue la plateforme non supportée (fail-closed, PRD-010 AI Studio) de la
    sandbox non configurée ou invalide sous Linux.

    Returns:
        Ligne de message destinée au REPL.
    """
    if not filesystem.sandbox_supported():
        plateforme = "Windows" if sys.platform == "win32" else sys.platform
        return (
            f"  filesystem : sandbox non supportée sur cette plateforme ({plateforme}) "
            "— utiliser WSL2 — tools filesystem indisponibles"
        )
    return (
        "  filesystem : sandbox non configurée ou invalide "
        "([sandbox] root dans ~/.config/ai-studio/settings.toml) — tools "
        "filesystem indisponibles"
    )


def _repl(
    session: ChatSession,
    *,
    stream: bool,
    verbose: bool = False,
    transport: Callable[..., Iterator[Any]] | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
    effective_model: str | None = None,
    factory: ProviderFactory | None = None,
) -> int:
    """Boucle interactive REPL jusqu'à ``/quit`` ou Ctrl-D/Ctrl-C.

    Args:
        session: Session de chat conservée entre les tours.
        stream: ``True`` pour streamer les réponses.
        verbose: État initial de ``/verbose`` (stats complètes).
        transport: Transport normalisé du provider (``ProviderRuntime.stream``).
        provider_id: Provider sélectionné (affiché sous le header).
        model_id: Modèle sélectionné (affiché sous le header).
        effective_model: Modèle réellement chargé, s'il diffère de l'alias.
        factory: Fabrique providers (commandes ``/model`` et ``/set thinking``).

    Returns:
        Code de retour processus (0 en sortie normale).
    """
    _console.print(_intro_panel())
    if provider_id is not None and model_id is not None:
        _print_chat_header(provider_id, model_id, effective_model)
    if not _web_actifs:
        # Mention discrète (PRD-011 §2.3) : jamais la clé, juste l'indispo.
        _console.print(
            Text(
                "  web : Tavily non configuré (TAVILY_API_KEY absente du .env) "
                "— tools web indisponibles",
                style="dim",
            )
        )
    if not _fs_actifs:
        # Mention discrète (PRD-013 §3.5) : juste l'indispo, jamais la racine.
        _console.print(Text(_message_fs_indispo(), style="dim"))
    # prompt_toolkit gère l'édition de ligne et l'historique ↑/↓ ; l'invite est
    # rendue par prompt_toolkit (couleur + largeur correctes), contrairement à
    # readline qui écrasait une invite imprimée séparément par rich. Multiligne
    # (PRD-014) : Entrée valide, Alt+Entrée insère un retour à la ligne.
    pt_session: PromptSession[str] = PromptSession(
        history=InMemoryHistory(),
        multiline=True,
        key_bindings=_make_repl_key_bindings(),
    )
    listed: list[str] = []  # ordre des noms de la dernière liste /load
    show_extra = True  # état initial de /extra (TICKET-16 ; renommé PRD-010)
    list_models_fn = (
        (lambda: factory.list_models(provider_id))
        if factory is not None and provider_id is not None
        else None
    )
    while True:
        try:
            _console.print()
            line = pt_session.prompt(PROMPT).strip()
        except (EOFError, KeyboardInterrupt):
            _console.print()
            return 0
        if not line:
            continue
        if line.startswith("/"):
            action = line.split()[0].lower()
            if action in {"/quit", "/exit"}:
                return 0
            if action == "/help":
                for command, description in COMMANDS.items():
                    _console.print(f"  [bold cyan]{command:<8}[/] {description}")
                _console.print(
                    "  [dim]Astuce : Alt+Entrée insère un retour à la ligne "
                    "(message multiligne).[/]"
                )
                continue
            if action == "/model":
                _cmd_model(
                    session,
                    line,
                    list_models_fn=list_models_fn,
                    provider_id=provider_id,
                    model_id=model_id,
                )
                continue
            if action == "/save":
                _cmd_save(session, line)
                continue
            if action == "/set":
                _cmd_set(
                    session,
                    line,
                    factory=factory,
                    provider_id=provider_id,
                    model_id=model_id,
                )
                continue
            if action == "/load":
                _cmd_load(
                    session, line, listed, factory=factory, provider_id=provider_id
                )
                continue
            if action == "/reset":
                session.reset()
                _console.print("[green]✓[/] Historique vidé.")
                continue
            if action == "/stats":
                _print_stats(
                    session.last_stats,
                    verbose=verbose,
                    tool_calls=session.last_tool_call_count,
                )
                continue
            if action == "/verbose":
                parts = line.split()
                arg = parts[1].lower() if len(parts) > 1 else ""
                if arg == "on":
                    verbose = True
                    _console.print("[green]✓[/] Stats complètes activées.")
                elif arg == "off":
                    verbose = False
                    _console.print("[green]✓[/] Stats discrètes activées.")
                else:
                    state = "on" if verbose else "off"
                    _console.print(
                        f"[yellow]Usage : /verbose on|off (actuel : {state})[/]"
                    )
                continue
            if action == "/extra":
                show_extra = _cmd_extra(session, line, show_extra)
                continue
            if action == "/tavily":
                _cmd_tavily()
                continue
            _console.print(
                Text(f"Commande inconnue : {action} (voir /help)", style="yellow")
            )
            continue
        try:
            _ask(
                session,
                line,
                stream=stream,
                verbose=verbose,
                show_extra=show_extra,
                transport=transport,
            )
        except ChatError as exc:
            _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
    return 0


def _cmd_chat(args: argparse.Namespace) -> int:
    """Sous-commande ``chat`` : one-shot si une question est fournie, sinon REPL."""
    try:
        catalog = load_providers_config()
        factory = ProviderFactory(catalog, default_model="", require_api_keys=True)
        provider_id, model_id = factory.resolve(
            provider=args.provider, model=args.model
        )
        session = factory.build_session(
            "chatbot",
            provider=provider_id,
            model=model_id,
            system_prompt=args.system,
            max_history=args.max_history,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            thinking=args.thinking,
        )
    except (ProviderConfigError, ProviderUnavailableError) as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return 1
    # PRD-008 : tools de démo enregistrés au démarrage (REPL et one-shot) —
    # même payload à chaque requête (préfixe stable → cache serveur).
    session.tools = _tools.tools_payload()
    _print_degradations(factory.degradations())
    stream = not args.no_stream
    spec = catalog.get(provider_id)
    try:
        if spec.lifecycle == "managed":
            with _console.status("[dim]préparation du provider…[/dim]"):
                factory.ensure_ready(
                    [provider_id], models_by_provider={provider_id: model_id}
                )
        else:
            factory.ensure_ready(
                [provider_id], models_by_provider={provider_id: model_id}
            )
    except (ProviderConfigError, ProviderUnavailableError) as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        factory.stop()
        return 1
    factory.resolve_effective_models({"chatbot": (provider_id, model_id)})
    effective_model = factory.effective_model(provider_id, model_id)
    transport = factory.runtime(provider_id).stream
    try:
        if args.question:
            _print_chat_header(provider_id, model_id, effective_model)
            _ask(
                session,
                args.question,
                stream=stream,
                verbose=args.verbose,
                transport=transport,
            )
            return 0
        return _repl(
            session,
            stream=stream,
            verbose=args.verbose,
            transport=transport,
            provider_id=provider_id,
            model_id=model_id,
            effective_model=effective_model,
            factory=factory,
        )
    finally:
        factory.stop()


def _cmd_models(args: argparse.Namespace) -> int:
    """Sous-commande ``models`` : liste les modèles disponibles d'un provider."""
    try:
        catalog = load_providers_config()
        factory = ProviderFactory(catalog, default_model="", require_api_keys=True)
        provider_id = args.provider or catalog.default
        result = factory.inventory_models(provider_id)
    except (ProviderConfigError, ProviderUnavailableError) as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return 1
    if result.error is not None:
        _err_console.print(Text(f"✗ Erreur : {result.error.message}", style="bold red"))
        return 1
    _console.print(Text(f"provider : {provider_id}", style="dim"))
    for descriptor in result.models:
        if descriptor.loaded:
            _console.print(f"  [green]✓[/] {descriptor.id}")
        else:
            _console.print(f"    {descriptor.id}")
    return 0


def _caps_summary(caps: Any) -> str:
    """Résumé lisible des capacités d'un provider (dont descripteur thinking)."""
    parts = [
        name
        for name in ("streaming", "tools", "usage", "seed", "temperature")
        if getattr(caps, name)
    ]
    thinking = caps.thinking
    if thinking is not None and thinking.supported:
        values = "/".join(thinking.values) or "aucune"
        desc = f"thinking({values}"
        if thinking.default:
            desc += f", défaut={thinking.default}"
        if thinking.request_param:
            desc += f", param={thinking.request_param}"
        desc += ")"
        parts.append(desc)
    elif thinking is not None:
        parts.append("thinking(non supporté)")
    return ", ".join(parts) or "—"


def _cmd_providers(args: argparse.Namespace) -> int:
    """Sous-commande ``providers`` : configuration résolue + source de chaque valeur."""
    try:
        explanations = explain_providers_config()
    except ProviderConfigError as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return 1
    for explanation in explanations:
        spec = explanation.spec
        suffix = "  (défaut)" if explanation.is_default else ""
        _console.print(
            Text(f"provider : {explanation.provider_id}{suffix}", style="bold")
        )
        values: list[tuple[str, str]] = [
            ("kind", spec.kind),
            ("base_url", spec.base_url),
            ("lifecycle", spec.lifecycle),
            ("default_model", spec.default_model or "—"),
            ("default_thinking", spec.default_thinking or "—"),
            ("api_key_env", spec.api_key_env or "—"),
            (
                "max_concurrent",
                str(spec.max_concurrent) if spec.max_concurrent is not None else "—",
            ),
            ("parallel", str(spec.parallel) if spec.parallel is not None else "—"),
            ("directory", spec.directory or "—"),
            ("command", " ".join(spec.command) if spec.command else "—"),
            ("probe_url", spec.probe_url or "—"),
            ("capacity_url", spec.capacity_url or "—"),
            ("check_models", str(spec.check_models).lower()),
            ("local", "—" if spec.local is None else str(spec.local).lower()),
            ("session_header", spec.session_header or "—"),
            ("capabilities", _caps_summary(spec.capabilities)),
            ("models", ", ".join(sorted(spec.models)) or "—"),
        ]
        for key, value in values:
            source = explanation.sources.get(key, "—")
            _console.print(Text(f"  {key:<16} = {value}  [{source}]"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construit le parser argparse complet (sous-commandes ``chat`` et ``models``).

    Returns:
        Parser prêt pour :meth:`argparse.ArgumentParser.parse_args`.
    """
    parser = argparse.ArgumentParser(
        prog="ai-studio katia",
        description="KatIA — chatbot d'AI Studio (one-shot ou REPL).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    chat = subparsers.add_parser("chat", help="Chatbot : one-shot ou REPL interactif.")
    chat.add_argument(
        "question",
        nargs="?",
        default=None,
        help="Question en one-shot ; absent → REPL.",
    )
    chat.add_argument(
        "--provider",
        default=None,
        help="Provider déclaré dans [providers] (défaut : [providers].default).",
    )
    chat.add_argument(
        "--model",
        default=None,
        help="Nom exact du modèle à utiliser (défaut : default_model du provider).",
    )
    chat.add_argument(
        "--thinking",
        default=None,
        help="Valeur canonique de thinking (ex. off, low, high).",
    )
    chat.add_argument("--system", default=None, help="Instruction système.")
    chat.add_argument(
        "--temperature", type=float, default=None, help="Température de génération."
    )
    chat.add_argument(
        "--max-tokens", type=int, default=None, help="Plafond de tokens générés."
    )
    chat.add_argument(
        "--max-history",
        type=int,
        default=DEFAULT_MAX_HISTORY,
        help="Messages user/assistant conservés (0 = historique complet).",
    )
    chat.add_argument(
        "--no-stream",
        action="store_true",
        help="Désactive le streaming (réponse en un bloc).",
    )
    chat.add_argument(
        "--verbose",
        action="store_true",
        help="Stats complètes sous chaque réponse (défaut : ligne discrète).",
    )

    models = subparsers.add_parser(
        "models", help="Liste les modèles disponibles d'un provider."
    )
    models.add_argument(
        "--provider",
        default=None,
        help="Provider déclaré dans [providers] (défaut : [providers].default).",
    )
    subparsers.add_parser(
        "providers",
        help="Affiche la configuration résolue des providers et la source des valeurs.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée CLI.

    Args:
        argv: Arguments de ligne de commande (``sys.argv[1:]`` par défaut).

    Returns:
        Code de retour processus : 0 succès, 1 erreur serveur, 2 usage invalide.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "chat":
            return _cmd_chat(args)
        if args.command == "models":
            return _cmd_models(args)
        if args.command == "providers":
            return _cmd_providers(args)
    except ChatError as exc:
        _err_console.print(Text(f"✗ Erreur : {exc}", style="bold red"))
        return 1
    parser.error(f"Commande inconnue : {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
