"""Scénarios TheRing (ressources du paquet) — résolution du dossier.

Les 16 scénarios TOML vivent dans ce dossier, embarqué dans le wheel via
``[tool.uv.build-backend] source-include``. Le chemin est résolu depuis
``__file__`` (jamais le CWD) ; ``AI_STUDIO_SCENARIOS_DIR`` le surcharge.
"""

from __future__ import annotations

import os
from pathlib import Path


def scenarios_dir() -> Path:
    """Dossier des scénarios : ``AI_STUDIO_SCENARIOS_DIR`` ou ressources du paquet.

    Returns:
        Chemin du dossier contenant les scénarios ``scenario_*.toml``.
    """
    raw = os.environ.get("AI_STUDIO_SCENARIOS_DIR")
    if raw:
        return Path(raw).expanduser()
    return Path(__file__).resolve().parent
