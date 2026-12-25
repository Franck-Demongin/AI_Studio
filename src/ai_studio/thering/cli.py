"""Point d'entrée de l'app TheRing (`ai-studio thering …`)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée TheRing — squelette P1 (portage PRD-001, T06–T08)."""
    parser = argparse.ArgumentParser(
        prog="ai-studio thering",
        description=(
            "TheRing — harness d'AI Studio (Console incluse : "
            "« ai-studio thering console »)."
        ),
    )
    parser.parse_args(list(argv) if argv is not None else None)
    print("TheRing : portage à venir (PRD-001).")
    return 0
