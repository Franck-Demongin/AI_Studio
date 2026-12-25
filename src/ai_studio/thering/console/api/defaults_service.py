"""Service d'application du changement de défaut (PRD-028/TICKET-03).

Orchestre validation catalogue, politique thinking, confirmation, persistance
atomique et cycle de vie serveur, hors endpoint HTTP.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ai_studio.core.providers import (
    ProviderConfigError,
    normalize_thinking_value,
    write_text_atomic,
)
from ai_studio.thering.console.api import providers_api
from ai_studio.thering.console.api.config import invalidate_thinking_cache


def change_default_inference(
    provider: str,
    model: str,
    *,
    thinking: bool | str | None = None,
    thinking_provided: bool = False,
    confirm_close_preexisting: bool = False,
    inference: Any,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Valide, persiste et applique un changement de défaut provider/modèle/thinking.

    La persistance atomique intervient avant l'effet de bord serveur ; si
    l'application du cycle de vie échoue, le fichier settings est restauré.

    Returns:
        ``{"requires_confirmation": True, ...}`` si une confirmation opérateur est
        requise, sinon ``{"requires_confirmation": False, ...}``.

    Raises:
        KeyError: provider inconnu.
        ProviderConfigError: sélection ou thinking invalide, persistance impossible.
        ProviderUnavailableError: provider hors ligne ou échec de bascule/fermeture.
    """
    current_validation = (
        validation
        if validation is not None
        else providers_api.validate_default_selection(provider, model)
    )
    provider_id = str(current_validation["provider"]).strip()
    model_id = str(current_validation["model"]).strip()
    thinking_payload = current_validation.get("thinking") or {}
    values = thinking_payload.get("values") or []
    supported = bool(thinking_payload.get("supported"))
    update_thinking = thinking_provided
    target_thinking: str | None = None
    if update_thinking and thinking is not None:
        normalized = normalize_thinking_value(thinking)
        if normalized is None or not supported or normalized not in values:
            possible = ", ".join(str(value) for value in values) or "aucune"
            raise ProviderConfigError(
                f"valeur de thinking {thinking!r} non supportée pour "
                f"{provider_id}/{model_id} — valeurs possibles : {possible}"
            )
        target_thinking = normalized
    elif not update_thinking:
        # Changement de provider/modèle sans thinking explicite : un ancien
        # default_thinking devenu incompatible est effacé atomiquement.
        current_spec = current_validation.get("spec")
        existing = getattr(current_spec, "default_thinking", None)
        if existing is not None and (not supported or existing not in values):
            update_thinking = True
            target_thinking = None

    plan = inference.default_change_plan(provider_id, model_id)
    if plan.get("requires_confirmation") and not confirm_close_preexisting:
        return {
            "requires_confirmation": True,
            "message": plan.get("message", "confirmation requise"),
            "provider": provider_id,
            "model": model_id,
        }

    settings_path: Path = providers_api.PROVIDERS_SETTINGS_PATH
    existed = settings_path.exists()
    original_text: str | None = None
    if existed:
        try:
            original_text = settings_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ProviderConfigError(
                f"settings illisible ({settings_path}) : {exc}"
            ) from exc

    providers_api.persist_default_inference(
        provider_id,
        model_id,
        path=settings_path,
        default_thinking=target_thinking,
        update_thinking=update_thinking,
    )
    model_changed = bool(plan.get("model_changed", True))
    try:
        inference.apply_default_change(
            provider_id,
            model_id,
            confirm_close_preexisting=confirm_close_preexisting,
            model_changed=model_changed,
        )
    except Exception as exc:
        try:
            if original_text is None:
                settings_path.unlink(missing_ok=True)
            else:
                write_text_atomic(settings_path, original_text)
        except Exception as rollback_exc:  # noqa: BLE001 — remonté en erreur explicite
            raise ProviderConfigError(
                f"échec application ({exc}) et restauration settings impossible "
                f"({rollback_exc})"
            ) from exc
        raise
    invalidate_thinking_cache()
    return {
        "requires_confirmation": False,
        "provider": provider_id,
        "model": model_id,
    }
