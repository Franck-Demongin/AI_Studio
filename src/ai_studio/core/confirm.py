"""Gate de confirmation HITL (TICKET-04 PRD-013) — module-feuille, stdlib pure.

La demande de confirmation est posée via un ``prompt_fn`` **injecté** : ce
module n'importe jamais :mod:`ai_studio.katia.cli` (le prompt concret — ``input`` en
REPL — vient de l'appelant), ce qui le rend testable avec un faux prompt. Pas de
toggle en v1 : strict, toujours confirmer (PRD §5.2) ; l'acceptation tacite est
reportée au backlog (PRD §4).

Dépendances internes : aucune — feuille du graphe (n'importe ni :mod:`cli` ni
:mod:`ai_studio.core.tools`).
"""

from __future__ import annotations

from collections.abc import Callable

#: Text du prompt de confirmation explicite (PRD §5.2 — strict, sans toggle).
PROMPT_CONFIRMATION = "Confirmer (Oui/Non) : "

#: Réponses affirmative acceptées (comparaison après ``strip().lower()``).
#: Couvre « Oui » (et sa variante sans accent tolérée), « o », « y »/« yes ».
#: Toute autre réponse — dont « Non », le vide ou une entrée interrompue — est
#: un refus.
_AFFIRMATIFS = frozenset({"oui", "o", "y", "yes"})


def demander_confirmation(description: str, prompt_fn: Callable[[str], str]) -> bool:
    """Poser une demande de confirmation explicite « Confirmer (Oui/Non) : ».

    Affiche ``description`` (la cible + l'action à confirmer), puis pose le
    prompt via ``prompt_fn`` et lit la réponse. Strict (v1, PRD §5.2) : pas de
    toggle — chaque action sensible est confirmée.

    Args:
        description: description de l'action à confirmer (cible + action).
        prompt_fn: fonction de prompt — reçoit le texte du prompt
            (``PROMPT_CONFIRMATION``) et retourne la réponse brute de
            l'utilisateur. **Injectée** : ce module n'importe jamais ``cli``
            (testable avec un faux prompt).

    Returns:
        ``True`` si la réponse est affirmative, ``False`` sinon (refus — y compris
        une réponse vide ou une entrée interrompue, traitée amont par l'appelant).
    """
    print(description)
    reponse = prompt_fn(PROMPT_CONFIRMATION)
    return reponse.strip().lower() in _AFFIRMATIFS
