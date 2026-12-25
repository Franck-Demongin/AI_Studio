"""Cycle de vie du serveur d'inférence : détection, lancement, arrêt (PRD-005).

Le CLI est un client HTTP ; ce module gère le cas « serveur absent au lancement » :
il détecte si le serveur répond (``/health``), le lance en **sous-processus** s'il est
configuré et que l'URL est locale, et l'arrête à la fermeture **seulement** si c'est
lui qui l'a démarré (``owns_server``). Le serveur étant un programme externe (moteur
C++), il ne peut pas être hébergé dans un thread Python : d'où le sous-processus.
"""

from __future__ import annotations

import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

#: Délai par défaut d'attente de readiness (``/health`` OK). Plage réaliste à affiner
#: par les tests (~15-20 s annoncées) ; valeur généreuse par défaut.
DEFAULT_READY_TIMEOUT = 120.0

#: Intervalle de sondage de la readiness, en secondes.
_POLL_INTERVAL = 0.5

#: Timeout court pour un ping de détection unique.
_DETECT_TIMEOUT = 2.0

#: Délai borné après SIGTERM avant SIGKILL de repli (arrêt owned).
_TERM_TIMEOUT = 10.0


@dataclass(frozen=True)
class ServerSettings:
    """Réglages de lancement du serveur (fichier TOML, lecture seule)."""

    directory: str | None = None
    command: list[str] | None = None

    @property
    def configured(self) -> bool:
        """True si un moyen de lancement (commande) est défini."""
        return bool(self.command)


def health_url(chat_url: str) -> str:
    """Dérive l'URL ``/health`` depuis l'URL du endpoint chat/completions.

    Args:
        chat_url: URL complète du endpoint ``/v1/chat/completions``.

    Returns:
        URL ``/health`` sur le même schéma + netloc.
    """
    parts = urllib.parse.urlsplit(chat_url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, "/health", "", ""))


def is_localhost(chat_url: str) -> bool:
    """True si l'hôte de l'URL est local (auto-launch possible).

    Args:
        chat_url: URL du endpoint chat/completions.

    Returns:
        True pour ``127.0.0.1``, ``localhost`` ou ``::1``.
    """
    host = urllib.parse.urlsplit(chat_url).hostname or ""
    return host in {"127.0.0.1", "localhost", "::1"}


def is_server_up(url: str, timeout: float = _DETECT_TIMEOUT) -> bool:
    """Ping un endpoint de health ; True si le serveur répond (2xx).

    Args:
        url: URL à appeler (ex. ``/health``).
        timeout: Délai maximum de la requête, en secondes.

    Returns:
        True si réponse 2xx, False sur toute erreur (refus, timeout, HTTP en erreur).
    """
    request = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            return isinstance(status, int) and 200 <= status < 300
    except (urllib.error.URLError, OSError):
        return False


class ServerLifecycle:
    """Détecte, lance (si besoin) et arrête le serveur ; possession (ownership).

    Attributes:
        owns_server: True si cette instance a démarré le serveur (donc doit l'arrêter).
    """

    def __init__(
        self,
        chat_url: str,
        settings: ServerSettings | None = None,
        *,
        ready_timeout: float = DEFAULT_READY_TIMEOUT,
    ) -> None:
        """Initialise le cycle de vie.

        Args:
            chat_url: URL du endpoint chat/completions du serveur.
            settings: Réglages de lancement (défaut : vide = pas d'auto-launch).
            ready_timeout: Délai d'attente de readiness après lancement, en secondes.
        """
        self._chat_url = chat_url
        self._settings = settings if settings is not None else ServerSettings()
        self._ready_timeout = ready_timeout
        self._proc: subprocess.Popen[bytes] | None = None
        self.owns_server = False

    def ensure(self) -> bool:
        """Détecte le serveur ; le lance en sous-processus s'il est absent.

        Ne lance que si l'URL est locale **et** un moyen de lancement est configuré ;
        sinon retourne False (l'appelant affiche l'erreur). Attend la readiness
        (``/health`` OK) après lancement, de façon bornée.

        Returns:
            True si le serveur répond après traitement (déjà up ou lancé), False sinon.
        """
        if is_server_up(health_url(self._chat_url)):
            self.owns_server = False
            return True
        if not (is_localhost(self._chat_url) and self._settings.configured):
            return False
        self._launch()
        return self._wait_ready()

    def _launch(self) -> None:
        """Démarre le serveur en sous-processus et marque la possession.

        ``STRATA_EXECV=1`` est exporté : setup.py remplace alors son image par
        ``execve`` vers ``server.py`` — le sous-processus Popen **est** le serveur
        (même mécanisme que l'image Docker). Sans cela, setup.py lance server.py via
        ``subprocess.call`` (enfant) et ne relaie pas les signaux : SIGTERM tuait
        setup.py pendant que le serveur survivait en orphelin (test à froid 2026-12-14).
        """
        directory = Path(self._settings.directory or ".").expanduser()
        command = [str(item) for item in (self._settings.command or [])]
        env = {**os.environ, "STRATA_EXECV": "1"}
        self._proc = subprocess.Popen(
            command,
            cwd=str(directory),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        self.owns_server = True

    def _wait_ready(self) -> bool:
        """Sond ``/health`` jusqu'à readiness ou expiration du délai.

        Returns:
            True si le serveur répond dans le délai, False sinon (ou si le
            sous-processus meurt immédiatement).
        """
        deadline = time.monotonic() + self._ready_timeout
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                return False
            if is_server_up(health_url(self._chat_url)):
                return True
            time.sleep(_POLL_INTERVAL)
        return False

    def stop(self) -> None:
        """Arrête le serveur **seulement** s'il a été démarré par cette instance.

        SIGTERM puis attente bornée, SIGKILL de repli si nécessaire. No-op si le
        serveur préexistait (``owns_server`` False) : on le laisse vivre.
        """
        if not self.owns_server or self._proc is None:
            return
        self._proc.terminate()
        try:
            self._proc.wait(timeout=_TERM_TIMEOUT)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=_TERM_TIMEOUT)
        self.owns_server = False
        self._proc = None
