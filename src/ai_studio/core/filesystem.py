"""Confinement filesystem pour les tools de l'agent (PRD-013, TICKET-01).

Module-feuille du graphe de dépendances (gabarit :mod:`ai_studio.core.tavily`)
: stdlib pure, zéro nouvelle dépendance. Fournit les primitives de confinement
applicatif utilisées par les tools filesystem (lecture TICKET-03, écriture
TICKET-05) :

- :func:`safe_resolve` — résolution d'un chemin utilisateur fourni par le
  modèle contre la racine de la sandbox, avec confinement **par composants**
  (jamais de préfixe texte), refus des absolus/``~``/``..``, des symlinks
  sortants et des symlinks dangling, plus la deny-list d'accès ;
- :func:`is_binary` / :func:`is_binary_path` — détection binaire (octet NUL /
  échec de décodage) → refus explicite ;
- :func:`walk_bounded` — parcours d'arborescence borné (skips des arbres
  bruyants, deny-list, revalidation de chaque symlink, plafond d'entrées) ;
- :func:`read_text_bounded` — lecture d'un fichier texte bornée en octets.

Motif de confinement (convergence Spring AI / MCP / Pydantic AI, cf. note brain
``sandboxing-fichiers-agents``) : trois couches dans l'ordre — (1) rejet des
composants ``..`` bruts avant normalisation ; (2) containment par composants sur
le chemin résolu (:meth:`pathlib.Path.relative_to` / :attr:`~pathlib.Path.parents`,
**jamais** ``startswith`` — un préfixe texte laisse passer ``/tmp/workspace-evil``
pour une racine ``/tmp/workspace``) ; (3) résolution des symlinks, dangling
toujours refusés. Les entrées de parcours récursif sont revalidées une à une.

Piège résiduel assumé : **TOCTOU** (vérifier puis utiliser — un symlink peut
être permuté entre les deux). Acceptable en CLI local mono-utilisateur ; le
durcissement (``O_NOFOLLOW``, ``openat2(RESOLVE_BENEATH)``, Landlock) change
d'étage (couche OS, hors périmètre PRD-013 §2).

**TICKET-02 (PRD-013 §3.5, §5.1)** : ce module porte aussi la validation
fail-closed de la racine sandbox (``[sandbox] root`` du fichier de settings,
lus en lecture seule) et l'enregistrement conditionnel des tools
(:func:`enregistrer_fs`, gabarit :func:`ai_studio.core.tavily.enregistrer_web`) :
racine absente ou invalide → **aucun tool exposé au modèle** (indication
discrète laissée à l'appelant). La règle intangible du composant caché (§5.1 —
pas de ``~/.ssh`` ni des répertoires de config/état de l'application) est appliquée ici.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ai_studio.core.settings import chats_dir, runs_dir, settings_path
from ai_studio.core.tools import ToolRegistry, ToolSpec

#: Plafond de lecture d'un fichier texte (octets) — garde contre les gros
#: fichiers (poids exclus du repo ; PRD §3.4 « plafond ~1 Mi »).
MAX_READ_BYTES = 1_048_576

#: Plafond d'entrées parcourues par :func:`walk_bounded` (garde anti-dérive).
MAX_WALK_ENTRIES = 10_000

#: Composants de chemin refusés (deny-list d'accès, PRD §3.4) : correspondance
#: **exacte** d'un composant. `.env` contient `TAVILY_API_KEY` au repo (risque
#: réel) ; `.git` est un dépôt ; `id_rsa` une clé SSH ; `secrets`/`credentials`
#: des conventions de dépôt de secrets. Liste extensible.
_DENY_COMPONENTS = frozenset({".env", ".git", "secrets", "credentials", "id_rsa"})

#: Suffixes de fichier refusés (deny-list d'accès, PRD §3.4) : certificats et
#: clés privées. Correspondance sur le nom du fichier (dernier composant).
_DENY_SUFFIXES = (".pem", ".key")

#: Répertoires ignorés par :func:`walk_bounded` (arbres bruyants / lourds,
#: PRD §3.4) : poids exclus du repo, inutiles à la recherche agent.
_WALK_SKIP_DIRS = frozenset({".venv", "__pycache__", "node_modules"})

#: Suffixes de fichiers ignorés par :func:`walk_bounded` (poids exclus du repo).
_WALK_SKIP_SUFFIXES = (".gguf",)


class SandboxError(Exception):
    """Erreur de confinement filesystem ; message déterministe.

    Traduite en résultat lisible par les tools (contrat
    :meth:`ai_studio.core.tools.ToolRegistry.execute`) : aucune exception brute
    ne doit fuir vers la boucle agent.
    """


class OutsideSandbox(SandboxError):
    """Chemin hors de la sandbox (absolu, ``~``, ``..``, symlink sortant,
    dangling, ou non-contenu par la racine)."""


class DeniedPath(SandboxError):
    """Chemin refusé par la deny-list d'accès (PRD §3.4)."""


def _a_traversal(user_path: str) -> bool:
    """Détecte un composant ``..`` brut (avant toute normalisation).

    Sépare sur les deux séparateurs de chemin (``/`` POSIX et ``\\`` défensif) ;
    bloque `/allowed/../etc/passwd` avant même toute résolution.

    Args:
        user_path: chemin tel que fourni par le modèle.

    Returns:
        `True` si au moins un composant vaut ``..``.
    """
    return ".." in user_path.replace("\\", "/").split("/")


def _est_dans(root_real: Path, candidate: Path) -> bool:
    """Teste le containment par composants (jamais de préfixe texte).

    Args:
        root_real: racine de la sandbox, résolue (symlinks suivis).
        candidate: chemin résolu à tester.

    Returns:
        `True` si ``candidate`` est la racine elle-même ou un descendant strict.
    """
    return candidate == root_real or root_real in candidate.parents


def _verifier_deny_list(rel: Path) -> None:
    """Lève :class:`DeniedPath` si un composant interne frappe la deny-list.

    La deny-list porte sur la partie du chemin **interne à la sandbox** (composants
    relatifs à la racine) : la racine elle-même (``rel`` vide) n'est pas refusée.

    Args:
        rel: chemin résolu relatif à la racine (``Path()`` si racine).

    Raises:
        DeniedPath: si un composant est deny-listé ou si le nom de fichier porte
            un suffixe refusé (``.pem``/``.key``).
    """
    if not rel.parts:
        return
    for part in rel.parts:
        if part in _DENY_COMPONENTS:
            raise DeniedPath(f"chemin refusé (deny-list) : {rel}")
    if rel.name.endswith(_DENY_SUFFIXES):
        raise DeniedPath(f"chemin refusé (deny-list) : {rel}")


def safe_resolve(root: Path, user_path: str) -> Path:
    """Résout un chemin utilisateur contre la racine de la sandbox.

    Confinement applicatif en trois couches (motif de convergence MCP / Spring AI
    / Pydantic AI) : rejet des absolus/``~``/``..`` **avant** normalisation ;
    jonction puis résolution des symlinks ; containment **par composants** sur le
    chemin résolu ; refus des symlinks dangling ; deny-list d'accès sur la partie
    interne. Toute violation lève une erreur déterministe (jamais de chemin hors
    sandbox renvoyé).

    Args:
        root: racine de la sandbox (résolue ou non — elle est résolue ici).
        user_path: chemin relatif fourni par le modèle (interdits : absolu,
            ``~``, ``..``).

    Returns:
        Le chemin résolu, contenu par la racine (la racine elle-même est acceptée).

    Raises:
        OutsideSandbox: chemin absolu, ``~``, traversée ``..``, symlink dangling,
            symlink sortant, ou non-contenu par la racine.
        DeniedPath: chemin deny-listé (PRD §3.4).
    """
    if not user_path:
        raise OutsideSandbox("chemin vide")
    if os.path.isabs(user_path) or user_path.startswith("~"):
        raise OutsideSandbox(
            f"chemin refusé (absolu ou « ~ » interdit) : {user_path!r}"
        )
    if _a_traversal(user_path):
        raise OutsideSandbox(f"chemin refusé (traversée « .. ») : {user_path!r}")

    root_real = root.resolve()
    candidate = Path(os.path.normpath(os.path.join(root_real, user_path)))

    # Symlink dangling : le lien existe mais sa cible n'existe pas → refus.
    if candidate.is_symlink() and not candidate.exists():
        raise OutsideSandbox(f"symlink dangling refusé : {user_path!r}")

    real = candidate.resolve()
    if not _est_dans(root_real, real):
        # Message générique : ne divulgue **jamais** la cible résolue (le refus
        # ne doit pas devenir un canal d'information cartographiant l'hôte —
        # contrat de la docstring : « jamais de chemin hors sandbox renvoyé »).
        raise OutsideSandbox("chemin refusé (résout hors de la sandbox)")

    rel = real.relative_to(root_real) if real != root_real else Path()
    _verifier_deny_list(rel)
    return real


def is_binary(data: bytes) -> bool:
    """Détecte un contenu binaire (octet NUL ou décodage UTF-8 échoué).

    Args:
        data: octets lus (ou échantillon).

    Returns:
        `True` si le contenu est binaire (refus d'exploitation texte).
    """
    if b"\x00" in data:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def is_binary_path(path: Path, *, sample: int = 8192) -> bool:
    """Détecte si un fichier est binaire en échantillonnant ses premiers octets.

    Args:
        path: fichier à tester (déjà résolu par :func:`safe_resolve`).
        sample: nombre d'octets à échantillonner (défaut 8192).

    Returns:
        `True` si le fichier est binaire. Un fichier illisible renvoie `False`
        (l'erreur de lecture est laissée à l'appelant).
    """
    try:
        with path.open("rb") as fh:
            entete = fh.read(sample)
    except OSError:
        return False
    return is_binary(entete)


def _symlink_sortant(root_real: Path, link: Path) -> bool:
    """Teste si un symlink (fichier ou répertoire) sort de la sandbox.

    Args:
        root_real: racine de la sandbox, résolue.
        link: chemin du symlink (non résolu).

    Returns:
        `True` si le symlink résout hors de la racine (ou est dangling).
    """
    if not link.is_symlink():
        return False
    if not link.exists():  # dangling
        return True
    try:
        real = link.resolve()
    except OSError:
        return True
    return not _est_dans(root_real, real)


def walk_bounded(
    root: Path,
    start: Path,
    *,
    max_entries: int = MAX_WALK_ENTRIES,
) -> Iterator[Path]:
    """Parcours borné de l'arborescence sous ``start`` (fichiers et répertoires).

    Garde-fous (PRD §3.4) : skips des arbres bruyants (``.venv``,
    ``__pycache__``, ``node_modules``) et des suffixes lourds (``.gguf``) ;
    deny-list appliquée ; **revalidation de chaque symlink** (un lien sortant ou
    dangling est ignoré — un symlink planté en cours de parcours ne doit pas
    sortir du périmètre) ; plafond ``max_entries`` (garde anti-dérive).

    Args:
        root: racine de la sandbox (résolue ici).
        start: répertoire de départ (déjà résolu, contenu par la racine).
        max_entries: plafond d'entrées rendues.

    Yields:
        Les chemins des fichiers **et** répertoires parcourus (l'appelant filtre
        via :meth:`pathlib.Path.is_file` / :meth:`~pathlib.Path.is_dir`), jusqu'au
        plafond. ``start`` lui-même n'est pas rendu.
    """
    root_real = root.resolve()
    compte = 0
    for dirpath, dirnames, filenames in os.walk(start, followlinks=False):
        base = Path(dirpath)
        # Prune in situ : répertoires ignorés (skip / deny-list / symlink sortant).
        conserves = []
        for nom in dirnames:
            complet = base / nom
            if nom in _WALK_SKIP_DIRS or nom in _DENY_COMPONENTS:
                continue
            if _symlink_sortant(root_real, complet):
                continue
            conserves.append(nom)
        dirnames[:] = conserves

        for nom in conserves:
            if compte >= max_entries:
                return
            compte += 1
            yield base / nom

        for nom in filenames:
            complet = base / nom
            if nom in _DENY_COMPONENTS or nom.endswith(_WALK_SKIP_SUFFIXES):
                continue
            if _symlink_sortant(root_real, complet):
                continue
            if compte >= max_entries:
                return
            compte += 1
            yield complet


def read_text_bounded(
    path: Path,
    *,
    max_bytes: int = MAX_READ_BYTES,
) -> tuple[str, bool]:
    """Lit un fichier texte en bornant le nombre d'octets lus.

    La détection binaire est laissée à :func:`is_binary_path` (appelée en amont
    par le tool) ; ici on se limite à la borne d'octets et au décodage UTF-8.

    Args:
        path: fichier à lire (déjà résolu par :func:`safe_resolve`).
        max_bytes: plafond d'octets lus (défaut :data:`MAX_READ_BYTES`).

    Returns:
        Tuple ``(contenu, tronqué)`` — ``contenu`` décodé en UTF-8 (au plus
        ``max_bytes`` octets lus), ``troniqué`` à `True` si le fichier dépassait
        la borne.

    Raises:
        UnicodeDecodeError: si le contenu lu n'est pas UTF-8 valide (le tool
        filtre les binaires en amont via :func:`is_binary_path`).
        OSError: si le fichier est illisible.
    """
    with path.open("rb") as fh:
        brut = fh.read(max_bytes + 1)
    tronque = len(brut) > max_bytes
    if tronque:
        brut = brut[:max_bytes]
    return brut.decode("utf-8"), tronque


#: Chemin par défaut du fichier de settings (XDG, cf.
#: :func:`ai_studio.core.settings.settings_path`) ; la section ``[sandbox]`` y
#: porte la racine (lecture seule, jamais exposée au modèle).
SANDBOX_SETTINGS_PATH = settings_path()

#: Répertoires système critiques : une racine sandbox qui les recouvre (dans
#: l'un ou l'autre sens) est refusée (PRD §3.5). ``/`` et ``/home`` ne sont
#: **pas** listés : ``/`` est refusé explicitement (et attrapé par le
#: recouvrement avec ``/etc``) ; ``/home`` le serait via ``~/.ssh`` (cas
#: ancêtre) — les lister refuserait à tort tout workspace légitime sous
#: ``/home/<user>``.
_SYSTEM_DIRS = (
    "/etc",
    "/usr",
    "/bin",
    "/sbin",
    "/boot",
    "/root",
    "/proc",
    "/sys",
    "/dev",
    "/var",
    "/lib",
    "/lib64",
)


class SandboxConfigError(SandboxError):
    """Configuration de la sandbox refusée (racine vide, absente, système,
    cachée, ou en recouvrement avec un chemin protégé) — fail-closed (PRD §3.5)."""


def _app_dir() -> Path:
    """Répertoire de l'application, dérivé du runtime (jamais en dur).

    Remonte depuis ce fichier jusqu'à une marque de dépôt (``pyproject.toml``
    ou ``.git``) ; à défaut, repli sur le dossier du paquet. Protège contre
    l'auto-modification (le dépôt porte ``AGENTS.md``, ``src/``, ``.env``).

    Returns:
        Le répertoire de l'application (racine de dépôt ou dossier du paquet).
    """
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() or (parent / ".git").exists():
            return parent
    return here.parents[1]


def _chemins_proteges() -> list[Path]:
    """Chemins que la racine sandbox ne doit jamais recouvrir (PRD §3.5).

    Répertoires système + données utilisateur sensibles + dossier de
    l'application (config/état : settings, historique de chats, runs ; code :
    auto-modification). Dérivés du runtime, résolus, limités aux chemins
    existants.

    Returns:
        Liste de chemins résolus et existants (déterministe pour un runtime donné).
    """
    home = Path.home()
    candidates = [Path(d) for d in _SYSTEM_DIRS]
    candidates += [
        home / ".ssh",
        home / ".aws",
        home / ".gnupg",
        home / ".config",
        home / ".kube",
        home / ".local" / "share" / "uv",
        settings_path(),
        chats_dir(),
        runs_dir(),
        _app_dir(),
    ]
    proteges: list[Path] = []
    for chemin in candidates:
        try:
            resolu = chemin.resolve()
        except OSError:
            continue
        if resolu.exists():
            proteges.append(resolu)
    return proteges


def _a_composant_cache(real: Path) -> bool:
    """Règle intangible (§5.1) : un composant du chemin résolu commence par ``.``.

    Args:
        real: chemin absolu résolu (symlinks suivis).

    Returns:
        `True` si au moins un composant commence par un point (ex. ``.ssh``,
        ``.config``) — racine cachée ou sous dossier caché.
    """
    return any(part.startswith(".") for part in real.parts)


def valider_racine(raw: str) -> Path:
    """Valide la racine sandbox de façon fail-closed (PRD §3.5, §5.1).

    Contrôles, dans l'ordre : non vide ; existe et est un répertoire ;
    résolution des symlinks ; **règle intangible du composant caché** (§5.1 —
    aucun composant du chemin résolu ne commence par un point) ; refus de ``/`` ;
    **recouvrement dans les deux sens** avec les chemins protégés (la racine
    n'est ni dans un protégé, ni au-dessus — cas ancêtre le plus grave). Toute
    violation lève :class:`SandboxConfigError` ; la racine invalide entraîne la
    non-enregistrement des tools (jamais d'exposition).

    Args:
        raw: valeur de ``[sandbox] root`` (peut contenir ``~``).

    Returns:
        La racine résolue (symlinks suivis), valide.

    Raises:
        SandboxConfigError: racine vide, absente, non-répertoire, à composant
            caché, égale à ``/``, ou en recouvrement avec un chemin protégé.
    """
    if not raw or not raw.strip():
        raise SandboxConfigError("racine sandbox vide")
    brut = Path(raw).expanduser()
    if not brut.exists():
        raise SandboxConfigError(f"racine sandbox absente : {raw!r}")
    if not brut.is_dir():
        raise SandboxConfigError(f"racine sandbox pas un répertoire : {raw!r}")
    real = brut.resolve()
    if _a_composant_cache(real):
        raise SandboxConfigError(
            f"racine sandbox refusée (composant caché — règle §5.1) : {real}"
        )
    if real == Path("/"):
        raise SandboxConfigError("racine sandbox refusée : « / » interdit")
    for protege in _chemins_proteges():
        if (
            real == protege
            or real.is_relative_to(protege)
            or protege.is_relative_to(real)
        ):
            raise SandboxConfigError(
                f"racine sandbox recouvre un chemin protégé : {protege}"
            )
    return real


def charger_racine_sandbox(path: Path | None = None) -> str | None:
    """Lit ``[sandbox] root`` depuis le fichier de settings (lecture seule).

    Repli vide (jamais d'exception, lecture best-effort du fichier) :
    fichier absent/invalide, section absente ou valeur non-chaîne → `None`. La
    validation fail-closed est laissée à :func:`valider_racine`.

    Args:
        path: fichier de settings (défaut :data:`SANDBOX_SETTINGS_PATH`).

    Returns:
        La valeur brute de ``[sandbox] root``, ou `None` si absente/invalide.
    """
    cible = path if path is not None else SANDBOX_SETTINGS_PATH
    if not cible.is_file():
        return None
    try:
        with cible.open("rb") as handle:
            data = tomllib.load(handle)
    except (tomllib.TOMLDecodeError, OSError):
        return None
    sandbox = data.get("sandbox")
    if not isinstance(sandbox, dict):
        return None
    root = sandbox.get("root")
    return root if isinstance(root, str) else None


#: Plafond de lignes rendues par :func:`_read_file` par tranche.
_LECTURE_LIMITE_PLAFOND = 2000
#: Plafond d'entrées rendues par :func:`_list_directory`.
_LISTE_LIMITE_PLAFOND = 1000
#: Plafond de résultats rendus par :func:`_search_files`.
_RECHERCHE_LIMITE_PLAFOND = 500
#: Plafond de chemins rendus par :func:`_find_files`.
_RECHERCHE_CHEMINS_PLAFOND = 1000
#: Troncature d'une ligne de résultat de recherche (caractères) — borne la
#: sortie face aux lignes très longues (fichiers minifiés).
_LIGNE_RECHERCHE_PLAFOND = 200


def _entier_borne(
    args: dict[str, Any], cle: str, defaut: int, plafond: int | None = None
) -> int:
    """Lit un argument entier borné (≥ 1, ≤ ``plafond`` si fourni).

    Args:
        args: arguments du tool.
        cle: nom du paramètre.
        defaut: valeur si absent ou non entier.
        plafond: borne supérieure optionnelle.

    Returns:
        Un entier ≥ 1 (borné par ``plafond`` si fourni).
    """
    brut = args.get(cle, defaut)
    try:
        valeur = int(brut)
    except (TypeError, ValueError):
        valeur = defaut
    valeur = max(1, valeur)
    if plafond is not None:
        valeur = min(valeur, plafond)
    return valeur


def _read_file(racine: Path, args: dict[str, Any]) -> str:
    """Tool ``read_file`` : lecture numérotée par tranches d'un fichier texte.

    Lit un fichier de la sandbox (résolu par :func:`safe_resolve`) et renvoie
    son contenu numéroté, par tranches (``offset``/``limit``). Refuse les
    répertoires, les binaires et les chemins hors sandbox.

    Args:
        racine: racine sandbox (résolue).
        args: arguments (``path`` requis, ``offset``, ``limit``).

    Returns:
        En-tête (plage + marqueur de troncature) + lignes numérotées, ou
        message d'erreur/refus déterministe.
    """
    chemin = args.get("path")
    if not isinstance(chemin, str):
        return "Erreur : paramètre « path » requis (chaîne)."
    offset = _entier_borne(args, "offset", 1)
    limit = _entier_borne(args, "limit", 500, _LECTURE_LIMITE_PLAFOND)
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if real.is_dir():
        return "Refusé : le chemin est un répertoire (utiliser list_directory)."
    if not real.exists():
        return f"Erreur : fichier introuvable : {chemin!r}."
    if is_binary_path(real):
        return "Refusé : fichier binaire (lecture texte uniquement)."
    try:
        contenu, tronque = read_text_bounded(real)
    except (OSError, UnicodeDecodeError):
        return f"Erreur : lecture impossible : {chemin!r}."
    lignes = contenu.splitlines()
    total = len(lignes)
    if total == 0:
        return f"Fichier vide : {chemin}."
    debut = offset - 1
    if debut >= total:
        return f"offset {offset} au-delà du fichier ({total} lignes)."
    fin = min(debut + limit, total)
    selection = lignes[debut:fin]
    entete = f"{chemin} — lignes {offset}–{offset + len(selection) - 1} / {total}"
    if tronque:
        entete += "  [tronqué : borne d'octets atteinte]"
    corps = "\n".join(f"{offset + i:>6} | {ligne}" for i, ligne in enumerate(selection))
    return f"{entete}\n{corps}"


def _list_directory(racine: Path, args: dict[str, Any]) -> str:
    """Tool ``list_directory`` : listing à plat borné d'un répertoire.

    Liste les entrées (nom, type, taille) d'un répertoire de la sandbox. Filtre
    les entrées deny-listées et les symlinks sortants ; à plat (non récursif),
    borné par ``limit``.

    Args:
        racine: racine sandbox (résolue).
        args: arguments (``path`` défaut racine, ``limit``).

    Returns:
        En-tête + entrées, ou message d'erreur/refus déterministe.
    """
    chemin = args.get("path", ".")
    if not isinstance(chemin, str):
        chemin = "."
    limit = _entier_borne(args, "limit", 200, _LISTE_LIMITE_PLAFOND)
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if not real.is_dir():
        return "Refusé : le chemin n'est pas un répertoire (utiliser read_file)."
    try:
        with os.scandir(real) as flux:
            entrees = list(flux)
    except OSError:
        return f"Erreur : lecture du répertoire impossible : {chemin!r}."
    filtrees = []
    for ent in entrees:
        nom = ent.name
        if nom in _DENY_COMPONENTS or nom.endswith(_DENY_SUFFIXES):
            continue
        try:
            if ent.is_symlink() and _symlink_sortant(racine, Path(ent.path)):
                continue
        except OSError:
            continue
        filtrees.append(ent)
    filtrees.sort(key=lambda ent: (not ent.is_dir(), ent.name))
    tronque = len(filtrees) > limit
    selection = filtrees[:limit]
    entete = f"{chemin} — {len(selection)} entrée(s)"
    if tronque:
        entete += " [tronqué]"
    if not selection:
        return f"{entete} (vide)."
    lignes = []
    for ent in selection:
        try:
            if ent.is_dir():
                type_, taille = "dir", "-"
            elif ent.is_symlink():
                type_, taille = "symlink", "-"
            else:
                type_, taille = "file", str(ent.stat().st_size)
        except OSError:
            type_, taille = "?", "?"
        lignes.append(f"{ent.name}  ({type_}, {taille} o)")
    return f"{entete}\n" + "\n".join(lignes)


def _search_files(racine: Path, args: dict[str, Any]) -> str:
    """Tool ``search_files`` : recherche d'un motif texte (parcours borné).

    Cherche un sous-motif littéral dans les fichiers de la sandbox (parcours
    borné :func:`walk_bounded`, binaires ignorés) ; renvoie ``fichier:ligne:
    contenu`` tronqué.

    Args:
        racine: racine sandbox (résolue).
        args: arguments (``pattern`` requis, ``path``, ``limit``).

    Returns:
        En-tête + lignes ``chemin:ligne: contenu``, ou aucun résultat / erreur.
    """
    motif = args.get("pattern")
    if not isinstance(motif, str) or not motif:
        return "Erreur : paramètre « pattern » requis (chaîne non vide)."
    chemin = args.get("path", ".")
    if not isinstance(chemin, str):
        chemin = "."
    limit = _entier_borne(args, "limit", 50, _RECHERCHE_LIMITE_PLAFOND)
    try:
        depart = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if not depart.is_dir():
        return "Refusé : le chemin de départ n'est pas un répertoire."
    resultats: list[str] = []
    tronque = False
    for entree in walk_bounded(racine, depart):
        if not entree.is_file() or is_binary_path(entree):
            continue
        try:
            contenu, _ = read_text_bounded(entree)
        except (OSError, UnicodeDecodeError):
            continue
        relatif = entree.relative_to(racine)
        for numero, ligne in enumerate(contenu.splitlines(), start=1):
            if motif in ligne:
                affichee = (
                    ligne
                    if len(ligne) <= _LIGNE_RECHERCHE_PLAFOND
                    else ligne[:_LIGNE_RECHERCHE_PLAFOND] + "…"
                )
                resultats.append(f"{relatif}:{numero}: {affichee}")
                if len(resultats) >= limit:
                    tronque = True
                    break
        if tronque:
            break
    if not resultats:
        return f"Aucun résultat pour {motif!r}."
    entete = f"{len(resultats)} résultat(s) pour {motif!r}"
    if tronque:
        entete += " [tronqué]"
    return f"{entete}\n" + "\n".join(resultats)


def _find_files(racine: Path, args: dict[str, Any]) -> str:
    """Tool ``find_files`` : recherche de chemins par glob (parcours borné).

    Trouve fichiers et répertoires correspondant à un glob (matché sur les
    chemins relatifs au répertoire de départ) via :func:`walk_bounded`.

    Args:
        racine: racine sandbox (résolue).
        args: arguments (``pattern`` requis, ``path``, ``limit``).

    Returns:
        En-tête + chemins relatifs, ou aucun résultat / erreur.
    """
    motif = args.get("pattern")
    if not isinstance(motif, str) or not motif:
        return "Erreur : paramètre « pattern » requis (chaîne non vide)."
    chemin = args.get("path", ".")
    if not isinstance(chemin, str):
        chemin = "."
    limit = _entier_borne(args, "limit", 200, _RECHERCHE_CHEMINS_PLAFOND)
    try:
        depart = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if not depart.is_dir():
        return "Refusé : le chemin de départ n'est pas un répertoire."
    resultats: list[str] = []
    tronque = False
    for entree in walk_bounded(racine, depart):
        try:
            relatif = entree.relative_to(depart)
        except ValueError:
            continue
        if relatif.full_match(motif):
            resultats.append(str(relatif))
            if len(resultats) >= limit:
                tronque = True
                break
    if not resultats:
        return f"Aucun résultat pour le motif {motif!r}."
    entete = f"{len(resultats)} résultat(s) pour {motif!r}"
    if tronque:
        entete += " [tronqué]"
    return f"{entete}\n" + "\n".join(resultats)


#: Plafond de lignes de diff affichées à l'approbation (note brain
#: ``approbation-liee-contenu`` : « borné, ex. 400 lignes »).
_DIFF_PLAFOND_LIGNES = 400


def _empreinte(donnees: str | bytes) -> str:
    """Empreinte sha256 (hexdigest) d'un texte (UTF-8) ou d'octets bruts.

    Args:
        donnees: contenu texte (encodé UTF-8) ou octets déjà encodés.

    Returns:
        Le hexdigest sha256.
    """
    if isinstance(donnees, str):
        donnees = donnees.encode("utf-8")
    return hashlib.sha256(donnees).hexdigest()


def _diff_unifie_borne(ancien: str, nouveau: str, libelle: str) -> str:
    """Diff unifié borné entre deux contenus (affichage à l'approbation).

    Args:
        ancien: contenu actuel (vide pour une création).
        nouveau: contenu proposé.
        libelle: libellé du fichier (chemin relatif) pour les en-têtes de diff.

    Returns:
        Le diff unifié (lignes), tronqué à :data:`_DIFF_PLAFOND_LIGNES` avec un
        marqueur, ou ``"(aucun changement)"`` si identiques.
    """
    if ancien == nouveau:
        return "(aucun changement)"
    lignes = list(
        difflib.unified_diff(
            ancien.splitlines(),
            nouveau.splitlines(),
            fromfile=f"{libelle} (actuel)",
            tofile=f"{libelle} (proposé)",
            lineterm="",
        )
    )
    if len(lignes) > _DIFF_PLAFOND_LIGNES:
        surplus = len(lignes) - _DIFF_PLAFOND_LIGNES
        entete = "\n".join(lignes[:_DIFF_PLAFOND_LIGNES])
        return f"{entete}\n… [+{surplus} lignes de diff]"
    return "\n".join(lignes)


def _contenu_actuel_pour_diff(real: Path) -> str:
    """Contenu actuel (texte borné) pour le diff, ou ``''`` / marqueur binaire.

    Args:
        real: fichier cible (résolu).

    Returns:
        Le contenu texte actuel, ``''`` si absent, ou un marqueur si binaire ou
        illisible (le diff reste affichable).
    """
    if not real.is_file():
        return ""
    if is_binary_path(real):
        return "(fichier binaire actuel — diff texte non pertinent)"
    try:
        contenu, _ = read_text_bounded(real)
        return contenu
    except (OSError, UnicodeDecodeError):
        return "(lecture de l'actuel impossible — diff partiel)"


def _appliquer_edit(
    contenu: str, old_string: str, new_string: str, replace_all: bool
) -> tuple[str | None, str | None]:
    """Applique un remplacement exact ``old_string`` → ``new_string`` (edit_file).

    Args:
        contenu: contenu actuel du fichier.
        old_string: chaîne exacte à remplacer.
        new_string: chaîne de remplacement.
        replace_all: remplacer toutes les occurrences (sinon l'ambiguïté est
            refusée).

    Returns:
        ``(nouveau_contenu, None)`` si l'édition est applicable, sinon
        ``(None, message d'erreur déterministe)``.
    """
    if old_string == new_string:
        return None, "old_string identique à new_string (rien à changer)."
    occurrences = contenu.count(old_string)
    if occurrences == 0:
        return None, "old_string absent du fichier."
    if occurrences > 1 and not replace_all:
        return None, (
            f"old_string ambigu ({occurrences} occurrences) ; utilisez replace_all."
        )
    return contenu.replace(old_string, new_string), None


def _relatif_affiche(racine: Path, real: Path, chemin: str) -> str:
    """Chemin relatif canonique affiché à l'approbation (+ origine symlink).

    Args:
        racine: racine sandbox (résolue).
        real: chemin résolu (sous la racine).
        chemin: chemin relatif fourni par le modèle.

    Returns:
        Le chemin relatif à la racine, précédé de ``"(via <chemin>)"`` si le
        chemin fourni diffère du résolu (symlinks suivis).
    """
    relatif = str(real.relative_to(racine))
    return f"{relatif}  (via {chemin})" if chemin != relatif else relatif


def _confirmation_write(
    racine: Path, pending: dict[str, str], args: dict[str, Any]
) -> str | None:
    """Prédicat de confirmation de ``write_file`` (TICKET-05) — proposition.

    Résout le chemin, calcule l'empreinte du contenu proposé et un diff borné,
    enregistre l'approbation attendue dans ``pending`` (liée au chemin résolu)
    et renvoie la description affichée à l'utilisateur. Renvoie ``None`` si le
    chemin/contenu est irresolvable ou inapplicable (le tool refusera alors sans
    prompt).

    Args:
        racine: racine sandbox (résolue).
        pending: store d'approbations (chemin résolu → empreinte du contenu).
        args: arguments validés (``path``, ``content``, ``expected_hash``?).

    Returns:
        Description (chemin relatif + empreinte + diff + risque), ou ``None``.
    """
    chemin = args.get("path")
    contenu = args.get("content")
    if not isinstance(chemin, str) or not isinstance(contenu, str):
        return None
    if "\x00" in contenu:
        return None
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError:
        return None
    if real.is_dir():
        return None
    empreinte = _empreinte(contenu)
    pending[str(real)] = empreinte
    risque = "écrasement" if real.exists() else "création"
    ancien = _contenu_actuel_pour_diff(real)
    diff = _diff_unifie_borne(ancien, contenu, _relatif_affiche(racine, real, chemin))
    return (
        f"write_file → {_relatif_affiche(racine, real, chemin)}  [{risque}]\n"
        f"content_sha256: {empreinte}\n"
        f"{diff}"
    )


def _write_file(racine: Path, pending: dict[str, str], args: dict[str, Any]) -> str:
    """Tool ``write_file`` (TICKET-05) — création/écrasement, approbation liée.

    À l'exécution : re-résout le chemin (revalidation), recalcule l'empreinte et
    la compare à l'approbation enregistrée (divergence ou absence → refus, non
    exécuté), applique la garde mécanique ``expected_hash``, puis écrit (parents
    créés).

    Args:
        racine: racine sandbox (résolue).
        pending: store d'approbations.
        args: arguments validés (``path``, ``content``, ``expected_hash``?).

    Returns:
        Message de succès, ou message de refus/erreur déterministe.
    """
    chemin = args.get("path")
    contenu = args.get("content")
    expected_hash = args.get("expected_hash")
    if not isinstance(chemin, str) or not isinstance(contenu, str):
        return "Erreur : paramètres « path » et « content » requis (chaînes)."
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if real.is_dir():
        return "Refusé : le chemin est un répertoire."
    if "\x00" in contenu:
        return "Refusé : contenu binaire (write_file écrit du texte)."
    empreinte = _empreinte(contenu)
    approuve = pending.pop(str(real), None)
    if approuve is None:
        return (
            "Refusé : aucune approbation enregistrée pour cette écriture "
            "(action non exécutée — re-proposez write_file)."
        )
    if approuve != empreinte:
        return (
            "Refusé : payload changed after approval "
            "(contenu modifié depuis l'approbation — action non exécutée)."
        )
    if isinstance(expected_hash, str):
        actuel = real.read_bytes() if real.is_file() else b""
        if _empreinte(actuel) != expected_hash:
            return (
                "Refusé : le fichier a changé depuis la lecture "
                "(expected_hash divergent — action non exécutée)."
            )
    existait = real.is_file()
    try:
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_text(contenu, encoding="utf-8")
    except OSError as exc:
        return f"Erreur : écriture impossible : {exc}"
    action = "Écrasé" if existait else "Créé"
    return (
        f"{action} : {chemin} "
        f"({len(contenu.encode('utf-8'))} octets, sha256 {empreinte[:12]}…)."
    )


def _confirmation_edit(
    racine: Path, pending: dict[str, str], args: dict[str, Any]
) -> str | None:
    """Prédicat de confirmation de ``edit_file`` (TICKET-05) — proposition.

    Même logique que :func:`_confirmation_write`, mais le contenu proposé est le
    résultat de l'édition (``old_string`` → ``new_string``) appliquée au fichier
    actuel. Si l'édition est inapplicable (absent/ambigu/identique), renvoie
    ``None`` (le tool refusera sans prompt).

    Args:
        racine: racine sandbox (résolue).
        pending: store d'approbations.
        args: arguments validés (``path``, ``old_string``, ``new_string``,
            ``replace_all``?).

    Returns:
        Description (chemin relatif + empreinte du résultat + diff), ou ``None``.
    """
    chemin = args.get("path")
    old_string = args.get("old_string")
    new_string = args.get("new_string")
    replace_all = bool(args.get("replace_all", False))
    if (
        not isinstance(chemin, str)
        or not isinstance(old_string, str)
        or not isinstance(new_string, str)
    ):
        return None
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError:
        return None
    if not real.is_file():
        return None
    try:
        contenu, _ = read_text_bounded(real)
    except (OSError, UnicodeDecodeError):
        return None
    nouveau, _ = _appliquer_edit(contenu, old_string, new_string, replace_all)
    if nouveau is None:
        return None
    empreinte = _empreinte(nouveau)
    pending[str(real)] = empreinte
    diff = _diff_unifie_borne(contenu, nouveau, _relatif_affiche(racine, real, chemin))
    return (
        f"edit_file → {_relatif_affiche(racine, real, chemin)}\n"
        f"content_sha256: {empreinte}\n"
        f"{diff}"
    )


def _edit_file(racine: Path, pending: dict[str, str], args: dict[str, Any]) -> str:
    """Tool ``edit_file`` (TICKET-05) — remplacement exact, approbation liée.

    Ne crée pas de fichier. À l'exécution : re-résout, re-lit, réapplique
    l'édition (si le fichier a changé, le résultat peut différer → la
    comparaison d'empreintes le détecte), compare à l'approbation enregistrée,
    applique ``expected_hash``, puis écrit.

    Args:
        racine: racine sandbox (résolue).
        pending: store d'approbations.
        args: arguments validés (``path``, ``old_string``, ``new_string``,
            ``replace_all``?, ``expected_hash``?).

    Returns:
        Message de succès, ou message de refus/erreur déterministe.
    """
    chemin = args.get("path")
    old_string = args.get("old_string")
    new_string = args.get("new_string")
    replace_all = bool(args.get("replace_all", False))
    expected_hash = args.get("expected_hash")
    if (
        not isinstance(chemin, str)
        or not isinstance(old_string, str)
        or not isinstance(new_string, str)
    ):
        return (
            "Erreur : paramètres « path », « old_string » et « new_string » "
            "requis (chaînes)."
        )
    try:
        real = safe_resolve(racine, chemin)
    except SandboxError as exc:
        return f"Refusé : {exc}"
    if not real.is_file():
        return f"Refusé : fichier inexistant (edit_file ne crée pas) : {chemin!r}."
    try:
        contenu, _ = read_text_bounded(real)
    except (OSError, UnicodeDecodeError) as exc:
        return f"Erreur : lecture impossible : {exc}"
    if isinstance(expected_hash, str) and _empreinte(real.read_bytes()) != (
        expected_hash
    ):
        return (
            "Refusé : le fichier a changé depuis la lecture "
            "(expected_hash divergent — action non exécutée)."
        )
    nouveau, erreur = _appliquer_edit(contenu, old_string, new_string, replace_all)
    if nouveau is None:
        return f"Refusé : {erreur}"
    empreinte = _empreinte(nouveau)
    approuve = pending.pop(str(real), None)
    if approuve is None:
        return (
            "Refusé : aucune approbation enregistrée pour cette édition "
            "(action non exécutée — re-proposez edit_file)."
        )
    if approuve != empreinte:
        return (
            "Refusé : payload changed after approval "
            "(fichier modifié depuis l'approbation — action non exécutée)."
        )
    try:
        real.write_text(nouveau, encoding="utf-8")
    except OSError as exc:
        return f"Erreur : écriture impossible : {exc}"
    return f"Modifié : {chemin} (sha256 {empreinte[:12]}…)."


def _fs_specs(racine: Path) -> list[ToolSpec]:
    """Specs des 6 tools filesystem (TICKET-03 lecture, TICKET-05 écriture).

    Noms et descriptions en anglais (§5.4 — alignement MCP) ; descriptions
    honnêtes (ce que le tool fait, permet et refuse). Les deux tools d'écriture
    partagent un store d'approbations ``pending`` (fermeture) : la proposition
    (:func:`_confirmation_write` / :func:`_confirmation_edit`) y enregistre
    l'empreinte du contenu approuvé ; la func (:func:`_write_file` /
    :func:`_edit_file`) la recalcule et la compare à l'exécution (approbation
    liée au contenu, PRD §3.6).

    Args:
        racine: racine sandbox validée (liée en fermeture de chaque tool).

    Returns:
        Liste des :class:`ToolSpec` (4 lecture + 2 écriture).
    """
    pending: dict[str, str] = {}
    return [
        ToolSpec(
            name="read_file",
            description=(
                "Reads a text file from the sandbox and returns its content "
                "with line numbers, in slices (offset/limit). Path is relative "
                "to the sandbox root: absolute paths, `..`, and symlinks "
                "pointing outside the sandbox are refused. Binary files and "
                "directories are refused."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relative to the sandbox root.",
                    },
                    "offset": {
                        "type": "integer",
                        "description": "First line to return (1-indexed, default 1).",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Lines to return (default 500, max 2000).",
                    },
                },
                "required": ["path"],
            },
            func=lambda args: _read_file(racine, args),
        ),
        ToolSpec(
            name="list_directory",
            description=(
                "Lists the entries of a sandbox directory (name, type, size), "
                "bounded and flat (not recursive). Path is relative to the "
                "sandbox root: absolute paths, `..`, and symlinks pointing "
                "outside the sandbox are refused. Deny-listed entries are hidden."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Directory to list, relative to the sandbox root "
                            "(default: root)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum entries (default 200).",
                    },
                },
                "required": [],
            },
            func=lambda args: _list_directory(racine, args),
        ),
        ToolSpec(
            name="search_files",
            description=(
                "Searches a literal text pattern in the sandbox files (bounded "
                "walk, heavy directories ignored). Returns matching "
                "file:line: content, truncated. Start path relative to the root; "
                "symlinks resolving outside the sandbox are ignored; binary "
                "files are skipped."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Literal text pattern to search for.",
                    },
                    "path": {
                        "type": "string",
                        "description": (
                            "Directory to start from, relative to the root "
                            "(default: root)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum matching lines (default 50).",
                    },
                },
                "required": ["pattern"],
            },
            func=lambda args: _search_files(racine, args),
        ),
        ToolSpec(
            name="find_files",
            description=(
                "Finds files and directories matching a glob pattern in the "
                "sandbox (bounded walk). Returns paths relative to the start "
                "directory, truncated. Pattern and start directory relative to "
                "the root; heavy directories and symlinks pointing outside are "
                "ignored."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": (
                            "Glob pattern (e.g. `**/*.py`), matched against "
                            "paths relative to the start directory."
                        ),
                    },
                    "path": {
                        "type": "string",
                        "description": (
                            "Directory to start from, relative to the root "
                            "(default: root)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum paths (default 200).",
                    },
                },
                "required": ["pattern"],
            },
            func=lambda args: _find_files(racine, args),
        ),
        ToolSpec(
            name="write_file",
            description=(
                "Writes (creates or overwrites) a text file in the sandbox, "
                "creating parent directories. Requires human confirmation (HITL): "
                "the canonical path, the content hash (sha256) and a bounded diff "
                "are shown before writing. Optional `expected_hash` guards against "
                "overwriting a file that changed since you last read it. Refuses "
                "deny-listed paths, outgoing symlinks, binary content, directories "
                "and paths outside the sandbox. Cannot delete files."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relative to the sandbox root.",
                    },
                    "content": {
                        "type": "string",
                        "description": "Full text content to write (UTF-8).",
                    },
                    "expected_hash": {
                        "type": "string",
                        "description": (
                            "Optional sha256 (hex) the target file is expected to "
                            "currently have; a mismatch refuses the write. Omit for "
                            "a new file."
                        ),
                    },
                },
                "required": ["path", "content"],
            },
            func=lambda args: _write_file(racine, pending, args),
            confirmation=lambda args: _confirmation_write(racine, pending, args),
        ),
        ToolSpec(
            name="edit_file",
            description=(
                "Replaces an exact string in an existing sandbox file (does not "
                "create files). Requires human confirmation (HITL): the canonical "
                "path, the resulting content hash (sha256) and a bounded diff are "
                "shown. Refuses if `old_string` is absent, ambiguous (multiple "
                "matches without `replace_all`), or identical to `new_string`. "
                "Optional `expected_hash` guards against a file that changed since "
                "you last read it. Refuses paths outside the sandbox and "
                "deny-listed paths."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relative to the sandbox root.",
                    },
                    "old_string": {
                        "type": "string",
                        "description": "Exact string to replace (must be present).",
                    },
                    "new_string": {
                        "type": "string",
                        "description": "Replacement string.",
                    },
                    "replace_all": {
                        "type": "boolean",
                        "description": "Replace all occurrences (default false).",
                    },
                    "expected_hash": {
                        "type": "string",
                        "description": (
                            "Optional sha256 (hex) the file is expected to currently "
                            "have; a mismatch refuses the edit."
                        ),
                    },
                },
                "required": ["path", "old_string", "new_string"],
            },
            func=lambda args: _edit_file(racine, pending, args),
            confirmation=lambda args: _confirmation_edit(racine, pending, args),
        ),
    ]


def sandbox_supported() -> bool:
    """Indique si la sandbox fichiers est supportée sur cette plateforme.

    Fail-closed (PRD-010 AI Studio, décision ETUDE-001 §5 n°4) : seule la
    plateforme Linux est supportée en v1 (le confinement applicatif repose sur
    des hypothèses POSIX, non auditées pour les chemins Windows : lecteurs, UNC,
    device, noms réservés, ADS, jonctions). Hors Linux, les tools fichiers ne
    doivent pas être exposés.

    Returns:
        `True` sur Linux, `False` sur les autres plateformes.
    """
    return sys.platform == "linux"


def enregistrer_fs(registre: ToolRegistry) -> bool:
    """Enregistre les tools filesystem si la plateforme et la racine sont valides.

    Enregistrement conditionnel fail-closed (gabarit
    :func:`ai_studio.core.tavily.enregistrer_web`) : hors Linux (plateforme non
    supportée, cf. :func:`sandbox_supported`), racine absente ou invalide →
    **aucun tool enregistré** (retour `False`, indication discrète au REPL
    laissée à l'appelant) ; racine valide → les specs :func:`_fs_specs` sont
    enregistrées (retour `True`). La décision est prise une fois au démarrage
    (le tableau ``tools`` d'une session reste stable — règle du cache préfixe).

    Args:
        registre: registre cible (instance de :class:`ToolRegistry`).

    Returns:
        `True` si la plateforme est supportée et la racine valide (tools
        enregistrés), `False` sinon.
    """
    if not sandbox_supported():
        return False
    raw = charger_racine_sandbox()
    if raw is None:
        return False
    try:
        racine = valider_racine(raw)
    except SandboxConfigError:
        return False
    for spec in _fs_specs(racine):
        registre.register(spec)
    return True
