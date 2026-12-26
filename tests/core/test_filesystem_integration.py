"""Scénario d'intégration bout-en-bout des tools filesystem (PRD-013/TICKET-06).

Valide la chaîne complète sur une sandbox réelle (``tmp_path``) : enregistrement
conditionnel (fail-closed, règle du point) → lecture → écriture avec approbation
explicite « Confirmer (Oui/Non) : » → refus utilisateur. Borné : aucun serveur,
aucun workload lourd — le dispatch (:func:`cli._run_tool_call`) est piloté avec
un prompt injecté.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from ai_studio.core import confirm, filesystem
from ai_studio.core.tools import ToolRegistry
from ai_studio.katia import cli


def _sandbox_avec_fichiers(tmp_path: Path) -> Path:
    """Une sandbox réelle avec quelques fichiers pour lecture/écriture."""
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def foo():\n    return 42\n")
    (root / "note.txt").write_text("chercher ceci\n")
    return root.resolve()


def _registre(monkeypatch: pytest.MonkeyPatch, root: Path) -> ToolRegistry:
    """Enregistre les tools filesystem pour ``root`` (racine valide, aucun protégé)."""
    monkeypatch.setattr(filesystem, "charger_racine_sandbox", lambda *a, **k: str(root))
    monkeypatch.setattr(filesystem, "_chemins_proteges", list)
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is True
    return registre


def test_enregistrement_valide_six_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = _sandbox_avec_fichiers(tmp_path)
    registre = _registre(monkeypatch, root)
    assert [s.name for s in registre.specs()] == [
        "read_file",
        "list_directory",
        "search_files",
        "find_files",
        "write_file",
        "edit_file",
    ]


def test_enregistrement_racine_composant_cache_fail_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Règle du point (§5.1) : racine à composant caché → aucun tool exposé."""
    root = tmp_path / ".cache" / "ws"
    root.mkdir(parents=True)
    monkeypatch.setattr(
        filesystem, "charger_racine_sandbox", lambda *a, **k: str(root.resolve())
    )
    monkeypatch.setattr(filesystem, "_chemins_proteges", list)
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False  # fail-closed
    assert registre.specs() == []  # rien n'est exposé au modèle


def test_enregistrement_racine_absente_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(filesystem, "charger_racine_sandbox", lambda *a, **k: None)
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False
    assert registre.specs() == []


def test_lecture_bout_en_bout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = _sandbox_avec_fichiers(tmp_path)
    registre = _registre(monkeypatch, root)
    assert "42" in registre.execute("read_file", {"path": "src/a.py"})
    assert "src" in registre.execute("list_directory", {})
    assert "note.txt:1" in registre.execute("search_files", {"pattern": "chercher"})
    assert "src/a.py" in registre.execute("find_files", {"pattern": "**/*.py"})


def test_ecriture_approbation_oui_ecrit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Chemin dispatch complet : proposition → « Confirmer (Oui/Non) : » → Oui → écrit."""
    root = _sandbox_avec_fichiers(tmp_path)
    registre = _registre(monkeypatch, root)
    monkeypatch.setattr(cli, "_tools", registre)
    prompts: list[str] = []

    def faux_prompt(prompt: str) -> str:
        prompts.append(prompt)
        return "oui"

    monkeypatch.setattr(cli, "_prompt_confirmation", faux_prompt)
    appel = {
        "id": "1",
        "function": {
            "name": "write_file",
            "arguments": json.dumps({"path": "sortie/f.txt", "content": "hello\n"}),
        },
    }
    resultat = cli._run_tool_call(appel, verbose=False, show_extra=False)
    assert "Créé" in resultat
    assert (root / "sortie" / "f.txt").read_text() == "hello\n"
    assert prompts == [confirm.PROMPT_CONFIRMATION]  # prompt explicite posé


def test_ecriture_refus_utilisateur_non_executee(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """« Non » → message déterministe au modèle, aucune écriture sur disque."""
    root = _sandbox_avec_fichiers(tmp_path)
    registre = _registre(monkeypatch, root)
    monkeypatch.setattr(cli, "_tools", registre)
    monkeypatch.setattr(cli, "_prompt_confirmation", lambda prompt: "non")
    appel = {
        "id": "1",
        "function": {
            "name": "write_file",
            "arguments": json.dumps({"path": "f.txt", "content": "X"}),
        },
    }
    resultat = cli._run_tool_call(appel, verbose=False, show_extra=False)
    assert resultat.startswith("Action refusée par l'utilisateur")
    assert not (root / "f.txt").exists()  # aucune écriture


def test_edit_file_approbation_oui(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Édition via le gate complet : approbation « Oui » → remplacement écrit."""
    root = _sandbox_avec_fichiers(tmp_path)
    registre = _registre(monkeypatch, root)
    monkeypatch.setattr(cli, "_tools", registre)
    monkeypatch.setattr(cli, "_prompt_confirmation", lambda prompt: "oui")
    appel = {
        "id": "1",
        "function": {
            "name": "edit_file",
            "arguments": json.dumps(
                {
                    "path": "note.txt",
                    "old_string": "chercher",
                    "new_string": "trouver",
                }
            ),
        },
    }
    resultat = cli._run_tool_call(appel, verbose=False, show_extra=False)
    assert "Modifié" in resultat
    assert (root / "note.txt").read_text() == "trouver ceci\n"


def test_repl_indication_discrète_filesystem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Smoke REPL borné : la mention discrète s'affiche quand les tools sont indisponibles.

    PRD-013 §3.5 — borné : la boucle de prompt sort immédiatement (EOF), aucun
    TTY ni serveur ; la console rich est redirigée vers un tampon (largeur fixée
    pour éviter la coupure de ligne) afin de capturer la mention.
    """
    import io

    from rich.console import Console

    tampon = io.StringIO()
    monkeypatch.setattr(
        cli,
        "_console",
        Console(file=tampon, force_terminal=False, width=500, highlight=False),
    )
    monkeypatch.setattr(cli, "_fs_actifs", False)

    def prompt_eof(self: object, *args: object, **kwargs: object) -> str:
        raise EOFError

    monkeypatch.setattr(cli.PromptSession, "prompt", prompt_eof)
    code = cli._repl(None, stream=False)  # type: ignore[arg-type]
    assert code == 0
    sortie = tampon.getvalue()
    assert "tools filesystem indisponibles" in sortie
    assert "sandbox non configurée" in sortie


pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="confinement sandbox POSIX uniquement (PRD-010 fail-closed hors Linux)",
)
