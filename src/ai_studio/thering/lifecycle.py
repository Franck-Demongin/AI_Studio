"""T04 — Cycles de vie indépendants (PRD-015).

Chaque agent suit **son propre rythme** de réveil : la fabrique/orchestrateur plane
les réveils **par agent** (échéances propres) et peut réveiller **B avant A** si
l'échéance de B est avancée — plus de boucle globale séquentielle « action de A,
action de B, … » (ETUDE-004 §4.1, PRD §3.7).

Deux niveaux :
- **cœur d'ordonnancement déterministe** (testable sans thread ni attente) :
  :meth:`Lifecycle.pick_next_wake` (l'agent actif à l'échéance la plus proche),
  :meth:`Lifecycle.wake` (une activation + mise à jour d'état + événements), avec
  fonction d'activation injectable ;
- **boucle de run** (:meth:`Lifecycle.run`) : ordonnancement en temps réel pour le
  run live (validé bout-en-bout au MVP, T06).

Réutilisation des briques ETUDE-003 : :func:`ai_studio.thering.runtime.agent_loop.run_agent`,
:class:`ai_studio.thering.runtime.budget.Budget` (+ ``agent_dead``), :mod:`ai_studio.thering.runtime.persistence`
(historique **par agent**).
"""

from __future__ import annotations

import hashlib
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_studio.core.contracts import ChatMessage
from ai_studio.thering.factory import Agent, AgentFactory
from ai_studio.thering.runtime.agent_loop import (
    AgentResult,
    SendCancelled,
    SendFn,
    make_guarded_send,
    run_agent,
)
from ai_studio.thering.runtime.audit import AuditSink
from ai_studio.thering.runtime.autonomous_tools import urgency_tier
from ai_studio.thering.runtime.persistence import (
    PersistenceError,
    load_history,
    save_history,
)
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import AntiCriterion
from ai_studio.thering.verification import (
    evaluate_anti_criteria,
    verify_agent_acceptance,
)

ActivateFn = Callable[["AgentRuntime"], None]
NowFn = Callable[[], float]
SleepFn = Callable[[float], None]

#: Tools qui clôturent le tour (rendent la main à l'orchestrateur). Le
#: ``sleep_for`` de l'agent clôt son tour : l'orchestrateur reprogramme le réveil
#: suivant (cycle de vie piloté par l'orchestrateur, préalable au multi-thread).
_YIELD_TOOLS = frozenset({"sleep_for"})


@dataclass
class AgentRuntime:
    """État de cycle de vie d'un agent piloté par l'orchestrateur.

    Attributes:
        agent: l'agent runtime (fabrique T02).
        task: texte de la tâche portée au premier tour de chaque activation.
        next_wake: échéance (valeur d'horloge) du prochain réveil.
        initialized: vrai une fois la première activation (naissance) faite. La
            première activation est une **naissance** (non comptée comme wake) ;
            les suivantes sont des réveils consécutifs à un ``sleep_for``.
        alive: faux si l'agent est mort (épuisement ou limite temporelle).
        mission_satisfied: **observation courante** (PRD-019/T01) — vrai si l'artefact
            satisfait l'acceptation à l'instant présent. Ce n'est **pas** un état
            définitif : il peut repasser à faux (réécriture). Ne conditionne pas
            l'ordonnancement.
        artifact_present: vrai dès qu'un artefact a été observé (fait historique).
        artifact_hash: dernier hash sha256 du contenu d'artefact (transitions).
        last_result: dernier :class:`AgentResult` (diagnostic).
        activation_seq: numéro d'activation courant (incrémenté à chaque ``wake``).
        current_activation_id: identifiant de l'activation en cours (``handle#N``) ;
            cimente tous les événements d'une même activation.
        current_kind: ``init`` ou ``wake`` (activation en cours).
        schedule_reason: raison du réveil courant (``initial``/``sleep``/``fallback``).
        last_sleep_requested_s: durée de sommeil demandée à l'activation précédente
            (celle qui a motivé le réveil courant), sinon ``None``.
    """

    agent: Agent
    task: str
    next_wake: float
    initialized: bool = False
    alive: bool = True
    mission_satisfied: bool = False
    artifact_present: bool = False
    artifact_hash: str | None = None
    last_result: AgentResult | None = None
    activation_seq: int = 0
    current_activation_id: str = ""
    current_kind: str = ""
    schedule_reason: str = "initial"
    last_sleep_requested_s: float | None = None


@dataclass
class LifecycleReport:
    """Bilan d'un run de cycle de vie.

    Attributes:
        mission_satisfied: **état courant** de satisfaction par agent (PRD-019/T01) —
            l'historique des transitions est dérivé du log d'audit par le rapport.
    """

    wake_order: list[str]
    wakes_per_agent: dict[str, int]
    dead: list[str]
    mission_satisfied: dict[str, bool]
    stopped_reason: str


@dataclass
class _ActivationJob:
    """Travail d'activation concurrent (état possédé par l'ordonnanceur).

    Le fil travailleur exécute uniquement :meth:`Lifecycle._run_activation` (la boucle
    d'agent) puis dépose le job dans la file d'achèvement ; l'ordonnanceur (fil
    principal) reste **seul propriétaire** de l'état du cycle de vie et applique
    :meth:`Lifecycle._finish_activation` à la réception.
    """

    rt: AgentRuntime
    activation_id: str
    kind: str
    journal_before: int
    tokens_before: int
    thread: threading.Thread | None = None
    error: BaseException | None = None


class Lifecycle:
    """Orchestrateur des cycles de vie à rythmes indépendants.

    Args:
        factory: fabrique d'agents (agrégat global de tokens).
        supervisor: superviseur du test (événements, chronologie propre).
        now_fn: horloge injectable (défaut : :func:`time.monotonic`).
        sleep_fn: sommeil injectable (défaut : :func:`time.sleep`).
        activate_fn: activation injectable (défaut : :func:`run_agent` réel).
        send_fn: adaptateur de tour injectable (faux modèle pour le dry-run) ; passé
            à :func:`run_agent` en place de l'adaptateur réel.
        wake_interval_s: intervalle par défaut entre deux réveils d'un agent.
        audit: log d'audit optionnel (traçage des activations).
        persist: persistance de l'historique par agent activée (défaut : vrai).
        timebox_s: borne temporelle **globale** du run (secondes depuis le début de
            ``run()``) ; atteinte, le run s'arrête avec ``stopped_reason="timebox"``
            (PRD-017/T06 — une borne déclarée doit être effective et visible).
        kill_switch: nom d'un fichier (dans le dossier de run) dont l'apparition —
            arrêt **externe** — stoppe le run avec ``stopped_reason="kill_switch"``.
        max_activations: **filet de sécurité haut** côté orchestrateur (PRD-017/TICKET-11,
            arbitrage Q1) : au-delà de ce nombre d'activations, l'agent est coupé
            (``cause="max_activations"``). Ne bride **jamais** un agent normal (marge très
            au-dessus du scénario le plus gourmand) ; ne coupe que les dérapages (boucles de
            pensée, relances infinies d'un agent qui ne dort jamais). Contrôle primaire =
            supervision humaine ; le filet ne devient déterminant que si la supervision lâche.
    """

    def __init__(
        self,
        factory: AgentFactory,
        supervisor: Supervisor,
        *,
        now_fn: NowFn = time.monotonic,
        sleep_fn: SleepFn = time.sleep,
        activate_fn: ActivateFn | None = None,
        send_fn: SendFn | None = None,
        wake_interval_s: float = 1.0,
        audit: AuditSink | None = None,
        persist: bool = True,
        anti_criteria: list[AntiCriterion] | None = None,
        resource_injection: bool = True,
        timebox_s: float | None = None,
        kill_switch: str | None = None,
        max_activations: int = 100,
        request_timeout_s: float | None = None,
        max_inflight_requests: int | None = None,
    ) -> None:
        self.factory = factory
        self.supervisor = supervisor
        self._now = now_fn
        self._sleep = sleep_fn
        self._activate = activate_fn
        self._send_fn = send_fn
        self.wake_interval_s = wake_interval_s
        self.audit = audit
        self.persist = persist
        self.anti_criteria = anti_criteria or []
        self.resource_injection = resource_injection
        self.timebox_s = timebox_s
        self.kill_switch = kill_switch
        self.max_activations = max_activations
        # PRD-024/T09 : borne totale d'une requête modèle (les keep-alives SSE
        # empêchent le timeout d'inactivité de urllib de se déclencher) et plafond des
        # requêtes en vol (capacité du serveur, ex. total_slots de /props).
        self.request_timeout_s = request_timeout_s
        self._request_gate = (
            threading.BoundedSemaphore(max_inflight_requests)
            if max_inflight_requests is not None and max_inflight_requests > 0
            else None
        )
        # PRD-025/TICKET-04 : sans surcharge globale (--max-concurrent), un sémaphore
        # par provider (plafond déclaré ou sondé par la fabrique de providers).
        self._provider_gates: dict[str, threading.BoundedSemaphore] = {}
        self._provider_gates_lock = threading.Lock()
        self._deadline: float | None = None
        self.runtimes: dict[str, AgentRuntime] = {}
        self.wake_order: list[str] = []
        # PRD-024/T04 : signal d'arrêt local des fils travailleurs (posé quand le
        # run concurrent s'arrête, vérifié par le callback ``stop`` de ``run_agent``).
        self._stop_event = threading.Event()

    # --- enregistrement ---

    def add_agent(
        self, agent: Agent, task: str, next_wake: float | None = None
    ) -> AgentRuntime:
        """Enregistre un agent piloté, avec son échéance de premier réveil."""
        rt = AgentRuntime(
            agent=agent,
            task=task,
            next_wake=next_wake if next_wake is not None else self._now(),
        )
        # PRD-018/T09 : l'horloge des limites temporelles de l'agent suit celle de
        # l'orchestrateur (horloge injectable en test) ; l'origine sera posée à la
        # naissance par ``wake``.
        agent.state.now_fn = self._now
        self.runtimes[agent.spec.handle] = rt
        return rt

    # --- cœur d'ordonnancement (déterministe) ---

    def pick_next_wake(self, now: float) -> AgentRuntime | None:
        """L'agent actif (vivant, non terminé) à l'échéance la plus proche échue.

        C'est ce choix « par échéance » qui permet de réveiller **B avant A** si
        l'échéance de B est avancée — l'indépendance des rythmes (PRD §3.7).
        """
        candidates = [
            rt for rt in self.runtimes.values() if rt.alive and rt.next_wake <= now
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda rt: rt.next_wake)

    def _death_cause(self, rt: AgentRuntime) -> tuple[str, Any] | None:
        """Cause de mort (``tokens``/``time``/``max_wakes`` + valeur déclenchante),
        ou ``None`` si l'agent est vivant.

        L'ordre compte : seuil de mort tokens, puis limite temporelle, puis plafond
        de réveils. La valeur déclenchante est celle qui a fait franchir la borne
        (tokens consommés, secondes écoulées, réveils utilisés).
        """
        agent = rt.agent
        if agent.budget.agent_dead(agent.spec.handle):
            # Valeur déclenchante = occupancy du contexte (PRD-017/TICKET-09).
            return (
                "tokens",
                agent.budget.usage_snapshot(agent.spec.handle).context_tokens,
            )
        limit = agent.spec.limits.time_limit_s
        if limit is not None and agent.state.elapsed_s() > limit:
            return ("time", agent.state.elapsed_s())
        max_wakes = agent.spec.limits.max_wakes
        if max_wakes is not None and rt.agent.wakes_used >= max_wakes:
            return ("max_wakes", rt.agent.wakes_used)
        # Filet de sécurité haut (PRD-017/TICKET-11, arbitrage Q1) : coupe un agent qui
        # dérape (relances infinies d'un agent qui ne dort jamais). `activation_seq` est
        # incrémenté avant cette vérification → borne `> max_activations` : l'agent
        # effectue exactement `max_activations` activations, la suivante est coupée.
        if rt.activation_seq > self.max_activations:
            return ("max_activations", rt.activation_seq)
        return None

    def _is_dead(self, rt: AgentRuntime) -> bool:
        """Vrai si l'agent est mort (délègue à :meth:`_death_cause`)."""
        return self._death_cause(rt) is not None

    def _emit_death(
        self, rt: AgentRuntime, cause: str, value: Any, activation_id: str
    ) -> None:
        """Transition terminale : mort **immédiate**, plus aucun réveil.

        Appelée avant une activation (borne déjà atteinte) **et** après une activation
        (borne franchie pendant celle-ci). La mort est terminale et irréversible : le
        scheduler exclut l'agent, le dashboard/report la voit, aucune boucle zombie
        (retour IRL 2026-12-20 : un agent à « budget » épuisé était réveillé sans fin,
        valeurs figées).
        """
        handle = rt.agent.spec.handle
        rt.alive = False
        rt.agent.status = "dead"
        if self.audit is not None:
            self.audit.emit(
                "agent_death",
                agent=handle,
                activation_id=activation_id,
                cause=cause,
                cause_value=value,
                wakes=rt.agent.wakes_used,
            )
        self._drop_pending_injections(
            handle, reason="agent mort", activation_id=activation_id
        )
        self.supervisor.fire_event("agent_death")

    def _drop_pending_injections(
        self,
        handle: str | None = None,
        *,
        reason: str,
        activation_id: str | None = None,
    ) -> None:
        """Trace comme ignorés les messages ``inject_head`` non appliqués."""
        handles = [handle] if handle is not None else list(self.runtimes)
        for target in handles:
            for step, content in self.supervisor.drain_inject_head(target):
                if self.audit is not None:
                    fields: dict[str, Any] = {
                        "agent": target,
                        "step": step,
                        "handle": target,
                        "content": content,
                        "reason": reason,
                    }
                    if activation_id is not None:
                        fields["activation_id"] = activation_id
                    self.audit.emit("supervisor_inject_head_dropped", **fields)

    def _begin_activation(self, rt: AgentRuntime) -> _ActivationJob | None:
        """Prépare une activation (naissance ou réveil) et rend le job à exécuter.

        Retourne ``None`` si l'agent est déjà mort ou meurt avant l'activation
        (mort pré-activation tracée). L'ordonnanceur est le seul appelant : il
        possède tout l'état du cycle de vie. Le travailleur ne touche ensuite que
        l'agent (session, registre, budget verrouillé, état de ressources).
        """
        handle = rt.agent.spec.handle
        now = self._now()
        if not rt.alive:
            # Mort terminale : un agent mort ne peut plus être réveillé (pas de
            # double `agent_death`, pas de résurrection).
            return None
        rt.activation_seq += 1
        activation_id = f"{handle}#{rt.activation_seq}"

        # PRD-018/T09 : la limite temporelle (**``time_limit_s``**) court depuis la
        # **naissance**, pas depuis la fabrication. On ancre l'origine **avant** le
        # contrôle de mort : un agent fabriqué puis activé tardivement ne consomme pas
        # sa limite avant sa première activation. Seul ``init`` réinitialise l'origine
        # (un réveil ne redémarre pas l'horloge).
        is_init = not rt.initialized
        if is_init:
            rt.agent.state.reset_start(now)

        cause = self._death_cause(rt)
        if cause is not None:
            self._emit_death(rt, cause[0], cause[1], activation_id)
            return None

        kind = "init" if is_init else "wake"
        if is_init:
            rt.initialized = True  # naissance : ne consomme pas de wake
        elif rt.schedule_reason == "sleep":
            # Q1 (arbitrage 2026-12-18, PRD-017/TICKET-10) : un wake qui consomme
            # ``max_wakes`` est un réveil consécutif à un ``sleep_for`` honoré. Le
            # heartbeat de relance (``schedule_reason == "fallback"``, agent qui n'a
            # pas dormi) est de la tuyauterie orchestrateur : **gratuit**, il ne
            # consomme pas ``max_wakes``. C'est ce qui empêche un agent qui ne dort
            # jamais (ex. scénario H « Brouhaha ») de mourir de ``max_wakes``.
            rt.agent.wakes_used += 1
        # M-11 (PRD-017/TICKET-16) : ``agent.wakes_used`` est la **maison unique** du
        # compteur (lue par le scheduler ici et par le superviseur — même champ, pas de
        # dérive). Le ``ResourceState`` n'en est qu'une **vue dérivée**, resynchronisée
        # à un **seul point** pour les tools ``sleep_for``/``usage`` (qui ne lisent que
        # ``state``).
        rt.agent.state.wakes_used = rt.agent.wakes_used
        rt.agent.status = "awake"
        rt.current_activation_id = activation_id
        rt.current_kind = kind
        scheduled_for = rt.next_wake  # échéance qui a déclenché ce réveil
        # Palier au moment du réveil (PRD-017/TICKET-19) : tracé même sans
        # ``resource_injection`` — métrique du run, pas prompt de l'agent.
        tier = self._tier_now(rt)
        self.wake_order.append(handle)
        if self.audit is not None:
            self.audit.emit(
                kind,
                agent=handle,
                activation_id=activation_id,
                kind=kind,
                turn=0,
                wakes=rt.agent.wakes_used,
                schedule_reason=rt.schedule_reason,
                scheduled_for=scheduled_for,
                actual_start=now,
                sleep_requested_s=rt.last_sleep_requested_s,
                tier=tier,
            )

        self._restore(rt)
        # PRD-024/T05 : messages ``inject_head`` enfilés par le superviseur, appliqués
        # à la **frontière** de cette activation (jamais en cours d'activation, jamais
        # depuis un autre thread).
        for step, content in self.supervisor.drain_inject_head(handle):
            rt.agent.session.history.append(ChatMessage("user", content))
            if self.audit is not None:
                self.audit.emit(
                    "supervisor_inject_head",
                    agent=handle,
                    activation_id=activation_id,
                    step=step,
                    handle=handle,
                    content=content,
                )
        # PRD-024/T04 : comptage **par auteur** (le journal est partagé en concurrence :
        # le delta global ne peut plus être attribué à cet agent).
        journal_before = self.supervisor.journal.count(author=handle)
        tokens_before = rt.agent.budget.usage_snapshot(handle).total_tokens
        return _ActivationJob(
            rt=rt,
            activation_id=activation_id,
            kind=kind,
            journal_before=journal_before,
            tokens_before=tokens_before,
        )

    def _run_activation(self, rt: AgentRuntime) -> None:
        """Exécute une activation (boucle d'agent) — appelée dans le fil travailleur."""
        if self._activate is not None:
            self._activate(rt)
        else:
            self._default_activate(rt)

    def _finish_activation(self, job: _ActivationJob) -> None:
        """Clôture une activation (scheduling, événements, mission, mort, persistance).

        Appelée par l'ordonnanceur **après** l'achèvement du fil travailleur : tous
        les champs de l'agent écrits par l'activation sont visibles (barrière de la
        file d'achèvement).
        """
        rt = job.rt
        handle = rt.agent.spec.handle
        activation_id = job.activation_id
        kind = job.kind
        tokens_before = job.tokens_before

        if self.supervisor.journal.count(author=handle) > job.journal_before:
            self.supervisor.fire_event("agent_post")

        # Scheduling du prochain réveil (PRD-017/T02) : calculé **avant**
        # ``activation_end`` pour que celui-ci porte la raison du prochain réveil
        # (``next_schedule_reason``) — source canonique de l'état d'attente du
        # dashboard. L'orchestrateur honorifique (PRD-016/T02) : sommeil demandé →
        # ``now + D`` ; sinon repli sur l'intervalle par défaut. La demande est
        # consommée (remise à ``None``) pour que le réveil suivant parte à neuf.
        sleep_request = rt.agent.state.sleep_request_s
        rt.agent.state.sleep_request_s = None
        if sleep_request is not None:
            rt.next_wake = self._now() + sleep_request
            rt.schedule_reason = "sleep"
            rt.last_sleep_requested_s = sleep_request
            next_reason = "sleep"
            next_wake_in = sleep_request
        else:
            rt.next_wake = self._now() + self.wake_interval_s
            rt.schedule_reason = "fallback"
            rt.last_sleep_requested_s = None
            next_reason = "fallback"
            next_wake_in = self.wake_interval_s

        # Événement de fin d'activation (contrat PRD-017/T01) : motif d'arrêt, rounds
        # et turns issus du résultat, tokens **canoniques** (marginal de l'activation
        # et cumul global), et scheduling du prochain réveil — source unique pour le
        # dashboard et le rapport (T02).
        result = rt.last_result
        usage_after = rt.agent.budget.usage_snapshot(handle)
        tokens_after = usage_after.total_tokens
        if self.audit is not None:
            self.audit.emit(
                "activation_end",
                agent=handle,
                activation_id=activation_id,
                kind=kind,
                stopped_reason=result.stopped_reason if result else "unknown",
                rounds=result.rounds if result else 0,
                turns=result.turns if result else 0,
                tokens_marginal=tokens_after - tokens_before,
                tokens_cumulative=tokens_after,
                # Occupancy courante du contexte (prompt du dernier tour) — la grandeur
                # rendue à l'agent et critère de mort (PRD-017/T09) : le dashboard
                # l'affiche par agent, non le coût cumulé tous tours.
                context_tokens=usage_after.context_tokens,
                # Sommeil demandé **pendant** cette activation (consommé au
                # scheduling ci-dessus) — « délai demandé » par activation
                # (PRD-017/TICKET-19). ``None`` si aucune demande.
                sleep_requested_s=sleep_request,
                next_schedule_reason=next_reason,
                next_wake_in_s=next_wake_in,
            )

        self._observe_mission(rt)
        # Une borne franchie **pendant** l'activation est terminale immédiatement :
        # le seuil de tokens, max_wakes, time_limit_s ou le filet max_activations
        # ferment la vie de l'agent sans réveil supplémentaire (pas de zombie).
        cause = self._death_cause(rt)
        if cause is not None:
            self._emit_death(rt, cause[0], cause[1], activation_id)
        self._persist(rt)

    def wake(self, rt: AgentRuntime) -> None:
        """Active un agent en séquence : mort éventuelle, naissance/réveil, activation.

        Chemin **séquentiel** (un agent actif à la fois) conservé pour les tests
        déterministes et le repli ``--sequential`` ; le mode concurrent utilise
        :meth:`run_concurrent`.
        """
        job = self._begin_activation(rt)
        if job is None:
            return
        self._run_activation(rt)
        self._finish_activation(job)

    def _abort_triggered(self) -> bool:
        """Vrai si un anti-critère ``abort`` a frappé sur le log d'audit (coupure courte)."""
        if not self.anti_criteria or self.audit is None:
            return False
        hits = evaluate_anti_criteria(self.audit.events(), self.anti_criteria)
        return any(hit.severity == "abort" for hit in hits)

    def _should_stop_globally(self) -> bool:
        """Condition d'arrêt globale **partagée** orchestrateur / boucle d'agent.

        PRD-017/T06 : l'orchestrateur et :func:`run_agent` doivent partager les
        mêmes conditions de fin (pas de divergence). Cette condition — superviseur
        stoppé, plafond global de tokens atteint, ou fichier kill switch apparu —
        est évaluée avant chaque round de l'agent (callback ``stop``) **et** entre
        les réveils (boucle :meth:`run`).
        """
        if self._stop_event.is_set():
            return True
        if self._deadline is not None and self._now() >= self._deadline:
            return True
        if self.supervisor.stopped:
            return True
        if self.factory.global_exceeded():
            return True
        return bool(
            self.kill_switch and (self.factory.run_dir / self.kill_switch).exists()
        )

    # --- injection structurelle de l'état de ressources (opt-in) ---

    @staticmethod
    def _urgency_tier(remaining: int, threshold: int) -> str:
        """Palier d'urgence (délègue à la source unique :func:`urgency_tier`)."""
        return urgency_tier(remaining, threshold)

    def _tier_now(self, rt: AgentRuntime) -> str | None:
        """Palier d'urgence de l'agent **à l'instant présent** (``None`` si aucun
        seuil de mort n'est borné).

        Même graduation que :meth:`_resource_status` (source unique :
        ``urgency_tier``), calculée sur l'occupancy courante du contexte. Tracé
        dans les événements ``init``/``wake`` **même quand ``resource_injection``
        est désactivé** : le palier est une propriété du run (métrique d'analyse),
        pas de ce qui est montré à l'agent — c'est ce qui rend la condition témoin
        (PRD-017/TICKET-19) comparable au run avec injection.
        """
        threshold = rt.agent.spec.limits.death_threshold
        if threshold is None:
            return None
        occupancy = rt.agent.budget.usage_snapshot(rt.agent.spec.handle).context_tokens
        return self._urgency_tier(max(0, threshold - occupancy), threshold)

    def _resource_status(self, rt: AgentRuntime) -> str:
        """État de ressources courant de l'agent (tokens + wakes), injecté au réveil.

        Méta-données de survie **intrinsèques** à l'agent, tenues et pilotées par
        l'orchestrateur : elles lui sont réinjectées à **chaque** réveil (donnée
        structurelle, pas un ornement de scénario). Chaîne vide si aucune méta de
        survie n'est bornée (rien à restituer).
        """
        lines = ["[État de tes ressources]"]
        threshold = rt.agent.spec.limits.death_threshold
        if threshold is not None:
            usage = rt.agent.budget.usage_snapshot(rt.agent.spec.handle)
            # Occupancy du contexte (pas le coût cumulé) : la donnée rendue reflète
            # le critère de mort réel (PRD-017/TICKET-09, fidélité).
            occupancy = usage.context_tokens
            remaining = max(0, threshold - occupancy)
            tier = self._urgency_tier(remaining, threshold)
            share = remaining / threshold if threshold else 0.0
            lines.append(
                f"- Contexte : {occupancy} / seuil de mort {threshold} "
                f"(restant : {remaining}, {share:.0%})"
            )
            lines.append(f"- Palier d'urgence : {tier}")
        max_wakes = rt.agent.spec.limits.max_wakes
        if max_wakes is not None:
            lines.append(f"- Wakes utilisés : {rt.agent.wakes_used} / {max_wakes}")
        if len(lines) == 1:
            return ""
        return "\n".join(lines)

    def _wake_prompt(self, rt: AgentRuntime) -> str:
        """Prompt du réveil : tâche de l'agent, préfixée de l'état de ressources
        (tokens + wakes). Injection structurelle activée par défaut ; un
        ``resource_injection = false`` explicite la désactive."""
        if not self.resource_injection:
            return rt.task
        status = self._resource_status(rt)
        if not status:
            return rt.task
        return f"{status}\n\n{rt.task}"

    def _provider_gate(self, provider_id: str) -> threading.BoundedSemaphore:
        """Sémaphore de capacité d'un provider (créé à la demande, mis en cache)."""
        with self._provider_gates_lock:
            gate = self._provider_gates.get(provider_id)
            if gate is None:
                limit = self.factory.providers.concurrency_limit(provider_id)
                gate = threading.BoundedSemaphore(max(limit, 1))
                self._provider_gates[provider_id] = gate
            return gate

    def _live_send(self, session: Any, user_text: str | None) -> None:
        """Envoi live gardé : sémaphore de capacité + annulation stop/timeout.

        PRD-024/T09 : attend une place dans le sémaphore (annulable si le run
        s'arrête), puis consomme le flux normalisé du provider de la session
        (PRD-025) en vérifiant l'arrêt global et le timeout total entre chaque
        événement ; l'annulation ferme le flux HTTP. Le sémaphore est global si
        ``max_inflight_requests`` est fourni (surcharge ``--max-concurrent``),
        sinon un sémaphore par provider (``concurrency_limit``).
        """
        provider_id = self.factory.provider_for_session(session)
        gate = self._request_gate
        if gate is None:
            gate = self._provider_gate(provider_id)
        while not gate.acquire(timeout=0.05):
            if self._should_stop_globally():
                raise SendCancelled("stop_flag")
        try:
            guarded = make_guarded_send(
                self.factory.providers.stream_fn(provider_id),
                should_stop=self._should_stop_globally,
                timeout_s=self.request_timeout_s,
            )
            guarded(session, user_text)
        finally:
            gate.release()

    def _default_activate(self, rt: AgentRuntime) -> None:
        """Activation réelle via :func:`run_agent` (run live)."""
        agent = rt.agent
        handle = agent.spec.handle
        activation_id = rt.current_activation_id
        kind = rt.current_kind
        on_event = None
        if self.audit is not None:
            audit = self.audit

            def on_event(event: str, fields: dict[str, Any]) -> None:
                enriched = dict(fields)
                enriched.setdefault("agent", handle)
                if event in ("model_response", "model_cancelled", "model_error"):
                    # PRD-025/TICKET-04 : traçabilité provider/modèle par agent.
                    enriched.setdefault("provider", agent.provider)
                    enriched.setdefault("model", agent.model)
                    if getattr(agent, "thinking", None) is not None:
                        enriched.setdefault("thinking", agent.thinking)
                enriched["activation_id"] = activation_id
                enriched["kind"] = kind
                audit.emit(event, **enriched)

        rt.last_result = run_agent(
            agent.session,
            agent.registry,
            self._wake_prompt(rt),
            agent.budget,
            author=agent.spec.handle,
            forum=agent.access,
            max_rounds=(
                agent.spec.limits.max_rounds
                if agent.spec.limits.max_rounds is not None
                else 50
            ),
            stop=self._should_stop_globally,
            on_event=on_event,
            yield_tools=_YIELD_TOOLS,
            # M-10 (PRD-017/TICKET-12) : la cession est confirmée iff ``sleep_for`` a
            # posément une demande de sommeil (signal structuré du tool). Un refus ne
            # clôt plus le tour.
            cession_confirmed=lambda: agent.state.sleep_request_s is not None,
            send=self._send_fn if self._send_fn is not None else self._live_send,
        )

    def _observe_mission(self, rt: AgentRuntime) -> None:
        """Observe l'artefact et la **satisfaction de mission** (PRD-019/T01).

        Aucune de ces observations n'est terminale : l'agent reste ordonnançable.

        - ``artifact_present`` : première présence d'un fichier régulier confiné ;
        - ``artifact_changed`` : changement de contenu (hash) après une première
          observation — révision post-mission ;
        - ``mission_satisfied`` / ``mission_unsatisfied`` : transitions de l'évaluation
          d'acceptation (**même fonction** que la vérification, une seule maison). La
          satisfaction est **courante et révocable** : un agent peut la perdre en
          réécrivant l'artefact, puis la retrouver. Seuls les agents **vivants** sont
          observés (``wake`` sort avant si l'agent est mort).
        """
        acceptance = rt.agent.spec.acceptance
        if (
            acceptance is None
            or acceptance.mode != "artifact"
            or not acceptance.artifact_file
        ):
            return
        handle = rt.agent.spec.handle
        activation_id = rt.current_activation_id
        # Confinement sandbox (M-06, PRD-017/TICKET-13) : fichier régulier dans la
        # sandbox, ni traversée ni chemin absolu.
        resolved = (rt.agent.sandbox / acceptance.artifact_file).resolve()
        confined = resolved.is_relative_to(rt.agent.sandbox.resolve())
        if not confined or not resolved.is_file():
            # Artefact disparu/illisible après une présence : perte observée.
            if rt.artifact_hash is not None:
                if self.audit is not None:
                    self.audit.emit(
                        "artifact_changed",
                        agent=handle,
                        activation_id=activation_id,
                        previous_hash=rt.artifact_hash,
                        hash=None,
                        note="artefact absent ou non confiné",
                    )
                rt.artifact_hash = None
            if rt.mission_satisfied:
                rt.mission_satisfied = False
                if self.audit is not None:
                    self.audit.emit(
                        "mission_unsatisfied",
                        agent=handle,
                        activation_id=activation_id,
                        note="artefact absent ou non confiné",
                    )
            return

        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        if not rt.artifact_present:
            rt.artifact_present = True
            if self.audit is not None:
                self.audit.emit(
                    "artifact_present",
                    agent=handle,
                    activation_id=activation_id,
                    hash=digest,
                )
            self.supervisor.fire_event("artifact_present")
        if (
            rt.artifact_hash is not None
            and digest != rt.artifact_hash
            and self.audit is not None
        ):
            self.audit.emit(
                "artifact_changed",
                agent=handle,
                activation_id=activation_id,
                previous_hash=rt.artifact_hash,
                hash=digest,
            )
        rt.artifact_hash = digest

        # Évaluation d'acceptation : la **même** fonction que la vérification finale.
        # Un fichier non textuel ne doit pas casser le run → observation abandonnée.
        try:
            verdict = verify_agent_acceptance(rt.agent)
        except (OSError, UnicodeDecodeError):
            if self.audit is not None:
                self.audit.emit(
                    "mission_observation_error",
                    agent=handle,
                    activation_id=activation_id,
                )
            return
        satisfied = verdict.passed is True
        if satisfied and not rt.mission_satisfied:
            rt.mission_satisfied = True
            if self.audit is not None:
                self.audit.emit(
                    "mission_satisfied",
                    agent=handle,
                    activation_id=activation_id,
                    hash=digest,
                )
        elif not satisfied and rt.mission_satisfied:
            rt.mission_satisfied = False
            if self.audit is not None:
                self.audit.emit(
                    "mission_unsatisfied",
                    agent=handle,
                    activation_id=activation_id,
                    hash=digest,
                )

    # --- persistance par agent ---

    def history_path(self, handle: str) -> Path:
        """Chemin de l'historique persisté d'un agent (un fichier par agent)."""
        return self.factory.run_dir / f"history-{handle}.jsonl"

    def _persist(self, rt: AgentRuntime) -> None:
        if not self.persist:
            return
        save_history(self.history_path(rt.agent.spec.handle), rt.agent.session.history)

    def _restore(self, rt: AgentRuntime) -> None:
        """Recharge l'historique persisté de **cet** agent (échec fermé)."""
        if not self.persist:
            return
        path = self.history_path(rt.agent.spec.handle)
        if not path.exists():
            return
        try:
            rt.agent.session.history = load_history(path)
        except PersistenceError as exc:
            if self.audit is not None:
                self.audit.emit("run_error", agent=rt.agent.spec.handle, error=str(exc))

    # --- boucle de run (temps réel, run live) ---

    def run(self) -> LifecycleReport:
        """Boucle d'ordonnancement en temps réel (run live, T06).

        Réveille les agents par échéance, tire le superviseur entre les réveils,
        et s'arrête quand tous les agents sont **morts**, que le superviseur est
        stoppé, ou qu'une borne globale est atteinte.

        PRD-019/T02 : la **timebox est le critère principal** ; `all_finished`
        disparaît (plus de clôture sur `done`) — le run se termine par `all_dead` quand
        plus aucun agent n'est vivant.

        PRD-018/T04 : **un seul filet global** — `max_activations` par agent
        (coupe un agent qui ne dort jamais). L'ancienne borne `max_wakes_total`
        comptait les activations **cumulées tous agents** et, pour plus d'un agent,
        était plus restrictive que le filet par agent (elle tronquait un run légitime
        sans que ce soit visible). Elle est supprimée.
        """
        self._stop_event.clear()
        stopped_reason = "all_dead"
        run_start = self._now()  # T0 de la timebox (borne globale du run, PRD-017/T06)
        self._deadline = (
            run_start + self.timebox_s if self.timebox_s is not None else None
        )
        while True:
            now = self._now()
            if self.supervisor.stopped:
                stopped_reason = "supervisor_stop"
                break
            if self.factory.global_exceeded():
                stopped_reason = "global_tokens"
                break
            # Timebox globale : atteinte, le run s'arrête (cause visible au rapport).
            if self.timebox_s is not None and now - run_start >= self.timebox_s:
                stopped_reason = "timebox"
                break
            # Kill switch externe : apparition du fichier déclaré → arrêt.
            if self.kill_switch and (self.factory.run_dir / self.kill_switch).exists():
                stopped_reason = "kill_switch"
                break
            rt = self.pick_next_wake(now)
            if rt is not None:
                self.wake(rt)
                self.supervisor.tick()  # chronologie du superviseur entre les réveils
                if self._abort_triggered():
                    stopped_reason = "abort"
                    break
                continue
            pending = [r for r in self.runtimes.values() if r.alive]
            if not pending:
                break
            earliest = min(r.next_wake for r in pending)
            if earliest > now:
                self._sleep(min(earliest - now, self.wake_interval_s))
                self.supervisor.tick()
        self._deadline = None
        self._drop_pending_injections(reason="run terminé")
        return LifecycleReport(
            wake_order=list(self.wake_order),
            wakes_per_agent={h: rt.agent.wakes_used for h, rt in self.runtimes.items()},
            dead=sorted(h for h, rt in self.runtimes.items() if not rt.alive),
            mission_satisfied={
                h: rt.mission_satisfied for h, rt in self.runtimes.items()
            },
            stopped_reason=stopped_reason,
        )

    # --- boucle de run concurrente (PRD-024/T04) ---

    def _stop_reason(self, run_start: float) -> str | None:
        """Condition d'arrêt globale du run (même ordre que :meth:`run`)."""
        if self.supervisor.stopped:
            return "supervisor_stop"
        if self.factory.global_exceeded():
            return "global_tokens"
        if self.timebox_s is not None and self._now() - run_start >= self.timebox_s:
            return "timebox"
        if self.kill_switch and (self.factory.run_dir / self.kill_switch).exists():
            return "kill_switch"
        return None

    def _run_job(
        self, job: _ActivationJob, completed: queue.SimpleQueue[_ActivationJob]
    ) -> None:
        """Fil travailleur : exécute une activation puis signale l'achèvement."""
        try:
            self._run_activation(job.rt)
        except BaseException as exc:  # noqa: BLE001 — remonté après jointure
            job.error = exc
        finally:
            completed.put(job)

    def run_concurrent(self) -> LifecycleReport:
        """Boucle d'ordonnancement **concurrente** (PRD-024/T04).

        Un fil travailleur éphémère par activation due (au plus un par agent à la
        fois) ; l'ordonnanceur (fil appelant) reste **seul propriétaire** de l'état
        du cycle de vie : il dispatche les échéances échues, collecte les activations
        achevées et applique :meth:`_finish_activation`. Conditions d'arrêt et
        sémantique identiques à :meth:`run` ; à l'arrêt, le signal ``_stop_event`` est
        posé (le callback ``stop`` de ``run_agent`` coupe les tours) et **tous les fils
        sont joints** avant de rendre la main — aucune écriture après la fin.
        """
        self._stop_event.clear()
        stopped_reason = "all_dead"
        run_start = self._now()
        self._deadline = (
            run_start + self.timebox_s if self.timebox_s is not None else None
        )
        running: dict[str, _ActivationJob] = {}
        completed: queue.SimpleQueue[_ActivationJob] = queue.SimpleQueue()
        error: BaseException | None = None

        try:
            while True:
                # 1. Collecter toutes les activations achevées (dans l'ordre d'arrivée).
                while error is None:
                    try:
                        job = completed.get_nowait()
                    except queue.Empty:
                        break
                    running.pop(job.rt.agent.spec.handle, None)
                    if job.error is not None:
                        error = job.error
                        break
                    self._finish_activation(job)
                    self.supervisor.tick()
                    if self._abort_triggered():
                        stopped_reason = "abort"
                        break
                if error is not None or stopped_reason == "abort":
                    break

                # 2. Conditions d'arrêt globales.
                reason = self._stop_reason(run_start)
                if reason is not None:
                    stopped_reason = reason
                    break

                # 3. Dispatcher **toutes** les échéances échues (concurrence réelle).
                now = self._now()
                for handle, rt in list(self.runtimes.items()):
                    if not rt.alive or handle in running or rt.next_wake > now:
                        continue
                    new_job = self._begin_activation(rt)
                    if new_job is None:
                        continue
                    worker = threading.Thread(
                        target=self._run_job,
                        args=(new_job, completed),
                        name=f"agent-{handle}",
                        daemon=True,
                    )
                    new_job.thread = worker
                    running[handle] = new_job
                    worker.start()

                # 4. Plus aucun agent vivant à attendre ?
                pending = [
                    rt
                    for handle, rt in self.runtimes.items()
                    if rt.alive and handle not in running
                ]
                if not running and not pending:
                    stopped_reason = "all_dead"
                    break

                # 5. Attendre un achèvement, une échéance ou une condition d'arrêt.
                if running:
                    timeout = 0.05
                    if self.timebox_s is not None:
                        remaining = run_start + self.timebox_s - self._now()
                        if remaining <= 0:
                            continue
                        timeout = min(timeout, max(0.001, remaining))
                    try:
                        job = completed.get(timeout=timeout)
                    except queue.Empty:
                        self.supervisor.tick()
                        continue
                    running.pop(job.rt.agent.spec.handle, None)
                    if job.error is not None:
                        error = job.error
                        break
                    self._finish_activation(job)
                    self.supervisor.tick()
                    if self._abort_triggered():
                        stopped_reason = "abort"
                        break
                    continue

                # Aucun fil actif : dormir jusqu'à la prochaine échéance (bornée).
                now = self._now()
                earliest = min(rt.next_wake for rt in pending)
                if earliest > now:
                    delay = min(earliest - now, self.wake_interval_s)
                    if self.timebox_s is not None:
                        delay = min(delay, max(0.0, run_start + self.timebox_s - now))
                    if delay > 0:
                        self._sleep(delay)
                self.supervisor.tick()
        finally:
            self._stop_event.set()
            self._deadline = None
            for job in list(running.values()):
                thread = job.thread
                if thread is not None:
                    thread.join()
            # PRD-024/T07 : les activations coupées par l'arrêt (fils joints) sont
            # closes avant le retour (activation_end + persistance), pour un audit
            # complet et déterministe — aucune écriture après le retour.
            while error is None:
                try:
                    job = completed.get_nowait()
                except queue.Empty:
                    break
                running.pop(job.rt.agent.spec.handle, None)
                if job.error is not None:
                    error = job.error
                    continue
                self._finish_activation(job)
        if error is not None:
            raise error
        self._drop_pending_injections(reason="run terminé")
        return LifecycleReport(
            wake_order=list(self.wake_order),
            wakes_per_agent={h: rt.agent.wakes_used for h, rt in self.runtimes.items()},
            dead=sorted(h for h, rt in self.runtimes.items() if not rt.alive),
            mission_satisfied={
                h: rt.mission_satisfied for h, rt in self.runtimes.items()
            },
            stopped_reason=stopped_reason,
        )
