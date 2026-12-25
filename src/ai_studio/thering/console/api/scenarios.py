"""Résolution partagée des scénarios de la console (PRD-028/TICKET-06).

Source unique de l'allowlist des scénarios TOML (main.py et RunManager), avec un
seul chargement par fichier et sans double parsing.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any

from ai_studio.thering.scenarios import scenarios_dir
from ai_studio.thering.testfile import TestFile, TestFileError, load_test_file


def _load_scenarios() -> dict[str, tuple[Path, TestFile]]:
    """Charge les scénarios TOML valides du dossier autorisé (ordre stable)."""
    result: dict[str, tuple[Path, TestFile]] = {}
    for path in sorted(scenarios_dir().glob("*.toml")):
        try:
            test_file = load_test_file(path)
        except TestFileError:
            continue
        result[test_file.test_id] = (path, test_file)
    return result


def scenario_map() -> dict[str, Path]:
    """Mapping ``test_id -> chemin`` des scénarios valides."""
    return {test_id: path for test_id, (path, _file) in _load_scenarios().items()}


def list_scenarios() -> list[dict[str, Any]]:
    """Métadonnées des scénarios (id, nom, question, timebox, agents, specs)."""
    return [
        {
            "test_id": test_file.test_id,
            "name": test_file.name,
            "question": test_file.question,
            "timebox_s": test_file.bounds.timebox_s,
            "agents": [spec.handle for spec in test_file.agents],
            "agent_specs": {
                spec.handle: {"provider": spec.provider, "model": spec.model}
                for spec in test_file.agents
            },
            "test_file_sha256": sha256(path.read_bytes()).hexdigest(),
        }
        for path, test_file in _load_scenarios().values()
    ]


def resolve_scenario(test_id: str) -> Path:
    """Chemin d'un scénario de l'allowlist.

    Raises:
        FileNotFoundError: scénario inconnu ou TOML invalide.
    """
    path = scenario_map().get(test_id)
    if path is None:
        raise FileNotFoundError(f"scénario inconnu : {test_id}")
    return path
