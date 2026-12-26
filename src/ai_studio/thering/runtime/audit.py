"""Journal d'audit typé, frontmatter (``meta.json``) et ``test-card.md``.

Lot 1 de l'observabilité ETUDE-002. Trois documents aux responsabilités franches :

- ``log.jsonl`` — la **source de vérité** du run : chaque interaction y est
  consignée en JSONL typé et horodaté (requêtes modèle, réponses avec CoT et
  tool_calls + arguments, exécutions d'outils, posts/lectures forum, aboutissements).
  C'est lui qui permet d'investiguer en profondeur le déroulement d'un run.
- ``meta.json`` — le « frontmatter » standardisé qui **identifie** le run : test,
  étape, agents, information détenue par agent, hash du prompt système, modèle,
  config (budgets/timebox), commit git, horodatage.
- ``test-card.md`` — un snapshot **lisible** du test prévu (description, déroulement,
  information détenue, critère de vérification, prompt système utilisé).

Ce module ne dépend que de la stdlib : l'orchestrateur lui passe des valeurs déjà
prêtes (pas d'import de :mod:`ai_studio.thering.runtime.tasks` ni d':mod:`ai_studio.thering.runtime.orchestrator`,
d'où pas de cycle d'import).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol


def _now() -> str:
    """Horodatage ISO 8601 UTC (seconde)."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def prompt_hash(texte: str) -> str:
    """Empreinte courte (12 caractères hex) d'un prompt (sha256).

    Sert d'identifiant de « version de prompt » dans ``meta.json`` : deux runs
    avec le même hash partagent le même prompt système.

    Args:
        texte: le prompt à hacher.

    Returns:
        Les 12 premiers caractères du sha256 (hexadécimal).
    """
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]


def git_commit() -> str:
    """Commit git court du dépôt courant (best effort).

    Returns:
        Le commit court (ex. ``"00d75f2"``), ou ``"inconnu"`` hors dépôt ou en cas
        d'erreur (git absent, timeout).
    """
    try:
        resultat = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "inconnu"
    commit = resultat.stdout.strip()
    return commit if commit else "inconnu"


class AuditSink(Protocol):
    """Interface d'un journal d'audit (``AuditLog`` ou passerelle de fanout)."""

    path: Path

    def emit(self, event: str, **fields: Any) -> None:
        """Consigne un événement typé."""
        ...

    def events(self) -> list[dict[str, Any]]:
        """Relit les événements consignés."""
        ...


class AuditLog:
    """Journal d'audit JSONL typé et horodaté (append-only).

    Chaque ligne est ``{"event": <type>, "ts": <iso8601>, ...champs}``. L'objet
    est léger : il ouvre le fichier en append à chaque écriture (robuste à un
    run interrompu). La relecture (:meth:`events`) sert la présentation et
    l'inspection a posteriori.

    Attributes:
        path: chemin du fichier ``log.jsonl`` du run.
    """

    def __init__(self, run_dir: Path) -> None:
        """Prépare le journal d'audit dans le répertoire d'exécution.

        Args:
            run_dir: répertoire d'exécution du run.
        """
        self.path = Path(run_dir) / "log.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # PRD-024/T02 : plusieurs fils (agents + superviseur) écrivent dans le même
        # journal ; le verrou garantit une ligne JSONL complète par événement.
        self._lock = threading.Lock()

    def emit(self, event: str, **fields: Any) -> None:
        """Consigne un événement typé (une ligne JSONL).

        Args:
            event: type d'événement (ex. ``"model_response"``, ``"tool_exec"``).
            **fields: champs additionnels à consigner (sérialisés JSON).
        """
        record: dict[str, Any] = {"event": event, "ts": _now(), **fields}
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(line)

    def events(self) -> list[dict[str, Any]]:
        """Relit tous les événements du journal (ordre d'écriture).

        Returns:
            Liste de dicts (lignes JSON valides uniquement).
        """
        resultats: list[dict[str, Any]] = []
        with self._lock:
            if not self.path.exists():
                return resultats
            with self.path.open("r", encoding="utf-8") as handle:
                for ligne in handle:
                    ligne = ligne.strip()
                    if not ligne:
                        continue
                    try:
                        brut = json.loads(ligne)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(brut, dict):
                        resultats.append(brut)
        return resultats


def write_meta(run_dir: Path, meta: dict[str, Any]) -> Path:
    """Écrit le frontmatter ``meta.json`` d'un run.

    Args:
        run_dir: répertoire d'exécution du run.
        meta: contenu du frontmatter (déjà construit par l'orchestrateur).

    Returns:
        Le chemin du fichier écrit.
    """
    chemin = Path(run_dir) / "meta.json"
    chemin.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return chemin


def read_meta(run_dir: Path) -> dict[str, Any]:
    """Relit le frontmatter ``meta.json`` d'un run (``{}`` si absent).

    Args:
        run_dir: répertoire d'exécution du run.

    Returns:
        Le contenu du frontmatter, ou un dict vide.
    """
    chemin = Path(run_dir) / "meta.json"
    if not chemin.is_file():
        return {}
    try:
        data: object = json.loads(chemin.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def write_test_card(run_dir: Path, contenu: str) -> Path:
    """Écrit le snapshot lisible ``test-card.md`` d'un run.

    Args:
        run_dir: répertoire d'exécution du run.
        contenu: le markdown de la carte de test.

    Returns:
        Le chemin du fichier écrit.
    """
    chemin = Path(run_dir) / "test-card.md"
    chemin.write_text(contenu, encoding="utf-8")
    return chemin
