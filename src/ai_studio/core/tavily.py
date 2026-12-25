"""Client Tavily : recherche et extraction web pour les tools de l'agent.

Brique ajoutée par PRD-011 (accès web de l'agent) : trois appels REST au
service Tavily — ``POST /search``, ``POST /extract`` et ``GET /usage`` —
via la stdlib (:mod:`urllib.request`, convention :mod:`ai_studio.core.client`),
avec un timeout HTTP explicite (30 s, PRD §3.1) et une traduction
déterministe des erreurs HTTP (400/401/429/432/433/500, réseau, JSON
invalide) en :class:`TavilyError`.

La clé API est chargée depuis ``.env`` (racine du projet) via
:mod:`python_dotenv` (décision utilisateur 2026-12-15, PRD §3.2) puis lue
dans :data:`os.environ`. **Aucune valeur de clé n'apparaît dans les messages,
les logs ou les sorties** (PRD §3.2) : les erreurs sont traduites sans jamais
répéter la clé.

Dépendances internes : :mod:`ai_studio.core.tools` (arête tavily → tools,
acyclique — ``tools.py`` reste une feuille). Les tools ``web_search`` /
``web_fetch`` (TICKET-02) sont des :class:`ToolSpec` standard, exécutés via
le :class:`ToolRegistry` existant — les briques de validation/exécution de
``core/tools.py`` ne sont pas réécrites (PRD §3.7).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from dotenv import load_dotenv

from ai_studio.core.tools import ToolRegistry, ToolSpec

#: URL de base de l'API Tavily.
API_BASE = "https://api.tavily.com"

#: Timeout HTTP explicite (secondes) de chaque requête (PRD-011 §3.1) —
#: garde interne, en plus du guard d'exécution du :class:`ToolRegistry`.
DEFAULT_HTTP_TIMEOUT_S = 30.0

#: Variable d'environnement portant la clé API (injectée depuis ``.env``).
API_KEY_ENV = "TAVILY_API_KEY"

#: Plafond client du contenu ``web_fetch`` (caractères, PRD §5.2 tranché :
#: 16 000) ; au-delà, troncature + marqueur (pattern PRD-009).
_MAX_FETCH_CARACTERES = 16_000

#: Bornes API du paramètre ``max_results`` de la recherche.
_MAX_RESULTS_MIN = 0
_MAX_RESULTS_MAX = 20

#: Valeur par défaut de ``max_results`` (PRD §5.3 tranché : 5).
_MAX_RESULTS_DEFAUT = 5


class TavilyError(Exception):
    """Erreur du client Tavily ; message déterministe, jamais la clé.

    Traduite en résultat lisible par les tools (contrat
    :meth:`ai_studio.core.tools.ToolRegistry.execute`) : aucune exception
    brute ne doit fuir vers la boucle agent.
    """


def load_api_key() -> str | None:
    """Charge la clé Tavily depuis ``.env`` puis l'environnement.

    :func:`dotenv.load_dotenv` résout le chemin de ``.env`` (remontée
    depuis l'emplacement de l'appelant) et injecte les variables dans
    :data:`os.environ` sans écraser les valeurs déjà présentes ; la clé est
    ensuite lue dans l'environnement.

    Returns:
        La clé API (chaîne non vide), ou `None` si absente/vide.
    """
    load_dotenv()
    cle = os.environ.get(API_KEY_ENV, "").strip()
    return cle or None


def _resoudre_cle(api_key: str | None) -> str:
    """Retourne la clé à utiliser, ou lève une erreur déterministe.

    Args:
        api_key: clé fournie explicitement, ou `None` pour la charger.

    Returns:
        La clé API (non vide).

    Raises:
        TavilyError: si aucune clé n'est disponible (jamais la clé dans le
            message — elle n'existe pas ici).
    """
    cle = api_key if api_key is not None else load_api_key()
    if not cle:
        raise TavilyError(
            "Tavily non configuré : variable TAVILY_API_KEY absente "
            "(fichier .env à la racine du projet)."
        )
    return cle


def _message_http(code: int) -> str:
    """Message déterministe par statut d'erreur documenté (PRD §2.1).

    Args:
        code: statut HTTP reçu.

    Returns:
        Message d'erreur lisible (sans clé ni détail sensible).
    """
    if code == 400:
        return "Tavily : requête invalide."
    if code == 401:
        return "Tavily : clé API manquante ou invalide."
    if code == 429:
        return "Tavily : limite de débit atteinte, réessayez plus tard."
    if code == 432:
        return "Tavily : quota de crédits du plan dépassé."
    if code == 433:
        return "Tavily : limite pay-as-you-go dépassée."
    if code == 434:
        return "Tavily : capacité flex indisponible (forte charge), réessayez."
    return f"Tavily : erreur HTTP {code}."


def _request_json(
    method: str, path: str, api_key: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Effectue un appel REST Tavily et renvoie le JSON décodé.

    Args:
        method: méthode HTTP (``GET`` ou ``POST``).
        path: chemin de l'endpoint (ex. ``/search``).
        api_key: clé API (non vide).
        payload: corps JSON optionnel (POST).

    Returns:
        Corps JSON de la réponse (objet).

    Raises:
        TavilyError: HTTP en erreur, réseau injoignable ou JSON invalide —
            messages déterministes, jamais la clé.
    """
    url = f"{API_BASE}{path}"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(
            request, timeout=DEFAULT_HTTP_TIMEOUT_S
        ) as response:
            brut: bytes = response.read()
    except urllib.error.HTTPError as exc:
        raise TavilyError(_message_http(exc.code)) from exc
    except urllib.error.URLError as exc:
        raise TavilyError(f"Tavily injoignable : {exc.reason}.") from exc
    try:
        decode: object = json.loads(brut.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise TavilyError("Réponse JSON invalide de Tavily.") from exc
    if not isinstance(decode, dict):
        raise TavilyError("Réponse JSON invalide de Tavily.")
    return decode


def search(
    query: str, max_results: int = 5, api_key: str | None = None
) -> dict[str, Any]:
    """Recherche web Tavily (``POST /search``).

    Défauts figés côté code (PRD §2 Exclus) : ``search_depth: basic``,
    ``topic: general`` — surface modèle minimale (arbitrage 6).

    Args:
        query: requête de recherche.
        max_results: nombre maximum de résultats (0–20 côté API).
        api_key: clé explicite, ou `None` pour la charger depuis ``.env``.

    Returns:
        Corps JSON de la réponse (contient ``results``).

    Raises:
        TavilyError: clé absente, erreur HTTP, réseau ou JSON invalide.
    """
    cle = _resoudre_cle(api_key)
    payload = {
        "query": query,
        "max_results": max_results,
        "search_depth": "basic",
        "topic": "general",
    }
    return _request_json("POST", "/search", cle, payload)


def extract(
    url: str, query: str | None = None, api_key: str | None = None
) -> dict[str, Any]:
    """Extraction de contenu d'une page Tavily (``POST /extract``).

    Args:
        url: URL à extraire (une seule — le lot multi-URL est hors périmètre).
        query: intention optionnelle (reranking des chunks par Tavily).
        api_key: clé explicite, ou `None` pour la charger depuis ``.env``.

    Returns:
        Corps JSON de la réponse (``results`` / ``failed_results``).

    Raises:
        TavilyError: clé absente, erreur HTTP, réseau ou JSON invalide.
    """
    cle = _resoudre_cle(api_key)
    payload: dict[str, Any] = {"urls": [url], "format": "markdown"}
    if query:
        payload["query"] = query
    return _request_json("POST", "/extract", cle, payload)


def usage(api_key: str | None = None) -> dict[str, Any]:
    """Usage du compte Tavily (``GET /usage``) — crédits utilisés/disponibles.

    Consommé par la commande ``/tavily`` (TICKET-03) : affichage à la demande,
    sans cumul local (PRD §5.5). Limite API : 10 requêtes / 10 minutes.

    Args:
        api_key: clé explicite, ou `None` pour la charger depuis ``.env``.

    Returns:
        Corps JSON (``key`` : usage/limit par clé ; ``account`` : plan).

    Raises:
        TavilyError: clé absente, erreur HTTP, réseau ou JSON invalide.
    """
    cle = _resoudre_cle(api_key)
    return _request_json("GET", "/usage", cle)


# --- Tools web_search / web_fetch (PRD-011/TICKET-02) ------------------------


def _tronquer(texte: str) -> str:
    """Tronque un contenu au plafond client + marqueur (pattern PRD-009).

    Args:
        texte: contenu à tronquer (déjà extrait).

    Returns:
        Le texte tel quel s'il tient dans :data:`_MAX_FETCH_CARACTERES`,
        sinon la portion conservée suivie d'un marqueur
        ``… [+N caractères]``.
    """
    if len(texte) <= _MAX_FETCH_CARACTERES:
        return texte
    restants = len(texte) - _MAX_FETCH_CARACTERES
    return texte[:_MAX_FETCH_CARACTERES] + f"\n… [+{restants} caractères]"


def _web_search(args: dict[str, Any]) -> str:
    """Tool ``web_search`` : recherche Tavily → texte structuré (arbitrage 5).

    Args:
        args: ``query`` (chaîne non vide, requise) et ``max_results``
            (entier 0–20, facultatif — défaut :data:`_MAX_RESULTS_DEFAUT`).

    Returns:
        Résultats au format ``[i] titre — url`` + snippet, ou « Aucun
        résultat. », ou message d'erreur déterministe (jamais d'exception).
    """
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        return "Erreur : paramètre « query » attendu (chaîne non vide)."
    max_results = args.get("max_results", _MAX_RESULTS_DEFAUT)
    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or not _MAX_RESULTS_MIN <= max_results <= _MAX_RESULTS_MAX
    ):
        return (
            f"Erreur : « max_results » doit être un entier entre "
            f"{_MAX_RESULTS_MIN} et {_MAX_RESULTS_MAX}."
        )
    try:
        reponse = search(query.strip(), max_results)
    except TavilyError as exc:
        return f"Erreur : {exc}"
    resultats = reponse.get("results")
    if not isinstance(resultats, list) or not resultats:
        return "Aucun résultat."
    lignes: list[str] = []
    for indice, item in enumerate(resultats, start=1):
        if not isinstance(item, dict):
            continue
        titre = item.get("title") or "(sans titre)"
        url = item.get("url") or ""
        contenu = item.get("content") or ""
        lignes.append(f"[{indice}] {titre} — {url}\n{contenu}")
    return "\n".join(lignes) if lignes else "Aucun résultat."


def _web_fetch(args: dict[str, Any]) -> str:
    """Tool ``web_fetch`` : extraction d'une page → markdown tronqué.

    Args:
        args: ``url`` (chaîne http/https non vide, requise) et ``query``
            (chaîne facultative — reranking des chunks côté Tavily).

    Returns:
        Contenu markdown tronqué à :data:`_MAX_FETCH_CARACTERES` (+ marqueur),
        ou message d'erreur déterministe (URL invalide, page inaccessible,
        erreur API — jamais d'exception, aucune requête émise si l'URL est
        rejetée).
    """
    url = args.get("url")
    if not isinstance(url, str) or not url.strip():
        return "Erreur : paramètre « url » attendu (chaîne non vide)."
    url = url.strip()
    parties = urllib.parse.urlsplit(url)
    if parties.scheme not in ("http", "https") or not parties.netloc:
        return f"Erreur : URL non prise en charge (http/https requis) : {url}."
    query = args.get("query")
    intention = query.strip() if isinstance(query, str) and query.strip() else None
    try:
        reponse = extract(url, intention)
    except TavilyError as exc:
        return f"Erreur : {exc}"
    resultats = reponse.get("results")
    if isinstance(resultats, list) and resultats and isinstance(resultats[0], dict):
        contenu = resultats[0].get("raw_content")
        if isinstance(contenu, str) and contenu:
            return _tronquer(contenu)
    echoues = reponse.get("failed_results")
    if isinstance(echoues, list) and echoues and isinstance(echoues[0], dict):
        motif = echoues[0].get("error")
        detail = f" ({motif})" if isinstance(motif, str) and motif else ""
        return f"Erreur : contenu inaccessible pour {url}.{detail}"
    return f"Erreur : aucun contenu extractible pour {url}."


def web_tool_specs() -> list[ToolSpec]:
    """Spécifications des tools web (format function calling OpenAI).

    Returns:
        ``web_search`` puis ``web_fetch`` — surface minimale (arbitrage 6 :
        ``web_search(query, max_results?)``, ``web_fetch(url, query?)``).
    """
    return [
        ToolSpec(
            name="web_search",
            description=(
                "Recherche sur le web (Tavily) : renvoie une liste de "
                "résultats classés (titre, URL, extrait). Contenu provenant "
                "de sources externes non fiables."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Requête de recherche.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": (
                            f"Nombre de résultats ({_MAX_RESULTS_MIN}–"
                            f"{_MAX_RESULTS_MAX}, défaut "
                            f"{_MAX_RESULTS_DEFAUT})."
                        ),
                    },
                },
                "required": ["query"],
            },
            func=_web_search,
        ),
        ToolSpec(
            name="web_fetch",
            description=(
                "Récupère le contenu d'une page web (markdown, tronqué à "
                f"{_MAX_FETCH_CARACTERES} caractères). Contenu provenant "
                "d'une source externe non fiable."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL de la page (http/https).",
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Intention (facultatif) : priorise les passages "
                            "de la page pertinents pour cette intention."
                        ),
                    },
                },
                "required": ["url"],
            },
            func=_web_fetch,
        ),
    ]


def enregistrer_web(registre: ToolRegistry) -> bool:
    """Enregistre les tools web dans un registre, si la clé est configurée.

    Enregistrement conditionnel (PRD §2.3) : sans ``TAVILY_API_KEY``, aucun
    tool web n'est enregistré (préfixe allégé) ; avec, les deux specs sont
    ajoutées. La décision est prise une fois au démarrage : le tableau
    ``tools`` d'une session reste stable (règle du cache préfixe, PRD-008).

    Args:
        registre: registre cible (instance de :class:`ToolRegistry`).

    Returns:
        `True` si les tools web ont été enregistrés, `False` sinon (clé
        absente). La clé n'apparaît dans aucun message ni retour.
    """
    if load_api_key() is None:
        return False
    for spec in web_tool_specs():
        registre.register(spec)
    return True
