"""Tests unitaires du CLI (helpers purs, sans serveur ni rendu terminal)."""

from __future__ import annotations

import argparse
import json
import threading
import urllib.request
from pathlib import Path
from typing import Any, Self

import pytest
from prompt_toolkit.formatted_text import to_plain_text
from prompt_toolkit.keys import Keys

from ai_studio.core import sessions as sessions_module
from ai_studio.core.tools import ToolRegistry, ToolSpec
from ai_studio.katia import chat as chat_module
from ai_studio.katia import cli
from ai_studio.katia.chat import (
    ChatError,
    ChatMessage,
    ChatSession,
    ChatStats,
    PhaseStats,
    save_session,
)
from ai_studio.katia.cli import (
    PROMPT,
    _fmt_duration,
    format_settings,
    format_stats,
    format_stats_line,
)


@pytest.fixture(autouse=True)
def _sondes_thinking_sans_reseau(monkeypatch: pytest.MonkeyPatch) -> None:
    """Aucune sonde thinking réelle dans les tests CLI (adaptateurs)."""
    from ai_studio.core import providers_adapters as adapters_mod

    def _none(
        self: Any,
        spec: Any,
        model: str,
        token: str | None = None,
        *,
        fetch: Any = None,
        timeout: float = 2.0,
    ) -> Any:
        return None

    for adapter_cls in (
        adapters_mod.OpenAIChatAdapter,
        adapters_mod.OllamaNativeAdapter,
        adapters_mod.PolystrataAdapter,
        adapters_mod.OpencodeAdapter,
        adapters_mod.AnthropicMessagesAdapter,
    ):
        monkeypatch.setattr(adapter_cls, "probe_thinking", _none)


def test_prompt_plain_text() -> None:
    """L'invite rendue par prompt_toolkit est bien « vous> » (XML échappé)."""
    assert to_plain_text(PROMPT) == "vous> "


def test_repl_key_bindings_valider_et_alt_entree() -> None:
    """Entrée valide le message ; Alt+Entrée insère « \\n » (PRD-014/T01)."""
    kb = cli._make_repl_key_bindings()
    par_cles = {tuple(binding.keys): binding for binding in kb.bindings}
    binding_valider = par_cles[(Keys.ControlM,)]
    binding_nouvelle_ligne = par_cles[(Keys.Escape, Keys.ControlM)]

    class FauxBuffer:
        def __init__(self) -> None:
            self.inserted: list[str] = []
            self.validees = 0

        def insert_text(self, data: str) -> None:
            self.inserted.append(data)

        def validate_and_handle(self) -> None:
            self.validees += 1

    class FausseApp:
        def __init__(self) -> None:
            self.current_buffer = FauxBuffer()

    class FauxEvent:
        def __init__(self) -> None:
            self.app = FausseApp()

    event = FauxEvent()
    binding_valider.handler(event)
    assert event.app.current_buffer.validees == 1
    assert event.app.current_buffer.inserted == []

    autre = FauxEvent()
    binding_nouvelle_ligne.handler(autre)
    assert autre.app.current_buffer.inserted == ["\n"]


def test_repl_transmet_message_multiligne(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le message multiligne (``\\n`` préservés) parvient intact à _ask (T01)."""
    session = ChatSession(url="http://x/v1/chat/completions")
    questions: list[str] = []

    monkeypatch.setattr(cli, "_ask", lambda s, q, **kwargs: questions.append(q))

    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.appels = 0

        def prompt(self, invite: Any) -> str:
            self.appels += 1
            if self.appels == 1:
                return "ligne1\nligne2"
            raise EOFError

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert cli._repl(session, stream=False) == 0
    assert questions == ["ligne1\nligne2"]


def test_repl_help_mentionne_alt_entree(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``/help`` mentionne le raccourci multiligne (PRD-014/T01)."""
    session = ChatSession(url="http://x/v1/chat/completions")

    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.appels = 0

        def prompt(self, invite: Any) -> str:
            self.appels += 1
            if self.appels == 1:
                return "/help"
            raise EOFError

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert cli._repl(session, stream=False) == 0
    out = capsys.readouterr().out
    assert "Alt+Entrée" in out
    assert "multiligne" in out


def test_console_marge_reduite_largeur_detectee(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Terminal 100 colonnes → largeur effective 96 (PRD-014/T03)."""
    monkeypatch.setenv("COLUMNS", "100")
    console = cli._ConsoleMarge()
    assert console.width == 96


def test_console_marge_plancher(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sous 40 colonnes, la marge est désactivée ; à 44, plancher 40 (C-002)."""
    monkeypatch.setenv("COLUMNS", "30")
    assert cli._ConsoleMarge().width == 30
    monkeypatch.setenv("COLUMNS", "44")
    assert cli._ConsoleMarge().width == 40


def test_console_marge_sapplique_aussi_largeur_explicite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une largeur posée explicitement sert de base à la marge (N → N − 4)."""
    monkeypatch.setenv("COLUMNS", "100")
    console = cli._ConsoleMarge()
    console.width = 200
    assert console.width == 196


def test_console_marge_repli_effectif(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Le rendu effectif respecte la largeur avec marge (PRD-014/T03, C-002)."""
    monkeypatch.setenv("COLUMNS", "80")
    console = cli._ConsoleMarge()
    console.print("mot " * 30, end="")  # 150 cellules → replié à ≤ 76
    out = capsys.readouterr().out
    assert max(len(ligne) for ligne in out.splitlines()) <= 76


def test_format_stats_none() -> None:
    assert format_stats(None) == "Aucune métrique disponible."


def test_recap_lines_last_exchange_full_text() -> None:
    """Récap : dernier échange si fin assistant ; user seul sinon ; texte intégral."""
    history = [
        ChatMessage("user", "u1"),
        ChatMessage("assistant", "a1"),
        ChatMessage("user", "u2"),
        ChatMessage("assistant", "a2"),
    ]
    assert cli._recap_lines(history) == [("vous>", "u2"), ("assistant>", "a2")]
    trailing_user = history + [ChatMessage("user", "u3")]
    assert cli._recap_lines(trailing_user) == [("vous>", "u3")]
    assert cli._recap_lines([]) == []
    multi = "ligne1\n" + "x" * 150
    ((label, text),) = cli._recap_lines([ChatMessage("assistant", multi)])
    assert label == "assistant>"
    assert text == multi  # rien n'est tronqué, retours conservés


def test_cmd_load_recap_shows_last_exchange(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """/load affiche le total puis le dernier échange en dim (pas tout l'historique)."""
    monkeypatch.setattr(sessions_module, "DEFAULT_CHATS_DIR", tmp_path)
    monkeypatch.setattr(cli._console, "width", 200)
    source = ChatSession(url="http://x/v1/chat/completions")
    long_answer = "fin " + "mot " * 30  # > 100 caractères : intégral, pas de troncature
    for user_text, answer in [
        ("premier", "première réponse"),
        ("deuxième", long_answer),
    ]:
        source.history.append(ChatMessage("user", user_text))
        source.history.append(ChatMessage("assistant", answer))
    save_session(source, directory=tmp_path, name="memo")

    session = ChatSession(url="http://x/v1/chat/completions")
    cli._cmd_load(session, "/load memo", [])
    out = capsys.readouterr().out
    assert "4 messages" in out
    assert (
        "vous> deuxième" in out and "assistant> fin mot" in out
    )  # labels collés au corps
    assert long_answer.strip() in out  # texte intégral, non tronqué
    assert "première réponse" not in out


def test_recap_labels_colored_body_dim(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Récap /load : labels colorés (cyan/magenta) comme au chat, corps dim."""
    from rich.console import Console

    monkeypatch.setattr(sessions_module, "DEFAULT_CHATS_DIR", tmp_path)
    monkeypatch.setattr(
        cli, "_console", Console(force_terminal=True, width=200, highlight=False)
    )
    source = ChatSession(url="http://x/v1/chat/completions")
    source.history.append(ChatMessage("user", "question"))
    source.history.append(ChatMessage("assistant", "réponse"))
    save_session(source, directory=tmp_path, name="memo")

    session = ChatSession(url="http://x/v1/chat/completions")
    cli._cmd_load(session, "/load memo", [])
    out = capsys.readouterr().out
    assert "\x1b[1;36m" in out  # cyan gras : label vous>
    assert "\x1b[1;35m" in out  # magenta gras : label assistant>
    assert "\x1b[2m" in out  # dim : corps de rappel


def test_cmd_load_shows_full_model_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Le message affiche le modèle via le hook d'adaptateur (plus d'alias codé)."""
    from ai_studio.core import providers_adapters as adapters_mod
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    monkeypatch.setattr(sessions_module, "DEFAULT_CHATS_DIR", tmp_path)
    monkeypatch.setattr(cli._console, "width", 200)
    source = ChatSession(url="http://x/v1/chat/completions")
    source.history.append(ChatMessage("user", "salut"))
    source.history.append(ChatMessage("assistant", "bonjour"))
    save_session(source, directory=tmp_path, name="memo")
    session = ChatSession(url="http://x/v1/chat/completions")
    catalog = load_providers_config(_chat_settings(tmp_path), env={})
    factory = ProviderFactory(catalog, default_model="", require_api_keys=False)

    monkeypatch.setattr(
        adapters_mod.PolystrataAdapter,
        "current_model",
        lambda self, spec, token=None: "qwen4-35b-a3b-ud-iq4_xs",
    )
    cli._cmd_load(session, "/load memo", [], factory=factory, provider_id="polystrata")
    out = capsys.readouterr().out
    assert "modèle qwen4-35b-a3b-ud-iq4_xs" in out

    def _boom(self: object, spec: object, token: str | None = None) -> str | None:
        raise ChatError("serveur down")

    monkeypatch.setattr(adapters_mod.PolystrataAdapter, "current_model", _boom)
    cli._cmd_load(session, "/load memo", [], factory=factory, provider_id="polystrata")
    assert "inconnu (serveur injoignable)" in capsys.readouterr().out

    monkeypatch.setattr(
        adapters_mod.PolystrataAdapter,
        "current_model",
        lambda self, spec, token=None: None,
    )
    cli._cmd_load(session, "/load memo", [], factory=factory, provider_id="polystrata")
    assert "aucun modèle chargé" in capsys.readouterr().out


def test_ask_shows_detected_image_and_passes_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """_ask affiche la détection vision et transmet les images validées."""
    monkeypatch.setattr(cli._console, "width", 200)
    img = tmp_path / "shot.png"
    img.write_bytes(b"png")
    session = ChatSession(url="http://x/v1/chat/completions")

    captured: dict[str, object] = {}

    def _events(s: object, q: str, images: object = None) -> object:
        captured["images"] = images
        yield chat_module.StreamEvent("content", "ok")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, f"décris {img}", stream=False)
    out = capsys.readouterr().out
    assert "image :" in out and str(img) in out
    assert "ok" in out  # la réponse streamée est bien affichée
    assert captured["images"] == [chat_module.ImageRef(path=img, format="png")]


def test_ask_invalid_image_proceeds_with_attestation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Chemin invalide : plus d'exception, le tour est envoyé (PRD-003)."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    captured: dict[str, object] = {}

    def _events(s: object, q: str, images: object = None) -> object:
        captured["images"] = images
        yield chat_module.StreamEvent("content", "ok")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "/tmp/rien-du-tout.png", stream=False)
    out = capsys.readouterr().out
    assert "ok" in out  # la réponse est bien affichée, le tour a poursuivi
    results = captured["images"]
    assert results is not None and len(results) == 1
    assert isinstance(results[0], chat_module.ImageFailure)


# --- PRD-003 / TICKET-03 : affichage CLI (stripping + erreur déterministe) ---


def test_strip_attestation_removes_block_sans_mention() -> None:
    """Bloc + ligne suivante virés sans placeholder ; contenu intact sinon."""
    content = (
        "<image_attestation>\n"
        '<image path="x.png" format="png" status="encoded"/>\n'
        "</image_attestation>\nbonjour"
    )
    assert cli._strip_attestation(content) == "bonjour"
    assert cli._strip_attestation("bonjour") == "bonjour"


def test_recap_lines_strips_attestation_from_assistant() -> None:
    """Le récap /load n'affiche pas le bloc ; l'historique stocké est intact."""
    history = [
        ChatMessage("user", "décris x.png"),
        ChatMessage(
            "assistant",
            "<image_attestation>\n"
            '<image path="x.png" format="png" status="encoded"/>\n'
            "</image_attestation>\nbonjour",
        ),
    ]
    lines = cli._recap_lines(history)
    assert lines == [("vous>", "décris x.png"), ("assistant>", "bonjour")]
    assert history[-1].content.startswith("<image_attestation>")  # stocké intact


def test_ask_shows_deterministic_error_line_for_failed_image(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Échec image : ligne d'erreur déterministe (gabarit ✗ Erreur), pas le texte modèle."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "ok")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "/tmp/rien-du-tout.png", stream=False)
    err = capsys.readouterr().err
    assert "✗ Erreur :" in err
    assert "introuvable" in err  # motif du résultat d'analyse, pas le texte modèle


def test_ask_ctrlc_keeps_partial_stream(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ctrl-C en plein stream : partielle conservée + marqueur, pas de traceback."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "bonjour ")
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    assert "(interrompu)" in out
    assert session.history[-1].role == "assistant"
    assert session.history[-1].content == "bonjour (interrompu)"
    assert session.last_stats is None


def test_ask_ctrlc_before_content_marks_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ctrl-C avant tout contenu : historique marqué « (interrompu) » seul."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("reasoning", "réfléchit…")
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    capsys.readouterr()
    assert session.history[-1].content == "(interrompu)"


def test_ask_ctrlc_non_stream_keeps_partial(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ctrl-C en mode non-stream : même comportement (partielle marquée)."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "début")
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=False)
    capsys.readouterr()
    assert session.history[-1].content == "début (interrompu)"


def test_ask_stream_mot_reparti_sur_deltas_intact(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un mot réparti sur plusieurs deltas n'est jamais coupé (PRD-014/T02)."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "bonjo")
        yield chat_module.StreamEvent("content", "ur le ")
        yield chat_module.StreamEvent("content", "mon")
        yield chat_module.StreamEvent("content", "de")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    assert "bonjour le monde" in out


def test_ask_stream_repliage_aux_frontieres_de_mots(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """À largeur réduite : lignes ≤ largeur et que des mots entiers (PRD-014/T02)."""
    monkeypatch.setattr(cli._console, "width", 20)
    session = ChatSession(url="http://x/v1/chat/completions")
    mots = {"assistant>", "alpha", "beta", "gamma", "delta", "epsilon"}

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "alpha beta gamma ")
        yield chat_module.StreamEvent("content", "delta epsilon")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    # Isoler le bloc streamé (la ligne discrète de stats suit le tour).
    bloc = out.split("aucune métrique")[0]
    lignes = [ligne for ligne in bloc.splitlines() if ligne.strip()]
    tokens = {token for ligne in lignes for token in ligne.split()}
    assert tokens <= mots  # aucun fragment de mot coupé
    assert all(len(ligne) <= 20 for ligne in lignes)


def test_ask_stream_mot_trop_long_coupure_assumee(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mot plus long que la largeur : coupé (inévitable) sans perte de caractères."""
    monkeypatch.setattr(cli._console, "width", 20)
    session = ChatSession(url="http://x/v1/chat/completions")
    mot = "x" * 45

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", mot)

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    assert out.count("x") == 45  # tous les caractères préservés, repliés par rich


def test_ask_ctrlc_flush_mot_incomplet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ctrl-C sur un mot incomplet : mot flushé avant « (interrompu) » (PRD-014/T02)."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("content", "bonjour le mon")
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    assert "bonjour le mon" in out
    assert out.index("mon") < out.index("(interrompu)")
    assert session.history[-1].content == "bonjour le mon (interrompu)"


def test_ask_stream_ligne_exactement_pleine_retour_explicite(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mot remplissant exactement la ligne : le suivant passe à la ligne (PRD-014/T02).

    Cas limite attrapé en vérification proprietà : sans retour explicite,
    le mot suivant serait collé (capture) ou dépendrait du wrap différé
    (DECAWM) du terminal.
    """
    monkeypatch.setattr(cli._console, "width", 20)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        # « abc deux » remplit la ligne exactement (11 + 3 + 1 + 4 + 1 = 20).
        yield chat_module.StreamEvent("content", "abc deux ")
        yield chat_module.StreamEvent("content", "trois")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True)
    out = capsys.readouterr().out
    bloc = out.split("aucune métrique")[0]
    lignes = [ligne for ligne in bloc.splitlines() if ligne.strip()]
    assert lignes[0] == "assistant> abc deux "
    assert lignes[1].startswith("trois")


def test_cmd_extra_shows_state_and_level(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """/extra seul affiche l'affichage courant + le niveau /set thinking."""
    # Largeur épinglée : la marge droite (PRD-014) replierait la longue ligne
    # d'usage ; on isole le contenu vérifié (gabarit des autres tests de rendu).
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")
    session.thinking = "low"
    assert cli._cmd_extra(session, "/extra", True) is True
    out = capsys.readouterr().out
    # même gabarit que /verbose : ligne jaune « Usage : … (actuel : …) »
    assert "Usage : /extra on|off" in out
    assert "affichage on" in out and "niveau thinking : low" in out
    assert cli._cmd_extra(session, "/extra off", True) is False
    assert "désactivé" in capsys.readouterr().out
    assert cli._cmd_extra(session, "/extra on", False) is True
    assert "activé" in capsys.readouterr().out
    session.thinking = None
    assert cli._cmd_extra(session, "/extra", True) is True
    assert "défaut serveur" in capsys.readouterr().out


def test_ask_thinking_blocks_interleaved(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Flux entrelacé r→c→r→c : deux blocs de chaque phase, dans l'ordre."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("reasoning", "réflexion ")
        yield chat_module.StreamEvent("content", "bonjour ")
        yield chat_module.StreamEvent("reasoning", "re-pense ")
        yield chat_module.StreamEvent("content", "suite")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True, show_extra=True)
    out = capsys.readouterr().out
    assert "réflexion " in out and "re-pense " in out
    positions = [
        out.index("pensee> "),
        out.index("assistant> "),
        out.index("pensee> ", out.index("pensee> ") + 1),
        out.index("assistant> ", out.index("assistant> ") + 1),
    ]
    assert positions == sorted(positions)  # ordre des blocs conservé
    assert out.count("pensee> ") == 2
    assert out.count("assistant> ") == 2


def test_ask_thinking_off_hides_reasoning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """show_extra=False : aucun bloc ``pensee> ``, réponse affichée."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    def _events(s: object, q: str, images: object = None) -> object:
        yield chat_module.StreamEvent("reasoning", "réflexion secrète")
        yield chat_module.StreamEvent("content", "bonjour")

    monkeypatch.setattr(cli, "send_events", _events)
    cli._ask(session, "q", stream=True, show_extra=False)
    out = capsys.readouterr().out
    assert "pensee> " not in out
    assert "réflexion secrète" not in out
    assert "assistant> " in out and "bonjour" in out


def test_cmd_save_mentions_refresh_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Le message de /save rappelle que /load rafraîchit la liste mémorisée."""
    monkeypatch.setattr(
        cli, "save_session", lambda session, name=None: Path("/tmp/factice.json")
    )
    monkeypatch.setattr(cli._console, "width", 200)  # pas de wrapping rich
    session = ChatSession(url="http://x/v1/chat/completions")
    cli._cmd_save(session, "/save")
    assert "Refais /load pour rafraîchir la liste" in capsys.readouterr().out


def test_cmd_load_listing_indexes_and_resolution(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """/load liste numérotée + mémorisée ; indice résolu ; nom prioritaire ; erreurs."""
    monkeypatch.setattr(sessions_module, "DEFAULT_CHATS_DIR", tmp_path)
    source = ChatSession(url="http://x/v1/chat/completions")
    source.history.append(ChatMessage("user", "vieux"))
    save_session(source, directory=tmp_path, name="2026-01-01_000000")
    source.history = [ChatMessage("user", "neuf")]
    save_session(source, directory=tmp_path, name="intro")
    session = ChatSession(url="http://x/v1/chat/completions")
    listed: list[str] = []
    cli._cmd_load(session, "/load", listed)
    out = capsys.readouterr().out
    assert "1. intro" in out and "2. 2026-01-01_000000" in out
    assert listed == ["intro", "2026-01-01_000000"]

    # indice résolu contre la liste mémorisée (aucun fichier « 2 » à ce stade)
    cli._cmd_load(session, "/load 2", listed)
    assert [m.content for m in session.history] == ["vieux"]

    # nom exact prioritaire : un fichier « 2.json » écrase l'indice homonyme
    (tmp_path / "2.json").write_text(
        json.dumps(
            {
                "saved_at": "2026-05-05T00:00:00",
                "params": {},
                "messages": [{"role": "user", "content": "homonyme"}],
            }
        ),
        encoding="utf-8",
    )
    cli._cmd_load(session, "/load 2", listed)
    assert [m.content for m in session.history] == ["homonyme"]

    cli._cmd_load(session, "/load intro", listed)
    assert [m.content for m in session.history] == ["neuf"]

    cli._cmd_load(session, "/load 9", listed)
    assert "hors liste (2 disponibles)" in capsys.readouterr().err
    cli._cmd_load(session, "/load absent", listed)
    assert "introuvable" in capsys.readouterr().err


def test_cmd_load_index_without_listing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Indice sans liste mémorisée → erreur explicite, session inchangée."""
    monkeypatch.setattr(
        sessions_module, "DEFAULT_CHATS_DIR", Path("/nonexistent-polystrata")
    )
    session = ChatSession(url="http://x/v1/chat/completions")
    cli._cmd_load(session, "/load 1", [])
    assert "liste vide" in capsys.readouterr().err
    assert session.history == []


def test_ask_respects_verbose(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """_ask affiche l'encadré (verbose=True) ou la ligne discrète (False)."""
    session = ChatSession(url="http://x/v1/chat/completions")
    session.last_stats = PhaseStats(
        prompt_tokens=1, completion_tokens=2, decode_s=0.5, total_s=1.0
    )
    monkeypatch.setattr(cli, "send_events", lambda s, q, images=None: iter([]))
    cli._ask(session, "q", stream=True, verbose=True)
    assert "metrics" in capsys.readouterr().out
    cli._ask(session, "q", stream=True, verbose=False)
    out = capsys.readouterr().out
    assert "metrics" not in out
    assert "tok/s" in out


def test_fmt_duration() -> None:
    """Durées humanisées : mm:ss.dd, h:mm:ss.dd au-delà d'une heure."""
    assert _fmt_duration(7.64) == "0:07.64"
    assert _fmt_duration(457.59) == "7:37.59"
    assert _fmt_duration(3671.2) == "1:01:11.20"
    assert _fmt_duration(None) == "n/a"


def test_format_stats_line_discrete() -> None:
    """Ligne discrète une ligne : phases PhaseStats, in/out, vitesse."""
    phases = PhaseStats(
        prompt_tokens=29,
        completion_tokens=71,
        prefill_s=0.27,
        thinking_s=0.61,
        ttft_s=0.88,
        generation_span_s=0.001,
        decode_s=7.0,
        total_s=7.64,
    )
    assert (
        format_stats_line(phases)
        == "0:07.64 · prefill 0:00.27 · thinking 0:00.61 · in 29 / out 71 tok · 10.1 tok/s"
    )
    no_thinking = PhaseStats(prompt_tokens=10, completion_tokens=5, total_s=2.0)
    assert "thinking —" in format_stats_line(no_thinking)
    # un chunk seul : fenêtre non mesurable → débit n/a (TICKET-17)
    assert format_stats_line(no_thinking).endswith("n/a")
    plain = ChatStats(prompt_tokens=10, completion_tokens=5, total_s=2.0)
    assert format_stats_line(plain) == "0:02.00 · in 10 / out 5 tok · n/a"
    assert format_stats_line(None) == "aucune métrique disponible"


def test_format_settings_defaults_and_values() -> None:
    """Réglages par défaut rendus lisiblement ; valeurs appliquées affichées."""
    session = ChatSession(url="http://127.0.0.1:8080/v1/chat/completions")
    text = format_settings(session)
    assert "temperature     : défaut serveur" in text
    assert "thinking        : défaut serveur" in text
    assert "max_tokens      : illimité" in text
    session.temperature = 0.5
    session.thinking = "low"
    session.max_tokens = 1024
    text = format_settings(session)
    assert "temperature     : 0.5" in text
    assert "thinking        : low" in text
    assert "max_tokens      : 1024" in text


def test_format_stats_phase_lines() -> None:
    """PhaseStats ajoute prefill/thinking ; ChatStats simple sans phases."""
    phases = PhaseStats(
        prompt_tokens=10,
        completion_tokens=5,
        prefill_s=0.5,
        thinking_s=2.0,
        ttft_s=2.5,
        generation_span_s=1.0,
        total_s=3.5,
    )
    text = format_stats(phases)
    assert "prefill phase     : 0.500 s" in text
    assert "thinking          : 2.000 s" in text
    assert "TTFT (1er content): 2.500 s" in text
    plain = ChatStats(prompt_tokens=10, completion_tokens=5, ttft_s=2.5)
    plain_text = format_stats(plain)
    assert "thinking" not in plain_text
    assert "TTFT (prefill)" in plain_text


def test_format_settings_server_default_parentheses() -> None:
    """Valeur session ``None`` : parenthèse selon les défauts partagés serveur."""
    session = ChatSession(url="http://127.0.0.1:8080/v1/chat/completions")
    assert "temperature     : défaut serveur (0.7)" in format_settings(
        session, {"temperature": 0.7}
    )
    assert "thinking        : défaut serveur (high)" in format_settings(
        session, {"reasoning_effort": "high"}
    )
    assert "(aucun défaut partagé configuré)" in format_settings(session, {})
    assert "(défauts non exposés)" in format_settings(session, None)
    # une valeur session fixée prime sur la parenthèse (ligne par ligne)
    session.temperature = 0.5
    lines = format_settings(session, {"temperature": 0.7}).splitlines()
    assert lines[0] == "temperature     : 0.5"
    assert "défaut serveur" in lines[1]  # thinking reste None → parenthèse maintenue


def test_format_stats_contains_measures() -> None:
    stats = ChatStats(
        prompt_tokens=10,
        completion_tokens=5,
        ttft_s=0.5,
        generation_span_s=1.0,
        total_s=1.5,
    )
    out = format_stats(stats)
    assert "prompt tokens     : 10" in out
    assert "completion tokens : 5" in out
    assert "0.500 s" in out
    assert "20.0 tok/s" in out  # prefill : 10 tokens / 0,5 s
    assert "5.0 tok/s" in out  # décode (repli génération) : 5 tokens / 1,0 s
    assert "débit global      : 3.3 tok/s" in out  # 5 tokens / 1,5 s bout-en-bout


def test_format_stats_nan_rates_show_na() -> None:
    stats = ChatStats(prompt_tokens=None, completion_tokens=None)
    out = format_stats(stats)
    assert "n/a" in out


def test_message_fs_indispo_plateforme_non_supportee(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T04 : message dédié hors Linux (WSL2), distinct de config invalide."""
    monkeypatch.setattr(cli.filesystem, "sandbox_supported", lambda: False)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    message = cli._message_fs_indispo()
    assert "sandbox non supportée sur cette plateforme (Windows)" in message
    assert "WSL2" in message
    assert "non configurée ou invalide" not in message


def test_message_fs_indispo_linux_sans_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sous Linux, le message existant « non configurée ou invalide » reste."""
    monkeypatch.setattr(cli.filesystem, "sandbox_supported", lambda: True)
    message = cli._message_fs_indispo()
    assert "sandbox non configurée ou invalide" in message
    assert "WSL2" not in message


def test_intro_panel_structure() -> None:
    """PRD-004 : panneau d'intro — titre version, subtitle /help, cadre cyan, art."""
    from io import StringIO

    from rich.console import Console

    from ai_studio import __version__

    panel = cli._intro_panel()
    assert panel.border_style == "cyan"
    buf = StringIO()
    Console(file=buf, width=80).print(panel)
    out = buf.getvalue()
    assert f"Chatbot - v{__version__}" in out
    assert "/help" in out
    assert "/____/" in out  # descendeur du y (art slant), aligné sous le y


# --- PRD-008 / TICKET-05 : boucle tools bornée + rendu REPL ------------------


def _sse_line(payload: dict[str, Any]) -> bytes:
    """Construit une ligne SSE ``data:`` à partir d'un payload JSON."""
    return ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8")


class _FakeSse:
    """Réponse SSE factuelle : lignes de bytes itérables + contexte manager."""

    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def __iter__(self) -> object:
        return iter(self._lines)


def _tool_calls_turn(calls: list[dict[str, Any]]) -> list[bytes]:
    """Tour SSE : appels d'outils structurés + ``finish_reason: tool_calls``."""
    return [
        _sse_line(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": index,
                                    "id": call["id"],
                                    "type": "function",
                                    "function": call["function"],
                                }
                                for index, call in enumerate(calls)
                            ]
                        }
                    }
                ]
            }
        ),
        _sse_line({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}),
        b"data: [DONE]\n\n",
    ]


def _content_turn(text: str) -> list[bytes]:
    """Tour SSE : contenu textuel + ``finish_reason: stop``."""
    return [
        _sse_line({"choices": [{"delta": {"content": text}}]}),
        _sse_line({"choices": [{"delta": {}, "finish_reason": "stop"}]}),
        b"data: [DONE]\n\n",
    ]


def _patch_sse_sequence(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[list[bytes]],
    requests: list[dict[str, Any]],
) -> None:
    """Simule une séquence de réponses SSE en capturant les payloads envoyés."""

    def fake_urlopen(request: Any, timeout: float = 0.0) -> _FakeSse:
        assert isinstance(request.data, bytes)
        requests.append(json.loads(request.data.decode("utf-8")))
        index = min(len(requests) - 1, len(responses) - 1)
        return _FakeSse(responses[index])

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)


def test_ask_boucle_tools_cycle_complet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cycle complet (verbose on) : appel → exécution gardée → résultat → réponse.

    Le rendu des appels est couplé à ``verbose`` (PRD-009) : on vérifie ici le
    gabarit ``⚙``/``→`` en mode verbose activé.
    """
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "call_1",
                        "function": {
                            "name": "heure_locale",
                            "arguments": '{"fuseau": "Europe/Paris"}',
                        },
                    }
                ]
            ),
            _content_turn("Il est midi à Paris."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "Quelle heure est-il à Paris ?", stream=False, verbose=True)
    out = capsys.readouterr().out
    assert "⚙ heure_locale(" in out
    assert "→" in out
    assert "Il est midi à Paris." in out
    assert [message.role for message in session.history] == [
        "user",
        "assistant",
        "tool",
        "assistant",
    ]
    tool_message = session.history[2]
    assert tool_message.tool_call_id == "call_1"
    assert tool_message.content.startswith("20")  # horodatage ISO (valeur libre)
    assert session.last_finish_reason == "stop"
    # Requête de continuation : messages tools + même tableau `tools` (préfixe).
    assert len(requests) == 2
    assert requests[1]["tools"] == requests[0]["tools"]
    assert requests[1]["tool_choice"] == "auto"
    assert requests[1]["messages"][-1]["role"] == "tool"


def test_ask_plafond_iterations(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Le plafond (8) stoppe la boucle : erreur dédiée, jamais de boucle infinie."""
    requests: list[dict[str, Any]] = []
    lines = _tool_calls_turn(
        [
            {
                "id": "c1",
                "function": {"name": "calcul", "arguments": '{"expression": "1+1"}'},
            }
        ]
    )
    _patch_sse_sequence(monkeypatch, [lines], requests)  # tool_calls à l'infini
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "boucle", stream=False, verbose=False)
    err = capsys.readouterr().err
    assert "plafond d'itérations tools atteint" in err
    assert len(requests) == 9  # tour initial + 8 continuations
    assert sum(1 for message in session.history if message.role == "tool") == 8
    assert session.last_finish_reason == "tool_calls"


def test_ask_appels_multiples_un_tour(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Deux appels dans un tour : exécutés et rendus dans l'ordre."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "2+2"}',
                        },
                    },
                    {
                        "id": "c2",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "3*3"}',
                        },
                    },
                ]
            ),
            _content_turn("4 et 9."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "calcule", stream=False, verbose=False)
    tools = [message for message in session.history if message.role == "tool"]
    assert [message.tool_call_id for message in tools] == ["c1", "c2"]
    assert [message.content for message in tools] == ["4", "9"]


def test_ask_outil_inconnu_traduit_en_erreur(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un appel vers un tool inconnu ne casse pas : erreur renvoyée au modèle."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [{"id": "c1", "function": {"name": "blat", "arguments": "{}"}}]
            ),
            _content_turn("Fait."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "blat ?", stream=False, verbose=False)
    tool_message = next(
        message for message in session.history if message.role == "tool"
    )
    assert "outil inconnu" in tool_message.content
    assert session.history[-1].content == "Fait."


def _chat_settings(tmp_path: Path, body: str = "") -> Path:
    """Écrit un ``settings.toml`` minimal valide pour le chatbot (T01)."""
    path = tmp_path / "settings.toml"
    content = (
        '[providers]\ndefault = "polystrata"\n\n'
        "[providers.polystrata]\nkind = 'polystrata'\n"
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'lifecycle = "managed"\n'
        'default_model = "qwen4-35b-a3b-ud-iq4_xs"\n'
    )
    path.write_text(content + body, encoding="utf-8")
    return path


def _model_desc(model_id: str, *, loaded: bool = False) -> Any:
    """Descripteur de modèle minimal pour les tests d'inventaire/listing."""
    from ai_studio.core.providers import (
        CapabilitiesSpec,
        ModelDescriptor,
        ThinkingSpec,
    )

    return ModelDescriptor(
        id=model_id,
        name=model_id,
        capabilities=CapabilitiesSpec(),
        thinking=ThinkingSpec(supported=False),
        local=True,
        loaded=loaded,
    )


def _chat_args(**overrides: Any) -> argparse.Namespace:
    """Namespace ``chat`` par défaut pour ``cli._cmd_chat``."""
    base: dict[str, Any] = {
        "provider": None,
        "model": None,
        "thinking": None,
        "system": None,
        "max_history": 20,
        "temperature": None,
        "max_tokens": None,
        "no_stream": False,
        "question": "heure ?",
        "verbose": False,
    }
    base.update(overrides)
    return argparse.Namespace(**base)


def test_parser_chat_provider_model_thinking_sans_legacy() -> None:
    """PRD-031/T01 : ``--provider``/``--model``/``--thinking``, aucun flag legacy."""
    parser = cli.build_parser()
    args = parser.parse_args(
        ["chat", "--provider", "ollama", "--model", "m", "--thinking", "low", "q"]
    )
    assert args.provider == "ollama"
    assert args.model == "m"
    assert args.thinking == "low"
    for option in ("--url", "--token", "--reasoning-effort"):
        with pytest.raises(SystemExit):
            parser.parse_args(["chat", option])
    models = parser.parse_args(["models", "--provider", "ollama"])
    assert models.provider == "ollama"


def test_cmd_chat_migration_server_legacy_refusee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T01 : ``[server]`` seul → erreur explicite avec extrait de migration."""
    path = tmp_path / "settings.toml"
    path.write_text('[server]\ndirectory = "/srv"\n', encoding="utf-8")
    from ai_studio.core.providers import load_providers_config

    monkeypatch.setattr(
        cli,
        "load_providers_config",
        lambda **kw: load_providers_config(path, env={}, **kw),
    )
    code = cli._cmd_chat(_chat_args())
    assert code == 1


def test_cmd_chat_resout_provider_modele_et_construit_la_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T01/T02 : fabrique + options CLI, session portée par build_session."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    path = _chat_settings(
        tmp_path,
        '\n[providers.ollama]\nkind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        "[providers.ollama.capabilities.thinking]\n"
        'supported = true\nvalues = ["off", "on"]\ndefault = "on"\n'
        'request_param = "think"\nresponse_field = "reasoning"\n',
    )
    catalog = load_providers_config(path, env={})
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    seen: dict[str, Any] = {}

    def fake_ask(session: ChatSession, question: str, **kwargs: Any) -> None:
        seen["session"] = session

    monkeypatch.setattr(cli, "_ask", fake_ask)
    code = cli._cmd_chat(
        _chat_args(provider="ollama", model="gemma4:12b", thinking="on")
    )
    assert code == 0
    session: ChatSession = seen["session"]
    spec = catalog.get("ollama")
    assert session.url == spec.chat_url
    assert session.model == "gemma4:12b"
    assert session.thinking == "on"

    # Sans option : défaut [providers].default / default_model du provider.
    code = cli._cmd_chat(_chat_args())
    assert code == 0
    session = seen["session"]
    assert session.model == "qwen4-35b-a3b-ud-iq4_xs"


def test_cmd_chat_provider_inconnu_erreur(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T01 : provider inconnu → erreur explicite, code 1."""
    path = _chat_settings(tmp_path)
    from ai_studio.core.providers import load_providers_config

    monkeypatch.setattr(
        cli,
        "load_providers_config",
        lambda **kw: load_providers_config(path, env={}, **kw),
    )
    assert cli._cmd_chat(_chat_args(provider="nope")) == 1


def test_cmd_chat_enregistre_tools_demo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """La session créée par ``chat`` porte le payload des tools de démo."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    path = _chat_settings(tmp_path)
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    seen: dict[str, Any] = {}

    def fake_ask(session: ChatSession, question: str, **kwargs: Any) -> None:
        seen["session"] = session

    monkeypatch.setattr(cli, "_ask", fake_ask)
    assert cli._cmd_chat(_chat_args(model="m1")) == 0
    session: ChatSession = seen["session"]
    # Oracle sensible à l'état de la clé Tavily (PRD-011 §2.3) : les tools de
    # démo sont toujours présents ; les tools web le sont si TAVILY_API_KEY
    # est configurée (enregistrement conditionnel au démarrage).
    from ai_studio.core import tavily

    attendus = {"heure_locale", "calcul"}
    if tavily.load_api_key():
        attendus |= {"web_search", "web_fetch"}
    # Oracle sensible à l'état de la sandbox (PRD-013 §3.5) : les 6 tools
    # filesystem le sont si [sandbox] root est valide (enregistrement
    # conditionnel au démarrage, fail-closed — décision `cli._fs_actifs`).
    if cli._fs_actifs:
        attendus |= {
            "read_file",
            "write_file",
            "edit_file",
            "list_directory",
            "search_files",
            "find_files",
        }
    assert {tool["function"]["name"] for tool in session.tools} == attendus


def test_ask_transport_provider_transmet_images(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T02 : ``_ask`` utilise le transport fourni (images comprises)."""
    monkeypatch.setattr(cli._console, "width", 200)
    img = tmp_path / "shot.png"
    img.write_bytes(b"png")
    session = ChatSession(url="http://x/v1/chat/completions")
    calls: list[tuple[str | None, object]] = []

    def transport(s: ChatSession, text: str | None, images: object = None) -> Any:
        calls.append((text, images))
        yield chat_module.StreamEvent("content", "ok")

    monkeypatch.setattr(
        cli,
        "send_events",
        lambda *a, **k: pytest.fail("send_events ne doit pas servir"),
    )
    cli._ask(session, f"décris {img}", stream=False, transport=transport)
    assert calls == [(f"décris {img}", [chat_module.ImageRef(path=img, format="png")])]


def test_cmd_chat_transport_et_header_provider_modele(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T02 : header provider/modèle (et modèle chargé), transport runtime."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)  # pas de wrapping lié à COLUMNS
    path = _chat_settings(tmp_path)
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    monkeypatch.setattr(
        ProviderFactory, "resolve_effective_models", lambda self, a: None
    )
    monkeypatch.setattr(
        ProviderFactory, "effective_model", lambda self, p, m: "qwen4-loaded"
    )
    seen: dict[str, Any] = {}

    def fake_ask(session: ChatSession, question: str, **kwargs: Any) -> None:
        seen.update(kwargs)

    monkeypatch.setattr(cli, "_ask", fake_ask)
    assert cli._cmd_chat(_chat_args(model="alias")) == 0
    out = capsys.readouterr().out
    assert "provider : polystrata" in out
    assert "modèle : alias" in out
    assert "chargé : qwen4-loaded" in out
    assert callable(seen["transport"])


def test_cmd_chat_affiche_degradations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T02 : capacité optionnelle omise → message de dégradation explicite."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    path = _chat_settings(
        tmp_path,
        '\n[providers.polystrata.models."m"]\ncapabilities = { temperature = false }\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    monkeypatch.setattr(cli, "_ask", lambda *a, **k: None)
    assert cli._cmd_chat(_chat_args(model="m", temperature=0.5)) == 0
    out = capsys.readouterr().out
    assert "dégradation" in out
    assert "temperature" in out
    assert "polystrata/m" in out


def test_repl_affiche_provider_modele_sous_header(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """PRD-031/T02 : ligne provider/modèle sous le panneau d'intro du REPL."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions")

    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def prompt(self, invite: Any) -> str:
            raise EOFError

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert (
        cli._repl(
            session,
            stream=False,
            provider_id="ollama",
            model_id="gemma4:12b",
            effective_model="gemma4:12b",
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "provider : ollama" in out
    assert "modèle : gemma4:12b" in out
    assert "chargé :" not in out


def test_cmd_chat_cycle_vie_managed_lance_puis_arrete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T03 : serveur ``managed`` possédé → ensure puis stop en fin de process."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        'directory = "/srv/poly"\ncommand = ["run-server"]\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    vus: dict[str, Any] = {"stopped": 0}

    class _Lifecycle:
        def __init__(self, chat_url: str, settings: Any) -> None:
            vus["args"] = (chat_url, settings)
            self.owns_server = True

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            if self.owns_server:
                vus["stopped"] += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _Lifecycle)
    monkeypatch.setattr(cli, "_ask", lambda *a, **k: None)
    assert cli._cmd_chat(_chat_args()) == 0
    assert vus["stopped"] == 1
    assert vus["args"][1].directory == "/srv/poly"
    assert vus["args"][1].command == ["run-server"]


def test_cmd_chat_serveur_preexistant_non_arrete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T03 : un serveur préexistant (non possédé) n'est jamais arrêté."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        'directory = "/srv/poly"\ncommand = ["run-server"]\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    vus = {"stopped": 0}

    class _Lifecycle:
        def __init__(self, chat_url: str, settings: Any) -> None:
            self.owns_server = False  # déjà lancé avant le chatbot

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            if self.owns_server:
                vus["stopped"] += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _Lifecycle)
    monkeypatch.setattr(cli, "_ask", lambda *a, **k: None)
    assert cli._cmd_chat(_chat_args()) == 0
    assert vus["stopped"] == 0


def test_cmd_chat_external_ne_lance_pas_de_serveur(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T03 : provider ``external`` → sonde seule, aucun lancement/arrêt."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        '\n[providers.ollama]\nkind = "ollama-native"\nbase_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\nprobe_url = "http://127.0.0.1:11434/api/tags"\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: pytest.fail("external ne doit jamais lancer de serveur"),
    )
    sondes: list[str] = []
    monkeypatch.setattr(
        providers_mod,
        "_probe_ok",
        lambda url, timeout=2.0: sondes.append(url) or True,
    )
    monkeypatch.setattr(cli, "_ask", lambda *a, **k: None)
    assert cli._cmd_chat(_chat_args(provider="ollama", model="gemma4:12b")) == 0
    assert sondes == ["http://127.0.0.1:11434/api/tags"]


def test_cmd_chat_indisponible_erreur_et_stop(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T03 : provider indisponible → message explicite, code 1, stop sûr."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        'directory = "/srv/poly"\ncommand = ["run-server"]\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(
        providers_mod,
        "ServerLifecycle",
        lambda *a, **k: type(
            "_L",
            (),
            {"ensure": staticmethod(lambda: False), "stop": lambda self: None},
        )(),
    )
    asked: list[str] = []
    monkeypatch.setattr(cli, "_ask", lambda *a, **k: asked.append("x"))
    assert cli._cmd_chat(_chat_args()) == 1
    assert asked == []


def test_cmd_chat_arrete_le_serveur_meme_si_ask_echoue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PRD-031/T03 : ``finally`` garantit l'arrêt du serveur possédé (erreur ou REPL)."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        'directory = "/srv/poly"\ncommand = ["run-server"]\n',
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    vus = {"stopped": 0}

    class _Lifecycle:
        def __init__(self, chat_url: str, settings: Any) -> None:
            self.owns_server = True

        def ensure(self) -> bool:
            return True

        def stop(self) -> None:
            if self.owns_server:
                vus["stopped"] += 1

    monkeypatch.setattr(providers_mod, "ServerLifecycle", _Lifecycle)

    def _boom(*a: Any, **k: Any) -> None:
        raise ChatError("panne")

    monkeypatch.setattr(cli, "_ask", _boom)
    with pytest.raises(ChatError):
        cli._cmd_chat(_chat_args())
    assert vus["stopped"] == 1

    # REPL fermé par /quit : arrêt également.
    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def prompt(self, invite: Any) -> str:
            return "/quit"

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert cli._cmd_chat(_chat_args(question=None)) == 0
    assert vus["stopped"] == 2


def test_factory_list_models_upstream_et_http(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD-031/T04 : inventaire générique — amont (directory), Ollama, OpenAI."""
    from ai_studio.core import providers as providers_mod
    from ai_studio.core.providers import (
        ProviderFactory,
        ProviderUnavailableError,
        load_providers_config,
    )

    path = _chat_settings(
        tmp_path,
        'directory = "/srv/poly"\n\n'
        "[providers.ollama]\nkind = 'ollama-native'\n"
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n'
        'probe_url = "http://127.0.0.1:11434/api/tags"\n',
    )
    catalog = load_providers_config(path, env={})
    monkeypatch.setattr(
        providers_mod,
        "list_upstream_models",
        lambda directory: [
            {"name": "qwen4-35b-a3b-ud-iq4_xs", "component_status": "present"},
            {"name": "absent", "component_status": "missing"},
        ],
    )
    fetched: list[str] = []

    def fetch_json(url: str, **kwargs: object) -> dict[str, object] | None:
        fetched.append(url)
        return {
            "models": [
                {"name": "m1", "capabilities": ["completion", "tools"]},
                {"name": "m2", "capabilities": ["completion", "tools"]},
            ]
        }

    factory = ProviderFactory(catalog, default_model="m", env={}, fetch_json=fetch_json)
    assert [d.id for d in factory.list_models("polystrata")] == [
        "qwen4-35b-a3b-ud-iq4_xs"
    ]
    assert [d.id for d in factory.list_models("ollama")] == ["m1", "m2"]
    assert fetched == ["http://127.0.0.1:11434/api/tags"]

    indispo = ProviderFactory(
        catalog,
        default_model="m",
        env={},
        fetch_json=lambda url, **kwargs: None,
    )
    with pytest.raises(ProviderUnavailableError):
        indispo.list_models("ollama")


def test_cmd_models_lists_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T04 : ``polystrata models --provider`` liste l'inventaire du provider."""
    from ai_studio.core.providers import load_providers_config

    path = _chat_settings(
        tmp_path,
        '\n[providers.ollama]\nkind = "ollama-native"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'lifecycle = "external"\n',
    )
    from ai_studio.core import providers as providers_mod

    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(
        providers_mod,
        "request_json",
        lambda url, **kwargs: {
            "models": [
                {"name": "gemma4:12b", "capabilities": ["completion", "tools"]},
                {"name": "qwen4:iq4_xs", "capabilities": ["completion", "tools"]},
            ]
        },
    )
    assert cli._cmd_models(argparse.Namespace(provider="ollama")) == 0
    out = capsys.readouterr().out
    assert "provider : ollama" in out
    assert "gemma4:12b" in out and "qwen4:iq4_xs" in out
    assert cli._cmd_models(argparse.Namespace(provider="nope")) == 1


def test_cmd_model_lecture_seule_sans_bascule(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """PRD-031/T04 : ``/model`` liste le provider courant en lecture seule (v1)."""
    monkeypatch.setattr(cli._console, "width", 200)
    session = ChatSession(url="http://x/v1/chat/completions", model="gemma4:12b")
    cli._cmd_model(
        session,
        "/model",
        list_models_fn=lambda: [
            _model_desc("gemma4:12b"),
            _model_desc("qwen4:iq4_xs"),
        ],
        provider_id="ollama",
        model_id="gemma4:12b",
    )
    out = capsys.readouterr().out
    assert "provider : ollama" in out
    assert "✓ gemma4:12b" in out and "qwen4:iq4_xs" in out
    assert session.model == "gemma4:12b"
    # Cible fournie : message explicite (pas de bascule à chaud en v1), liste rendue.
    cli._cmd_model(
        session,
        "/model qwen4:iq4_xs",
        list_models_fn=lambda: [_model_desc("gemma4:12b")],
        provider_id="ollama",
        model_id="gemma4:12b",
    )
    out = capsys.readouterr().out
    assert "Bascule à chaud non disponible en v1" in out
    assert "gemma4:12b" in out
    assert session.model == "gemma4:12b"


def test_cmd_set_thinking_canonique_et_refus(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """PRD-031/T04 : ``/set thinking`` valeurs canoniques via descripteur, refus explicite."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    path = _chat_settings(tmp_path)
    catalog = load_providers_config(path, env={})
    factory = ProviderFactory(
        catalog,
        default_model="qwen4-35b-a3b-ud-iq4_xs",
        env={},
        probe_thinking_enabled=False,
    )
    session = factory.build_session(
        "chatbot", provider="polystrata", model="qwen4-35b-a3b-ud-iq4_xs"
    )
    cli._cmd_set(
        session,
        "/set thinking low",
        factory=factory,
        provider_id="polystrata",
        model_id="qwen4-35b-a3b-ud-iq4_xs",
    )
    out = capsys.readouterr().out
    assert "thinking = low" in out
    assert session.reasoning_effort == "low"
    assert session.thinking == "low"
    # Valeur non supportée : refus explicite, session inchangée.
    cli._cmd_set(
        session,
        "/set thinking bogus",
        factory=factory,
        provider_id="polystrata",
        model_id="qwen4-35b-a3b-ud-iq4_xs",
    )
    capture = capsys.readouterr()
    assert "Erreur" in capture.err and "valeurs possibles" in capture.err
    assert session.thinking == "low"


def test_cmd_set_defauts_reserves_polystrata(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-033/T04 : défauts partagés via le hook d'adaptateur (plus de branche id)."""
    from ai_studio.core import providers_adapters as adapters_mod
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    session = ChatSession(url="http://x/v1/chat/completions")
    path = _chat_settings(
        tmp_path,
        '\n[providers.ollama]\nkind = "ollama-native"\n',
    )
    catalog = load_providers_config(path, env={})
    factory = ProviderFactory(catalog, default_model="", require_api_keys=False)
    appels: list[str] = []
    monkeypatch.setattr(
        adapters_mod.PolystrataAdapter,
        "shared_defaults",
        lambda self, sess: appels.append(sess.url) or {"temperature": 0.7},
    )
    cli._cmd_set(session, "/set", factory=factory, provider_id="ollama")
    out = capsys.readouterr().out
    assert appels == []
    assert "défaut serveur" in out
    cli._cmd_set(session, "/set", factory=factory, provider_id="polystrata")
    out = capsys.readouterr().out
    assert appels == ["http://x/v1/chat/completions"]
    assert "défaut serveur (0.7)" in out


def test_repl_model_et_set_cables_sur_la_fabrique(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T04 : ``/model`` et ``/set thinking`` du REPL utilisent la fabrique."""
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = _chat_settings(tmp_path)
    catalog = load_providers_config(path, env={})
    factory = ProviderFactory(
        catalog,
        default_model="qwen4-35b-a3b-ud-iq4_xs",
        env={},
        probe_thinking_enabled=False,
    )
    monkeypatch.setattr(
        ProviderFactory,
        "list_models",
        lambda self, provider_id: [_model_desc("m1"), _model_desc("m2")],
    )
    session = factory.build_session(
        "chatbot", provider="polystrata", model="qwen4-35b-a3b-ud-iq4_xs"
    )
    commands = iter(["/model", "/set thinking low", "/help", "/quit"])

    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def prompt(self, invite: Any) -> str:
            return next(commands)

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert (
        cli._repl(
            session,
            stream=False,
            provider_id="polystrata",
            model_id="qwen4-35b-a3b-ud-iq4_xs",
            factory=factory,
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "provider : polystrata" in out
    assert "m1" in out and "m2" in out
    assert "thinking = low" in out
    assert "lecture seule" in out
    assert session.thinking == "low"


def _e2e_settings(tmp_path: Path) -> Path:
    """Settings d'un provider ``remote`` mocké pour les tests d'intégration T05."""
    path = tmp_path / "settings.toml"
    path.write_text(
        '[providers]\ndefault = "mock"\n\n'
        '[providers.mock]\nkind = "openai-chat"\nbase_url = "http://mock.local/v1"\n'
        'lifecycle = "remote"\napi_key_env = "MOCK_KEY"\n'
        'default_model = "mock-model"\n',
        encoding="utf-8",
    )
    return path


def _fake_transport(
    session: ChatSession, user_text: str | None, images: Any = None
) -> Any:
    """Transport factice : complète la session comme send_events et yield la réponse."""
    if user_text is not None:
        session.history.append(ChatMessage("user", user_text))
    session.history.append(ChatMessage("assistant", f"réponse à {user_text or '...'}"))
    session.last_finish_reason = "stop"
    session.last_tool_calls = []
    session.last_stats = PhaseStats(prompt_tokens=3, completion_tokens=2, total_s=0.1)
    yield chat_module.StreamEvent("content", f"réponse à {user_text or '...'}")


def test_e2e_chat_one_shot_provider_remote(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T05 : e2e one-shot — config ``[providers]``, header, transport, clé."""
    from ai_studio.core.providers import load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = _e2e_settings(tmp_path)
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setenv("MOCK_KEY", "sk-mock")
    monkeypatch.setattr(
        adapters_mod.OpenAIChatAdapter, "probe_thinking", lambda *a, **k: None
    )
    monkeypatch.setattr(adapters_mod, "send_events", _fake_transport)
    assert cli.main(["chat", "bonjour"]) == 0
    out = capsys.readouterr().out
    assert "provider : mock" in out
    assert "modèle : mock-model" in out
    assert "réponse à bonjour" in out

    # Clé absente → erreur explicite, code 1, aucun secret affiché.
    monkeypatch.delenv("MOCK_KEY", raising=False)
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    code = cli.main(["chat", "bonjour"])
    captured = capsys.readouterr()
    assert code == 1
    assert "MOCK_KEY" in captured.err


def test_e2e_chat_repl_thinking_save_load(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-031/T05 : e2e REPL — question, /set thinking, /save, /reset, /load."""
    from ai_studio.core.providers import load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = _chat_settings(tmp_path)
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    from ai_studio.core import providers_adapters as adapters_mod

    monkeypatch.setattr(
        adapters_mod.PolystrataAdapter, "probe_thinking", lambda *a, **k: None
    )
    monkeypatch.setattr(adapters_mod, "send_events", _fake_transport)
    from ai_studio.core.providers import ProviderFactory

    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    monkeypatch.setattr(sessions_module, "DEFAULT_CHATS_DIR", tmp_path / "chats")
    commands = iter(
        ["bonjour", "/set thinking low", "/save memo", "/reset", "/load memo", "/quit"]
    )

    class FausseSessionPT:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def prompt(self, invite: Any) -> str:
            return next(commands)

    monkeypatch.setattr(cli, "PromptSession", FausseSessionPT)
    assert cli.main(["chat"]) == 0
    out = capsys.readouterr().out
    assert "provider : polystrata" in out
    assert "thinking = low" in out
    assert "réponse à bonjour" in out
    saved = (tmp_path / "chats" / "memo.json").read_text(encoding="utf-8")
    assert '"thinking": "low"' in saved
    assert "Conversation « memo » restaurée" in out


def test_e2e_chat_provider_anthropic_sans_modification_appelant(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-032/T05 : un provider ``anthropic-messages`` fonctionne via la fabrique."""
    from ai_studio.core.providers import load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = tmp_path / "settings.toml"
    path.write_text(
        '[providers]\ndefault = "claude"\n\n'
        "[providers.claude]\n"
        'kind = "anthropic-messages"\n'
        'base_url = "https://api.anthropic.com/v1"\n'
        'lifecycle = "remote"\n'
        'api_key_env = "ANTHROPIC_API_KEY"\n'
        'default_model = "claude-sonnet"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    lines = [
        b"event: message_start\n",
        b'data: {"type":"message_start","message":{"usage":{"input_tokens":3}}}\n',
        b"\n",
        b"event: content_block_start\n",
        (
            b'data: {"type":"content_block_start","index":0,'
            b'"content_block":{"type":"text","text":""}}\n'
        ),
        b"\n",
        b"event: content_block_delta\n",
        (
            b'data: {"type":"content_block_delta","index":0,'
            b'"delta":{"type":"text_delta","text":"Bonjour Claude"}}\n'
        ),
        b"\n",
        b"event: message_delta\n",
        (
            b'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},'
            b'"usage":{"output_tokens":2}}\n'
        ),
        b"\n",
        b"event: message_stop\n",
        b'data: {"type":"message_stop"}\n',
        b"\n",
    ]
    captured: list[Any] = []

    class _Resp:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def __iter__(self) -> Any:
            return iter(lines)

    def fake_urlopen(request: Any, timeout: float = 0.0) -> _Resp:
        captured.append(request)
        return _Resp()

    monkeypatch.setattr(
        "ai_studio.core.providers_adapters.urllib.request.urlopen", fake_urlopen
    )
    assert cli.main(["chat", "--provider", "claude", "bonjour"]) == 0
    out = capsys.readouterr().out
    assert "provider : claude" in out
    assert "modèle : claude-sonnet" in out
    assert "Bonjour Claude" in out
    assert captured and captured[0].full_url == "https://api.anthropic.com/v1/messages"


def test_cmd_providers_affiche_config_resolue_et_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-033/T04 : ``polystrata providers`` affiche valeurs et sources."""
    from ai_studio.core.providers import explain_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = _chat_settings(
        tmp_path,
        '\n[providers.ollama]\nkind = "ollama-native"\ndefault_model = "gemma4:e4b"\n',
    )
    monkeypatch.setattr(
        cli,
        "explain_providers_config",
        lambda: explain_providers_config(path, env={}),
    )
    assert cli.main(["providers"]) == 0
    out = capsys.readouterr().out
    assert "provider : polystrata  (défaut)" in out
    assert "provider : ollama" in out
    assert "kind" in out and "polystrata" in out and "[settings.toml]" in out
    # ollama : base_url/lifecycle dérivés du kind, modèle déclaré par l'utilisateur.
    ollama_block = out.split("provider : ollama", 1)[1]
    assert "base_url" in ollama_block and "[défaut kind]" in ollama_block
    assert "lifecycle" in ollama_block and "external" in ollama_block
    assert "probe_url" in ollama_block and "[dérivé kind]" in ollama_block
    assert "gemma4:e4b" in ollama_block


def test_e2e_chat_config_minimale_polystrata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PRD-033/T05 : config minimale (kind + directory + default_model) suffit."""
    from ai_studio.core import providers_adapters as adapters_mod
    from ai_studio.core.providers import ProviderFactory, load_providers_config

    monkeypatch.setattr(cli._console, "width", 200)
    path = tmp_path / "settings.toml"
    path.write_text(
        '[providers.polystrata]\nkind = "polystrata"\n'
        'directory = "/srv/poly"\ndefault_model = "m-local"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        cli, "load_providers_config", lambda **kw: load_providers_config(path, env={})
    )
    monkeypatch.setattr(ProviderFactory, "ensure_ready", lambda self, *a, **k: None)
    monkeypatch.setattr(
        adapters_mod.PolystrataAdapter, "probe_thinking", lambda *a, **k: None
    )
    monkeypatch.setattr(adapters_mod, "send_events", _fake_transport)
    assert cli.main(["chat", "bonjour"]) == 0
    out = capsys.readouterr().out
    assert "provider : polystrata" in out
    assert "modèle : m-local" in out
    assert "réponse à bonjour" in out


def test_format_stats_tools_line() -> None:
    """Le compteur tools n'apparaît que si > 0, après thinking (PRD-009)."""
    phases = PhaseStats(
        prompt_tokens=10,
        completion_tokens=5,
        prefill_s=0.5,
        thinking_s=2.0,
        ttft_s=2.5,
        generation_span_s=1.0,
        total_s=3.5,
    )
    assert "tools" not in format_stats(phases)  # défaut 0 : aucune ligne
    text = format_stats(phases, tool_calls=3)
    assert f"tools{' ' * 13}: 3" in text
    assert text.index("thinking") < text.index("tools")  # après thinking


def test_format_stats_line_tools_segment() -> None:
    """Le segment tools X n'apparaît que si > 0, après thinking (PRD-009)."""
    phases = PhaseStats(prompt_tokens=29, completion_tokens=71, total_s=7.64)
    assert "tools" not in format_stats_line(phases)  # défaut 0
    line = format_stats_line(phases, tool_calls=2)
    assert "tools 2" in line
    assert line.index("thinking") < line.index("tools 2")  # après thinking


def test_ask_compteur_tools_stats(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un appel tools exécuté → compteur 1 transmis à la ligne discrète (PRD-009)."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "1+1"}',
                        },
                    }
                ]
            ),
            _content_turn("2."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "calcule", stream=False, verbose=False)
    out = capsys.readouterr().out
    assert "tools 1" in out  # segment de la ligne discrète
    assert session.last_tool_call_count == 1


def test_ask_compteur_tools_cumulatif_rounds(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Compteur cumulatif sur tous les rounds d'un même tour utilisateur."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "1+1"}',
                        },
                    }
                ]
            ),
            _tool_calls_turn(
                [
                    {
                        "id": "c2",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "2+2"}',
                        },
                    }
                ]
            ),
            _content_turn("2 et 4."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "calcule", stream=False, verbose=False)
    out = capsys.readouterr().out
    assert "tools 2" in out  # 2 appels sur 2 rounds
    assert session.last_tool_call_count == 2


def test_ask_sans_tools_pas_de_compteur(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Tour sans tool : compteur 0, aucun segment tools (PRD-009)."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(monkeypatch, [_content_turn("Bonjour.")], requests)
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    cli._ask(session, "bonjour", stream=False, verbose=False)
    out = capsys.readouterr().out
    assert "tools" not in out
    assert session.last_tool_call_count == 0


def test_tool_spinner_label() -> None:
    """Label du spinner de phase tools : format ``tool call (X): <nom>``."""
    assert cli._tool_spinner_label(1, "heure_locale") == "tool call (1): heure_locale"
    assert cli._tool_spinner_label(12, "calcul") == "tool call (12): calcul"


def test_render_tool_result_courte(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Résultat ≤ 3 lignes → intégral, sans marqueur de troncature."""
    cli._render_tool_result("une seule ligne")
    out = capsys.readouterr().out
    assert "→ une seule ligne" in out
    assert "[+" not in out  # pas de marqueur


def test_render_tool_result_troncature_longue(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Résultat > 3 lignes → 3 lignes affichées + marqueur ``… [+N lignes]``."""
    cli._render_tool_result("l1\nl2\nl3\nl4\nl5")
    out = capsys.readouterr().out
    assert "→ l1" in out
    assert "l2" in out
    assert "l3" in out
    assert "… [+2 lignes]" in out  # 5 - 3 = 2 masquées
    assert "l4" not in out  # surplus masqué
    assert "l5" not in out


def test_render_tool_result_erreur(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Une erreur conserve le gabarit ``✗`` (stderr, rouge gras)."""
    cli._render_tool_result("Erreur : outil inconnu « blat ».")
    err = capsys.readouterr().err
    assert "✗ Erreur : outil inconnu" in err


def test_run_tool_call_verbose_off_rend_resultat_complet(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """extra on + verbose off : trace ``tool> <nom>``, résultat complet renvoyé."""
    call = {
        "id": "c1",
        "function": {"name": "calcul", "arguments": '{"expression": "6*7"}'},
    }
    result = cli._run_tool_call(call, verbose=False, show_extra=True)
    out = capsys.readouterr().out
    assert result == "42"  # résultat complet, non tronqué
    assert "tool> calcul" in out  # trace simplifiée persistante
    assert "⚙" not in out  # pas de ligne d'appel détaillée
    assert "→" not in out  # pas de ligne de résultat


def test_run_tool_call_verbose_on_rend_appel_et_resultat(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """extra on + verbose on : ligne d'appel ``⚙`` puis résultat ``→``."""
    call = {
        "id": "c1",
        "function": {"name": "calcul", "arguments": '{"expression": "6*7"}'},
    }
    result = cli._run_tool_call(call, verbose=True, show_extra=True)
    out = capsys.readouterr().out
    assert result == "42"
    assert "⚙ calcul(" in out
    assert "→ 42" in out


def test_ask_verbose_off_affiche_trace_tool(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """verbose off : trace simplifiée ``tool> <nom>``, ni appel ni résultat détaillés."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "1+1"}',
                        },
                    }
                ]
            ),
            _content_turn("2."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "calcule", stream=False, verbose=False)
    out = capsys.readouterr().out
    assert "tool> calcul" in out  # trace simplifiée entrelacée
    assert "⚙" not in out  # pas de ligne d'appel détaillée
    assert "→" not in out  # pas de ligne de résultat
    # le cycle reste intact : résultat en historique
    tools = [message for message in session.history if message.role == "tool"]
    assert [message.content for message in tools] == ["2"]


def test_ask_troncature_visuelle_historique_integral(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Troncature visuelle (3 lignes) mais message ``tool`` intégral.

    On simule un outil renvoyant un résultat long (scraping) : l'affichage est
    tronqué + marqueur, mais l'historique conserve le résultat complet
    (PRD-009, point 5).
    """
    long_result = "\n".join(f"ligne {i}" for i in range(1, 30))  # 29 lignes
    monkeypatch.setattr(cli._tools, "execute", lambda name, arguments: long_result)
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {"name": "scraper", "arguments": "{}"},
                    }
                ]
            ),
            _content_turn("Fait."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "scrape", stream=False, verbose=True)
    out = capsys.readouterr().out
    # troncature visuelle : 3 lignes + marqueur, surplus masqué
    assert "→ ligne 1" in out
    assert "… [+26 lignes]" in out  # 29 - 3
    assert "ligne 29" not in out  # surplus masqué
    # historique intégral : le message tool contient tout
    tool_message = next(m for m in session.history if m.role == "tool")
    assert tool_message.content == long_result


def test_run_tool_call_extra_off_aucun_rendu(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """extra off : aucun rendu (ni trace ni appel), résultat complet renvoyé."""
    call = {
        "id": "c1",
        "function": {"name": "calcul", "arguments": '{"expression": "6*7"}'},
    }
    result = cli._run_tool_call(call, verbose=True, show_extra=False)
    out = capsys.readouterr().out
    assert result == "42"  # le tool s'exécute quand même
    assert "tool>" not in out
    assert "⚙" not in out
    assert "→" not in out


def test_ask_extra_off_masque_les_tools(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Niveau 2 (verbose off, extra off) : aucun rendu des tools, cycle intact."""
    requests: list[dict[str, Any]] = []
    _patch_sse_sequence(
        monkeypatch,
        [
            _tool_calls_turn(
                [
                    {
                        "id": "c1",
                        "function": {
                            "name": "calcul",
                            "arguments": '{"expression": "1+1"}',
                        },
                    }
                ]
            ),
            _content_turn("2."),
        ],
        requests,
    )
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        tools=cli._tools.tools_payload(),
    )
    cli._ask(session, "calcule", stream=False, verbose=False, show_extra=False)
    out = capsys.readouterr().out
    assert "tool>" not in out  # pas de trace d'appel
    assert "⚙" not in out  # pas de ligne d'appel détaillée
    assert "→" not in out  # pas de ligne de résultat
    # le cycle reste intact : le tool s'exécute, résultat en historique
    tools = [message for message in session.history if message.role == "tool"]
    assert [message.content for message in tools] == ["2"]


# --- PRD-011 / TICKET-03 : commande /tavily ----------------------------------


def test_cmd_tavily_affiche_credits(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Usage affiché à la demande : utilisés / limite + restants."""
    monkeypatch.setattr(
        cli.tavily,
        "usage",
        lambda api_key=None: {
            "key": {
                "usage": 150,
                "limit": 1000,
                "search_usage": 100,
                "extract_usage": 25,
            }
        },
    )
    cli._cmd_tavily()
    out = capsys.readouterr().out
    assert "150" in out and "1000" in out and "850" in out
    assert "recherche : 100" in out and "extraction : 25" in out


def test_cmd_tavily_erreur(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Clé absente (TavilyError) → message ✗ déterministe."""
    from ai_studio.core.tavily import TavilyError

    def _lever(api_key: str | None = None) -> dict[str, Any]:
        raise TavilyError("Tavily non configuré : variable TAVILY_API_KEY absente.")

    monkeypatch.setattr(cli.tavily, "usage", _lever)
    cli._cmd_tavily()
    out = capsys.readouterr().out
    assert "✗" in out and "non configuré" in out


def test_cmd_tavily_reponse_inattendue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Structure inattendue → message « indisponible », pas de plantage."""
    monkeypatch.setattr(cli.tavily, "usage", lambda api_key=None: {})
    cli._cmd_tavily()
    assert "indisponible" in capsys.readouterr().out


def test_cmd_tavily_limite_nulle_repli_compte(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``key.limit`` null (forme réelle mesurée, plan Researcher) → repli
    sur ``account.plan_usage``/``plan_limit`` ; les crédits s'affichent.
    """
    monkeypatch.setattr(
        cli.tavily,
        "usage",
        lambda api_key=None: {
            "key": {
                "usage": 29,
                "limit": None,
                "search_usage": 29,
                "extract_usage": 0,
            },
            "account": {
                "current_plan": "Researcher",
                "plan_usage": 29,
                "plan_limit": 1000,
            },
        },
    )
    cli._cmd_tavily()
    out = capsys.readouterr().out
    assert "29" in out and "1000" in out and "971" in out
    assert "indisponible" not in out


def test_help_contient_tavily() -> None:
    """/help liste /tavily (description courte, sans option)."""
    assert "/tavily" in cli.COMMANDS


# ---------------------------------------------------------------------------
# TICKET-04 PRD-013 — gate HITL dans `_run_tool_call` (thread principal)
# ---------------------------------------------------------------------------


def _registre_stub(confirmation: Any, executees: list[int]) -> ToolRegistry:
    """Registre avec un tool stub ``stub_confirm`` (enregistre le thread de func).

    Args:
        confirmation: prédicat de confirmation (ou ``None`` pour aucun).
        executees: liste recevant l'identifiant du thread à chaque exécution de
            ``func`` (pour vérifier que func tourne en thread worker).

    Returns:
        Un :class:`ToolRegistry` contenant le stub.
    """

    def func(args: dict[str, Any]) -> str:
        executees.append(threading.get_ident())
        return "RESULTAT_STUB"

    spec = ToolSpec(
        name="stub_confirm",
        description="stub",
        parameters={"type": "object", "properties": {}},
        func=func,
        confirmation=confirmation,
    )
    registre = ToolRegistry()
    registre.register(spec)
    return registre


def test_gate_confirmation_thread_principal_et_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prompt sur le thread principal ; func exécutée en thread worker (différent)."""
    executees: list[int] = []
    prompts: list[int] = []
    registre = _registre_stub(lambda args: "stub_confirm → cible", executees)
    monkeypatch.setattr(cli, "_tools", registre)

    def faux_prompt(prompt: str) -> str:
        prompts.append(threading.get_ident())
        return "oui"

    monkeypatch.setattr(cli, "_prompt_confirmation", faux_prompt)
    appel = {"id": "1", "function": {"name": "stub_confirm", "arguments": "{}"}}
    fil_principal = threading.get_ident()
    resultat = cli._run_tool_call(appel, verbose=False, show_extra=False)
    assert resultat == "RESULTAT_STUB"  # confirmé → exécuté
    assert prompts == [fil_principal]  # prompt posé sur le thread principal
    assert executees and executees[0] != fil_principal  # func en thread worker


def test_gate_confirmation_refus_non_executa_ge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """« Non » → message déterministe au modèle, tool non exécuté, aucune exception."""
    executees: list[int] = []
    registre = _registre_stub(lambda args: "stub_confirm → cible", executees)
    monkeypatch.setattr(cli, "_tools", registre)
    monkeypatch.setattr(cli, "_prompt_confirmation", lambda prompt: "non")
    appel = {"id": "1", "function": {"name": "stub_confirm", "arguments": "{}"}}
    resultat = cli._run_tool_call(appel, verbose=False, show_extra=False)
    assert resultat == "Action refusée par l'utilisateur : stub_confirm → cible"
    assert executees == []  # tool non exécuté


def test_gate_sans_predicat_aucun_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tool sans prédicat ``confirmation`` → aucun prompt, exécution normale."""
    executees: list[int] = []
    registre = _registre_stub(None, executees)
    monkeypatch.setattr(cli, "_tools", registre)

    def interdit(prompt: str) -> str:
        raise AssertionError("prompt ne doit pas être appelé")

    monkeypatch.setattr(cli, "_prompt_confirmation", interdit)
    appel = {"id": "1", "function": {"name": "stub_confirm", "arguments": "{}"}}
    assert cli._run_tool_call(appel, verbose=False, show_extra=False) == "RESULTAT_STUB"
    assert executees


def test_gate_predicat_none_aucun_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prédicat renvoyant ``None`` (appel non sensible) → aucun prompt."""
    executees: list[int] = []
    registre = _registre_stub(lambda args: None, executees)
    monkeypatch.setattr(cli, "_tools", registre)

    def interdit(prompt: str) -> str:
        raise AssertionError("prompt ne doit pas être appelé")

    monkeypatch.setattr(cli, "_prompt_confirmation", interdit)
    appel = {"id": "1", "function": {"name": "stub_confirm", "arguments": "{}"}}
    assert cli._run_tool_call(appel, verbose=False, show_extra=False) == "RESULTAT_STUB"
    assert executees


def test_gate_confirmation_suspend_le_spinner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le spinner de phase est suspendu pendant le prompt puis relancé.

    Ordre vérifié : ``stop`` (avant le prompt) → ``prompt`` → ``start`` (après).
    Sans suspension, le refresh du live display rich parasite la saisie builtin
    ``input()`` : le prompt « Confirmer (Oui/Non) : » et la réponse de
    l'utilisateur deviennent illisibles (retour utilisateur IRL, PRD-013).
    """
    executees: list[int] = []
    registre = _registre_stub(lambda args: "stub_confirm → cible", executees)
    monkeypatch.setattr(cli, "_tools", registre)

    evenements: list[str] = []

    class FauxSpinner:
        def stop(self) -> None:
            evenements.append("stop")

        def start(self) -> None:
            evenements.append("start")

    def faux_prompt(prompt: str) -> str:
        evenements.append("prompt")
        return "oui"

    monkeypatch.setattr(cli, "_prompt_confirmation", faux_prompt)
    appel = {"id": "1", "function": {"name": "stub_confirm", "arguments": "{}"}}
    resultat = cli._run_tool_call(
        appel, verbose=False, show_extra=False, spinner=FauxSpinner()
    )
    assert resultat == "RESULTAT_STUB"  # confirmé → exécuté
    assert evenements == ["stop", "prompt", "start"]
