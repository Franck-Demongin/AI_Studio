"""Tests du gate de confirmation HITL (:mod:`ai_studio.core.confirm`, TICKET-04).

Couvre :mechanism:`demander_confirmation` (réponses affirmative/refus, texte du
prompt) et la propriété de feuille (``core/`` n'importe jamais ``cli``). Le
câblage dispatch (``cli._run_tool_call``) est testé dans ``test_cli.py``.
"""

from __future__ import annotations

import subprocess
import sys

from ai_studio.core import confirm


def test_demander_confirmation_oui() -> None:
    assert confirm.demander_confirmation("cible → action", lambda prompt: "oui") is True


def test_demander_confirmation_variantes_affirmatives() -> None:
    for reponse in ("Oui", "OUI", "o", "O", "y", "yes", "YES", "  oui  "):
        assert confirm.demander_confirmation("c", lambda p, r=reponse: r) is True


def test_demander_confirmation_non() -> None:
    assert (
        confirm.demander_confirmation("cible → action", lambda prompt: "non") is False
    )


def test_demander_confirmation_toute_autre_reponse_est_refus() -> None:
    # Vide, bruit, ambigu : tout ce qui n'est pas affirmative est un refus.
    for reponse in ("", "   ", "peut-être", "x", "non merci"):
        assert confirm.demander_confirmation("c", lambda p, r=reponse: r) is False


def test_demander_confirmation_recoit_le_prompt_explicite() -> None:
    recus: list[str] = []

    def faux_prompt(prompt: str) -> str:
        recus.append(prompt)
        return "oui"

    confirm.demander_confirmation("c", faux_prompt)
    assert recus == [confirm.PROMPT_CONFIRMATION]
    assert confirm.PROMPT_CONFIRMATION == "Confirmer (Oui/Non) : "


def test_core_confirm_nimporte_pas_cli() -> None:
    """Feuille : importer ``core.confirm`` ne charge jamais ``ai_studio.katia.cli``.

    Vérifié à chaud (sous-process isolé) : si ``cli`` était importé (directement
    ou transitivement), ``sys.modules`` le contiendrait et le test échouerait.
    """
    code = (
        "import sys; import ai_studio.core.confirm; "
        "sys.exit(1 if 'ai_studio.katia.cli' in sys.modules else 0)"
    )
    resultat = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, check=False
    )
    assert resultat.returncode == 0, resultat.stderr.decode()
