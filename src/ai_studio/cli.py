"""Point d'entrée unique `ai-studio` — dispatcher vers les deux apps produit.

- `ai-studio katia …` : app **KatIA** (chatbot).
- `ai-studio thering …` : app **TheRing** (harness, Console incluse :
  `ai-studio thering console`).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from ai_studio import __version__
from ai_studio.core.env import assurer_env_example, charger_env


def build_parser() -> argparse.ArgumentParser:
    """Construit le parseur racine du dispatcher (pour l'aide)."""
    parser = argparse.ArgumentParser(
        prog="ai-studio",
        description=(
            "AI Studio — socle commun et deux apps produit : "
            "KatIA (chatbot) et TheRing (harness, Console incluse)."
        ),
    )
    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Affiche la version d'AI Studio.",
    )
    parser.add_argument(
        "app",
        nargs="?",
        choices=("katia", "thering"),
        help="Application à lancer.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée `ai-studio` : route vers l'app demandée."""
    charger_env()
    assurer_env_example()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        build_parser().print_help()
        return 0
    if args[0] in ("-V", "--version"):
        print(f"ai-studio {__version__}")
        return 0
    if args[0] == "katia":
        from ai_studio.katia.cli import main as katia_main

        return katia_main(args[1:])
    if args[0] == "thering":
        from ai_studio.thering.cli import main as thering_main

        return thering_main(args[1:])
    build_parser().error(
        f"commande inconnue : {args[0]!r} (attendu : « katia » ou « thering »)"
    )
    return 2
