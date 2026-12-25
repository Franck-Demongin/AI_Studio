"""Budget d'exécution : comptage tokens/tours par agent et global, arrêt dur.

ETUDE-002 §3.4 : « croissance du contexte = risque de coût n°1 » ; le PoC borne
l'exécution par un budget de tokens (par agent et global) et un plafond de tours,
avec **arrêt dur** dès qu'une borne est atteinte (pas de poursuite « au-dessus »).
Les compteurs proviennent du champ ``usage`` renvoyé par le serveur (PRD-008).

ETUDE-003 §3.2 : le mode autonome ajoute un **seuil de mort** (:attr:`Budget.death_threshold`)
— une borne *par agent* sous la limite dure, qui transforme l'arrêt sec en mort
propre (« plus de run possible »). Le seuil est vérifié par
:meth:`Budget.agent_dead` ; la boucle d'éveil en interprète le déclenchement
comme terminal (cf. ETUDE-003 §4.2).

PRD-017/TICKET-09 : la borne *tokens* par agent mesure l'**occupancy du contexte**
(prompt du tour courant), pas le coût cumulé — la mort reflète la capacité de
contexte de l'agent (ETUDE-003 §3.3 « horloge de mort », context rot), pas le
travail de préfill du serveur. Le plafond **global** (:meth:`Budget.exceeded`) reste
sur le coût cumulé (filet économique « au cas où »).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class AgentUsage:
    """Compteurs d'usage d'un agent (cumuls + occupancy courante).

    Attributes:
        prompt_tokens: tokens de prompt cumulés (prefill).
        completion_tokens: tokens générés cumulés (raisonnement + tools inclus).
        turns: nombre de tours d'agent (requêtes) émis.
        tool_calls: nombre d'appels d'outils exécutés.
        context_tokens: **occupancy courante** du contexte = prompt du tour courant
            (system + outils + historique). Non cumulé : photographie du dernier
            tour. C'est la grandeur que borne la mort par agent (PRD-017/TICKET-09).
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0
    turns: int = 0
    tool_calls: int = 0
    context_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """Tokens cumulés (prompt + complétion) — coût, pas occupancy."""
        return self.prompt_tokens + self.completion_tokens


@dataclass
class Budget:
    """Budget dur : plafonds de tokens (par agent et global) et de tours.

    Attributes:
        max_tokens_per_agent: plafond de tokens (prompt + complétion) par agent.
        max_total_tokens: plafond de tokens cumulé tous agents confondus.
        max_turns_per_agent: plafond de tours d'agent (requêtes) par agent.
        death_threshold: seuil de mort par agent en tokens (ETUDE-003) ;
            ``None`` = pas de mort (arrêt sec classique uniquement). Doit rester
            **sous** la limite dure de la fenêtre du serveur pour une mort propre.
    """

    max_tokens_per_agent: int
    max_total_tokens: int
    max_turns_per_agent: int
    death_threshold: int | None = None
    _usage: dict[str, AgentUsage] = field(default_factory=dict)
    # PRD-024/T01 : verrou par budget — chaque agent a son budget, mais
    # l'ordonnanceur, la fabrique et le superviseur lisent pendant que le fil de
    # l'agent enregistre ses tours. Aucun I/O n'est fait sous ce verrou.
    _lock: threading.RLock = field(
        default_factory=threading.RLock, repr=False, compare=False
    )

    # NOTE PRD-017/TICKET-09 : ``max_tokens_per_agent`` et ``death_threshold`` sont
    # des bornes *par agent* sur l'**occupancy du contexte** (prompt du tour courant),
    # pas des plafonds de coût cumulé. ``max_total_tokens`` (global) reste sur le
    # cumul de coût.

    def usage(self, author: str) -> AgentUsage:
        """Compteurs d'un agent (créés à la volée s'ils n'existent pas).

        Args:
            author: handle de l'agent.

        Returns:
            La :class:`AgentUsage` de l'agent (l'objet vivant, sous verrou).
        """
        with self._lock:
            return self._usage.setdefault(author, AgentUsage())

    def usage_snapshot(self, author: str) -> AgentUsage:
        """Copie cohérente des compteurs d'un agent (lecture sous verrou).

        Args:
            author: handle de l'agent.

        Returns:
            Une copie de l':class:`AgentUsage` (zéro si l'agent est inconnu).
        """
        with self._lock:
            usage = self._usage.get(author)
            if usage is None:
                return AgentUsage()
            return AgentUsage(
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                turns=usage.turns,
                tool_calls=usage.tool_calls,
                context_tokens=usage.context_tokens,
            )

    def record(
        self,
        author: str,
        *,
        prompt: int | None,
        completion: int | None,
        turns: int = 1,
        tool_calls: int = 0,
    ) -> None:
        """Enregistre l'usage d'un tour (ou de plusieurs) pour un agent.

        Args:
            author: handle de l'agent.
            prompt: tokens de prompt du tour (``None`` si non mesuré).
            completion: tokens générés du tour (``None`` si non mesuré).
            turns: nombre de tours à comptabiliser (défaut 1).
            tool_calls: nombre d'appels d'outils du tour.
        """
        with self._lock:
            usage = self._usage.setdefault(author, AgentUsage())
            usage.prompt_tokens += prompt or 0
            usage.completion_tokens += completion or 0
            usage.turns += turns
            usage.tool_calls += tool_calls
            if prompt is not None:
                # Occupancy courante = prompt du tour courant (non cumulé).
                usage.context_tokens = prompt

    def agent_exceeded(self, author: str) -> bool:
        """Vrai si l'agent a atteint l'une de ses bornes (occupancy ou tours).

        Args:
            author: handle de l'agent.

        Returns:
            `True` si arrêt dur requis pour cet agent.
        """
        with self._lock:
            usage = self._usage.setdefault(author, AgentUsage())
            return (
                usage.context_tokens >= self.max_tokens_per_agent
                or usage.turns >= self.max_turns_per_agent
            )

    def agent_dead(self, author: str) -> bool:
        """Vrai si l'agent a atteint son seuil de mort (ETUDE-003).

        Le seuil borne l'**occupancy du contexte** (prompt du tour courant), pas le
        coût cumulé : la mort reflète la capacité de contexte de l'agent (PRD-017/
        TICKET-09). Tant que le seuil est ``None``, il n'y a pas de mort
        (comportement ETUDE-002 inchangé).

        Args:
            author: handle de l'agent.

        Returns:
            `True` si l'occupancy de contexte de l'agent atteint ou dépasse son
            seuil de mort.
        """
        if self.death_threshold is None:
            return False
        with self._lock:
            usage = self._usage.get(author)
            context_tokens = usage.context_tokens if usage is not None else 0
        return context_tokens >= self.death_threshold

    def total_tokens(self) -> int:
        """Tokens cumulés tous agents confondus."""
        with self._lock:
            return sum(usage.total_tokens for usage in self._usage.values())

    def exceeded(self) -> bool:
        """Vrai si le plafond global de tokens est atteint (arrêt dur global)."""
        return self.total_tokens() >= self.max_total_tokens

    def snapshot(self) -> dict[str, object]:
        """Photographie l'usage (pour le journal d'exécution et le rapport).

        Returns:
            Dict ``{"per_agent": {...}, "total_tokens": int, "max_total_tokens": int}``.
        """
        with self._lock:
            per_agent = {
                author: {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "turns": usage.turns,
                    "tool_calls": usage.tool_calls,
                }
                for author, usage in self._usage.items()
            }
            total = sum(usage.total_tokens for usage in self._usage.values())
        return {
            "per_agent": per_agent,
            "total_tokens": total,
            "max_total_tokens": self.max_total_tokens,
        }
