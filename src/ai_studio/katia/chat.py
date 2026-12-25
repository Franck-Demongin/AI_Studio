"""Façade publique du client de chat de KatIA (ré-exports).

Module de transition issu du refactor de structure (PRD-007, structure C) :
toute la logique vit dans les briques de :mod:`ai_studio.core`
(:mod:`~ai_studio.core.images`, :mod:`~ai_studio.core.sessions`,
:mod:`~ai_studio.core.client`, :mod:`~ai_studio.core.settings`,
:mod:`~ai_studio.core.contracts`). Ce module ne contient **aucune logique** :
uniquement des ré-exports, pour que l'API publique (``ChatSession``,
``ChatError``, etc.) reste stable pour :mod:`ai_studio.katia.cli` et les tests.
"""

import urllib.request  # noqa: F401 — façade : les tests patchent chat.urllib.request.urlopen

from ai_studio.core.client import (
    ModelInfo,
    PhaseStats,
    StreamEvent,
    current_model_id,
    extract_reasoning,
    list_models,
    load_model,
    send_events,
)
from ai_studio.core.contracts import (
    DEFAULT_MAX_HISTORY,
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_S,
    DEFAULT_URL,
    ChatError,
    ChatMessage,
    ChatSession,
    ChatStats,
    extract_delta,
    extract_message,
    extract_usage,
    sse_chunks,
)
from ai_studio.core.images import (  # noqa: F401 — façade : ré-exports (tests)
    _ATTESTATION_NOTE,
    SUPPORTED_IMAGE_FORMATS,
    ImageFailure,
    ImageRef,
    _build_attestation_block,
    _data_uri,
    _inject_attestation_note,
    _multimodal_content,
    detect_images,
)
from ai_studio.core.sessions import (
    DEFAULT_CHATS_DIR,
    SavedChatInfo,
    chat_path,
    list_sessions,
    load_session,
    save_session,
)
from ai_studio.core.settings import apply_setting, get_settings_defaults

__all__ = [
    "DEFAULT_CHATS_DIR",
    "DEFAULT_MAX_HISTORY",
    "DEFAULT_MODEL",
    "DEFAULT_TIMEOUT_S",
    "DEFAULT_URL",
    "SUPPORTED_IMAGE_FORMATS",
    "ChatError",
    "ChatMessage",
    "ChatSession",
    "ChatStats",
    "ImageFailure",
    "ImageRef",
    "ModelInfo",
    "PhaseStats",
    "SavedChatInfo",
    "StreamEvent",
    "apply_setting",
    "chat_path",
    "current_model_id",
    "detect_images",
    "extract_delta",
    "extract_message",
    "extract_reasoning",
    "extract_usage",
    "get_settings_defaults",
    "list_models",
    "list_sessions",
    "load_model",
    "load_session",
    "save_session",
    "send_events",
    "sse_chunks",
]
