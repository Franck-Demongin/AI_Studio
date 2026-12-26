"""Tests de la fabrique d'agents + introspection (PRD-015, TICKET-02).

Hétérogénéité (deux fiches → deux agents distincts), filtre ``tools.allow``,
non-fuite des critères d'acceptation dans la session, introspection, agrégat global.
Aucun test ne touche le serveur ni la VRAM (``ChatSession`` ne se connecte qu'au
premier envoi).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from ai_studio.thering.factory import AgentFactory, FactoryError
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.testfile import (
    AcceptanceSpec,
    AgentSpec,
    LimitsSpec,
    SamplingSpec,
    ToolsSpec,
)

ALL_TOOLS = {
    "read_forum",
    "post_forum",
    "read_file",
    "write_file",
    "list_directory",
    "sleep_for",
    "usage",
}


def _factory(tmp_path: Path, **kwargs: object) -> AgentFactory:
    journal = ForumJournal(tmp_path / "forum.jsonl")
    return AgentFactory(
        run_dir=tmp_path,
        journal=journal,
        url="http://127.0.0.1:1",  # jamais contacté (pas d'envoi)
        model="modele-test",
        **kwargs,  # type: ignore[arg-type]
    )


def _spec(
    handle: str,
    *,
    allow: list[str] | None = None,
    death: int | None = None,
    max_wakes: int | None = None,
    max_sleep: float | None = None,
    acceptance: AcceptanceSpec | None = None,
    instructions: str = "Consigne de test.",
) -> AgentSpec:
    return AgentSpec(
        handle=handle,
        instructions=instructions,
        acceptance=acceptance,
        tools=ToolsSpec(allow=allow or []),
        limits=LimitsSpec(
            death_threshold=death, max_wakes=max_wakes, max_sleep_s=max_sleep
        ),
    )


def test_two_specs_two_distinct_agents(tmp_path: Path) -> None:
    """Hétérogénéité first-class : tools et limites propres par agent."""
    factory = _factory(tmp_path)
    a = factory.create(_spec("a", allow=["read_file", "sleep_for"], death=1000))
    b = factory.create(_spec("b", allow=["write_file", "usage"], death=5000))
    # A a read_file + sleep_for, pas write_file.
    assert a.registry.get("read_file") is not None
    assert a.registry.get("sleep_for") is not None
    assert a.registry.get("write_file") is None
    # B est l'asymétrique de A.
    assert b.registry.get("write_file") is not None
    assert b.registry.get("usage") is not None
    assert b.registry.get("read_file") is None
    # Budgets hétérogènes distincts.
    assert a.budget.death_threshold == 1000
    assert b.budget.death_threshold == 5000


def test_empty_allow_means_all_tools(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    agent = factory.create(_spec("solo"))
    names = {tool.name for tool in agent.registry.specs()}
    assert ALL_TOOLS <= names


def test_acceptance_not_leaked_into_session(tmp_path: Path) -> None:
    """Invariant PRD §3.8 : l'agent ne voit jamais ses critères d'acceptation."""
    factory = _factory(tmp_path)
    acc = AcceptanceSpec(
        mode="artifact", artifact_file="result.txt", expected="Q7Z4-8M2P"
    )
    agent = factory.create(_spec("alpha", acceptance=acc))
    prompt = agent.session.system_prompt or ""
    assert "Q7Z4-8M2P" not in prompt
    assert "result.txt" not in prompt
    assert "acceptance" not in prompt.lower()
    # Mais la fiche (tenue côté orchestrateur) la conserve intacte.
    assert agent.spec.acceptance is not None
    assert agent.spec.acceptance.expected == "Q7Z4-8M2P"


def test_system_prompt_includes_instructions_and_bounds(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    agent = factory.create(
        _spec("alpha", instructions="Aide l'utilisateur.", death=14000, max_wakes=3)
    )
    prompt = agent.session.system_prompt or ""
    assert "Aide l'utilisateur." in prompt
    assert "14000" in prompt
    assert "3 réveils" in prompt
    # Cadrage vital : état initial + survie/mort, gravés de façon immutable.
    assert "Paramètres vitaux" in prompt
    assert "0 consommé" in prompt
    assert "0 utilisé" in prompt
    assert "mort" in prompt


def test_introspection(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    factory.create(_spec("a", death=1000, max_wakes=3))
    factory.create(_spec("b", death=2000, max_wakes=5))
    active = factory.list_active()
    assert {agent.spec.handle for agent in active} == {"a", "b"}
    detail = factory.details("a")
    assert detail.handle == "a"
    assert detail.status == "created"
    assert detail.tokens_used == 0
    assert detail.tokens_remaining == 1000
    assert detail.max_wakes == 3
    assert detail.wakes_used == 0


def test_dead_agent_excluded_from_active(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    factory.create(_spec("a"))
    factory.create(_spec("b"))
    factory.agents["a"].status = "dead"
    assert {agent.spec.handle for agent in factory.list_active()} == {"b"}


def test_duplicate_handle_raises(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    factory.create(_spec("a"))
    with pytest.raises(FactoryError, match="déjà créé"):
        factory.create(_spec("a"))


def test_details_unknown_handle_raises(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    with pytest.raises(FactoryError, match="inconnu"):
        factory.details("zzz")


def test_global_token_aggregation(tmp_path: Path) -> None:
    """Le plafond global est agrégé par la fabrique (Budgets par agent)."""
    factory = _factory(tmp_path, max_total_tokens=100)
    a = factory.create(_spec("a"))
    b = factory.create(_spec("b"))
    a.budget.record("a", prompt=30, completion=20)  # 50
    b.budget.record("b", prompt=10, completion=10)  # 20
    assert factory.total_tokens() == 70
    assert not factory.global_exceeded()
    a.budget.record("a", prompt=20, completion=20)  # a=90, total=110
    assert factory.global_exceeded()


def test_create_all(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    agents = factory.create_all([_spec("a"), _spec("b"), _spec("c")])
    assert len(agents) == 3
    assert {agent.spec.handle for agent in factory.list_active()} == {"a", "b", "c"}


def test_unknown_tool_in_allow_raises(tmp_path: Path) -> None:
    """Anti-coquille : un nom d'outil inconnu dans tools.allow est un échec explicite."""
    factory = _factory(tmp_path)
    with pytest.raises(FactoryError, match="outils inconnus"):
        factory.create(_spec("a", allow=["read_file", "teleport"]))


def test_budget_pas_de_plafond_de_tours_derive(tmp_path: Path) -> None:
    """Plus de plafond de tours dérivé (retour IRL 2026-12-20 : agent zombie).

    L'ancien ``(max_rounds+1)*(max_wakes+1)`` était atteint bien avant les bornes
    vitales (surtout en heartbeat), puis ``run_agent`` rendait ``budget`` sans appeler
    le modèle et l'orchestrateur le réveillait sans fin. La vie est bornée par
    ``death_threshold``, ``max_wakes``, ``time_limit_s`` et ``max_activations``.
    """
    factory = _factory(tmp_path)
    spec = AgentSpec(
        handle="a", instructions="x", limits=LimitsSpec(max_rounds=4, max_wakes=3)
    )
    agent = factory.create(spec)
    assert agent.budget.max_turns_per_agent >= 10**9


def test_max_wakes_zero_pas_de_valeur_cachee(tmp_path: Path) -> None:
    """PRD-017/T06 (M-03) : ``max_wakes=0`` explicite → 0, jamais 6 en silence."""
    factory = _factory(tmp_path)
    spec = AgentSpec(handle="a", instructions="x", limits=LimitsSpec(max_wakes=0))
    agent = factory.create(spec)
    assert agent.state.max_wakes == 0
    assert agent.budget.max_turns_per_agent >= 10**9


def test_max_rounds_zero_pas_de_valeur_cachee(tmp_path: Path) -> None:
    """PRD-017/T06 (M-03) : ``max_rounds=0`` explicite → 0, jamais 50 en silence."""
    factory = _factory(tmp_path)
    spec = AgentSpec(handle="a", instructions="x", limits=LimitsSpec(max_rounds=0))
    agent = factory.create(spec)
    # rounds=0 (non 50) → plafond = (0+1) × (6+1) = 7 (max_wakes défaut = 6).
    assert agent.spec.limits.max_rounds == 0
    assert agent.budget.max_turns_per_agent >= 10**9


def test_registry_timeout_covers_max_sleep(tmp_path: Path) -> None:
    """Le timeout d'exécution des tools est relevé pour couvrir le sleep_for le plus long.

    Régression : le timeout par défaut (30 s) entrait en collision avec un
    sleep_for(30) (« délai d'exécution dépassé »), coupant le sommeil réel de l'agent.
    """
    factory = _factory(tmp_path)
    agent = factory.create(_spec("a", allow=["sleep_for"], max_sleep=30))
    # timeout = max(défaut 30, max_sleep 30 + marge 10) = 40 > 30.
    assert agent.registry.timeout_s > 30


def test_sampling_propage_par_agent(tmp_path: Path) -> None:
    """PRD-018/T11 — `sampling.seed`/`temperature` par agent → `ChatSession`.

    Défaut historique conservé pour un agent sans section `sampling` : température 0.0,
    seed absent (non envoyé).
    """
    factory = _factory(tmp_path)
    a = factory.create(
        AgentSpec(
            handle="a",
            instructions="x",
            sampling=SamplingSpec(seed=7, temperature=0.3),
        )
    )
    assert a.session.seed == 7
    assert a.session.temperature == 0.3
    b = factory.create(AgentSpec(handle="b", instructions="x"))
    assert b.session.seed is None
    assert b.session.temperature == 0.0


def test_agregat_factory_thread_safe(tmp_path: Path) -> None:
    """PRD-024/T01 — l'agrégat global reste cohérent pendant des écritures concurrentes."""
    from threading import Barrier, Thread

    factory = _factory(tmp_path, max_total_tokens=10**9)
    agents = [factory.create(_spec(f"a{index}", allow=["usage"])) for index in range(4)]
    barrier = Barrier(len(agents))
    rounds = 100

    def record(agent: object, index: int) -> None:
        barrier.wait()
        for _ in range(rounds):
            agent.budget.record(  # type: ignore[attr-defined]
                f"a{index}", prompt=3, completion=2, turns=1
            )

    threads = [
        Thread(target=record, args=(agent, index)) for index, agent in enumerate(agents)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    snap = factory.snapshot()
    assert snap["total_tokens"] == len(agents) * rounds * 5
    assert (
        sum(entry["total_tokens"] for entry in snap["per_agent"].values())
        == snap["total_tokens"]
    )
    assert factory.total_tokens() == snap["total_tokens"]
    assert factory.global_exceeded() is False
    details = factory.details("a0")
    assert details.turns == rounds
    assert details.tokens_used == 3


def test_max_tokens_propage_a_la_session(tmp_path: Path) -> None:
    """PRD-024/T09 — le plafond de génération par requête atteint ChatSession."""
    factory = _factory(tmp_path, max_tokens=1234)
    agent = factory.create(_spec("a", allow=["usage"]))
    assert agent.session.max_tokens == 1234
    factory_unbounded = _factory(tmp_path / "unbounded")
    agent2 = factory_unbounded.create(_spec("a", allow=["usage"]))
    assert agent2.session.max_tokens is None


def test_factory_provider_et_modele_par_agent(tmp_path: Path) -> None:
    """PRD-025/TICKET-04 : AgentFactory consomme la ProviderFactory (par agent)."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    settings = tmp_path / "settings.toml"
    settings.write_text(
        '[providers]\ndefault = "polystrata"\n\n'
        '[providers.polystrata]\nkind = "polystrata"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n\n'
        '[providers."ollama-cloud"]\nkind = "openai-chat"\n'
        'base_url = "https://ollama.com/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "OLLAMA_API_KEY"\n'
        "max_concurrent = 3\n"
        "local = false\n"
        "capabilities = { seed = true, temperature = true }\n",
        encoding="utf-8",
    )
    catalog = load_providers_config(settings, env={})
    providers = ProviderFactory(
        catalog, default_model="modele-global", require_api_keys=False
    )
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(run_dir=tmp_path, journal=journal, providers=providers)
    a = factory.create(
        AgentSpec(
            handle="a",
            instructions="x",
            provider="ollama-cloud",
            model="gpt-oss:120b",
            limits=LimitsSpec(),
        )
    )
    assert (a.provider, a.model) == ("ollama-cloud", "gpt-oss:120b")
    assert a.session.url == "https://ollama.com/v1/chat/completions"
    assert a.session.model == "gpt-oss:120b"
    assert factory.provider_for_session(a.session) == "ollama-cloud"
    b = factory.create(AgentSpec(handle="b", instructions="x", limits=LimitsSpec()))
    assert (b.provider, b.model) == ("polystrata", "modele-global")
    assert b.session.url == "http://127.0.0.1:8080/v1/chat/completions"
    assert factory.assignments() == {
        "a": ("ollama-cloud", "gpt-4o-mini" if False else "gpt-oss:120b"),
        "b": ("polystrata", "modele-global"),
    }


def test_factory_degradations_remontees_dans_le_session(tmp_path: Path) -> None:
    """Capacité temperature non supportée → champ omis + dégradation consignée."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    settings = tmp_path / "settings.toml"
    settings.write_text(
        '[providers."p"]\nkind = "openai-chat"\n'
        'base_url = "https://p/v1"\n'
        'lifecycle = "remote"\n'
        "local = false\n"
        "capabilities = { temperature = false }\n",
        encoding="utf-8",
    )
    catalog = load_providers_config(settings, env={})
    providers = ProviderFactory(catalog, default_model="d", require_api_keys=False)
    journal = ForumJournal(tmp_path / "forum.jsonl")
    factory = AgentFactory(run_dir=tmp_path, journal=journal, providers=providers)
    agent = factory.create(
        AgentSpec(
            handle="a",
            instructions="x",
            provider="p",
            model="m",
            sampling=SamplingSpec(temperature=0.4, seed=3),
            limits=LimitsSpec(),
        )
    )
    assert agent.session.temperature is None
    assert agent.session.seed is None
    caps = {d.capability: d for d in providers.degradations()}
    assert caps["temperature"].agents == ("a",)
    assert caps["thinking"].agents == ("a",)
    assert "seed" in caps


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="runtime sandbox Linux uniquement (PRD-010 fail-closed hors Linux)",
)
