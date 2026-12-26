"""Tests unitaires de la brique tools (PRD-008 / TICKET-01).

Cible : :mod:`ai_studio.core.tools` — registre, sérialisation OpenAI,
validation d'arguments et exécution gardée. Sans HTTP ni serveur.
"""

from __future__ import annotations

import re
import time
from typing import Any

import pytest

from ai_studio.core.tools import (
    ToolError,
    ToolFunc,
    ToolRegistry,
    ToolSpec,
    default_registry,
    validate_arguments,
)

_HORODATAGE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")


def _tool(name: str = "t", func: ToolFunc | None = None) -> ToolSpec:
    """Construit un ToolSpec minimal de test."""
    return ToolSpec(
        name=name,
        description=f"tool de test {name}",
        parameters={"type": "object", "properties": {}, "required": []},
        func=func if func is not None else (lambda args: "ok"),
    )


# --- Registre -----------------------------------------------------------------


def test_register_et_get() -> None:
    registre = ToolRegistry()
    spec = _tool("alpha")
    registre.register(spec)
    assert registre.get("alpha") is spec
    assert registre.get("inconnu") is None


def test_register_doublon_leve_tool_error() -> None:
    registre = ToolRegistry()
    registre.register(_tool("alpha"))
    with pytest.raises(ToolError, match="déjà enregistré"):
        registre.register(_tool("alpha"))


def test_specs_dans_ordre_enregistrement() -> None:
    registre = ToolRegistry()
    registre.register(_tool("b"))
    registre.register(_tool("a"))
    assert [spec.name for spec in registre.specs()] == ["b", "a"]


def test_tools_payload_format_openai() -> None:
    registre = ToolRegistry()
    spec = ToolSpec(
        name="alpha",
        description="desc",
        parameters={"type": "object", "properties": {"x": {"type": "string"}}},
        func=lambda args: "ok",
    )
    registre.register(spec)
    assert registre.tools_payload() == [
        {
            "type": "function",
            "function": {
                "name": "alpha",
                "description": "desc",
                "parameters": {
                    "type": "object",
                    "properties": {"x": {"type": "string"}},
                },
            },
        }
    ]


def test_tools_payload_registre_vide() -> None:
    assert ToolRegistry().tools_payload() == []


# --- Validation d'arguments --------------------------------------------------


def test_validate_arguments_valide() -> None:
    schema = {
        "type": "object",
        "properties": {"x": {"type": "string"}},
        "required": ["x"],
    }
    assert validate_arguments(schema, {"x": "v"}) == []


def test_validate_arguments_requis_manquant() -> None:
    schema = {
        "type": "object",
        "properties": {"x": {"type": "string"}},
        "required": ["x"],
    }
    erreurs = validate_arguments(schema, {})
    assert erreurs == ["paramètre requis manquant : x"]


def test_validate_arguments_type_invalide() -> None:
    schema = {"type": "object", "properties": {"x": {"type": "string"}}}
    assert validate_arguments(schema, {"x": 5}) == ["x : type attendu « string »"]


def test_validate_arguments_bool_refuse_comme_integer() -> None:
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
    assert validate_arguments(schema, {"n": True}) != []
    assert validate_arguments(schema, {"n": 3}) == []


def test_validate_arguments_objet_imbrique() -> None:
    schema = {
        "type": "object",
        "properties": {
            "pos": {
                "type": "object",
                "properties": {"lat": {"type": "number"}},
                "required": ["lat"],
            }
        },
    }
    assert validate_arguments(schema, {"pos": {"lon": 1.0}}) == [
        "pos.lat : propriété requise manquante"
    ]
    assert validate_arguments(schema, {"pos": {"lat": "paris"}}) == [
        "pos.lat : type attendu « number »"
    ]


def test_validate_arguments_tableau_avec_items() -> None:
    schema = {
        "type": "object",
        "properties": {"vals": {"type": "array", "items": {"type": "integer"}}},
    }
    assert validate_arguments(schema, {"vals": [1, "deux", 3]}) == [
        "vals[1] : type attendu « integer »"
    ]


def test_validate_arguments_proprietes_inconnues_tolerees() -> None:
    schema = {"type": "object", "properties": {"x": {"type": "string"}}}
    assert validate_arguments(schema, {"x": "v", "bruit": 42}) == []


# --- Exécution gardée --------------------------------------------------------


def test_execute_succes() -> None:
    registre = ToolRegistry()
    registre.register(_tool("echo", lambda args: f"vu:{args.get('x')}"))
    assert registre.execute("echo", {"x": "1"}) == "vu:1"


def test_execute_arguments_chaine_json() -> None:
    registre = ToolRegistry()
    registre.register(_tool("echo", lambda args: f"vu:{args.get('x')}"))
    assert registre.execute("echo", '{"x": "1"}') == "vu:1"


def test_execute_chaine_vide_equipe_a_objet_vide() -> None:
    registre = ToolRegistry()
    registre.register(_tool("compte", lambda args: f"n={len(args)}"))
    assert registre.execute("compte", "") == "n=0"


def test_execute_json_invalide() -> None:
    registre = ToolRegistry()
    registre.register(_tool("t"))
    assert "arguments JSON invalides" in registre.execute("t", "{pas du json")


def test_execute_json_non_objet() -> None:
    registre = ToolRegistry()
    registre.register(_tool("t"))
    assert "doivent former un objet" in registre.execute("t", "[1, 2]")


def test_execute_outil_inconnu() -> None:
    assert "outil inconnu" in ToolRegistry().execute("blat", {})


def test_execute_erreurs_de_validation_traduites() -> None:
    registre = ToolRegistry()
    registre.register(
        ToolSpec(
            name="t",
            description="d",
            parameters={
                "type": "object",
                "properties": {"x": {"type": "string"}},
                "required": ["x"],
            },
            func=lambda args: "ok",
        )
    )
    resultat = registre.execute("t", {})
    assert resultat.startswith("Erreur : arguments invalides")
    assert "paramètre requis manquant : x" in resultat


def test_execute_exception_traduite_en_erreur() -> None:
    def boomech(args: dict[str, Any]) -> str:
        raise ValueError("coup de bol")

    registre = ToolRegistry()
    registre.register(_tool("boom", boomech))
    resultat = registre.execute("boom", {})
    assert resultat.startswith("Erreur : échec")
    assert "coup de bol" in resultat


def test_execute_timeout() -> None:
    def lent(args: dict[str, Any]) -> str:
        time.sleep(0.3)
        return "trop tard"

    registre = ToolRegistry(timeout_s=0.05)
    registre.register(_tool("lent", lent))
    debut = time.monotonic()
    resultat = registre.execute("lent", {})
    assert time.monotonic() - debut < 0.25
    assert "délai d'exécution dépassé" in resultat
    assert "0,05" in resultat or "0.05" in resultat


# --- Tools de démo -----------------------------------------------------------


def test_default_registry_outils_attendus() -> None:
    registre = default_registry()
    assert {spec.name for spec in registre.specs()} == {"heure_locale", "calcul"}
    assert len(registre.tools_payload()) == 2


def test_heure_locale_sans_argument() -> None:
    registre = default_registry()
    resultat = registre.execute("heure_locale", {})
    assert not resultat.startswith("Erreur")
    assert _HORODATAGE.match(resultat)


def test_heure_locale_avec_fuseau() -> None:
    registre = default_registry()
    resultat = registre.execute("heure_locale", {"fuseau": "Europe/Paris"})
    assert not resultat.startswith("Erreur")
    assert resultat.endswith("(Europe/Paris)")
    assert _HORODATAGE.match(resultat)


def test_heure_locale_fuseau_iana_sans_base_systeme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T02 : tzdata fournit le fallback IANA (Windows sans base système)."""
    import zoneinfo

    original = zoneinfo.TZPATH
    zoneinfo.reset_tzpath([])
    try:
        resultat = default_registry().execute(
            "heure_locale", {"fuseau": "Europe/Paris"}
        )
    finally:
        zoneinfo.reset_tzpath(original)
    assert not resultat.startswith("Erreur")
    assert resultat.endswith("(Europe/Paris)")


def test_heure_locale_fuseau_inconnu() -> None:
    registre = default_registry()
    resultat = registre.execute("heure_locale", {"fuseau": "Gotham/Nothing"})
    assert "fuseau horaire inconnu" in resultat


def test_calcul_expression_valide() -> None:
    registre = default_registry()
    assert registre.execute("calcul", {"expression": "2 + 3 * 4"}) == "14"
    assert registre.execute("calcul", {"expression": "(2 + 3) * 4"}) == "20"
    assert registre.execute("calcul", {"expression": "7 / 2"}) == "3.5"
    assert registre.execute("calcul", {"expression": "2 ** 10"}) == "1024"
    assert registre.execute("calcul", {"expression": "-5 + 3"}) == "-2"


def test_calcul_expression_invalide() -> None:
    registre = default_registry()
    assert "expression invalide" in registre.execute(
        "calcul", {"expression": "import os"}
    )


def test_calcul_syntaxe_non_arithmetique() -> None:
    registre = default_registry()
    resultat = registre.execute("calcul", {"expression": "prix * 2"})
    assert "expression non supportée" in resultat


def test_calcul_division_par_zero() -> None:
    registre = default_registry()
    assert "Erreur" in registre.execute("calcul", {"expression": "1 / 0"})


def test_calcul_exposant_trop_grand() -> None:
    registre = default_registry()
    resultat = registre.execute("calcul", {"expression": "9 ** 9 ** 9"})
    assert "exposant entier trop grand" in resultat


def test_calcul_resultat_non_fini() -> None:
    registre = default_registry()
    assert "résultat non fini" in registre.execute(
        "calcul", {"expression": "1e308 * 10"}
    )
