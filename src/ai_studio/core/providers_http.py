"""Helpers HTTP et dérivation d'URL des providers (PRD-028/TICKET-05).

Centralise les requêtes JSON best-effort (sondes, inventaires, déchargement) et
les dérivations d'endpoints natifs/probes sans exposer de dépendance aux modules
appelants.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

from ai_studio.core.contracts import USER_AGENT


def request_json(
    url: str,
    *,
    data: Mapping[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 2.0,
    headers: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """GET/POST JSON best-effort : dict ou ``None``, jamais d'exception réseau.

    Args:
        url: URL cible.
        data: corps JSON pour un POST (sinon GET).
        token: jeton Bearer optionnel (jamais inclus dans une erreur).
        timeout: délai maximal en secondes.
        headers: en-têtes supplémentaires optionnels.

    Returns:
        Le dict JSON décodé, ou ``None`` si injoignable/illisible/non-dict.
    """
    request_headers = {"User-Agent": USER_AGENT}
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    if headers:
        request_headers.update(headers)
    body = json.dumps(dict(data)).encode("utf-8") if data is not None else None
    request = urllib.request.Request(
        url,
        data=body,
        headers=request_headers,
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return payload if isinstance(payload, dict) else None


def probe_ok(url: str, timeout: float = 2.0) -> bool:
    """Sonde de disponibilité : vrai si une réponse HTTP (même erreur) est obtenue."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError, urllib.error.URLError):
        return False


def api_root(base_url: str) -> str:
    """Racine d'API en préservant un éventuel sous-chemin (sans ``/v1``/chat)."""
    parts = urllib.parse.urlsplit(base_url.strip())
    if not parts.scheme or not parts.netloc:
        return ""
    path = parts.path.rstrip("/")
    for suffix in ("/chat/completions", "/v1"):
        if path.endswith(suffix):
            path = path[: -len(suffix)].rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}"


def derive_url(base_url: str, path: str) -> str:
    """Dérive ``path`` (commençant par ``/``) depuis ``base_url`` sans perdre le préfixe."""
    root = api_root(base_url)
    if not root:
        return ""
    return f"{root}/{path.lstrip('/')}"
