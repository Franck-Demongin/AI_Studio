"""Garde-fous d'architecture (ETUDE-009 §3.2, PRD-001).

Vérifie mécaniquement, par AST/grep sur `src/ai_studio/` :
- les règles de dépendance (core ← katia/thering, thering.console ⊂ thering,
  interdiction des imports inverses ou croisés entre apps) ;
- l'absence de `sys.path.insert`/`sys.path.append` ;
- l'absence de références legacy (`~/.polystrata`, `POLYSTRATA_*`, `scripts/harness`,
  `apps/console`, `forum_poc`) hors liste blanche (le moteur PolyStrata et le
  `kind = "polystrata"` restent légitimes).
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "ai_studio"

# Motifs interdits dans le code source (hors liste blanche ci-dessous).
LEGACY_PATTERNS = (
    "~/.polystrata",
    "POLYSTRATA_",
    "scripts/harness",
    "apps/console",
    "forum_poc",
    "polystrata-forum-runs",
    "sandbox_polystrata",
    "polystrata-console",
)


def _source_files() -> list[Path]:
    """Fichiers Python du paquet `ai_studio`."""
    return sorted(SRC.rglob("*.py"))


def _imported_modules(path: Path) -> list[str]:
    """Modules importés (absolus `ai_studio.*` ou relatifs résolus) par un fichier."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    rel = path.relative_to(SRC.parent).with_suffix("")
    package = list(rel.parts[:-1])
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - node.level + 1]
                target = ".".join([*base, *(node.module or "").split(".")])
            else:
                target = node.module or ""
            modules.append(target)
    return modules


def _package_of(path: Path) -> str:
    """Nom pointé du paquet contenant un fichier (`ai_studio.core`, …)."""
    return ".".join(path.relative_to(SRC.parent).parts[:-1])


# (paquet, préfixes interdits) — règles de dépendance (§3.2).
FORBIDDEN_DEPENDENCIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ai_studio.core", ("ai_studio.katia", "ai_studio.thering")),
    ("ai_studio.katia", ("ai_studio.thering",)),
    ("ai_studio.thering", ("ai_studio.katia",)),
    (
        "ai_studio.thering.console",
        ("ai_studio.katia",),
    ),
)


def test_aucun_sys_path_manuel() -> None:
    """Aucun fichier source n'injecte de chemin dans `sys.path`."""
    for path in _source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "path"
                and node.func.attr in ("insert", "append")
            ):
                raise AssertionError(f"sys.path manipulé dans {path}")


def test_dependances_autorisees() -> None:
    """Les règles core ← apps et l'isolation KatIA/TheRing/Console sont respectées."""
    for path in _source_files():
        package = _package_of(path)
        for prefix, forbidden in FORBIDDEN_DEPENDENCIES:
            if package == prefix or package.startswith(prefix + "."):
                for module in _imported_modules(path):
                    for banned in forbidden:
                        if module == banned or module.startswith(banned + "."):
                            raise AssertionError(
                                f"{path} importe {module} (interdit depuis {prefix})"
                            )


def test_aucun_import_legacy() -> None:
    """Aucun module importe un paquet legacy top-level (polystrata, harness, forum_poc)."""
    for path in _source_files():
        for module in _imported_modules(path):
            for banned in ("polystrata", "harness", "forum_poc"):
                if module == banned or module.startswith(banned + "."):
                    raise AssertionError(f"{path} importe le module legacy {module}")


def test_aucune_reference_legacy() -> None:
    """Aucun nom/chemin legacy n'apparaît dans le code source."""
    for path in _source_files():
        text = path.read_text(encoding="utf-8")
        for pattern in LEGACY_PATTERNS:
            if pattern in text:
                raise AssertionError(f"référence legacy « {pattern} » dans {path}")


def test_aucune_branche_provider_polystrata_dans_appelants() -> None:
    """Plus de branche/constante `polystrata` en dur dans les appelants (PRD-033/T04)."""
    paths = [
        SRC / "katia/cli.py",
        SRC / "core/providers.py",
        SRC / "thering/console/api/inference.py",
        SRC / "thering/console/api/config.py",
        SRC / "thering/console/api/providers_api.py",
        SRC / "thering/cli.py",
        SRC / "thering/factory.py",
    ]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "DEFAULT_PROVIDER_ID" not in text, path
        assert 'provider_id == "polystrata"' not in text, path
        assert "preexisting_polystrata_running" not in text, path
