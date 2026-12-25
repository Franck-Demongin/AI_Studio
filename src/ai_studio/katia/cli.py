"""Point d'entrée de l'app KatIA (`ai-studio katia …`)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée KatIA — squelette P1 (portage PRD-001, T04)."""
    parser = argparse.ArgumentParser(
        prog="ai-studio katia",
        description="KatIA — chatbot d'AI Studio.",
    )
    parser.parse_args(list(argv) if argv is not None else None)
    print("KatIA : portage à venir (PRD-001).")
    return 0
