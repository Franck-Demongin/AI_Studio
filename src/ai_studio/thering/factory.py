"""T02 — Fabrique d'agents + introspection (PRD-015).

La fabrique transforme une **fiche** (:class:`ai_studio.thering.testfile.AgentSpec`) en agent
runtime complet, en réutilisant les briques du runtime (``build_registry``,
``ForumAccess``, ``ResourceState``, ``Budget``, sandbox) — sans les dupliquer.

Hétérogénéité first-class : chaque agent porte ses propres ``tools``, ``limits``,
``memory`` et ``instructions`` (pool homogène **ou** asymétrique). Un **Budget par
agent** exprime nativement des limites hétérogènes (seuil de mort, tours) ; le
plafond **global** est agrégé par la fabrique (:meth:`AgentFactory.total_tokens`).

Invariant de sécurité (ETUDE-004 §4.3, PRD §3.8) : les critères d'acceptation
(``spec.acceptance``) sont tenus par l'orchestrateur et **jamais** injectés dans la
session de l'agent — le system prompt ne voit que ``instructions`` + les bornes.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_studio.core.contracts import ChatSession
from ai_studio.core.providers import (
    CapabilitiesSpec,
    ProviderCatalog,
    ProviderFactory,
    ProviderSpec,
)
from ai_studio.core.tools import DEFAULT_TOOL_TIMEOUT_S, ToolRegistry
from ai_studio.thering.runtime.autonomous_tools import ResourceState, autonomous_specs
from ai_studio.thering.runtime.budget import Budget
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.runtime.poc_tools import ForumAccess, build_registry
from ai_studio.thering.testfile import AgentSpec

# Plafond de secours quand une borne n'est pas fixée (machine partagée : borné par
# défaut). Le plafond global réel est agrégé par la fabrique, pas par ce sentinel.
_UNLIMITED = 10**9


class FactoryError(Exception):
    """Échec de la fabrique (handle dupliqué, sandbox illisible…)."""


@dataclass
class Agent:
    """Agent runtime : l'assemblage complet porté par la fiche.

    Attributes:
        spec: la fiche d'origine (dont ``acceptance``, tenue hors session).
        session: session de chat (system prompt = instructions + bornes, **sans**
            les critères d'acceptation).
        registry: registre d'outils de l'agent (déjà filtré par ``tools.allow``).
        state: ressources de l'agent (partagées avec les tools ``sleep_for``/``usage``).
        budget: budget **propre** de l'agent (limites hétérogènes).
        access: accès forum borné de l'agent.
        sandbox: racine sandbox de l'agent.
        status: état de cycle de vie (posé par T04 ; ``created`` à la fabrication).
        wakes_used: réveils consommés — **maison unique** du compteur (M-11,
            PRD-017/TICKET-16) : lue par le scheduler (runtime, via ``rt.agent``) et par
            le superviseur (même champ, pas de dérive) ; ``ResourceState.wakes_used`` n'en
            est qu'une vue dérivée resynchronisée à un point.
    """

    spec: AgentSpec
    session: ChatSession
    registry: ToolRegistry
    state: ResourceState
    budget: Budget
    access: ForumAccess
    sandbox: Path
    status: str = "created"
    wakes_used: int = 0
    provider: str | None = None
    model: str = ""
    thinking: str | None = None


@dataclass(frozen=True)
class AgentDetails:
    """Détail d'introspection d'un agent (ressources + cycle de vie)."""

    handle: str
    status: str
    tokens_used: int
    tokens_remaining: int | None
    turns: int
    wakes_used: int
    max_wakes: int | None


def _system_prompt(spec: AgentSpec) -> str:
    """System prompt = instructions + paramètres vitaux (jamais l'acceptation).

    Les paramètres vitaux (budget de tokens, nombre de réveils) sont gravés ici de
    façon **immutable** : l'agent connaît ses limites et leur caractère vital (les
    atteindre = mort = échec de mission). Les **valeurs courantes**, elles, sont
    réinjectées à chaque réveil dans la conversation (voir ``Lifecycle``).
    """
    parts = [spec.instructions.strip()] if spec.instructions.strip() else []
    vitals: list[str] = []
    if spec.limits.death_threshold is not None:
        vitals.append(
            f"seuil de mort {spec.limits.death_threshold} tokens "
            f"(tu démarres à 0 consommé)"
        )
    if spec.limits.max_wakes is not None:
        vitals.append(f"{spec.limits.max_wakes} réveils max (tu démarres à 0 utilisé)")
    if spec.limits.time_limit_s is not None:
        vitals.append(f"limite {spec.limits.time_limit_s:g} s")
    if spec.limits.max_sleep_s is not None:
        vitals.append(f"sommeil ≤ {spec.limits.max_sleep_s:g} s")
    if vitals:
        parts.append(
            "**Paramètres vitaux** : " + " ; ".join(vitals) + ". Ce sont tes limites "
            "vitales — les atteindre = mort = échec de la mission."
        )
    return "\n\n".join(parts)


def _build_registry(
    spec: AgentSpec, sandbox: Path, access: ForumAccess, state: ResourceState
) -> ToolRegistry:
    """Registre complet (forum + workspace + autonome) filtré par ``tools.allow``.

    Filtrage par intersection : seuls les outils dont le nom figure dans
    ``tools.allow`` sont enregistrés. ``allow`` vide → tous les outils.
    """
    # Le timeout d'exécution par défaut (30 s) entre en collision avec un
    # ``sleep_for`` aussi long que ``max_sleep_s`` : on le relève pour que le sommeil
    # réel de l'agent ne soit jamais coupé par le filet de sécurité des tools.
    timeout_s = max(DEFAULT_TOOL_TIMEOUT_S, state.max_sleep_s + 10.0)
    full = build_registry(sandbox, access, extra_specs=autonomous_specs(state))
    full.timeout_s = timeout_s
    allowed = spec.tools.allow
    if not allowed:
        return full
    allowed_set = set(allowed)
    full_names = {tool.name for tool in full.specs()}
    unknown = allowed_set - full_names
    if unknown:
        raise FactoryError(
            f"outils inconnus dans tools.allow : {sorted(unknown)} "
            f"(disponibles : {sorted(full_names)})"
        )
    registry = ToolRegistry(timeout_s=timeout_s)
    for tool_spec in full.specs():
        if tool_spec.name in allowed_set:
            registry.register(tool_spec)
    return registry


def _legacy_provider_factory(url: str, model: str) -> ProviderFactory:
    """Fabrique minimale (un seul provider générique ``legacy`` local).

    Utilisée quand ``AgentFactory`` reçoit ``url``/``model`` sans ``providers``
    (tests, appels historiques) : provider ``openai-chat`` déclaré comme un
    autre, sans preset ni exigence de clé.
    """
    spec = ProviderSpec(
        provider_id="legacy",
        base_url=url,
        lifecycle="remote",
        kind="openai-chat",
        local=True,
        check_models=False,
        capabilities=CapabilitiesSpec(seed=True, temperature=True),
    )
    catalog = ProviderCatalog(default="legacy", providers={"legacy": spec})
    return ProviderFactory(catalog, default_model=model, require_api_keys=False)


class AgentFactory:
    """Fabrique d'agents à partir de fiches, avec introspection.

    Args:
        run_dir: répertoire du run (sandboxes, historique).
        journal: journal du forum **partagé** entre agents.
        providers: fabrique de providers (PRD-025) — résolution et sessions par
            agent ; c'est le chemin nominal.
        url: URL du serveur d'inférence (rétrocompatibilité : sans ``providers``,
            construit une fabrique minimale sur un seul provider générique
            ``openai-chat`` d'identifiant ``legacy``).
        model: nom du modèle (idem, avec ``url``).
        max_total_tokens: plafond global de tokens (agrégé par la fabrique).
        max_tokens: plafond de tokens générés par requête modèle (PRD-024/T09 ;
            ``None`` = pas de plafond, comportement historique).

    Attributes:
        agents: agents créés, indexés par handle.
    """

    def __init__(
        self,
        *,
        run_dir: Path,
        journal: ForumJournal,
        url: str | None = None,
        model: str | None = None,
        providers: ProviderFactory | None = None,
        max_total_tokens: int | None = None,
        max_tokens: int | None = None,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.journal = journal
        if providers is None:
            if url is None or model is None:
                raise FactoryError(
                    "AgentFactory exige `providers` ou, à défaut, `url` et `model`."
                )
            providers = _legacy_provider_factory(url, model)
        self.providers = providers
        self.max_total_tokens = max_total_tokens
        self.max_tokens = max_tokens
        self.agents: dict[str, Agent] = {}
        # id(session) -> provider_id : l'ordonnanceur retrouve le provider d'une
        # session pour appliquer son flux normalisé et son plafond de concurrence.
        self._session_providers: dict[int, str] = {}
        # PRD-024/T01 : verrou de la fabrique pour l'agrégat et la carte des agents
        # (ordre d'acquisition : fabrique puis budget, jamais l'inverse).
        self._lock = threading.RLock()

    def create(self, spec: AgentSpec) -> Agent:
        """Fabrique un agent à partir de sa fiche. Lève :class:`FactoryError` si
        le handle est déjà pris (unicité requise pour l'introspection et le budget).
        """
        if spec.handle in self.agents:
            raise FactoryError(f"handle déjà créé : {spec.handle}")
        sandbox = self.run_dir / f"sandbox-{spec.handle}"
        sandbox.mkdir(parents=True, exist_ok=True)

        access = ForumAccess(self.journal, spec.handle)
        death = spec.limits.death_threshold
        # PRD-017/TICKET-09 : ``death_threshold`` borne l'**occupancy du contexte** par
        # agent (capacité), pas le coût cumulé. Si aucun seuil n'est fixé, il n'y a
        # **pas** de plafond de tokens par agent (le global reste le filet économique) :
        # un plafond caché à 24 000 créait un « budget » que le lifecycle ne traitait
        # pas comme une mort (agent zombie, retour IRL 2026-12-20).
        #
        # Pas de plafond de tours **dérivé** non plus : ``(max_rounds+1)*(max_wakes+1)``
        # était atteint bien avant les bornes vitales (surtout en heartbeat), puis
        # ``run_agent`` rendait ``budget`` sans appeler le modèle et l'orchestrateur
        # réveillait l'agent indéfiniment (valeurs figées). La vie est bornée par
        # ``death_threshold``, ``max_wakes``, ``time_limit_s`` et le filet
        # ``max_activations`` du lifecycle ; ``max_rounds`` borne chaque activation.
        budget = Budget(
            max_tokens_per_agent=death if death is not None else _UNLIMITED,
            max_total_tokens=self.max_total_tokens or _UNLIMITED,
            max_turns_per_agent=_UNLIMITED,
            death_threshold=death,
        )
        state = ResourceState(
            budget=budget,
            author=spec.handle,
            death_threshold=death,
            max_wakes=spec.limits.max_wakes if spec.limits.max_wakes is not None else 6,
            time_limit_s=spec.limits.time_limit_s,
            max_sleep_s=spec.limits.max_sleep_s
            if spec.limits.max_sleep_s is not None
            else 60.0,
        )
        registry = _build_registry(spec, sandbox, access, state)
        provider_id, model_id = self.providers.resolve(
            provider=spec.provider, model=spec.model
        )
        effective_model = self.providers.effective_model(provider_id, model_id)
        session = self.providers.build_session(
            spec.handle,
            provider=provider_id,
            model=model_id,
            system_prompt=_system_prompt(spec),
            max_history=spec.memory.max_history,
            # Paramètres d'échantillonnage par agent (PRD-018/T11) : défaut historique
            # ``temperature=0.0`` conservé quand la fiche n'en fixe pas.
            temperature=(
                spec.sampling.temperature
                if spec.sampling.temperature is not None
                else 0.0
            ),
            seed=spec.sampling.seed,
            max_tokens=self.max_tokens,
            tools=registry.tools_payload(),
        )
        agent = Agent(
            spec=spec,
            session=session,
            registry=registry,
            state=state,
            budget=budget,
            access=access,
            sandbox=sandbox,
            provider=provider_id,
            model=effective_model,
            thinking=getattr(session, "thinking", None),
        )
        with self._lock:
            self.agents[spec.handle] = agent
            self._session_providers[id(session)] = provider_id
        return agent

    def provider_for_session(self, session: Any) -> str:
        """Provider d'une session d'agent (défaut du catalogue si inconnue).

        Args:
            session: session de chat d'un agent.

        Returns:
            Identifiant du provider de la session.
        """
        with self._lock:
            return self._session_providers.get(
                id(session), self.providers.catalog.default
            )

    def assignments(self) -> dict[str, tuple[str, str]]:
        """Affectations effectives des agents créés : ``handle -> (provider, model)``."""
        with self._lock:
            agents = list(self.agents.values())
        return {
            agent.spec.handle: (agent.provider or "", agent.model) for agent in agents
        }

    def create_all(self, specs: list[AgentSpec]) -> list[Agent]:
        """Fabrique tous les agents d'un fichier de test (dans l'ordre des fiches)."""
        return [self.create(spec) for spec in specs]

    def total_tokens(self) -> int:
        """Tokens cumulés **tous agents confondus** (plafond global agrégé)."""
        with self._lock:
            agents = list(self.agents.values())
        return sum(
            agent.budget.usage_snapshot(agent.spec.handle).total_tokens
            for agent in agents
        )

    def snapshot(self) -> dict[str, Any]:
        """Photographie canonique de l'usage (source unique du rapport, PRD-017/T02).

        Consolidation **par agent** des :class:`~ai_studio.thering.runtime.budget.Budget` (chaque agent
        porte son propre budget) : une seule maison pour la métrique « tokens », lue
        ensuite par le rapport sans ré-agrégation manuelle (critère de fidélité).
        """
        per_agent: dict[str, dict[str, int]] = {}
        with self._lock:
            agents = list(self.agents.values())
        total = 0
        for agent in agents:
            handle = agent.spec.handle
            usage = agent.budget.usage_snapshot(handle)
            per_agent[handle] = {
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": usage.completion_tokens,
                "total_tokens": usage.total_tokens,
                "turns": usage.turns,
                "tool_calls": usage.tool_calls,
            }
            total += usage.total_tokens
        return {
            "per_agent": per_agent,
            "total_tokens": total,
            "max_total_tokens": self.max_total_tokens,
        }

    def global_exceeded(self) -> bool:
        """Vrai si le plafond global de tokens est atteint (si fixé)."""
        if self.max_total_tokens is None:
            return False
        return self.total_tokens() >= self.max_total_tokens

    def list_active(self) -> list[Agent]:
        """Agents non terminés (statut pas ``dead`` ni ``done``)."""
        with self._lock:
            return [a for a in self.agents.values() if a.status != "dead"]

    def details(self, handle: str) -> AgentDetails:
        """Détail d'introspection d'un agent (ressources + cycle de vie)."""
        with self._lock:
            agent = self.agents.get(handle)
        if agent is None:
            raise FactoryError(f"agent inconnu : {handle}")
        usage = agent.budget.usage_snapshot(handle)
        death = agent.spec.limits.death_threshold
        # Critère de mort = occupancy du contexte (PRD-017/TICKET-09) : l'introspection
        # rend la même grandeur (used + remaining = seuil), pas le coût cumulé.
        remaining = (death - usage.context_tokens) if death is not None else None
        return AgentDetails(
            handle=handle,
            status=agent.status,
            tokens_used=usage.context_tokens,
            tokens_remaining=remaining,
            turns=usage.turns,
            wakes_used=agent.wakes_used,
            max_wakes=agent.spec.limits.max_wakes,
        )
