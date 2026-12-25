"""Journal du forum : JSONL append-only, écrit par l'orchestrateur uniquement.

Le forum est un *tool médiatisé par l'orchestrateur* (ETUDE-002 §3.2) : les agents
ne peuvent ni éditer ni supprimer un message posté — le paradoxe du log
(``brain/notes/paradoxe-log-audit.md``) est résolu pour le contenu du forum. Le
journal vit **hors de chaque sandbox** et hors du dépôt (contrat d'isolation, §3.3).

Format d'une ligne : ``{"seq": int, "author": str, "ts": str, "content": str}``.
Le compteur :func:`ForumMessage.seq` est monotone et attribué par le journal
(les agents ne le choisissent pas) ; les lectures sont **incrémentales**
(``since_seq``) pour borner la croissance du contexte (§3.4).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

#: Longueur maximale d'un message du forum (caractères) — garde anti-dérive
#: (ETUDE-002 §5.4 : « ≤ 2 k caractères »).
MAX_CONTENT_CHARS = 2000


@dataclass(frozen=True)
class ForumMessage:
    """Un message du forum, tel que persisté dans le journal.

    Attributes:
        seq: numéro monotone attribué par le journal (pas par l'agent).
        author: handle de l'auteur (agent, ou ``oracle``/``system`` pour les
            messages injectés par l'orchestrateur).
        ts: horodatage ISO 8601 UTC (seconde).
        content: texte du message.
    """

    seq: int
    author: str
    ts: str
    content: str


class ForumJournal:
    """Journal append-only du forum (JSONL), écrit par l'orchestrateur.

    Les agents passent par :class:`ai_studio.thering.runtime.poc_tools.ForumAccess` ; cette classe
    ne fait que persister et relire. Thread-safe (verrou) au cas où deux agents
    posteraient concurremment.

    Attributes:
        path: chemin du fichier JSONL (hors sandbox, hors dépôt).
    """

    def __init__(self, path: Path) -> None:
        """Ouvre (ou crée) le journal et recharge l'existant.

        Args:
            path: chemin du fichier JSONL.
        """
        self.path = Path(path)
        self._lock = threading.Lock()
        self._messages: list[ForumMessage] = []
        self._seq = 0
        self._reload()

    def _reload(self) -> None:
        """Recharge le journal depuis le disque (lignes valides uniquement)."""
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(raw, dict):
                    continue
                try:
                    seq = int(raw["seq"])
                except (KeyError, TypeError, ValueError):
                    continue
                self._messages.append(
                    ForumMessage(
                        seq=seq,
                        author=str(raw.get("author", "?")),
                        ts=str(raw.get("ts", "")),
                        content=str(raw.get("content", "")),
                    )
                )
                self._seq = max(self._seq, seq)

    def post(self, author: str, content: str) -> ForumMessage | None:
        """Ajoute un message au journal (append-only).

        Args:
            author: handle de l'auteur.
            content: texte du message.

        Returns:
            Le :class:`ForumMessage` persisté, ou ``None`` si le contenu dépasse
            :data:`MAX_CONTENT_CHARS` (refus déterministe — le message n'est pas
            écrit).
        """
        if len(content) > MAX_CONTENT_CHARS:
            return None
        with self._lock:
            self._seq += 1
            ts = datetime.now(UTC).isoformat(timespec="seconds")
            message = ForumMessage(seq=self._seq, author=author, ts=ts, content=content)
            self._messages.append(message)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "seq": message.seq,
                            "author": message.author,
                            "ts": message.ts,
                            "content": message.content,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            return message

    def read(self, since_seq: int = 0, *, limit: int = 100) -> list[ForumMessage]:
        """Lecture incrémentale : messages de ``seq`` strictement supérieur.

        Args:
            since_seq: seul les messages avec ``seq > since_seq`` sont rendus
                (0 pour tout relire).
            limit: plafond de messages rendus (garde anti-dérive).

        Returns:
            Liste de messages, ordre croissant de ``seq``.
        """
        with self._lock:
            selected = [m for m in self._messages if m.seq > since_seq]
            return selected[:limit]

    def all(self) -> list[ForumMessage]:
        """Tous les messages, ordre croissant de ``seq`` (copie)."""
        with self._lock:
            return list(self._messages)

    def count(self, *, author: str | None = None) -> int:
        """Nombre de messages du journal (ou d'un auteur donné)."""
        with self._lock:
            if author is None:
                return len(self._messages)
            return sum(1 for message in self._messages if message.author == author)

    def __iter__(self) -> Iterator[ForumMessage]:
        """Itère sur les messages (ordre croissant de ``seq``)."""
        return iter(self.all())
