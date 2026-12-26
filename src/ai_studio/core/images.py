"""Brique images/multimodal : détection, contenu OpenAI, attestations.

Domaine extrait de :mod:`ai_studio.katia.chat` (PRD-007, structure C) : détection
des chemins d'image dans une question (logique pure), construction du contenu
multimodal OpenAI (data URI), et attestations d'images (PRD-003) — bloc
``<image_attestation>`` et note système built-in.

Aucune dépendance interne : stdlib uniquement ; ce module n'importe ni
:mod:`ai_studio.katia.chat`, ni :mod:`ai_studio.katia.cli`, ni aucune autre brique.
"""

import base64
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Vision : détection et validation des chemins d'image (logique pure).
# ---------------------------------------------------------------------------

#: Formats d'image acceptés par le modèle (PRD-002 §6 n°4 ; gif/bmp exclus).
SUPPORTED_IMAGE_FORMATS = ("png", "jpg", "jpeg", "webp")

#: Extensions reconnues par la détection (les non supportées produisent une
#: erreur explicite plutôt qu'un silence).
_RECOGNIZED_IMAGE_EXTS = ("png", "jpe?g", "webp", "gif", "bmp")

#: Un candidat est un chemin se terminant par une extension image (insensible
#: à la casse).
_IMAGE_EXT_RE = re.compile(
    r"\.(" + "|".join(_RECOGNIZED_IMAGE_EXTS) + r")$", re.IGNORECASE
)

#: Toute occurrence d'extension image dans un texte (sans ancrage en fin).
_EXT_ANY_RE = re.compile(
    r"\.(" + "|".join(_RECOGNIZED_IMAGE_EXTS) + r")\b", re.IGNORECASE
)

#: Tokens (runs de caractères non espaces) d'une question.
_TOKEN_RE = re.compile(r"\S+")

#: Préfixe d'un chemin absolu Windows (lecteur ``X:\``/``X:/`` ou UNC ``\\``).
_WIN_ABS_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")

#: Lettre de lecteur Windows (``C:``), y compris chemin relatif au lecteur.
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class ImageRef:
    """Image référencée par une question : chemin validé + format normalisé.

    Attributes:
        path: Chemin résolu (``~`` développé) vers le fichier image.
        format: Extension normalisée en minuscules, sans point.
    """

    path: Path
    format: str


@dataclass(frozen=True)
class ImageFailure:
    """Candidat image rejeté à la détection, avec motif déterministe (PRD-003).

    Attributes:
        candidate: Chaîne brute détectée dans la question.
        path: Chemin résolu (``~`` développé), même si le fichier est absent.
        format: Extension normalisée détectée (ex. ``gif``).
        reason: Motif lisible, repris tel quel dans l'attestation.
    """

    candidate: str
    path: Path
    format: str
    reason: str


def _is_pathish(token: str) -> bool:
    """Vrai si le token ressemble à un chemin (séparateur, lecteur ou ``~``)."""
    return (
        "/" in token
        or token.startswith("~")
        or "\\" in token
        or _WIN_DRIVE_RE.match(token) is not None
    )


def _inspect_candidate(candidate: str) -> ImageRef | ImageFailure:
    """Valide un candidat chemin d'image sans lever d'exception.

    Args:
        candidate: Chaîne brute se terminant par une extension image reconnue.

    Returns:
        :class:`ImageRef` (chemin résolu, format normalisé) si le chemin est
        valide ; :class:`ImageFailure` avec un motif déterministe sinon
        (format non supporté, fichier absent ou illisible).
    """
    match = _IMAGE_EXT_RE.search(candidate)
    assert match is not None  # garantis par les appelants
    ext = match.group(1).lower()
    path = Path(candidate).expanduser()
    if ext not in SUPPORTED_IMAGE_FORMATS:
        supported = ", ".join(SUPPORTED_IMAGE_FORMATS)
        return ImageFailure(
            candidate=candidate,
            path=path,
            format=ext,
            reason=f"format d'image non supporté : « {candidate} » (supportés : {supported})",
        )
    if not path.is_file():
        return ImageFailure(
            candidate=candidate,
            path=path,
            format=ext,
            reason=f"image introuvable : « {candidate} »",
        )
    if not os.access(path, os.R_OK):
        return ImageFailure(
            candidate=candidate,
            path=path,
            format=ext,
            reason=f"image illisible : « {candidate} »",
        )
    return ImageRef(path=path, format=ext)


def detect_images(question: str) -> list[ImageRef | ImageFailure]:
    """Détecte les chemins d'image présents dans une question.

    Deux règles, dans cet ordre :

    1. La question entière (espaces et guillemets retirés) **commence** par
       ``/``, ``~``, ``.`` ou un chemin absolu Windows (lecteur ``X:\\`` ou UNC
       ``\\\\``) et se termine par une extension image — couvre les chemins
       contenant des espaces collés tels quels ;
    2. Sinon, balayage des occurrences d'extension : pour chaque occurrence,
       le plus court candidat (du token terminal vers le début) qui **existe
       sur disque** est retenu — cela reconstruit les chemins à espaces noyés
       en milieu de phrase ; à défaut de candidat existant, un candidat
       « pathish » absent produit un échec typé (motif explicite).

    Un « .png » isolé dans du texte (sans séparateur de chemin, sans fichier
    homonyme) n'est jamais détecté : pas de faux positif sur la discussion de
    formats.

    Args:
        question: Texte saisi par l'utilisateur.

    Returns:
        Un résultat par candidat détecté, dans l'ordre : :class:`ImageRef`
        (valide) ou :class:`ImageFailure` (motif déterministe). Aucune
        exception n'est levée : le tour poursuit, l'échec est attesté
        (PRD-003).
    """
    stripped = question.strip().strip("'\"")
    is_absolute = stripped.startswith(("/", "~", ".")) or (
        _WIN_ABS_RE.match(stripped) is not None
    )
    if is_absolute and _IMAGE_EXT_RE.search(stripped):
        return [_inspect_candidate(stripped)]
    results: list[ImageRef | ImageFailure] = []
    tokens = [(m.start(), m.end()) for m in _TOKEN_RE.finditer(question)]
    for match in _EXT_ANY_RE.finditer(question):
        end = match.end()
        found: str | None = None
        missing: str | None = None
        for start, _token_end in reversed(tokens):
            if start >= end:
                continue
            candidate = question[start:end].strip().strip("'\"")
            if not candidate or not _IMAGE_EXT_RE.search(candidate):
                continue
            path = Path(candidate).expanduser()
            if path.is_file():
                found = candidate
                break
            if _is_pathish(candidate) and missing is None:
                missing = candidate
        if found is not None:
            result = _inspect_candidate(found)
            if result not in results:
                results.append(result)
        elif missing is not None:
            failure = _inspect_candidate(missing)
            if failure not in results:
                results.append(failure)
    return results


#: MIME correspondant à chaque format d'image supporté (data URI OpenAI).
_IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def _data_uri(image: ImageRef) -> str:
    """Encode une image validée en data URI base64 (format ``image_url`` OpenAI).

    Args:
        image: Image validée par :func:`detect_images` (fichier lisible).

    Returns:
        Chaîne ``data:<mime>;base64,<payload>``.
    """
    encoded = base64.b64encode(image.path.read_bytes()).decode("ascii")
    return f"data:{_IMAGE_MIME[image.format]};base64,{encoded}"


def _multimodal_content(question: str, images: list[ImageRef]) -> list[dict[str, Any]]:
    """Construit le contenu multimodal OpenAI d'un message utilisateur.

    Args:
        question: Texte saisi (transmis tel quel, chemin compris).
        images: Images validées à joindre au message.

    Returns:
        Liste ``[{"type": "text", ...}, {"type": "image_url", ...}]``.
    """
    content: list[dict[str, Any]] = [{"type": "text", "text": question}]
    for image in images:
        content.append({"type": "image_url", "image_url": {"url": _data_uri(image)}})
    return content


# ---------------------------------------------------------------------------
# Attestation d'images (PRD-003) : bloc système + note built-in.
# ---------------------------------------------------------------------------

#: Note système built-in (PRD-003 §2.2) : texte figé, constant dans la session
#: (stabilité du cache préfixe), injectée dans le message ``system`` en tête de
#: toute requête émise par :func:`send_events`.
_ATTESTATION_NOTE = """Note système — attestations d'images :
- Certains messages assistant commencent par un bloc <image_attestation> : c'est
  un enregistrement généré par le système (jamais par toi), qui atteste qu'une
  ou plusieurs images ont bien été transmises et analysées — ou non — à ce tour.
- Interdiction formelle : ne génère jamais toi-même un bloc
  <image_attestation>, même partiel ou imité.
- Si un bloc indique status="error" pour une image : accuse l'erreur et sa
  raison, et ne décris ni n'invente aucun contenu de cette image ; réponds au
  reste de la question le cas échéant, sans jamais toucher au contenu image."""


def _escape_attr(value: str) -> str:
    """Échappe une valeur d'attribut XML (``&``, ``<``, ``"``).

    Args:
        value: Valeur brute (chemin, format, motif).

    Returns:
        Valeur sûre dans un attribut entre guillemets doubles.
    """
    return value.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def _build_attestation_block(images: list[ImageRef | ImageFailure]) -> str:
    """Construit le bloc d'attestation ``<image_attestation>`` (PRD-003 §2.1).

    Format figé : ouverture, un élément ``<image>`` par image détectée dans
    l'ordre de détection, fermeture. ``status="encoded"`` pour une image
    valide ; ``status="error"`` + ``reason`` pour un échec (PRD-003 TICKET-02).
    Fait historique figé à l'instant T : ni horodatage, ni hash (décision
    utilisateur 2026-12-13).

    Args:
        images: Résultats de détection de ce tour (valides ou échecs), dans
            l'ordre de détection.

    Returns:
        Bloc multiline, préfixé au ``content`` assistant stocké.
    """
    lines = ["<image_attestation>"]
    for item in images:
        path = _escape_attr(str(item.path))
        fmt = _escape_attr(item.format)
        if isinstance(item, ImageRef):
            lines.append(f'<image path="{path}" format="{fmt}" status="encoded"/>')
        else:
            reason = _escape_attr(item.reason)
            lines.append(
                f'<image path="{path}" format="{fmt}"'
                f' status="error" reason="{reason}"/>'
            )
    lines.append("</image_attestation>")
    return "\n".join(lines)


def _inject_attestation_note(payload_obj: dict[str, Any]) -> None:
    """Assure la note built-in dans le message ``system`` en tête du payload.

    Fusion avec le prompt utilisateur s'il existe (utilisateur d'abord, note
    ensuite, un seul message ``system`` en tête) ; sinon insertion d'un
    ``system`` dédié en position 0. Présente dès la première requête, quelle
    que soit la présence d'images (invariance = stabilité du cache préfixe).

    Args:
        payload_obj: Corps de requête, muté en place (clé ``messages``).
    """
    messages = payload_obj["messages"]
    if messages and messages[0]["role"] == "system":
        messages[0]["content"] = f"{messages[0]['content']}\n\n{_ATTESTATION_NOTE}"
    else:
        messages.insert(0, {"role": "system", "content": _ATTESTATION_NOTE})
