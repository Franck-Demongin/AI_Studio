"""Tests de la couche d'évolution : ré-exports stables de :mod:`ai_studio.core.contracts`.

Dès qu'une nouvelle fonctionnalité est ajoutée dans :mod:`ai_studio.katia.chat`,
son test vit ici (un fichier de test par module, cf. ``AGENTS.md``).
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Self

import pytest

from ai_studio.core import client as client_module
from ai_studio.core import contracts as chat_base
from ai_studio.katia import chat
from ai_studio.katia.chat import (
    ChatError,
    ChatMessage,
    ChatSession,
    ImageFailure,
    ImageRef,
    ModelInfo,
    PhaseStats,
    apply_setting,
    chat_path,
    current_model_id,
    detect_images,
    extract_reasoning,
    get_settings_defaults,
    list_models,
    list_sessions,
    load_model,
    load_session,
    save_session,
    send_events,
)

# Noms ré-exportés de chat_base (les symboles propres à la couche d'évolution,
# ex. list_models, ne sont pas couverts par ce garde-fou d'identité).
_BASE_NAMES = [
    "DEFAULT_MAX_HISTORY",
    "DEFAULT_TIMEOUT_S",
    "DEFAULT_URL",
    "ChatError",
    "ChatMessage",
    "ChatSession",
    "ChatStats",
    "extract_delta",
    "extract_message",
    "extract_usage",
    "sse_chunks",
]


class _FakeResponse:
    """Réponse HTTP factuelle (contexte manager + ``read``)."""

    def __init__(self, body: bytes = b"{}") -> None:
        self._body = body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


def test_chat_reexports_chat_base_api() -> None:
    """Chaque nom ré-exporté de chat_base est bien l'objet de chat_base."""
    assert chat.__all__, "la couche d'évolution doit exposer une API publique"
    for name in _BASE_NAMES:
        assert name in chat.__all__, f"{name} absent de chat.__all__"
        assert getattr(chat, name) is getattr(chat_base, name), (
            f"{name} diverge entre chat et chat_base"
        )


def test_list_models_parses_ids_and_derives_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """list_models dérive /api/models et parse id + statut + current."""
    payload = {
        "models": [
            {"id": "a", "status": "loaded", "current": True},
            {"id": "b", "status": "available", "current": False},
            {"id": "c"},
        ],
        "current": "a",
    }
    seen: dict[str, str] = {}

    def fake_urlopen(
        request: urllib.request.Request, timeout: float = 0.0
    ) -> _FakeResponse:
        seen["url"] = request.full_url
        return _FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    models = list_models("http://srv:8080/v1/chat/completions")
    assert seen["url"] == "http://srv:8080/api/models"
    assert [(m.id, m.status, m.current) for m in models] == [
        ("a", "loaded", True),
        ("b", "available", False),
        ("c", "unknown", False),
    ]


def test_load_model_posts_exact_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """load_model poste {"model": <id>} sur /v1/load."""
    seen: dict[str, object] = {}

    def fake_urlopen(
        request: urllib.request.Request, timeout: float = 0.0
    ) -> _FakeResponse:
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    load_model("http://srv:8080/v1/chat/completions", "qwen4-35b-a3b-ud-q3_k_xl")
    assert seen["url"] == "http://srv:8080/api/models/load"
    assert seen["body"] == {"model": "qwen4-35b-a3b-ud-q3_k_xl"}


def _session_with_history() -> ChatSession:
    """Session factuelle avec deux messages et un jeton (à ne pas persister)."""
    session = ChatSession(url="http://srv:8080/v1/chat/completions", model="m1")
    session.token = "secret"
    session.history = [
        ChatMessage(role="user", content="bonjour"),
        ChatMessage(role="assistant", content="salut"),
    ]
    return session


def test_save_session_writes_readable_json(tmp_path: Path) -> None:
    """save_session crée le répertoire, écrit un JSON lisible et sans jeton."""
    session = _session_with_history()
    path = save_session(session, directory=tmp_path / "chats")
    assert (tmp_path / "chats").is_dir()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{6}\.json", path.name)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["messages"] == [
        {"role": "user", "content": "bonjour"},
        {"role": "assistant", "content": "salut"},
    ]
    assert data["params"]["model"] == "m1"
    assert "saved_at" in data
    assert "secret" not in path.read_text(encoding="utf-8")


def test_save_session_named_and_invalid_names(tmp_path: Path) -> None:
    """Nom explicite honoré ; séparateurs, ``.``/``..`` et vide refusés."""
    session = _session_with_history()
    path = save_session(session, directory=tmp_path, name="mon-chat")
    assert path.name == "mon-chat.json"
    for bad in ("bad/name", "..", "   "):
        with pytest.raises(ChatError):
            save_session(session, directory=tmp_path, name=bad)


def test_save_session_empty_history_and_unwritable_dir(tmp_path: Path) -> None:
    """Historique vide refusé ; répertoire bloqué par un fichier → ChatError."""
    session = _session_with_history()
    empty = ChatSession(url="http://srv:8080/v1/chat/completions")
    with pytest.raises(ChatError):
        save_session(empty, directory=tmp_path)
    blocker = tmp_path / "blocker"
    blocker.write_text("pas un répertoire", encoding="utf-8")
    with pytest.raises(ChatError):
        save_session(session, directory=blocker)


def test_extract_reasoning_reads_delta_field() -> None:
    """extract_reasoning lit ``delta.reasoning_content`` et ``delta.reasoning``."""
    chunk = {"choices": [{"delta": {"reasoning_content": "hmm", "content": "x"}}]}
    assert extract_reasoning(chunk) == "hmm"
    # Ollama (modèles cloud) expose le même texte sous ``delta.reasoning``.
    ollama_chunk = {"choices": [{"delta": {"reasoning": "hmm", "content": "x"}}]}
    assert extract_reasoning(ollama_chunk) == "hmm"
    assert extract_reasoning({"choices": [{"delta": {"content": "x"}}]}) is None
    assert (
        extract_reasoning({"choices": [{"delta": {"reasoning_content": ""}}]}) is None
    )
    assert extract_reasoning({"choices": [{"delta": {"reasoning": ""}}]}) is None
    details = {"choices": [{"delta": {"reasoning_details": "détail"}}]}
    assert extract_reasoning(details) == "détail"
    detail_list = {
        "choices": [
            {
                "delta": {
                    "reasoning_details": [
                        {"type": "reasoning.text", "text": "a"},
                        {"text": "b"},
                    ]
                }
            }
        ]
    }
    assert extract_reasoning(detail_list) == "ab"
    assert extract_reasoning({}) is None


class _FakeSseResponse:
    """Réponse SSE factuelle : lignes de bytes itérables + contexte manager."""

    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def __iter__(self) -> object:
        return iter(self._lines)


def test_send_events_tags_phases_and_sets_phase_stats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """send_events tag reasoning/content, met à jour historique et PhaseStats."""
    lines = [
        # chunk d'en-tête de rôle : content vide → aucun événement
        b'data: {"choices": [{"delta": {"role": "assistant", "content": ""}}]}\n\n',
        b'data: {"choices": [{"delta": {"reasoning_content": "think "}}]}\n\n',
        b'data: {"choices": [{"delta": {"reasoning_content": "more"}}]}\n\n',
        b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\n',
        b'data: {"choices": [{"delta": {"content": " world"}}]}\n\n',
        b'data: {"usage": {"prompt_tokens": 5, "completion_tokens": 4}}\n\n',
        b"data: [DONE]\n\n",
    ]
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=0.0: _FakeSseResponse(lines)
    )
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    events = list(send_events(session, "hi"))
    assert [event.phase for event in events] == [
        "reasoning",
        "reasoning",
        "content",
        "content",
    ]
    assert "".join(e.text for e in events if e.phase == "content") == "hello world"
    stats = session.last_stats
    assert isinstance(stats, PhaseStats)
    assert stats.prompt_tokens == 5
    assert stats.completion_tokens == 4
    assert stats.prefill_s is not None and stats.prefill_s >= 0
    assert stats.thinking_s is not None and stats.thinking_s >= 0
    assert stats.ttft_s is not None
    assert [m.role for m in session.history] == ["user", "assistant"]


def test_send_events_inclut_extra_headers_et_user_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Les en-têtes de session du provider et l'User-Agent client sont envoyés."""
    seen: dict[str, str] = {}

    def fake_urlopen(request: object, timeout: float = 0.0) -> _FakeSseResponse:
        seen.update(
            {k.lower(): v for k, v in request.header_items()}  # type: ignore[attr-defined]
        )
        return _FakeSseResponse(
            [
                b'data: {"choices": [{"delta": {"content": "ok"}}]}\n\n',
                b"data: [DONE]\n\n",
            ]
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    session = ChatSession(
        url="http://srv:8080/v1/chat/completions",
        extra_headers={"x-opencode-session": "ses_test"},
    )
    list(send_events(session, "hi"))
    assert seen.get("x-opencode-session") == "ses_test"
    assert seen.get("user-agent", "").startswith("ai-studio/")


def test_send_events_reasoning_only_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Flux entièrement reasoning (max_tokens épuisé sur la pensée) → ChatError."""
    lines = [
        b'data: {"choices": [{"delta": {"role": "assistant", "content": ""}}]}\n\n',
        b'data: {"choices": [{"delta": {"reasoning_content": "pensee"}}]}\n\n',
        b'data: {"choices": [{"delta": {}, "finish_reason": "length"}]}\n\n',
        b"data: [DONE]\n\n",
    ]
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=0.0: _FakeSseResponse(lines)
    )
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    with pytest.raises(ChatError):
        list(send_events(session, "hi"))
    assert [m.role for m in session.history] == ["user"]


def test_current_model_id_returns_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    """current_model_id renvoie l'identifiant ``current``, None si aucun chargé."""
    monkeypatch.setattr(
        client_module,
        "list_models",
        lambda *a: [ModelInfo(id="m1", status="available")],
    )
    assert current_model_id("http://x/v1/chat/completions") is None
    monkeypatch.setattr(
        client_module,
        "list_models",
        lambda *a: [
            ModelInfo(id="m1", status="available"),
            ModelInfo(id="m2", status="loaded", current=True),
        ],
    )
    assert current_model_id("http://x/v1/chat/completions") == "m2"


def test_chat_path_validates_name(tmp_path: Path) -> None:
    """chat_path valide le nom comme save_session ; extension facultative."""
    assert chat_path("memo", tmp_path) == tmp_path / "memo.json"
    assert chat_path("memo.json", tmp_path) == tmp_path / "memo.json"
    with pytest.raises(ChatError):
        chat_path("../escape", tmp_path)


def test_list_sessions_sorts_and_tolerates_broken(tmp_path: Path) -> None:
    """list_sessions trie par date décroissante ; fichier cassé → date None."""
    (tmp_path / "b.json").write_text(
        json.dumps({"saved_at": "2026-01-02T10:00:00", "messages": []}),
        encoding="utf-8",
    )
    (tmp_path / "a.json").write_text(
        json.dumps({"saved_at": "2026-03-04T10:00:00", "messages": []}),
        encoding="utf-8",
    )
    (tmp_path / "broken.json").write_text("{pas du json", encoding="utf-8")
    infos = list_sessions(tmp_path)
    assert [info.name for info in infos] == ["a", "b", "broken"]
    assert infos[0].saved_at == "2026-03-04T10:00:00"
    assert infos[2].saved_at is None
    assert list_sessions(tmp_path / "absent") == []


def test_load_session_restores_messages_and_params(tmp_path: Path) -> None:
    """load_session restaure historique et paramètres ; session vierge mise à jour."""
    source = ChatSession(url="http://srv:8080/v1/chat/completions")
    source.temperature = 0.7
    source.max_tokens = 512
    source.thinking = "low"
    source.history.append(ChatMessage("user", "salut"))
    source.history.append(ChatMessage("assistant", "bonjour"))
    save_session(source, directory=tmp_path, name="memo")

    target = ChatSession(url="http://srv:8080/v1/chat/completions")
    target.history.append(ChatMessage("user", "ancienne"))
    load_session(target, "memo", directory=tmp_path)
    assert [(m.role, m.content) for m in target.history] == [
        ("user", "salut"),
        ("assistant", "bonjour"),
    ]
    assert target.temperature == 0.7
    assert target.max_tokens == 512
    assert target.thinking == "low"


def test_load_session_errors_leave_session_unchanged(tmp_path: Path) -> None:
    """Introuvable / JSON cassé / format invalide → ChatError, session intacte."""
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    session.history.append(ChatMessage("user", "intacte"))
    with pytest.raises(ChatError):
        load_session(session, "absent", directory=tmp_path)
    (tmp_path / "casse.json").write_text("{", encoding="utf-8")
    with pytest.raises(ChatError):
        load_session(session, "casse", directory=tmp_path)
    (tmp_path / "vide.json").write_text(
        json.dumps({"saved_at": "x", "params": {}, "messages": []}), encoding="utf-8"
    )
    with pytest.raises(ChatError):
        load_session(session, "vide", directory=tmp_path)
    assert [m.content for m in session.history] == ["intacte"]


def test_get_settings_defaults_parses_and_derives_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """get_settings_defaults dérive /settings et renvoie ``defaults`` (dict ou {})."""
    payloads = [
        {"shared": False, "defaults": {"temperature": 0.7, "reasoning_effort": "high"}},
        {"shared": True, "defaults": "pas-un-dict"},
    ]
    seen: dict[str, str] = {}
    remaining = list(payloads)

    def fake_urlopen(
        request: urllib.request.Request, timeout: float = 0.0
    ) -> _FakeResponse:
        seen["url"] = request.full_url
        return _FakeResponse(json.dumps(remaining.pop(0)).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    url = "http://srv:8080/v1/chat/completions"
    assert get_settings_defaults(url) == {
        "temperature": 0.7,
        "reasoning_effort": "high",
    }
    assert seen["url"] == "http://srv:8080/settings"
    assert get_settings_defaults(url) == {}


def test_apply_setting_temperature_bounds() -> None:
    """temperature acceptée dans 0–2 ; hors bornes ou non parsable → inchangé."""
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    assert apply_setting(session, "temperature", "0.7") == "temperature = 0.7"
    assert session.temperature == 0.7
    for bad in ("2.5", "-0.1", "abc", "nan"):
        with pytest.raises(ChatError):
            apply_setting(session, "temperature", bad)
    assert session.temperature == 0.7


def test_apply_setting_all_params_and_unknown() -> None:
    """Chaque paramètre modifie la session ; inconnu/hors bornes → inchangé."""
    session = ChatSession(url="http://srv:8080/v1/chat/completions")
    # Le thinking n'est plus réglé par apply_setting (valeurs canoniques via la
    # fabrique côté CLI, PRD-031/T04) : paramètre inconnu ici.
    with pytest.raises(ChatError):
        apply_setting(session, "thinking", "high")
    apply_setting(session, "max_tokens", "4096")
    assert session.max_tokens == 4096
    with pytest.raises(ChatError):
        apply_setting(session, "max_tokens", "0")
    apply_setting(session, "timeout", "30")
    assert session.timeout == 30.0
    with pytest.raises(ChatError):
        apply_setting(session, "timeout", "-1")
    apply_setting(session, "max_history", "0")
    assert session.max_history == 0
    with pytest.raises(ChatError):
        apply_setting(session, "max_history", "-1")
    with pytest.raises(ChatError):
        apply_setting(session, "inconnu", "1")


def test_load_model_http_error_raises_chat_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une 503 (modèle en échec) devient une ChatError avec le code serveur."""

    def fake_urlopen(
        request: urllib.request.Request, timeout: float = 0.0
    ) -> _FakeResponse:
        raise urllib.error.HTTPError(
            request.full_url,
            503,
            "Service Unavailable",
            {},
            io.BytesIO(b'{"error": "engine failed to start"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ChatError) as info:
        load_model("http://srv:8080/v1/chat/completions", "b")
    assert "503" in str(info.value)


def test_chat_session_constructible_via_couche_evolution() -> None:
    """Une session est instanciable via la couche d'évolution (compat cli.py)."""
    session = chat.ChatSession(system_prompt="test")
    assert isinstance(session, chat_base.ChatSession)
    assert session.messages_payload() == [{"role": "system", "content": "test"}]


def _write_png(path: Path, content: bytes = b"fake-png") -> Path:
    """Crée un fichier image bidon (la validation ne lit pas les octets)."""
    path.write_bytes(content)
    return path


def test_detect_images_valid_path(tmp_path: Path) -> None:
    """Un chemin png valide → ImageRef(chemin résolu, format normalisé)."""
    img = _write_png(tmp_path / "photo.png")
    refs = detect_images(str(img))
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_extension_case_insensitive(tmp_path: Path) -> None:
    """L'extension est insensible à la casse ; format normalisé en minuscules."""
    img = _write_png(tmp_path / "PHOTO.PNG")
    refs = detect_images(str(img))
    assert [r.format for r in refs] == ["png"]


def test_detect_images_jpg_and_jpeg(tmp_path: Path) -> None:
    """jpg et jpeg sont acceptés, format conservé tel qu'écrit (minuscule)."""
    jpg = _write_png(tmp_path / "a.jpg")
    jpeg = _write_png(tmp_path / "b.jpeg")
    assert [r.format for r in detect_images(str(jpg))] == ["jpg"]
    assert [r.format for r in detect_images(str(jpeg))] == ["jpeg"]


def test_detect_images_path_with_spaces(tmp_path: Path) -> None:
    """Un chemin contenant des espaces, collé seul, est détecté en entier."""
    dossier = tmp_path / "Captures d'écran"
    dossier.mkdir()
    img = _write_png(dossier / "Capture 2026-12-13 13-52-23.png")
    refs = detect_images(str(img))
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_chemin_windows_lecteur_absent_pathish() -> None:
    """PRD-010/T03 : un chemin Windows à lecteur est pathish même absent."""
    refs = detect_images(r"mon image C:\dossier\absente.png")
    assert len(refs) == 1
    failure = refs[0]
    assert isinstance(failure, ImageFailure)
    assert failure.reason.startswith("image introuvable")
    assert failure.candidate == r"C:\dossier\absente.png"


def test_detect_images_chemin_windows_unc_absent_pathish() -> None:
    """PRD-010/T03 : un chemin UNC Windows est pathish même absent."""
    refs = detect_images(r"partage \\serveur\partage\absente.png")
    assert len(refs) == 1
    failure = refs[0]
    assert isinstance(failure, ImageFailure)
    assert failure.reason.startswith("image introuvable")


def test_detect_images_chemin_windows_absolu_avec_espaces() -> None:
    """PRD-010/T03 : la règle 1 reconnaît un chemin absolu Windows à espaces."""
    refs = detect_images(r"C:\My Images\photo absente.png")
    assert len(refs) == 1
    assert isinstance(refs[0], ImageFailure)
    assert refs[0].candidate == r"C:\My Images\photo absente.png"


@pytest.mark.skipif(sys.platform != "win32", reason="chemin réel Windows")
def test_detect_images_chemin_windows_reel(tmp_path: Path) -> None:
    """PRD-010/T03 : un chemin Windows réel (espaces inclus) est détecté."""
    dossier = tmp_path / "My Images"
    dossier.mkdir()
    img = _write_png(dossier / "photo.png")
    refs = detect_images(str(img))
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_quoted_path(tmp_path: Path) -> None:
    """Guillemets entourant le chemin sont ignorés à la détection."""
    img = _write_png(tmp_path / "photo.png")
    refs = detect_images(f"'{img}'")
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_bare_extension_not_detected(tmp_path: Path) -> None:
    """« .png » isolé dans du texte : pas de faux positif, liste vide."""
    assert detect_images("le format .png est populaire mais .jpg aussi") == []


def test_detect_images_path_mid_sentence(tmp_path: Path) -> None:
    """Un chemin sans espaces au milieu d'une phrase est détecté."""
    img = _write_png(tmp_path / "shot.png")
    refs = detect_images(f"regarde ce fichier {img} svp")
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_missing_file_returns_failure(tmp_path: Path) -> None:
    """Chemin pathish absent → ImageFailure « introuvable », plus d'exception."""
    missing = tmp_path / "nope.png"
    results = detect_images(str(missing))
    assert len(results) == 1
    failure = results[0]
    assert isinstance(failure, ImageFailure)
    assert "introuvable" in failure.reason
    assert failure.candidate == str(missing)
    assert failure.path == missing
    assert failure.format == "png"


def test_detect_images_unsupported_extension_returns_failure(
    tmp_path: Path,
) -> None:
    """gif/bmp : fichier existant mais format refusé → ImageFailure explicite."""
    gif = _write_png(tmp_path / "anim.gif")
    results = detect_images(str(gif))
    assert len(results) == 1
    failure = results[0]
    assert isinstance(failure, ImageFailure)
    assert "non supporté" in failure.reason
    assert failure.format == "gif"


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="chmod 0o000 sans effet sous Windows (PRD-011/T01)",
)
def test_detect_images_unreadable_file_returns_failure(tmp_path: Path) -> None:
    """Fichier présent mais sans droit de lecture → ImageFailure « illisible »."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("root lit tous les fichiers")
    img = _write_png(tmp_path / "prive.png")
    img.chmod(0o000)
    try:
        results = detect_images(str(img))
    finally:
        img.chmod(0o644)
    assert len(results) == 1
    failure = results[0]
    assert isinstance(failure, ImageFailure)
    assert "illisible" in failure.reason


def test_detect_images_no_path_no_images() -> None:
    """Question sans aucun candidat → liste vide, aucune élévation."""
    assert detect_images("salut, comment ça va ?") == []


def test_detect_images_spaced_path_mid_sentence(tmp_path: Path) -> None:
    """Chemin à espaces noyé après du texte : reconstitué via le balayage."""
    dossier = tmp_path / "Captures d'écran"
    dossier.mkdir()
    img = _write_png(dossier / "Capture 2026-12-13 13-52-23.png")
    refs = detect_images(f"Décris cette image en une phrase : {img}")
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_pathish_missing_mid_sentence_returns_failure(
    tmp_path: Path,
) -> None:
    """Chemin « pathish » absent au milieu d'une phrase → ImageFailure."""
    missing = tmp_path / "a b.png"
    results = detect_images(f"regarde {missing} svp")
    assert len(results) == 1
    assert isinstance(results[0], ImageFailure)
    assert "introuvable" in results[0].reason


def test_detect_images_tilde_expanded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """« ~ » est résolu (expanduser) : chemin stocké = chemin absolu réel."""
    monkeypatch.setenv("HOME", str(tmp_path))
    if sys.platform == "win32":
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
    img = _write_png(tmp_path / "shot.png")
    refs = detect_images("~/shot.png")
    assert refs == [ImageRef(path=img, format="png")]
    # mid-sentence : le balayage d'existence résout aussi « ~ »
    refs = detect_images("regarde ~/shot.png svp")
    assert refs == [ImageRef(path=img, format="png")]


def test_detect_images_two_paths_both_detected(tmp_path: Path) -> None:
    """Deux chemins existants dans la même question → deux ImageRef."""
    a = _write_png(tmp_path / "a.png")
    b = _write_png(tmp_path / "b.jpg")
    refs = detect_images(f"compare {a} et {b}")
    assert refs == [ImageRef(path=a, format="png"), ImageRef(path=b, format="jpg")]


def test_phase_stats_decode_rate() -> None:
    """Le débit de décode = tokens / fenêtre post-prefill ; non mesurable → nan."""
    stats = PhaseStats(completion_tokens=10, decode_s=2.0)
    assert stats.decode_tokens_per_s == 5.0
    assert math.isnan(
        PhaseStats(completion_tokens=10, decode_s=0.0).decode_tokens_per_s
    )
    assert math.isnan(PhaseStats(completion_tokens=10).decode_tokens_per_s)


def test_send_events_decode_s_single_chunk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Réponse en un chunk : fenêtre de décode non mesurable → ``decode_s`` None."""
    import io

    session = ChatSession(url="http://x/v1/chat/completions")
    monkeypatch.setattr(
        chat.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(_SSE_OK)
    )
    list(chat.send_events(session, "salut"))
    assert session.last_stats is not None
    assert session.last_stats.decode_s is None


def test_send_events_decode_s_multi_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deux chunks de contenu : fenêtre de décode mesurée (≥ 0)."""
    import io

    sse = (
        b'data: {"choices":[{"delta":{"content":"bonjour "}}]}\n\n'
        b'data: {"choices":[{"delta":{"content":"monde"}}]}\n\n'
        b"data: [DONE]\n\n"
    )
    session = ChatSession(url="http://x/v1/chat/completions")
    monkeypatch.setattr(chat.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(sse))
    list(chat.send_events(session, "salut"))
    assert session.last_stats is not None
    assert session.last_stats.decode_s is not None
    assert session.last_stats.decode_s >= 0.0


# --- TICKET-08 : transmission multimodal ---


def test_data_uri_encodes_base64(tmp_path: Path) -> None:
    """La data URI contient le base64 des octets et le MIME du format."""
    img = _write_png(tmp_path / "x.png", content=b"\x00\x01\x02abc")
    uri = chat._data_uri(ImageRef(path=img, format="png"))
    expected = base64.b64encode(b"\x00\x01\x02abc").decode("ascii")
    assert uri == f"data:image/png;base64,{expected}"
    jpeg = _write_png(tmp_path / "y.jpg")
    ref = ImageRef(path=jpeg, format="jpg")
    assert chat._data_uri(ref).startswith("data:image/jpeg;base64,")


def test_multimodal_content_shape(tmp_path: Path) -> None:
    """Le contenu multimodal ouvre sur le texte puis une entrée image_url."""
    img = _write_png(tmp_path / "x.png")
    content = chat._multimodal_content("décris : " + str(img), [ImageRef(img, "png")])
    assert content[0] == {"type": "text", "text": "décris : " + str(img)}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


_SSE_OK = (
    b'data: {"choices":[{"delta":{"content":"bonjour"}}]}\n\n'
    b'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":1}}\n\n'
    b"data: [DONE]\n\n"
)


def test_send_events_multimodal_payload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Un chemin image valide produit un payload multimodal image_url base64."""
    import io

    session = ChatSession(url="http://x/v1/chat/completions")
    img = _write_png(tmp_path / "shot.png")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    events = list(chat.send_events(session, "décris " + str(img)))
    assert [e.text for e in events if e.phase == "content"] == ["bonjour"]
    payload = json.loads(captured[0])
    content = payload["messages"][-1]["content"]
    assert isinstance(content, list)
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_send_events_invalid_image_proceeds_with_error_attestation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chemin invalide : le tour poursuit, payload texte seul, attestation error."""
    session = ChatSession(url="http://x/v1/chat/completions")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "/tmp/absolument-pas/rien.png"))
    payload = json.loads(captured[0])
    assert payload["messages"][-1]["content"] == "/tmp/absolument-pas/rien.png"
    stored = session.history[-1].content
    assert stored.startswith("<image_attestation>")
    assert 'status="error"' in stored
    assert "introuvable" in stored


def test_send_events_plain_question_payload_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans image, le contenu du message reste une chaîne (comportement v1)."""
    import io

    session = ChatSession(url="http://x/v1/chat/completions")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "salut"))
    payload = json.loads(captured[0])
    assert payload["messages"][-1]["content"] == "salut"


def test_send_events_uses_provided_images(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Les images validées par l'appelant sont utilisées même hors question."""
    import io

    session = ChatSession(url="http://x/v1/chat/completions")
    img = _write_png(tmp_path / "prov.png")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "que vois-tu ?", images=[ImageRef(img, "png")]))
    content = json.loads(captured[0])["messages"][-1]["content"]
    assert content[1]["type"] == "image_url"


# --- PRD-003 / TICKET-01 : attestation d'images ---


def test_attestation_block_format_single(tmp_path: Path) -> None:
    """Bloc figé PRD §2.1 : ouverture, un élément encoded, fermeture."""
    img = _write_png(tmp_path / "x.png")
    block = chat._build_attestation_block([ImageRef(path=img, format="png")])
    assert block == (
        "<image_attestation>\n"
        f'<image path="{img}" format="png" status="encoded"/>\n'
        "</image_attestation>"
    )


def test_attestation_block_multi_image_order(tmp_path: Path) -> None:
    """Un élément par image, dans l'ordre de détection."""
    a = _write_png(tmp_path / "a.png")
    b = _write_png(tmp_path / "b.jpg")
    block = chat._build_attestation_block([ImageRef(a, "png"), ImageRef(b, "jpg")])
    lines = block.splitlines()
    assert lines[0] == "<image_attestation>"
    assert f'path="{a}" format="png" status="encoded"' in lines[1]
    assert f'path="{b}" format="jpg" status="encoded"' in lines[2]
    assert lines[3] == "</image_attestation>"


def test_attestation_block_escapes_attribute_values(tmp_path: Path) -> None:
    """Guillemets/espaces du chemin échappés, jamais de rupture d'attribut."""
    img = tmp_path / 'qu"ote & <>.png'
    block = chat._build_attestation_block([ImageRef(path=img, format="png")])
    segment = block.split('path="')[1].split('" format')[0]
    assert '"' not in segment
    assert "&quot;" in segment and "&amp;" in segment and "&lt;" in segment


def test_attestation_note_injected_without_system_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans ``--system``, un message system dédié est inséré en tête."""
    session = ChatSession(url="http://x/v1/chat/completions")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "salut"))
    payload = json.loads(captured[0])
    assert payload["messages"][0] == {
        "role": "system",
        "content": chat._ATTESTATION_NOTE,
    }
    assert payload["messages"][-1]["content"] == "salut"


def test_attestation_note_merged_with_user_system_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prompt utilisateur d'abord, note ensuite, un seul system en tête."""
    session = ChatSession(
        url="http://x/v1/chat/completions", system_prompt="Sois bref."
    )
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "salut"))
    payload = json.loads(captured[0])
    head = payload["messages"][0]
    assert head["role"] == "system"
    assert head["content"].startswith("Sois bref.")
    assert head["content"].endswith(chat._ATTESTATION_NOTE)
    assert sum(1 for m in payload["messages"] if m["role"] == "system") == 1


def test_attestation_note_constant_across_turns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La note est identique d'un tour à l'autre (stabilité du cache préfixe)."""
    session = ChatSession(url="http://x/v1/chat/completions")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "premier tour"))
    list(chat.send_events(session, "second tour"))
    heads = [json.loads(data)["messages"][0]["content"] for data in captured]
    assert heads[0] == heads[1] == chat._ATTESTATION_NOTE


def test_send_events_prepends_block_to_stored_assistant(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Bloc stocké en tête du content assistant ; stream live inchangé."""
    session = ChatSession(url="http://x/v1/chat/completions")
    img = _write_png(tmp_path / "shot.png")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    events = list(chat.send_events(session, "décris " + str(img)))
    assert [e.text for e in events if e.phase == "content"] == ["bonjour"]
    stored = session.history[-1].content
    assert stored.startswith("<image_attestation>")
    assert stored.endswith("\nbonjour")
    assert f'<image path="{img}" format="png" status="encoded"/>' in stored


def test_send_events_plain_question_no_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans image : content assistant intact, note présente quand même."""
    session = ChatSession(url="http://x/v1/chat/completions")
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, "salut"))
    assert session.history[-1].content == "bonjour"
    payload = json.loads(captured[0])
    assert payload["messages"][0]["role"] == "system"


def test_attestation_roundtrip_save_load(tmp_path: Path) -> None:
    """Le bloc survit au save/load à l'identique (historique fidèle)."""
    session = ChatSession(url="http://x/v1/chat/completions")
    session.history.append(ChatMessage("user", "décris x.png"))
    session.history.append(
        ChatMessage(
            "assistant",
            chat._build_attestation_block(
                [ImageRef(path=tmp_path / "x.png", format="png")]
            )
            + "\nbonjour",
        )
    )
    path = save_session(session, directory=tmp_path / "chats")
    restored = ChatSession(url="http://x/v1/chat/completions")
    load_session(restored, path.stem, directory=tmp_path / "chats")
    assert restored.history == session.history


# --- PRD-003 / TICKET-02 : flux erreur (proceed + attestation error) ---


def test_detect_images_mixed_valid_and_missing(tmp_path: Path) -> None:
    """Une image valide et un chemin absent → ImageRef puis ImageFailure."""
    good = _write_png(tmp_path / "ok.png")
    missing = tmp_path / "absent.png"
    results = detect_images(f"compare {good} et {missing}")
    assert len(results) == 2
    assert results[0] == ImageRef(path=good, format="png")
    assert isinstance(results[1], ImageFailure)
    assert "introuvable" in results[1].reason


def test_send_events_mixed_images_payload_and_attestation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Payload multimodal pour la seule image valide ; attestation encoded+error."""
    session = ChatSession(url="http://x/v1/chat/completions")
    good = _write_png(tmp_path / "ok.png")
    missing = tmp_path / "absent.png"
    captured: list[bytes] = []

    def _fake_urlopen(request: object, timeout: float | None = None) -> object:
        captured.append(request.data)  # type: ignore[union-attr]
        return io.BytesIO(_SSE_OK)

    monkeypatch.setattr(chat.urllib.request, "urlopen", _fake_urlopen)
    list(chat.send_events(session, f"compare {good} et {missing}"))
    payload = json.loads(captured[0])
    content = payload["messages"][-1]["content"]
    assert isinstance(content, list)
    image_parts = [p for p in content if p["type"] == "image_url"]
    assert len(image_parts) == 1  # seule la valide est encodée
    stored = session.history[-1].content
    assert 'status="encoded"' in stored and 'status="error"' in stored


def test_attestation_block_error_element() -> None:
    """Échec : élément status=error avec path et reason échappés."""
    failure = ImageFailure(
        candidate='x "y".png',
        path=Path('/tmp/x "y".png'),
        format="png",
        reason='image introuvable : « x "y".png »',
    )
    block = chat._build_attestation_block([failure])
    assert block.startswith("<image_attestation>")
    assert block.endswith("</image_attestation>")
    path_segment = block.split('path="')[1].split('" format')[0]
    assert "&quot;" in path_segment
    reason_segment = block.split('reason="')[1].split('"/>')[0]
    assert "&quot;" in reason_segment
    assert 'status="error"' in block
