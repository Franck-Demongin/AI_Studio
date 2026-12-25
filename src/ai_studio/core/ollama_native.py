"""Transport natif Ollama ``/api/chat`` (PRD-027).

Le provider Ollama local utilise l'API officielle ``POST /api/chat`` (NDJSON) :
elle porte nativement ``think`` (booléen ou niveau), les appels d'outils, les
images, ``options`` (température/seed/``num_predict``) et les compteurs d'usage.
L'endpoint OpenAI-compatible ``/v1/chat/completions`` d'Ollama ignore ``think``
et peut renvoyer des générations vides avec ``reasoning_effort="none"``.

Ce module traduit la ``ChatSession`` (historique et outils au format OpenAI) vers
le protocole natif Ollama et produit les mêmes :class:`StreamEvent` / mutations de
session que :func:`ai_studio.core.client.send_events`.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Generator
from typing import Any

from ai_studio.core.client import StreamEvent, StreamState
from ai_studio.core.contracts import USER_AGENT, ChatError, ChatMessage, ChatSession
from ai_studio.core.images import (
    ImageFailure,
    ImageRef,
    _inject_attestation_note,
    _multimodal_content,
    detect_images,
)
from ai_studio.core.providers_http import derive_url

_LEVELS = ("minimal", "low", "medium", "high", "xhigh", "max")


def native_chat_url(base_url: str) -> str:
    """Dérive l'endpoint natif ``/api/chat`` depuis la ``base_url`` du provider."""
    url = derive_url(base_url, "/api/chat")
    if not url:
        raise ChatError(f"URL Ollama invalide : {base_url!r}")
    return url


def _native_think(session: ChatSession) -> bool | str | None:
    """Traduit le thinking de session vers le champ natif ``think`` d'Ollama."""
    value: Any = session.thinking
    if value is None and session.think is not None:
        value = session.think
    if value is None and session.reasoning_effort is not None:
        value = session.reasoning_effort
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    key = str(value).strip().lower()
    if key in ("off", "none", "false", "disabled", "0"):
        return False
    if key in ("on", "true", "enabled", "1"):
        return True
    if key in _LEVELS:
        return key
    return None


def _extract_content(content: Any) -> tuple[str, list[str]]:
    """Convertit un contenu OpenAI en ``(texte, images base64)`` pour Ollama."""
    if isinstance(content, str):
        return content, []
    if not isinstance(content, list):
        return "", []
    texts: list[str] = []
    images: list[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind == "text":
            text = part.get("text")
            if isinstance(text, str):
                texts.append(text)
        elif kind == "image_url":
            image_url = part.get("image_url")
            url = image_url.get("url") if isinstance(image_url, dict) else None
            if isinstance(url, str) and ";base64," in url:
                images.append(url.split(";base64,", 1)[1])
    return "\n".join(texts), images


def _native_tool_call(call: dict[str, Any]) -> dict[str, Any]:
    """Convertit un appel d'outil OpenAI (arguments JSON) au format natif Ollama."""
    function = call.get("function")
    function = function if isinstance(function, dict) else {}
    name = function.get("name")
    raw_arguments = function.get("arguments", "{}")
    arguments: object
    if isinstance(raw_arguments, str):
        try:
            parsed = json.loads(raw_arguments)
            arguments = parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            arguments = {}
    elif isinstance(raw_arguments, dict):
        arguments = raw_arguments
    else:
        arguments = {}
    return {
        "function": {
            "name": name if isinstance(name, str) else "",
            "arguments": arguments,
        }
    }


def convert_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convertit les messages OpenAI d'une requête en messages natifs Ollama."""
    converted: list[dict[str, Any]] = []
    names_by_id: dict[str, str] = {}
    for message in messages:
        role = message.get("role")
        if not isinstance(role, str):
            continue
        content, images = _extract_content(message.get("content", ""))
        item: dict[str, Any] = {"role": role, "content": content}
        if images:
            item["images"] = images
        raw_calls = message.get("tool_calls")
        if role == "assistant" and isinstance(raw_calls, list):
            calls = [
                _native_tool_call(call) for call in raw_calls if isinstance(call, dict)
            ]
            if calls:
                # Doc Ollama / correctif Gemma4 (ollama#19044, #18861) : un message
                # assistant porteur de tool_calls a un contenu vide dans l'historique
                # natif ; conserver le texte à côté des tool_calls déclenche une
                # réponse vide (EOS) avec think=false après un résultat d'outil.
                item["content"] = ""
                item["tool_calls"] = calls
                for call in raw_calls:
                    if not isinstance(call, dict):
                        continue
                    call_id = call.get("id")
                    function = call.get("function")
                    name = function.get("name") if isinstance(function, dict) else None
                    if isinstance(call_id, str) and isinstance(name, str):
                        names_by_id[call_id] = name
        if role == "tool":
            call_id = message.get("tool_call_id")
            if isinstance(call_id, str) and call_id in names_by_id:
                item["tool_name"] = names_by_id[call_id]
        converted.append(item)
    return converted


def build_native_payload(
    session: ChatSession,
    *,
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    """Construit le corps ``/api/chat`` natif depuis la session et ses messages."""
    payload: dict[str, Any] = {
        "model": session.model,
        "messages": convert_messages(messages),
        "stream": True,
    }
    think = _native_think(session)
    if think is not None:
        payload["think"] = think
    options: dict[str, Any] = {}
    if session.temperature is not None:
        options["temperature"] = session.temperature
    if session.seed is not None:
        options["seed"] = session.seed
    if session.max_tokens is not None:
        options["num_predict"] = session.max_tokens
    if options:
        payload["options"] = options
    if session.tools:
        payload["tools"] = session.tools
    return payload


def _native_tool_fragments(raw_calls: Any, offset: int = 0) -> list[dict[str, Any]]:
    """Normalise ``message.tool_calls`` natif en fragments d'accumulateur."""
    if not isinstance(raw_calls, list):
        return []
    fragments: list[dict[str, Any]] = []
    for position, call in enumerate(raw_calls):
        if not isinstance(call, dict):
            continue
        function = call.get("function")
        function = function if isinstance(function, dict) else {}
        name = function.get("name")
        raw_arguments = function.get("arguments", {})
        if isinstance(raw_arguments, str):
            arguments = raw_arguments
        elif isinstance(raw_arguments, dict):
            arguments = json.dumps(raw_arguments, ensure_ascii=False)
        else:
            arguments = "{}"
        call_id = call.get("id")
        fragments.append(
            {
                "index": offset + position,
                "id": call_id
                if isinstance(call_id, str) and call_id
                else f"call_{uuid.uuid4().hex[:8]}",
                "name": name if isinstance(name, str) else "",
                "arguments": arguments,
            }
        )
    return fragments


def stream_ollama_native(
    chat_url: str,
    session: ChatSession,
    user_text: str | None = None,
    images: list[ImageRef | ImageFailure] | None = None,
) -> Generator[StreamEvent]:
    """Envoie un tour via ``POST /api/chat`` natif Ollama (streaming NDJSON)."""
    if user_text is None:
        images = []
    elif images is None:
        images = detect_images(user_text)
    session.last_tool_calls = []
    session.last_finish_reason = None
    session.last_reasoning = ""
    if user_text is not None:
        session.history.append(ChatMessage("user", user_text))
    messages = session.messages_payload()
    payload_obj: dict[str, Any] = {"messages": messages}
    _inject_attestation_note(payload_obj)
    valid = [ref for ref in images if isinstance(ref, ImageRef)]
    if valid and user_text is not None:
        messages[-1]["content"] = _multimodal_content(user_text, valid)
    payload = build_native_payload(session, messages=messages)
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        **session.extra_headers,
    }
    if session.token:
        headers["Authorization"] = f"Bearer {session.token}"
    request = urllib.request.Request(
        chat_url, data=body, headers=headers, method="POST"
    )

    state = StreamState()
    done_seen = False
    try:
        with urllib.request.urlopen(request, timeout=session.timeout) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(chunk, dict):
                    continue
                error = chunk.get("error")
                if isinstance(error, str) and error:
                    raise ChatError(f"Erreur Ollama : {error}")
                message = chunk.get("message")
                if isinstance(message, dict):
                    now = time.perf_counter()
                    thinking = message.get("thinking")
                    content = message.get("content")
                    raw_calls = message.get("tool_calls")
                    if isinstance(thinking, str) and thinking:
                        state.record_reasoning(thinking, now)
                        yield StreamEvent("reasoning", thinking)
                    fragments = _native_tool_fragments(
                        raw_calls, offset=len(state.accumulator.completed())
                    )
                    if fragments:
                        state.mark_prefill(now)
                        state.last_event_at = now
                        state.accumulator.add(fragments)
                        for fragment in fragments:
                            arguments = fragment.get("arguments")
                            if arguments:
                                state.mark_event(now)
                                yield StreamEvent(
                                    "tool_call",
                                    str(arguments),
                                    name=str(fragment.get("name") or ""),
                                )
                    if isinstance(content, str) and content:
                        state.record_content(content, now)
                        yield StreamEvent("content", content)
                if chunk.get("done") is True:
                    done_seen = True
                    prompt_eval = chunk.get("prompt_eval_count")
                    completion_eval = chunk.get("eval_count")
                    state.set_usage(
                        prompt_eval if isinstance(prompt_eval, int) else None,
                        completion_eval if isinstance(completion_eval, int) else None,
                    )
                    raw_reason = chunk.get("done_reason")
                    candidate = raw_reason if isinstance(raw_reason, str) else "stop"
                    state.finish_reason = (
                        "tool_calls"
                        if state.accumulator.completed() and candidate != "length"
                        else candidate
                    )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ChatError(f"Erreur HTTP {exc.code} : {detail}") from exc
    except urllib.error.URLError as exc:
        raise ChatError(f"Serveur injoignable ({chat_url}) : {exc.reason}") from exc
    finally:
        session.last_reasoning = state.reasoning_text()

    if state.finish_reason is None:
        state.finish_reason = "tool_calls" if state.accumulator.completed() else "stop"
    state.finalize(session, images=images, allow_empty=done_seen)
