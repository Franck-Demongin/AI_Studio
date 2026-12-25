"""Brique tools : registre de function calling, sérialisation, exécution gardée.

Domaine propre au PRD-008 (support des tools) : spécifications de tools
(:class:`ToolSpec`), registre explicite (:class:`ToolRegistry`), sérialisation
vers le champ ``tools`` de l'API OpenAI-compatible du serveur PolyStrata, et
exécution locale gardée (timeout, validation des arguments, erreurs traduites
en résultat — jamais de crash propagé à la boucle agent).

Les tools sont envoyés au champ ``tools`` de chaque requête chat ; c'est le
serveur qui les rend dans le tour system via le chat template (bloc ``# Tools``)
— le client n'injecte jamais de définition de tool dans le prompt système
(cf. ``brain/notes/integration-tools-moe.md``, « Faits vérifiés »).

Dépendances internes : aucune — ce module est une feuille du graphe de
dépendances (il n'importe même pas :mod:`ai_studio.core.contracts`).
"""

from __future__ import annotations

import ast
import json
import math
import operator
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

#: Délai maximum d'exécution d'un tool, en secondes (PRD-008, point 4 tranché :
#: 10 s à l'origine ; relevé à 30 s par PRD-011 §3.1 — global, pas par tool).
DEFAULT_TOOL_TIMEOUT_S = 30.0

#: Exposant entier maximal accepté par le tool de démo :func:`_calcul`.
_MAX_INT_EXPONENT = 100

#: Longueur maximale d'une expression arithmétique (tool de démo :func:`_calcul`).
_MAX_EXPRESSION_LENGTH = 200

#: Variable d'environnement : délai artificiel (en secondes) ajouté au tool de
#: démo :func:`_calcul` pour rendre le spinner de phase tools observable en
#: conditions réelles (PRD-009, vérification IRL). Les tools de démo renvoient
#: instantanément — sans délai, le spinner est illisible. Absent, vide ou non
#: numérique → aucun délai (comportement nominal, tests rapides). À maintenir
#: sous :data:`DEFAULT_TOOL_TIMEOUT_S` (30 s), sinon le tool timeout.
_TOOL_DELAY_ENV = "AI_STUDIO_TOOL_DELAY_S"

#: Callable d'un tool : arguments validés (dict) → contenu du résultat (str).
ToolFunc = Callable[[dict[str, Any]], str]


class ToolError(Exception):
    """Erreur interne d'un tool ; ne fuit jamais hors de :meth:`ToolRegistry.execute`."""


@dataclass(frozen=True)
class ToolSpec:
    """Spécification d'un tool, au format function calling OpenAI.

    Attributes:
        name: nom unique du tool, tel que vu par le modèle.
        description: description lue par le modèle pour choisir le tool.
        parameters: schéma JSON-Schema des paramètres (objet ``type: object``).
        func: callable exécuté localement ; reçoit les arguments validés et
            renvoie le contenu du résultat.
        confirmation: prédicat de confirmation HITL (TICKET-04 PRD-013). Reçoit
            les arguments validés (dict) ; renvoie une description de
            confirmation (cible + action) si l'appel est sensible, ``None``
            sinon. ``None`` (défaut) → aucun prompt (rétrocompatible). La demande
            est posée sur le **thread principal** au niveau dispatch
            (``cli._run_tool_call``), jamais dans ``func`` (thread worker —
            PRD §3.3).
    """

    name: str
    description: str
    parameters: dict[str, Any]
    func: ToolFunc
    confirmation: Callable[[dict[str, Any]], str | None] | None = None


def _sous_dict(schema: dict[str, Any], cle: str) -> dict[str, Any]:
    """Extrait une sous-section de schéma (objet), ou un dict vide."""
    valeur = schema.get(cle)
    return valeur if isinstance(valeur, dict) else {}


def _sous_liste(schema: dict[str, Any], cle: str) -> list[Any]:
    """Extrait une sous-section de schéma (liste), ou une liste vide."""
    valeur = schema.get(cle)
    return valeur if isinstance(valeur, list) else []


def _verifier_type(valeur: Any, type_json: str) -> bool:
    """Teste une valeur Python contre un type JSON-Schema de base.

    Args:
        valeur: valeur à tester.
        type_json: nom de type JSON-Schema (`string`, `integer`, `number`,
            `boolean`, `object`, `array`).

    Returns:
        `True` si la valeur respecte le type ; les types inconnus du
        validateur sont tolérés (le schéma reste alors indicatif).
    """
    if type_json == "boolean":
        return isinstance(valeur, bool)
    if type_json == "integer":
        return isinstance(valeur, int) and not isinstance(valeur, bool)
    if type_json == "number":
        return isinstance(valeur, (int, float)) and not isinstance(valeur, bool)
    if type_json == "string":
        return isinstance(valeur, str)
    if type_json == "object":
        return isinstance(valeur, dict)
    if type_json == "array":
        return isinstance(valeur, list)
    return True


def _valider_valeur(nom: str, valeur: Any, schema: dict[str, Any]) -> list[str]:
    """Valide récursivement une valeur contre un sous-schéma de propriétés.

    Args:
        nom: nom (ou chemin qualifié) de la valeur, pour les messages.
        valeur: valeur à contrôler.
        schema: sous-schéma JSON-Schema (``type``, ``properties``,
            ``required``, ``items``).

    Returns:
        Liste de messages d'erreur, vide si la valeur est valide.
    """
    type_json = schema.get("type")
    if isinstance(type_json, str) and not _verifier_type(valeur, type_json):
        return [f"{nom} : type attendu « {type_json} »"]
    erreurs: list[str] = []
    if isinstance(valeur, dict):
        for requis in _sous_liste(schema, "required"):
            if isinstance(requis, str) and requis not in valeur:
                erreurs.append(f"{nom}.{requis} : propriété requise manquante")
        sous = _sous_dict(schema, "properties")
        for cle, val in valeur.items():
            spec = sous.get(cle)
            if isinstance(spec, dict):
                erreurs.extend(_valider_valeur(f"{nom}.{cle}", val, spec))
    elif isinstance(valeur, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for indice, element in enumerate(valeur):
                erreurs.extend(_valider_valeur(f"{nom}[{indice}]", element, items))
    return erreurs


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> list[str]:
    """Valide des arguments contre un schéma JSON (validateur maison, stdlib).

    Couvre les propriétés requises et les types de base (`string`, `integer`,
    `number`, `boolean`, `object`, `array`), avec récursion dans `properties`
    et `items`. Les propriétés inconnues sont tolérées : le callable décide.

    Args:
        schema: schéma JSON-Schema des paramètres du tool.
        arguments: arguments à contrôler.

    Returns:
        Liste de messages d'erreur ; vide si les arguments sont valides.
    """
    erreurs: list[str] = []
    proprietes = _sous_dict(schema, "properties")
    for requis in _sous_liste(schema, "required"):
        if isinstance(requis, str) and requis not in arguments:
            erreurs.append(f"paramètre requis manquant : {requis}")
    for nom, valeur in arguments.items():
        spec = proprietes.get(nom)
        if isinstance(spec, dict):
            erreurs.extend(_valider_valeur(nom, valeur, spec))
    return erreurs


class ToolRegistry:
    """Registre explicite de tools (PRD-008, TICKET-01).

    Enregistrement statique en code (pas de manifeste de configuration pour
    la v1 — chantier distinct) ; sérialisation au format OpenAI via
    :meth:`tools_payload` ; exécution gardée via :meth:`execute`.

    Attributes:
        timeout_s: délai maximum d'exécution d'un tool, en secondes.
    """

    def __init__(self, timeout_s: float = DEFAULT_TOOL_TIMEOUT_S) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self.timeout_s = timeout_s

    def register(self, spec: ToolSpec) -> None:
        """Enregistre un tool ; refuse un doublon de nom.

        Args:
            spec: spécification du tool à enregistrer.

        Raises:
            ToolError: si un tool du même nom est déjà enregistré.
        """
        if spec.name in self._tools:
            raise ToolError(f"tool déjà enregistré : {spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        """Retourne la spécification d'un tool, ou `None` si le nom est inconnu.

        Args:
            name: nom du tool.

        Returns:
            La :class:`ToolSpec` correspondante, ou `None`.
        """
        return self._tools.get(name)

    def specs(self) -> list[ToolSpec]:
        """Retourne les spécifications enregistrées, dans l'ordre d'enregistrement.

        Returns:
            Liste de :class:`ToolSpec`.
        """
        return list(self._tools.values())

    def tools_payload(self) -> list[dict[str, Any]]:
        """Sérialise le registre au format du champ `tools` de l'API OpenAI.

        Returns:
            Liste `{"type": "function", "function": {...}}`, prête à être
            jointe à chaque requête chat. La même liste doit être envoyée à
            chaque requête : l'omettre changerait le préfixe rendu côté
            serveur et invalidierait le cache KV (cf. PRD-008 §2).
        """
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for spec in self._tools.values()
        ]

    def execute(self, name: str, arguments: dict[str, Any] | str) -> str:
        """Exécute un tool de façon gardée ; renvoie toujours une chaîne.

        Aucune exception n'est propagée : outil inconnu, arguments JSON ou
        schéma invalides, échec d'exécution et dépassement de délai sont tous
        traduits en message d'erreur — qui sera renvoyé au modèle comme
        contenu du message `tool` (PRD-008, point 4 tranché).

        Args:
            name: nom du tool à exécuter.
            arguments: arguments sous forme de dict, ou de chaîne JSON (le
                serveur transmet les arguments en deltas textuels ; le
                TICKET-03 les réassemblera avant l'appel).

        Returns:
            Contenu du résultat (chaîne), ou message d'erreur décrivant le
            problème.
        """
        spec = self._tools.get(name)
        if spec is None:
            return f"Erreur : outil inconnu « {name} »."
        brut: object = arguments
        args: dict[str, Any]
        if isinstance(brut, str):
            texte = brut.strip()
            if not texte:
                args = {}
            else:
                try:
                    decode = json.loads(texte)
                except json.JSONDecodeError:
                    return f"Erreur : arguments JSON invalides pour « {name} »."
                if not isinstance(decode, dict):
                    return (
                        f"Erreur : les arguments de « {name} » doivent former un objet."
                    )
                args = decode
        elif isinstance(brut, dict):
            args = brut
        else:
            return f"Erreur : les arguments de « {name} » doivent former un objet."
        problemes = validate_arguments(spec.parameters, args)
        if problemes:
            details = " ; ".join(problemes)
            return f"Erreur : arguments invalides pour « {name} » : {details}."
        return self._run(spec, args)

    def _run(self, spec: ToolSpec, args: dict[str, Any]) -> str:
        """Exécute le callable dans un thread daemon borné par le timeout.

        Args:
            spec: spécification du tool à exécuter.
            args: arguments déjà validés contre le schéma.

        Returns:
            Contenu du résultat, ou message d'erreur (échec, timeout).
        """
        resultat: list[str] = [""]
        echec: list[str | None] = [None]

        def worker() -> None:
            try:
                sortie: object = spec.func(args)
            except Exception as exc:  # noqa: BLE001 — toute erreur est un résultat
                echec[0] = str(exc) or exc.__class__.__name__
                return
            resultat[0] = (
                sortie
                if isinstance(sortie, str)
                else json.dumps(sortie, ensure_ascii=False, default=str)
            )

        fil = threading.Thread(target=worker, daemon=True)
        fil.start()
        fil.join(self.timeout_s)
        if fil.is_alive():
            return (
                f"Erreur : délai d'exécution dépassé ({self.timeout_s:g}s) "
                f"pour « {spec.name} »."
            )
        if echec[0] is not None:
            return f"Erreur : échec de « {spec.name} » : {echec[0]}."
        return resultat[0]


def _heure_locale(args: dict[str, Any]) -> str:
    """Tool de démo : heure courante, locale ou dans un fuseau horaire IANA.

    Args:
        args: dictionnaire contenant au plus une clé `fuseau` (chaîne, fuseau
            IANA — facultatif).

    Returns:
        Horodatage `AAAA-MM-JJ HH:MM:SS` (suffixé du fuseau si demandé), ou
        message d'erreur.
    """
    fuseau = args.get("fuseau")
    if isinstance(fuseau, str) and fuseau.strip():
        nom = fuseau.strip()
        try:
            zone = ZoneInfo(nom)
        except (ZoneInfoNotFoundError, ValueError):
            return f"Erreur : fuseau horaire inconnu : {nom}."
        return f"{datetime.now(zone).isoformat(sep=' ', timespec='seconds')} ({nom})"
    return datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")


_OP_BINAIRE: dict[type, Callable[[int | float, int | float], int | float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

_OP_UNAIRE: dict[type, Callable[[int | float], int | float]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _evaluer_noeud(node: ast.expr) -> int | float:
    """Évalue récursivement un nœud AST arithmétique (nombres et opérateurs).

    Args:
        node: nœud racine d'une expression déjà parsée en mode `eval`.

    Returns:
        Résultat numérique (entier ou flottant).

    Raises:
        ToolError: syntaxe non arithmétique, opérateur non supporté ou
            exposant entier trop grand.
    """
    if isinstance(node, ast.Constant):
        valeur = node.value
        if isinstance(valeur, bool) or not isinstance(valeur, int | float):
            raise ToolError("seuls les nombres sont admis dans l'expression")
        return valeur
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OP_UNAIRE:
        return _OP_UNAIRE[type(node.op)](_evaluer_noeud(node.operand))
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            gauche = _evaluer_noeud(node.left)
            droite = _evaluer_noeud(node.right)
            if (
                isinstance(gauche, int)
                and isinstance(droite, int)
                and droite > _MAX_INT_EXPONENT
            ):
                raise ToolError(f"exposant entier trop grand (max {_MAX_INT_EXPONENT})")
            return gauche**droite
        op = _OP_BINAIRE.get(type(node.op))
        if op is None:
            raise ToolError(
                "opérateur non supporté (admis : + - * / // % ** et parenthèses)"
            )
        return op(_evaluer_noeud(node.left), _evaluer_noeud(node.right))
    raise ToolError(
        "expression non supportée (admis : nombres, + - * / // % ** et parenthèses)"
    )


def _delai_demo() -> None:
    """Dort ``AI_STUDIO_TOOL_DELAY_S`` secondes si la variable est définie et > 0.

    Utilitaire de vérification IRL du spinner de phase tools (PRD-009) : les
    tools de démo terminent trop vite pour que le spinner soit lisible. Aucun
    effet si la variable d'environnement est absente, vide ou non numérique.
    """
    brut = os.environ.get(_TOOL_DELAY_ENV, "")
    if not brut:
        return
    try:
        duree = float(brut)
    except ValueError:
        return
    if duree > 0:
        time.sleep(duree)


def _calcul(args: dict[str, Any]) -> str:
    """Tool de démo : évaluation arithmétique restreinte, sans `eval`.

    Args:
        args: dictionnaire contenant la clé `expression` (chaîne non vide,
            200 caractères au maximum).

    Returns:
        Résultat sous forme de chaîne, ou message d'erreur.
    """
    _delai_demo()
    expression = args.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        return "Erreur : paramètre « expression » attendu (chaîne non vide)."
    texte = expression.strip()
    if len(texte) > _MAX_EXPRESSION_LENGTH:
        return (
            f"Erreur : expression trop longue "
            f"({_MAX_EXPRESSION_LENGTH} caractères max)."
        )
    try:
        arbre = ast.parse(texte, mode="eval")
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return "Erreur : expression invalide."
    try:
        resultat = _evaluer_noeud(arbre.body)
    except ToolError as exc:
        return f"Erreur : {exc}."
    except (ZeroDivisionError, OverflowError) as exc:
        return f"Erreur : {exc}."
    if isinstance(resultat, float):
        if not math.isfinite(resultat):
            return "Erreur : résultat non fini (débordement)."
        if resultat.is_integer():
            return str(int(resultat))
    return str(resultat)


def default_registry() -> ToolRegistry:
    """Construit le registre par défaut avec les tools de démo du PRD-008.

    Returns:
        Registre contenant `heure_locale` et `calcul` (point 2 tranché :
        effets de bord nuls, suffisent à démontrer le cycle).
    """
    registre = ToolRegistry()
    registre.register(
        ToolSpec(
            name="heure_locale",
            description=(
                "Heure actuelle, locale ou dans un fuseau horaire IANA "
                "(ex. « Europe/Paris »)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "fuseau": {
                        "type": "string",
                        "description": "Fuseau horaire IANA (facultatif).",
                    },
                },
                "required": [],
            },
            func=_heure_locale,
        )
    )
    registre.register(
        ToolSpec(
            name="calcul",
            description=(
                "Évalue une expression arithmétique (nombres, + - * / // % ** "
                "et parenthèses)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Expression arithmétique à évaluer.",
                    },
                },
                "required": ["expression"],
            },
            func=_calcul,
        )
    )
    return registre
