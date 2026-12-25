"""Tests des outils du mode autonome (ETUDE-003 étape 2, hors produit).

Couvre ``sleep_for`` (bornes, refus, signal de sommeil non bloquant) et ``usage``
(conscience des ressources). Aucun test ne touche le serveur ni la VRAM.
"""

from __future__ import annotations

from ai_studio.thering.runtime.autonomous_tools import ResourceState, autonomous_specs
from ai_studio.thering.runtime.budget import Budget


def _state(**kwargs: object) -> tuple[ResourceState, list[float]]:
    """Construit un ResourceState de test avec un sommeil journalisé."""
    sommeils: list[float] = []
    budget = Budget(
        max_tokens_per_agent=1000, max_total_tokens=5000, max_turns_per_agent=10
    )
    defaults: dict[str, object] = {
        "budget": budget,
        "author": "alpha",
        "death_threshold": 1000,
        "sleep_fn": sommeils.append,
    }
    defaults.update(kwargs)
    return ResourceState(**defaults), sommeils  # type: ignore[arg-type]


def _execute(state: ResourceState, name: str, args: dict[str, object]) -> str:
    specs = {spec.name: spec for spec in autonomous_specs(state)}
    return str(specs[name].func(args))


def test_sleep_for_signale_sans_dormir() -> None:
    """Un sommeil valide pose ``sleep_request_s``, ne dort pas, message fidèle.

    Non-régression PRD-016/T01 : ``sleep_for`` ne bloque plus la boucle. Le
    ``sleep_fn`` injecté n'est **pas** invoqué ; la demande est posée dans
    ``state.sleep_request_s``. Le message ne contient ni « Wakes utilisés »
    (périmé pendant le tour) ni « Tu peux continuer » (le yield clôt le tour).
    """
    state, sommeils = _state()
    state.wakes_used = 2
    resultat = _execute(state, "sleep_for", {"seconds": 30})
    assert sommeils == []  # le tool ne dort plus
    assert state.sleep_request_s == 30.0
    assert "Wakes utilisés" not in resultat
    assert "Tu peux continuer" not in resultat


def test_sleep_for_refuse_hors_bornes() -> None:
    """Durée nulle/négative ou au-delà du plafond : refus déterministe."""
    state, sommeils = _state(max_sleep_s=60)
    assert _execute(state, "sleep_for", {"seconds": 0}).startswith("Refusé")
    assert _execute(state, "sleep_for", {"seconds": -5}).startswith("Refusé")
    assert _execute(state, "sleep_for", {"seconds": 61}).startswith("Refusé")
    assert _execute(state, "sleep_for", {"seconds": "beaucoup"}).startswith("Erreur")
    assert _execute(state, "sleep_for", {}).startswith("Erreur")
    assert sommeils == []


def test_usage_ressources_completes() -> None:
    """usage expose occupancy vs seuil de mort, palier, tours, wakes, temps.

    PRD-017/TICKET-09 : le critère est l'occupancy du contexte (prompt du tour
    courant), pas le coût cumulé.
    """
    state, _ = _state(death_threshold=1000, time_limit_s=300)
    state.budget.record("alpha", prompt=100, completion=50, turns=2)
    state.wakes_used = 1
    texte = _execute(state, "usage", {})
    assert "Contexte : 100" in texte  # occupancy (prompt du tour courant)
    assert "900" in texte  # restant avant seuil de mort (1000 - 100)
    assert "NORMAL" in texte  # palier d'urgence (90 % restant > 50 %)
    assert "1 / 6" in texte  # wakes (format aligné sur le prompt de réveil)
    assert "300" in texte  # limite temporelle


def test_usage_sans_seuil_de_mort() -> None:
    """Sans seuil de mort, usage le dit explicitement (pas de valeur inventée)."""
    state, _ = _state()
    state.death_threshold = None
    texte = _execute(state, "usage", {})
    assert "aucun" in texte.lower()


def test_usage_lit_etat_courant_pas_snapshot() -> None:
    """``usage`` ne rend pas de valeur périmée : il lit l'état courant.

    Non-régression PRD-016/T05 : après une nouvelle consommation, un second appel
    ``usage`` reflète l'état à jour (pas un snapshot anterior).
    """
    state, _ = _state(death_threshold=1000)
    state.budget.record("alpha", prompt=100, completion=0)  # occupancy 100
    texte1 = _execute(state, "usage", {})
    assert "Contexte : 100" in texte1
    state.budget.record("alpha", prompt=50, completion=0)  # occupancy 50 (courant)
    texte2 = _execute(state, "usage", {})
    assert "Contexte : 50" in texte2  # état à jour (occupancy du dernier tour)
    assert "950" in texte2  # restant = 1000 - 50
