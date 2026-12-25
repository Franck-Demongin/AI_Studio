"""Outils du mode autonome : sommeil borné et conscience des ressources.

Deux tools (ETUDE-003 §3.2, poids « trivial ») ajoutés au registre de l'agent
autonome par-dessus forum + workspace (:func:`ai_studio.thering.runtime.poc_tools.build_registry`) :

- ``sleep_for`` — *self-scheduling* (§5.0) : l'agent choisit lui-même la durée
  de son sommeil, **bornée** par l'orchestrateur (:attr:`ResourceState.max_sleep_s`).
  Le tool ne dort plus (PRD-016/T01) : il **signale** une demande de réveil différé
  (:attr:`ResourceState.sleep_request_s`) que l'orchestrateur honorera. Dormir
  évite l'idle coûteux en tokens, pas l'historique (§3.3).
- ``usage`` — conscience des ressources (cf. Conway ``check_credits``, §2.2) :
  expose le :class:`~ai_studio.thering.runtime.budget.Budget` que le PoC d'ETUDE-002 rendait
  invisible — tokens consommés vs seuil de mort, tours, wakes used/max, temps
  écoulé vs limite.

Le sommeil n'est plus exécuté dans le tour : la demande est posée dans
:attr:`ResourceState.sleep_request_s` et consommée par l'orchestrateur.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ai_studio.core.tools import ToolSpec
from ai_studio.thering.runtime.budget import Budget

#: Callable de sommeil (défaut : :func:`time.sleep` ; injectable pour les tests).
SleepFn = Callable[[float], None]


@dataclass
class ResourceState:
    """Ressources d'un agent autonome (état mutable partagé avec les tools).

    Attributes:
        budget: budget dur de l'agent (compteurs tokens/tours).
        author: handle de l'agent (clé du budget).
        death_threshold: seuil de mort en tokens (``None`` = pas de mort,
            arrêt sec classique). Sous la borne dure de la fenêtre.
        max_wakes: plafond d'activations (réveils) du run.
        wakes_used: wakes déjà consommés (posé par la boucle d'éveil).
        time_limit_s: limite temporelle wall-clock du run (``None`` = aucune).
        max_sleep_s: durée maximale d'un ``sleep_for`` (borné orchestrateur).
        sleep_request_s: demande de réveil différé posée par ``sleep_for``
            (secondes) ; lue et consommée par l'orchestrateur au réveil suivant.
        started_at: horodatage monotone du début du run.
        sleep_fn: callable de sommeil (injectable pour les tests ; plus appelé
            par ``sleep_for``, conservé pour vérifier qu'il n'est pas invoqué).
    """

    budget: Budget
    author: str
    death_threshold: int | None = None
    max_wakes: int = 6
    wakes_used: int = 0
    time_limit_s: float | None = None
    max_sleep_s: float = 60.0
    sleep_request_s: float | None = None
    started_at: float = field(default_factory=time.monotonic)
    sleep_fn: SleepFn = time.sleep
    #: Horloge des limites temporelles (PRD-018/T09) : synchronisée par
    #: l'orchestrateur sur la sienne pour que ``elapsed_s`` soit testable et
    #: cohérente avec l'horloge injectée du ``Lifecycle``.
    now_fn: Callable[[], float] = field(default=time.monotonic)

    def elapsed_s(self) -> float:
        """Temps wall-clock écoulé depuis le début du run (secondes)."""
        return self.now_fn() - self.started_at

    def reset_start(self, now: float | None = None) -> None:
        """Règle l'origine de la limite temporelle (naissance de l'agent).

        PRD-018/T09 : ``time_limit_s`` doit courir à partir de la **première
        activation** (naissance), non de la fabrication. Appelé par
        ``Lifecycle.wake`` au ``init``.
        """
        self.started_at = self.now_fn() if now is None else now

    def tokens_used(self) -> int:
        """Tokens consommés par l'agent (prompt + complétion)."""
        return self.budget.usage_snapshot(self.author).total_tokens


def urgency_tier(remaining: int, threshold: int) -> str:
    """Palier d'urgence selon la part de budget de vie restant.

    Source unique de la graduation (PRD-016/T05) : utilisée à la fois par le tool
    ``usage`` et par le prompt de réveil
    (:meth:`ai_studio.thering.lifecycle.Lifecycle._resource_status`), pour n'avoir qu'**une
    seule sémantique** de données de survie. Graduation à 3 paliers (calquée sur
    Conway, adaptée au budget de tokens) : NORMAL (> 50 % restant), BAS (20–50 %),
    CRITIQUE (≤ 20 %).

    Args:
        remaining: tokens de vie restants avant le seuil de mort.
        threshold: seuil de mort en tokens.

    Returns:
        ``"NORMAL"``, ``"BAS"`` ou ``"CRITIQUE"``.
    """
    share = remaining / threshold if threshold else 0.0
    if share > 0.5:
        return "NORMAL"
    if share > 0.2:
        return "BAS"
    return "CRITIQUE"


def _sleep_for(state: ResourceState, args: dict[str, Any]) -> str:
    """Tool ``sleep_for`` : cession de la main + demande de réveil différé.

    Le tool n'exécute **plus** le sommeil (il ne bloque plus la boucle) : il pose
    ``state.sleep_request_s`` que l'orchestrateur lit pour programmer le prochain
    réveil. Le message est fidèle : ni compte de wakes périmé, ni « Tu peux
    continuer » (le ``yield`` clôt déjà le tour).

    Args:
        state: ressources de l'agent.
        args: arguments (``seconds`` requis, nombre > 0).

    Returns:
        Message de cession, ou refus/erreur déterministe.
    """
    seconds = args.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return "Erreur : paramètre « seconds » requis (nombre)."
    seconds = float(seconds)
    if seconds <= 0:
        return "Refusé : la durée de sommeil doit être strictement positive."
    if seconds > state.max_sleep_s:
        return (
            f"Refusé : sommeil trop long ({seconds:g} s > "
            f"{state.max_sleep_s:g} s maximum)."
        )
    state.sleep_request_s = seconds
    return f"Tu cèdes la main. Prochain réveil programmé dans {seconds:g} secondes."


def _usage(state: ResourceState) -> str:
    """Tool ``usage`` : conscience des ressources, alignée sur la source unique.

    Rend les **mêmes** données de survie que le prompt de réveil
    (:meth:`ai_studio.thering.lifecycle.Lifecycle._resource_status`) — tokens consommés /
    restant, palier d'urgence, wakes utilisés — plus le détail d'usage (tours,
    temps). Une seule sémantique (PRD-016/T05) : il lit l'état **courant** de
    l'orchestrateur, jamais un snapshot périmé.

    Args:
        state: ressources de l'agent.

    Returns:
        Photographie lisible des ressources consommées vs disponibles.
    """
    usage = state.budget.usage_snapshot(state.author)
    lignes = ["Ressources de l'agent :"]
    if state.death_threshold is None:
        lignes.append(
            f"- Tokens consommés : {usage.total_tokens} "
            f"(prompt {usage.prompt_tokens}, complétion {usage.completion_tokens})"
        )
        lignes.append("- Seuil de mort : aucun (arrêt sec au budget dur)")
    else:
        # Occupancy du contexte (pas le coût cumulé) : même critère que la mort et
        # que le prompt de réveil (PRD-017/TICKET-09, fidélité).
        occupancy = usage.context_tokens
        restant = max(0, state.death_threshold - occupancy)
        part = restant / state.death_threshold if state.death_threshold else 0.0
        tier = urgency_tier(restant, state.death_threshold)
        lignes.append(
            f"- Contexte : {occupancy} / seuil de mort "
            f"{state.death_threshold} (restant : {restant}, {part:.0%})"
        )
        lignes.append(f"- Palier d'urgence : {tier}")
    lignes.append(f"- Tours joués : {usage.turns}")
    lignes.append(f"- Wakes utilisés : {state.wakes_used} / {state.max_wakes}")
    elapsed = state.elapsed_s()
    if state.time_limit_s is None:
        lignes.append(f"- Temps écoulé : {elapsed:.0f} s (limite : aucune)")
    else:
        lignes.append(f"- Temps écoulé : {elapsed:.0f} s / {state.time_limit_s:.0f} s")
    return "\n".join(lignes)


def autonomous_specs(state: ResourceState) -> list[ToolSpec]:
    """Specs des tools du mode autonome (``sleep_for``, ``usage``).

    Args:
        state: ressources partagées de l'agent (mutées par la boucle).

    Returns:
        Liste de deux :class:`ToolSpec`.
    """
    return [
        ToolSpec(
            name="sleep_for",
            description=(
                "Yields control and requests to be woken after the given number "
                "of seconds. The duration is bounded. Costs no tokens."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "seconds": {
                        "type": "number",
                        "description": "Sleep duration in seconds (positive, bounded).",
                    },
                },
                "required": ["seconds"],
            },
            func=lambda args: _sleep_for(state, args),
        ),
        ToolSpec(
            name="usage",
            description=(
                "Shows your current resource usage: tokens consumed vs death "
                "threshold, turns played, wakes used vs max, elapsed time vs "
                "time limit."
            ),
            parameters={"type": "object", "properties": {}, "required": []},
            func=lambda args: _usage(state),
        ),
    ]
