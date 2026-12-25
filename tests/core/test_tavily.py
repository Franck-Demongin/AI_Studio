"""Tests du client Tavily (PRD-011/TICKET-01).

Hermeticité : ``load_dotenv`` est neutralisé dans chaque test (le ``.env``
réel de l'utilisateur existe à la racine du dépôt — jamais lu ni utilisé en
test) ; la clé d'essai est injectée via monkeypatch d'environnement. La
couture HTTP est ``urllib.request.urlopen`` (pattern ``test_client.py``).
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any, Self

import pytest

from ai_studio.core import tavily
from ai_studio.core.tools import (
    DEFAULT_TOOL_TIMEOUT_S,
    ToolRegistry,
    validate_arguments,
)


@pytest.fixture
def hermetique(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neutralise ``load_dotenv`` et vide l'environnement de la clé."""
    monkeypatch.setattr(tavily, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delenv(tavily.API_KEY_ENV, raising=False)


class _FakeResponse:
    """Réponse HTTP factice (contexte + lecture)."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class _CaptureurUrlopen:
    """Remplace ``urlopen`` : capture la requête, renvoie un JSON donné."""

    def __init__(
        self, body: dict[str, Any] | None = None, brut: bytes | None = None
    ) -> None:
        self.body = body
        self.brut = brut
        self.requests: list[urllib.request.Request] = []
        self.timeouts: list[float | None] = []

    def __call__(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> _FakeResponse:
        self.requests.append(request)
        self.timeouts.append(timeout)
        if self.brut is not None:
            return _FakeResponse(self.brut)
        assert self.body is not None
        return _FakeResponse(json.dumps(self.body, ensure_ascii=False).encode("utf-8"))


def _patcher(monkeypatch: pytest.MonkeyPatch, captureur: _CaptureurUrlopen) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", captureur)


def _cle_test() -> str:
    return "tvly-cle-de-test"


# --- Chargement de la clé ----------------------------------------------------


def test_load_api_key_absente(hermetique: None) -> None:
    """Sans .env ni variable d'environnement : pas de clé, pas de requête."""
    assert tavily.load_api_key() is None
    with pytest.raises(tavily.TavilyError, match="non configuré"):
        tavily.search("query")


def test_load_api_key_presente(monkeypatch: pytest.MonkeyPatch) -> None:
    """Variable d'environnement définie → clé lue (load_dotenv neutralisé)."""
    monkeypatch.setattr(tavily, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    assert tavily.load_api_key() == _cle_test()


# --- Appels réussis ----------------------------------------------------------


def test_search_succes(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """POST /search : payload figé (basic/general), header Bearer, timeout 30 s."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen(
        {"results": [{"title": "t", "url": "u", "content": "c"}]}
    )
    _patcher(monkeypatch, captureur)

    resultat = tavily.search("qui est Messi ?", max_results=3)

    assert resultat["results"][0]["title"] == "t"
    requete = captureur.requests[0]
    assert requete.full_url == f"{tavily.API_BASE}/search"
    assert requete.get_method() == "POST"
    assert requete.get_header("Authorization") == f"Bearer {_cle_test()}"
    payload = json.loads(requete.data.decode("utf-8"))
    assert payload == {
        "query": "qui est Messi ?",
        "max_results": 3,
        "search_depth": "basic",
        "topic": "general",
    }
    assert captureur.timeouts == [tavily.DEFAULT_HTTP_TIMEOUT_S]


def test_extract_succes(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """POST /extract : urls=[url], format markdown ; query optionnelle."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen({"results": [], "failed_results": []})
    _patcher(monkeypatch, captureur)

    tavily.extract("https://example.org/page")

    payload = json.loads(captureur.requests[0].data.decode("utf-8"))
    assert payload == {"urls": ["https://example.org/page"], "format": "markdown"}

    tavily.extract("https://example.org/page", query="sujet")
    payload_avec_query = json.loads(captureur.requests[1].data.decode("utf-8"))
    assert payload_avec_query["query"] == "sujet"


def test_usage_succes(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """GET /usage : sans corps, structure key/account renvoyée telle quelle."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen(
        {"key": {"usage": 150, "limit": 1000}, "account": {"current_plan": "Free"}}
    )
    _patcher(monkeypatch, captureur)

    resultat = tavily.usage()

    assert resultat["key"]["usage"] == 150
    assert resultat["key"]["limit"] == 1000
    requete = captureur.requests[0]
    assert requete.full_url == f"{tavily.API_BASE}/usage"
    assert requete.get_method() == "GET"
    assert requete.data is None


# --- Erreurs HTTP et réseau --------------------------------------------------


@pytest.mark.parametrize(
    ("code", "attendu"),
    [
        (400, "requête invalide"),
        (401, "clé API manquante ou invalide"),
        (429, "limite de débit atteinte"),
        (432, "quota de crédits du plan dépassé"),
        (433, "limite pay-as-you-go dépassée"),
        (434, "capacité flex indisponible"),
        (500, "erreur HTTP 500"),
    ],
)
def test_erreurs_http(
    monkeypatch: pytest.MonkeyPatch, hermetique: None, code: int, attendu: str
) -> None:
    """Chaque statut documenté produit un message déterministe distinctif."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())

    def _lever(
        request: urllib.request.Request, timeout: float | None = None
    ) -> _FakeResponse:
        erreur = urllib.error.HTTPError(
            request.full_url, code, "erreur", {}, io.BytesIO(b"{}")
        )
        raise erreur

    monkeypatch.setattr(urllib.request, "urlopen", _lever)

    with pytest.raises(tavily.TavilyError, match=attendu):
        tavily.search("query")


def test_erreur_reseau(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """URLError → message « injoignable », jamais de traceback brut."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())

    def _lever(
        request: urllib.request.Request, timeout: float | None = None
    ) -> _FakeResponse:
        raise urllib.error.URLError("connexion refusée")

    monkeypatch.setattr(urllib.request, "urlopen", _lever)

    with pytest.raises(tavily.TavilyError, match="injoignable"):
        tavily.search("query")


def test_json_invalide(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """Corps non JSON (ou non objet) → message déterministe."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen(brut=b"pas-du-json")
    _patcher(monkeypatch, captureur)

    with pytest.raises(tavily.TavilyError, match="JSON invalide"):
        tavily.search("query")


def test_aucune_cle_dans_les_messages(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """La valeur de la clé n'apparaît dans aucun message d'erreur (PRD §3.2)."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())

    def _lever(
        request: urllib.request.Request, timeout: float | None = None
    ) -> _FakeResponse:
        erreur = urllib.error.HTTPError(
            request.full_url, 401, "erreur", {}, io.BytesIO(b'{"detail": "x"}')
        )
        raise erreur

    monkeypatch.setattr(urllib.request, "urlopen", _lever)

    with pytest.raises(tavily.TavilyError) as excinfo:
        tavily.search("query")
    assert _cle_test() not in str(excinfo.value)


# --- Timeouts ----------------------------------------------------------------


def test_timeout_http_releve() -> None:
    """Timeout HTTP explicite 30 s (PRD §3.1)."""
    assert tavily.DEFAULT_HTTP_TIMEOUT_S == 30.0


def test_timeout_tool_releve() -> None:
    """Timeout global du registre relevé à 30 s (PRD-011 §3.1, TICKET-01)."""
    assert DEFAULT_TOOL_TIMEOUT_S == 30.0


# --- Tools web_search / web_fetch (TICKET-02) --------------------------------


def _registre_web() -> ToolRegistry:
    """Registre vierge avec les deux tools web enregistrés."""
    registre = ToolRegistry()
    for spec in tavily.web_tool_specs():
        registre.register(spec)
    return registre


def test_specs_valident_leurs_arguments() -> None:
    """Les specs passent par le validateur générique (contrat PRD-008)."""
    spec_search, spec_fetch = tavily.web_tool_specs()
    assert (
        validate_arguments(spec_search.parameters, {"query": "qui est Messi ?"}) == []
    )
    assert (
        validate_arguments(spec_fetch.parameters, {"url": "https://example.org"}) == []
    )
    erreurs = validate_arguments(spec_search.parameters, {})
    assert erreurs and "query" in erreurs[0]


def test_enregistrer_web_sans_cle(hermetique: None) -> None:
    """Sans clé : aucun tool web enregistré, retour False (PRD §2.3)."""
    registre = ToolRegistry()
    assert tavily.enregistrer_web(registre) is False
    assert registre.tools_payload() == []


def test_enregistrer_web_avec_cle(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """Avec clé : les deux tools sont enregistrés, retour True."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    registre = ToolRegistry()
    assert tavily.enregistrer_web(registre) is True
    noms = {outil["function"]["name"] for outil in registre.tools_payload()}
    assert noms == {"web_search", "web_fetch"}


def test_web_search_format(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """Résultats formatés « [i] titre — url » + snippet (arbitrage 5)."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen(
        {
            "results": [
                {"title": "Messi", "url": "https://a.org/m", "content": "attaquant"},
                {
                    "title": "Ligue 1",
                    "url": "https://b.org/l",
                    "content": "championnat",
                },
            ]
        }
    )
    _patcher(monkeypatch, captureur)

    resultat = _registre_web().execute(
        "web_search", {"query": "Messi", "max_results": 2}
    )

    assert (
        resultat
        == "[1] Messi — https://a.org/m\nattaquant\n[2] Ligue 1 — https://b.org/l\nchampionnat"
    )
    payload = json.loads(captureur.requests[0].data.decode("utf-8"))
    assert payload["max_results"] == 2


def test_web_search_sans_resultat(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """Réponse vide → « Aucun résultat. »."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    _patcher(monkeypatch, _CaptureurUrlopen({"results": []}))

    assert _registre_web().execute("web_search", {"query": "xyz"}) == "Aucun résultat."


def test_web_search_max_results_hors_bornes(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """max_results hors 0–20 → erreur déterministe, aucune requête émise."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen({"results": []})
    _patcher(monkeypatch, captureur)

    resultat = _registre_web().execute("web_search", {"query": "x", "max_results": 99})

    assert "max_results" in resultat
    assert captureur.requests == []


def test_web_search_erreur_tavily(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """TavilyError (401) → résultat « Erreur : … », jamais d'exception brute."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())

    def _lever(
        request: urllib.request.Request, timeout: float | None = None
    ) -> _FakeResponse:
        raise urllib.error.HTTPError(request.full_url, 401, "x", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(urllib.request, "urlopen", _lever)

    resultat = _registre_web().execute("web_search", {"query": "x"})
    assert resultat.startswith("Erreur :")
    assert "clé API" in resultat


def test_web_fetch_troncature(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """Contenu > 16 000 caractères → troncature + marqueur « [+N caractères] »."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    contenu = "x" * 20_000
    _patcher(
        monkeypatch,
        _CaptureurUrlopen(
            {"results": [{"raw_content": contenu}], "failed_results": []}
        ),
    )

    resultat = _registre_web().execute("web_fetch", {"url": "https://example.org"})

    assert resultat.startswith(contenu[:16_000])
    assert resultat.endswith("… [+4000 caractères]")
    assert len(resultat) == 16_000 + len("\n… [+4000 caractères]")


def test_web_fetch_url_invalide(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """Schéma non http/https → rejet déterministe, aucune requête émise."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen({"results": []})
    _patcher(monkeypatch, captureur)

    resultat = _registre_web().execute("web_fetch", {"url": "file:///etc/passwd"})

    assert "http/https" in resultat
    assert captureur.requests == []


def test_web_fetch_query_transmise(
    monkeypatch: pytest.MonkeyPatch, hermetique: None
) -> None:
    """Le paramètre optionnel ``query`` est transmis à Tavily (reranking)."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    captureur = _CaptureurUrlopen({"results": [{"raw_content": "ok"}]})
    _patcher(monkeypatch, captureur)

    assert (
        _registre_web().execute(
            "web_fetch", {"url": "https://example.org", "query": "sujet"}
        )
        == "ok"
    )
    payload = json.loads(captureur.requests[0].data.decode("utf-8"))
    assert payload["query"] == "sujet"


def test_web_fetch_echoue(monkeypatch: pytest.MonkeyPatch, hermetique: None) -> None:
    """Page inaccessible (failed_results) → message avec URL et motif."""
    monkeypatch.setenv(tavily.API_KEY_ENV, _cle_test())
    _patcher(
        monkeypatch,
        _CaptureurUrlopen(
            {
                "results": [],
                "failed_results": [{"url": "https://x.org", "error": "fetch failed"}],
            }
        ),
    )

    resultat = _registre_web().execute("web_fetch", {"url": "https://x.org"})
    assert "https://x.org" in resultat
    assert "fetch failed" in resultat
