"""Cycle de vie upstream PolyStrata et libération Ollama (PRD-025, PRD-028/T06).

Extrait de ``core.providers`` : inventaire/run-config upstream, bascule à chaud
et libération VRAM Ollama. ``core.providers`` ré-exporte ces helpers.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ai_studio.core.providers_config import (
    ProviderConfigError,
    ProviderUnavailableError,
)
from ai_studio.core.providers_http import api_root, derive_url, request_json


def _resolve_terminal_dir(directory: str) -> Path:
    """Localise le dossier ``terminal`` d'une installation PolyStrata amont.

    Args:
        directory: répertoire déclaré du provider (racine du dépôt amont ou
            dossier ``terminal``).

    Returns:
        Le dossier contenant ``strata.py`` / les run configs ``strata-*.json``.

    Raises:
        ProviderUnavailableError: installation introuvable.
    """
    base = Path(directory).expanduser()
    if (base / "terminal" / "strata.py").is_file() or (
        base / "terminal" / "setup.py"
    ).is_file():
        return base / "terminal"
    if (base / "strata.py").is_file():
        return base
    candidate = base / "terminal"
    if candidate.is_dir():
        return candidate
    raise ProviderUnavailableError(
        f"installation PolyStrata introuvable dans {base} "
        "(ni terminal/strata.py ni strata.py)"
    )


def _resolve_terminal_python(terminal_dir: Path) -> Path:
    """Interpréteur du Terminal PolyStrata (Python embarqué ou venv terminal)."""
    candidates = (
        terminal_dir / "python" / "bin" / "python3",
        terminal_dir / ".venv" / "bin" / "python",
        terminal_dir.parent / "python" / "bin" / "python3",
        terminal_dir.parent / ".venv" / "bin" / "python",
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise ProviderUnavailableError(
        f"interpréteur du Terminal PolyStrata introuvable sous {terminal_dir} "
        "(python embarqué ou .venv)"
    )


def list_upstream_models(directory: str) -> list[dict[str, Any]]:
    """Inventaire des modèles installés d'une installation PolyStrata amont.

    Appelle en lecture seule ``strata.py models list --installed --install-dir
    <terminal> --output json`` (aucun téléchargement, aucun démarrage).

    Args:
        directory: répertoire déclaré du provider (racine amont ou ``terminal``).

    Returns:
        Les entrées ``models`` de l'inventaire (id, name, source_config,
        component_status, missing…).

    Raises:
        ProviderUnavailableError: outil amont introuvable, en échec ou réponse
            illisible.
    """
    terminal_dir = _resolve_terminal_dir(directory)
    python = _resolve_terminal_python(terminal_dir)
    strata_py = terminal_dir / "strata.py"
    if not strata_py.is_file():
        raise ProviderUnavailableError(f"strata.py introuvable dans {terminal_dir}")
    command = [
        str(python),
        str(strata_py),
        "models",
        "list",
        "--installed",
        "--install-dir",
        str(terminal_dir),
        "--output",
        "json",
        "--quiet",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=str(terminal_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProviderUnavailableError(
            f"inventaire des modèles polystrata illisible (strata models list) : {exc}"
        ) from exc
    if result.returncode != 0:
        lines = (result.stderr or result.stdout or "").strip().splitlines()
        detail = lines[-1] if lines else f"code {result.returncode}"
        raise ProviderUnavailableError(f"strata models list a échoué : {detail}")
    try:
        payload = json.loads(result.stdout)
    except ValueError as exc:
        raise ProviderUnavailableError(
            "strata models list : sortie JSON invalide"
        ) from exc
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        raise ProviderUnavailableError(
            "strata models list : réponse inattendue (champ models absent)"
        )
    return [item for item in models if isinstance(item, dict)]


def select_upstream_model(directory: str, model: str) -> Path:
    """Choisit le run config upstream d'un modèle installé (présence vérifiée).

    Args:
        directory: répertoire déclaré du provider.
        model: identifiant du modèle demandé (``model_name``, ex.
            ``qwen4-35b-a3b-ud-iq4_xs``).

    Returns:
        Chemin absolu du run config ``source_config`` du modèle.

    Raises:
        ProviderConfigError: modèle absent des modèles installés (liste des
            modèles ``present`` + invite à en choisir un ou l'installer).
        ProviderUnavailableError: inventaire amont illisible/indisponible.
    """
    entries = list_upstream_models(directory)
    present: dict[str, Path] = {}
    known: dict[str, dict[str, Any]] = {}
    for entry in entries:
        name = entry.get("name")
        config = entry.get("source_config")
        if not isinstance(name, str) or not name:
            continue
        known[name] = entry
        if entry.get("component_status") != "present":
            continue
        if not isinstance(config, str) or not config:
            continue
        path = Path(config)
        if path.is_file():
            present[name] = path
    config_path = present.get(model)
    if config_path is not None:
        return config_path
    installed = sorted(present)
    shown = ", ".join(installed) or "aucun"
    extra = ""
    status = known.get(model)
    if status is not None:
        missing = [
            str(item.get("file"))
            for item in (status.get("missing") or [])
            if isinstance(item, dict) and item.get("file")
        ]
        detail = f" : {', '.join(missing)}" if missing else ""
        extra = (
            f" — run config présent ({status.get('id')}) mais composants "
            f"manquants{detail}"
        )
    raise ProviderConfigError(
        f"modèle {model!r} absent des modèles installés de polystrata "
        f"(présents : {shown}){extra} — définir `default_model` sur un modèle "
        "présent (`strata models list --installed`), ou l'installer via setup.sh"
    )


def switch_polystrata_model(
    chat_url: str, model: str, token: str | None = None, timeout: float = 180.0
) -> None:
    """Bascule à chaud le modèle servi par un serveur polystrata (``/api/models/load``).

    Endpoint natif du serveur (``POST /api/models/load {"model": <id>}``) : attend la
    fin des requêtes en cours puis remplace le modèle en mémoire (un seul modèle
    chargé à la fois). N'arrête ni ne relance le processus serveur.

    Args:
        chat_url: URL chat/completions du serveur (racine ``/api/models/load`` dérivée).
        model: identifiant du modèle cible (``model_name``, ex.
            ``qwen4-35b-a3b-ud-iq4_xs``).
        token: jeton Bearer optionnel.
        timeout: délai maximal de la bascule (chargement du modèle inclus).

    Raises:
        ProviderConfigError: modèle refusé par le serveur (404/409/422, réponse en
            erreur) — message du serveur conservé (sans secret).
        ProviderUnavailableError: serveur injoignable ou erreur 5xx.
    """
    if not api_root(chat_url):
        raise ProviderConfigError(f"URL de serveur invalide : {chat_url!r}")
    url = derive_url(chat_url, "/api/models/load")
    body = json.dumps({"model": model}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            raw = exc.read().decode("utf-8", "replace")
            parsed = json.loads(raw)
            err = parsed.get("error") if isinstance(parsed, dict) else None
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                detail = err["message"]
            elif isinstance(parsed, dict) and isinstance(parsed.get("message"), str):
                detail = parsed["message"]
            else:
                detail = raw.strip()[:300]
        except (OSError, ValueError):
            detail = exc.reason if isinstance(exc.reason, str) else ""
        if exc.code >= 500:
            raise ProviderUnavailableError(
                f"bascule du modèle {model!r} impossible (HTTP {exc.code})"
                + (f" : {detail}" if detail else "")
            ) from exc
        raise ProviderConfigError(
            f"bascule du modèle {model!r} refusée (HTTP {exc.code})"
            + (f" : {detail}" if detail else "")
        ) from exc
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise ProviderUnavailableError(
            f"serveur polystrata injoignable pour basculer vers {model!r} : {exc}"
        ) from exc


def release_ollama_models(base_url: str, *, timeout: float = 2.0) -> list[str]:
    """Libère la VRAM des modèles Ollama chargés (``keep_alive: 0``).

    Interroge ``GET /api/ps`` puis, pour chaque modèle chargé, envoie une
    inférence vide ``POST /api/generate`` avec ``keep_alive = 0`` — mécanisme
    documenté Ollama pour décharger immédiatement les modèles. Best-effort :
    aucune exception n'est levée si Ollama est absent ou en erreur.

    Args:
        base_url: URL racine du provider Ollama (ex. ``http://127.0.0.1:11434/v1``).
        timeout: délai maximum de chaque requête, en secondes.

    Returns:
        Les noms des modèles pour lesquels la demande de déchargement a été envoyée.
    """
    ps_payload = request_json(derive_url(base_url, "/api/ps"), timeout=timeout)
    if ps_payload is None:
        return []
    entries = ps_payload.get("models")
    if not isinstance(entries, list):
        return []
    names: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name") or entry.get("model")
        if isinstance(name, str) and name.strip() and name.strip() not in names:
            names.append(name.strip())
    unloaded: list[str] = []
    generate_url = derive_url(base_url, "/api/generate")
    for name in names:
        payload = request_json(
            generate_url,
            data={
                "model": name,
                "prompt": "",
                "stream": False,
                "keep_alive": 0,
            },
            timeout=timeout,
        )
        if payload is not None:
            unloaded.append(name)
    return unloaded
