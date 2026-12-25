"""Tests de la persistance inter-runs (ETUDE-003 étape 1, hors produit).

Couvre l'aller-retour sérialisation/rechargement (messages simples et
porteurs de tool_calls), la croissance monotone et l'échec fermé sur fichier
absent ou corrompu. Aucun test ne touche le serveur ni la VRAM.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.core.contracts import ChatMessage
from ai_studio.thering.runtime.persistence import (
    PersistenceError,
    load_history,
    save_history,
)


def test_aller_retour_messages_simple(tmp_path: Path) -> None:
    """Un historique simple survit à l'aller-retour, ordre et rôles conservés."""
    chemin = tmp_path / "history.jsonl"
    messages = [
        ChatMessage("system", "règles"),
        ChatMessage("user", "mission"),
        ChatMessage("assistant", "je commence"),
    ]
    save_history(chemin, messages)
    assert chemin.is_file()
    recharge = load_history(chemin)
    assert [(m.role, m.content) for m in recharge] == [
        (m.role, m.content) for m in messages
    ]
    assert all(m.tool_calls is None for m in recharge)


def test_aller_retour_tool_calls(tmp_path: Path) -> None:
    """tool_calls et tool_call_id sont préservés (format OpenAI)."""
    chemin = tmp_path / "history.jsonl"
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "post_forum", "arguments": '{"content": "salut"}'},
    }
    messages = [
        ChatMessage("user", "mission"),
        ChatMessage("assistant", "", tool_calls=[call]),
        ChatMessage("tool", "Posté (seq 1).", tool_call_id="c1"),
    ]
    save_history(chemin, messages)
    recharge = load_history(chemin)
    assert recharge[1].tool_calls == [call]
    assert recharge[2].tool_call_id == "c1"
    assert recharge[2].content == "Posté (seq 1)."


def test_croissance_monotone(tmp_path: Path) -> None:
    """Réécrire un historique augmenté ne perd jamais les messages précédents."""
    chemin = tmp_path / "history.jsonl"
    base = [ChatMessage("user", "mission"), ChatMessage("assistant", "bonjour")]
    save_history(chemin, base)
    complete = base + [
        ChatMessage("user", "continue"),
        ChatMessage("assistant", "suite"),
    ]
    save_history(chemin, complete)
    recharge = load_history(chemin)
    assert len(recharge) == 4
    assert [m.content for m in recharge] == ["mission", "bonjour", "continue", "suite"]


def test_charge_absent_echoue_ferme(tmp_path: Path) -> None:
    """Un fichier absent lève PersistenceError (pas de repli silencieux)."""
    with pytest.raises(PersistenceError):
        load_history(tmp_path / "invisible.jsonl")


def test_charge_corrompu_echoue_ferme(tmp_path: Path) -> None:
    """JSON invalide, rôle inconnu ou content non-chaîne : PersistenceError."""
    chemin = tmp_path / "history.jsonl"
    chemin.write_text(
        '{"role": "user", "content": "ok"}\n{pas du json}\n', encoding="utf-8"
    )
    with pytest.raises(PersistenceError):
        load_history(chemin)
    chemin.write_text('{"role": "admin", "content": "x"}\n', encoding="utf-8")
    with pytest.raises(PersistenceError):
        load_history(chemin)
    chemin.write_text('{"role": "user", "content": 42}\n', encoding="utf-8")
    with pytest.raises(PersistenceError):
        load_history(chemin)


def test_lignes_vides_ignores(tmp_path: Path) -> None:
    """Les lignes vides sont ignorées (tolérance), pas les lignes invalides."""
    chemin = tmp_path / "history.jsonl"
    chemin.write_text(
        '\n{"role": "user", "content": "a"}\n\n{"role": "assistant", "content": "b"}\n\n',
        encoding="utf-8",
    )
    recharge = load_history(chemin)
    assert [m.content for m in recharge] == ["a", "b"]


# ---------------------------------------------------------------------------
# Persistance atomique (PRD-024/T03)
# ---------------------------------------------------------------------------


def test_echec_remplacement_laisse_ancien_fichier_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un échec de `os.replace` ne corrompt pas la cible ni ne laisse de temporaire."""
    import os

    chemin = tmp_path / "history.jsonl"
    save_history(chemin, [ChatMessage("user", "ancien")])

    def boom(src: object, dst: object) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        save_history(chemin, [ChatMessage("user", "nouveau")])

    assert [m.content for m in load_history(chemin)] == ["ancien"]
    assert list(tmp_path.iterdir()) == [chemin]


def test_echec_en_cours_d_ecriture_laisse_ancien_fichier_intact(tmp_path: Path) -> None:
    """Un échec pendant la sérialisation supprime le temporaire et garde l'ancien."""
    chemin = tmp_path / "history.jsonl"
    save_history(chemin, [ChatMessage("user", "ancien")])

    class Broken:
        @property
        def role(self) -> str:
            raise RuntimeError("message cassé")

        @property
        def content(self) -> str:
            return "x"

        @property
        def tool_calls(self) -> None:
            return None

        @property
        def tool_call_id(self) -> None:
            return None

    with pytest.raises(RuntimeError):
        save_history(
            chemin,
            [ChatMessage("user", "ok"), Broken()],  # type: ignore[list-item]
        )

    assert [m.content for m in load_history(chemin)] == ["ancien"]
    assert list(tmp_path.iterdir()) == [chemin]


def test_ecritures_concurrentes_fichiers_distincts(tmp_path: Path) -> None:
    """Chaque agent écrit son propre fichier : aucune interférence entre fils."""
    from threading import Barrier, Thread

    barriers = Barrier(4)

    def save(index: int) -> None:
        barriers.wait()
        messages = [
            ChatMessage("user", "mission"),
            ChatMessage("assistant", f"réponse {index}"),
        ]
        save_history(tmp_path / f"history-a{index}.jsonl", messages)

    threads = [Thread(target=save, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    for index in range(4):
        reloaded = load_history(tmp_path / f"history-a{index}.jsonl")
        assert [m.content for m in reloaded] == ["mission", f"réponse {index}"]
