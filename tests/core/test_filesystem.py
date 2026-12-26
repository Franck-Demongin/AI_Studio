"""Tests du confinement filesystem (PRD-013/TICKET-01).

Hermeticité : chaque test construit sa sandbox dans ``tmp_path`` (aucun chemin
réel de l'utilisateur n'est touché). On couvre les trois couches du motif de
confinement (traversée, containment par composants, symlinks), la deny-list
d'accès, la détection binaire, le parcours borné et la borne d'octets.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.core import filesystem
from ai_studio.core.filesystem import (
    DeniedPath,
    OutsideSandbox,
    SandboxConfigError,
    charger_racine_sandbox,
    is_binary,
    is_binary_path,
    read_text_bounded,
    safe_resolve,
    valider_racine,
    walk_bounded,
)
from ai_studio.core.tools import ToolRegistry, ToolSpec


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """Une racine de sandbox vide et résolue."""
    root = tmp_path / "ws"
    root.mkdir()
    return root.resolve()


# ---------------------------------------------------------------------------
# safe_resolve — refus des absolus, ~ et traversée ..
# ---------------------------------------------------------------------------


def test_safe_resolve_refuse_absolu(sandbox: Path) -> None:
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "/etc/passwd")


def test_safe_resolve_refuse_tilde(sandbox: Path) -> None:
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "~/.ssh/id_rsa")


def test_safe_resolve_refuse_traversee(sandbox: Path) -> None:
    for chemin in ("../secret", "a/../../secret", "a/../..", ".."):
        with pytest.raises(OutsideSandbox):
            safe_resolve(sandbox, chemin)


def test_safe_resolve_refuse_chemin_vide(sandbox: Path) -> None:
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "")


def test_safe_resolve_accepte_relatif_valide(sandbox: Path) -> None:
    (sandbox / "sub").mkdir()
    (sandbox / "sub" / "f.txt").write_text("bon")
    resolu = safe_resolve(sandbox, "sub/f.txt")
    assert resolu == sandbox / "sub" / "f.txt"


def test_safe_resolve_accepte_racine(sandbox: Path) -> None:
    assert safe_resolve(sandbox, ".") == sandbox


# ---------------------------------------------------------------------------
# safe_resolve — containment par composants (piège du préfixe texte)
# ---------------------------------------------------------------------------


def test_safe_resolve_refuse_symlink_sortant(sandbox: Path, tmp_path: Path) -> None:
    evil = tmp_path / "dehors"
    evil.mkdir()
    (evil / "passwd").write_text("sekret")
    (sandbox / "link").symlink_to(evil)
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "link/passwd")


def test_safe_resolve_containment_par_composants(sandbox: Path, tmp_path: Path) -> None:
    # Un sibling dont le nom préfixe celui de la racine (ws vs ws-evil) : un
    # préfixe texte laisserait passer, le containment par composants non.
    sibling = tmp_path / (sandbox.name + "-evil")
    sibling.mkdir()
    (sibling / "f.txt").write_text("x")
    (sandbox / "link").symlink_to(sibling)
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "link/f.txt")


def test_safe_resolve_accepte_symlink_interne(sandbox: Path) -> None:
    (sandbox / "sub").mkdir()
    (sandbox / "sub" / "f.txt").write_text("bon")
    (sandbox / "link").symlink_to(sandbox / "sub")
    assert safe_resolve(sandbox, "link/f.txt") == sandbox / "sub" / "f.txt"


def test_safe_resolve_refuse_symlink_dangling(sandbox: Path) -> None:
    (sandbox / "dangling").symlink_to(sandbox / "nexiste-pas")
    with pytest.raises(OutsideSandbox):
        safe_resolve(sandbox, "dangling")


# ---------------------------------------------------------------------------
# safe_resolve — deny-list d'accès
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "chemin",
    [
        ".env",
        "config.pem",
        "cert.key",
        "id_rsa",
        "credentials",
        ".git/config",
        "secrets/token.txt",
        "sous/.env",
    ],
)
def test_safe_resolve_refuse_deny_list(sandbox: Path, chemin: str) -> None:
    cible = sandbox / chemin
    cible.parent.mkdir(parents=True, exist_ok=True)
    if chemin.endswith((".pem", ".key")) or "/" not in chemin:
        cible.write_text("x")
    with pytest.raises(DeniedPath):
        safe_resolve(sandbox, chemin)


def test_safe_resolve_accepte_hors_deny_list(sandbox: Path) -> None:
    (sandbox / "notes.txt").write_text("bon")
    assert safe_resolve(sandbox, "notes.txt") == sandbox / "notes.txt"


# ---------------------------------------------------------------------------
# Détection binaire
# ---------------------------------------------------------------------------


def test_is_binary_detecte_nul() -> None:
    assert is_binary(b"prefix\x00suffix") is True


def test_is_binary_detecte_decodage_invalide() -> None:
    assert is_binary(b"\xff\xfe\xfd") is True


def test_is_binary_accepte_texte() -> None:
    assert is_binary("texte utf-8 éèê".encode()) is False


def test_is_binary_path_fichier_binaire(sandbox: Path) -> None:
    (sandbox / "b.bin").write_bytes(b"\x00\x01\x02")
    assert is_binary_path(sandbox / "b.bin") is True


def test_is_binary_path_fichier_texte(sandbox: Path) -> None:
    (sandbox / "t.txt").write_text("salut")
    assert is_binary_path(sandbox / "t.txt") is False


# ---------------------------------------------------------------------------
# walk_bounded — skips, deny-list, plafonds, symlinks
# ---------------------------------------------------------------------------


def test_walk_bounded_skie_arbres_bruyants(sandbox: Path) -> None:
    (sandbox / "a.py").write_text("a")
    (sandbox / "model.gguf").write_text("poids")
    for dossier in (".venv", "__pycache__", "node_modules"):
        (sandbox / dossier).mkdir()
        (sandbox / dossier / "x.py").write_text("x")
    (sandbox / ".env").write_text("KEY=v")
    (sandbox / "sub").mkdir()
    (sandbox / "sub" / "b.py").write_text("b")

    rendus = sorted(p.name for p in walk_bounded(sandbox, sandbox))
    # .venv/__pycache__/node_modules/.env/model.gguf ignorés ; rendus : le
    # répertoire sub, a.py et sub/b.py.
    assert rendus == ["a.py", "b.py", "sub"]


def test_walk_bounded_plafond_entrees(sandbox: Path) -> None:
    for i in range(5):
        (sandbox / f"f{i}.txt").write_text("x")
    rendus = list(walk_bounded(sandbox, sandbox, max_entries=3))
    assert len(rendus) == 3


def test_walk_bounded_ignores_symlink_sortant(sandbox: Path, tmp_path: Path) -> None:
    evil = tmp_path / "dehors"
    evil.mkdir()
    (evil / "cacheux.py").write_text("x")
    (sandbox / "link").symlink_to(evil)
    (sandbox / "ici.py").write_text("x")
    rendus = [p.name for p in walk_bounded(sandbox, sandbox)]
    assert "link" not in rendus
    assert "ici.py" in rendus


# ---------------------------------------------------------------------------
# read_text_bounded — borne d'octets
# ---------------------------------------------------------------------------


def test_read_text_bounded_complet(sandbox: Path) -> None:
    (sandbox / "petit.txt").write_text("bonjour")
    contenu, tronque = read_text_bounded(sandbox / "petit.txt", max_bytes=100)
    assert contenu == "bonjour"
    assert tronque is False


def test_read_text_bounded_tronque(sandbox: Path) -> None:
    (sandbox / "gros.txt").write_text("a" * 1000)
    contenu, tronque = read_text_bounded(sandbox / "gros.txt", max_bytes=100)
    assert contenu == "a" * 100
    assert tronque is True


# ---------------------------------------------------------------------------
# valider_racine — fail-closed (PRD-013 §3.5, §5.1)
# ---------------------------------------------------------------------------


def test_valider_racine_refuse_vide() -> None:
    for brut in ("", "   "):
        with pytest.raises(SandboxConfigError):
            valider_racine(brut)


def test_valider_racine_refuse_absente(tmp_path: Path) -> None:
    with pytest.raises(SandboxConfigError):
        valider_racine(str(tmp_path / "nexiste"))


def test_valider_racine_refuse_fichier(tmp_path: Path) -> None:
    fichier = tmp_path / "f.txt"
    fichier.write_text("x")
    with pytest.raises(SandboxConfigError):
        valider_racine(str(fichier))


def test_valider_racine_refuse_racine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(filesystem, "_chemins_proteges", list)
    with pytest.raises(SandboxConfigError):
        valider_racine("/")


def test_valider_racine_refuse_composant_cache(tmp_path: Path) -> None:
    # Règle intangible §5.1 : un composant caché (≈ ~/.ssh) est refusé.
    cache = tmp_path / ".ssh"
    cache.mkdir()
    with pytest.raises(SandboxConfigError):
        valider_racine(str(cache))


def test_valider_racine_refuse_recouvrement_protege(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protege = tmp_path / "protege"
    protege.mkdir()
    monkeypatch.setattr(filesystem, "_chemins_proteges", lambda: [protege])
    # racine == protégé
    with pytest.raises(SandboxConfigError):
        valider_racine(str(protege))
    # racine ancêtre du protégé (cas le plus grave : recouvrement dans les deux sens)
    with pytest.raises(SandboxConfigError):
        valider_racine(str(tmp_path))
    # racine descendante du protégé
    sous = protege / "sous"
    sous.mkdir()
    with pytest.raises(SandboxConfigError):
        valider_racine(str(sous))


def test_valider_racine_accepte_hors_proteges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protege = tmp_path / "protege"
    protege.mkdir()
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.setattr(filesystem, "_chemins_proteges", lambda: [protege])
    assert valider_racine(str(ws)) == ws.resolve()


# ---------------------------------------------------------------------------
# charger_racine_sandbox — lecture [sandbox] root (lecture seule)
# ---------------------------------------------------------------------------


def test_charger_racine_fichier_absent(tmp_path: Path) -> None:
    assert charger_racine_sandbox(tmp_path / "nexiste.toml") is None


def test_charger_racine_valide(tmp_path: Path) -> None:
    fichier = tmp_path / "settings.toml"
    fichier.write_text('[sandbox]\nroot = "/quelque/part"\n')
    assert charger_racine_sandbox(fichier) == "/quelque/part"


def test_charger_racine_sans_section(tmp_path: Path) -> None:
    fichier = tmp_path / "settings.toml"
    fichier.write_text('[server]\ndirectory = "x"\n')
    assert charger_racine_sandbox(fichier) is None


def test_charger_racine_valeur_non_chaine(tmp_path: Path) -> None:
    fichier = tmp_path / "settings.toml"
    fichier.write_text("[sandbox]\nroot = 123\n")
    assert charger_racine_sandbox(fichier) is None


def test_charger_racine_toml_invalide(tmp_path: Path) -> None:
    fichier = tmp_path / "settings.toml"
    fichier.write_text("[sandbox\nroot = ???\n")
    assert charger_racine_sandbox(fichier) is None


# ---------------------------------------------------------------------------
# enregistrer_fs — enregistrement conditionnel fail-closed (stub)
# ---------------------------------------------------------------------------


def _stub_spec() -> ToolSpec:
    return ToolSpec(
        name="stub_tool",
        description="d",
        parameters={"type": "object", "properties": {}},
        func=lambda args: "ok",
    )


def test_enregistrer_fs_racine_absente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(filesystem, "charger_racine_sandbox", lambda *a, **k: None)
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False
    assert registre.specs() == []


def test_enregistrer_fs_racine_invalide(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        filesystem, "charger_racine_sandbox", lambda *a, **k: str(tmp_path / "nexiste")
    )
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False
    assert registre.specs() == []


def test_enregistrer_fs_racine_valide_enregistre(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    monkeypatch.setattr(filesystem, "charger_racine_sandbox", lambda *a, **k: str(root))
    monkeypatch.setattr(filesystem, "_chemins_proteges", list)
    monkeypatch.setattr(filesystem, "_fs_specs", lambda racine: [_stub_spec()])
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is True
    assert [s.name for s in registre.specs()] == ["stub_tool"]


def test_sandbox_supported_selon_plateforme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T04 : seule Linux est supportée (fail-closed ailleurs)."""
    monkeypatch.setattr(filesystem.sys, "platform", "win32")
    assert filesystem.sandbox_supported() is False
    monkeypatch.setattr(filesystem.sys, "platform", "darwin")
    assert filesystem.sandbox_supported() is False
    monkeypatch.setattr(filesystem.sys, "platform", "linux")
    assert filesystem.sandbox_supported() is True


def test_enregistrer_fs_plateforme_non_supportee_aucun_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRD-010/T04 : hors Linux, aucun tool et aucune lecture de config."""
    monkeypatch.setattr(filesystem, "sandbox_supported", lambda: False)
    monkeypatch.setattr(
        filesystem,
        "charger_racine_sandbox",
        lambda *a, **k: pytest.fail("config lue hors Linux"),
    )
    monkeypatch.setattr(
        filesystem,
        "valider_racine",
        lambda *a, **k: pytest.fail("racine validée hors Linux"),
    )
    registre = ToolRegistry()
    assert filesystem.enregistrer_fs(registre) is False
    assert registre.specs() == []


# ---------------------------------------------------------------------------
# TICKET-03 — les 4 tools de lecture
# ---------------------------------------------------------------------------


def test_fs_specs_quatre_lectures() -> None:
    specs = filesystem._fs_specs(Path("/sandbox"))
    lecture = specs[:4]  # les 4 tools de lecture (TICKET-03), en tête
    assert [s.name for s in lecture] == [
        "read_file",
        "list_directory",
        "search_files",
        "find_files",
    ]
    for spec in lecture:
        assert spec.description  # description honnête non vide (anglais, §5.4)
        assert spec.parameters["type"] == "object"


def test_read_file_numéroté(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("l1\nl2\nl3\n")
    sortie = filesystem._read_file(sandbox, {"path": "f.txt"})
    assert "l1" in sortie and "l2" in sortie and "l3" in sortie
    assert "3 / 3" in sortie  # en-tête : lignes 1–3 / 3


def test_read_file_offset_limit(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("alpha\nbravo\ncharlie\ndelta\necho\n")
    sortie = filesystem._read_file(sandbox, {"path": "f.txt", "offset": 2, "limit": 2})
    assert "bravo" in sortie and "charlie" in sortie
    assert "alpha" not in sortie and "delta" not in sortie and "echo" not in sortie


def test_read_file_refuse_repertoire(sandbox: Path) -> None:
    (sandbox / "sub").mkdir()
    assert filesystem._read_file(sandbox, {"path": "sub"}).startswith("Refusé")


def test_read_file_refuse_binaire(sandbox: Path) -> None:
    (sandbox / "b.bin").write_bytes(b"\x00\x01\x02")
    assert "binaire" in filesystem._read_file(sandbox, {"path": "b.bin"})


def test_read_file_introuvable(sandbox: Path) -> None:
    assert "introuvable" in filesystem._read_file(sandbox, {"path": "nexiste.txt"})


def test_read_file_refuse_hors_sandbox(sandbox: Path) -> None:
    assert filesystem._read_file(sandbox, {"path": "../secret"}).startswith("Refusé")


def test_read_file_path_requis(sandbox: Path) -> None:
    assert "path" in filesystem._read_file(sandbox, {})


def test_list_directory_entrees(sandbox: Path) -> None:
    (sandbox / "sub").mkdir()
    (sandbox / "a.txt").write_text("x")
    sortie = filesystem._list_directory(sandbox, {})
    assert "sub" in sortie and "a.txt" in sortie
    assert "dir" in sortie and "file" in sortie


def test_list_directory_cache_deny_list(sandbox: Path) -> None:
    (sandbox / ".env").write_text("KEY=v")
    (sandbox / "visible.txt").write_text("x")
    sortie = filesystem._list_directory(sandbox, {})
    assert ".env" not in sortie
    assert "visible.txt" in sortie


def test_list_directory_plafond(sandbox: Path) -> None:
    for i in range(5):
        (sandbox / f"f{i}.txt").write_text("x")
    assert "[tronqué]" in filesystem._list_directory(sandbox, {"limit": 2})


def test_list_directory_refuse_fichier(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("x")
    assert filesystem._list_directory(sandbox, {"path": "f.txt"}).startswith("Refusé")


def test_list_directory_ignores_symlink_sortant(sandbox: Path, tmp_path: Path) -> None:
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    (sandbox / "link").symlink_to(dehors)
    (sandbox / "ici.txt").write_text("x")
    sortie = filesystem._list_directory(sandbox, {})
    assert "link" not in sortie
    assert "ici.txt" in sortie


def test_search_files_trouve(sandbox: Path) -> None:
    (sandbox / "a.txt").write_text("ligne un\nmot-clé ici\n")
    (sandbox / "b.txt").write_text("rien\n")
    sortie = filesystem._search_files(sandbox, {"pattern": "mot-clé"})
    assert "a.txt:2" in sortie
    assert "mot-clé ici" in sortie


def test_search_files_aucun_resultat(sandbox: Path) -> None:
    (sandbox / "a.txt").write_text("rien\n")
    assert "Aucun résultat" in filesystem._search_files(sandbox, {"pattern": "absent"})


def test_search_files_ignores_binaire(sandbox: Path) -> None:
    (sandbox / "b.bin").write_bytes(b"\x00motcle\x00")
    assert "Aucun résultat" in filesystem._search_files(sandbox, {"pattern": "motcle"})


def test_search_files_pattern_requis(sandbox: Path) -> None:
    assert "pattern" in filesystem._search_files(sandbox, {})


def test_search_files_refuse_hors_sandbox(sandbox: Path) -> None:
    sortie = filesystem._search_files(sandbox, {"pattern": "x", "path": "../"})
    assert sortie.startswith("Refusé")


def test_find_files_glob(sandbox: Path) -> None:
    (sandbox / "sub").mkdir()
    (sandbox / "sub" / "a.py").write_text("x")
    (sandbox / "b.txt").write_text("x")
    sortie = filesystem._find_files(sandbox, {"pattern": "**/*.py"})
    assert "sub/a.py" in sortie
    assert "b.txt" not in sortie


def test_find_files_aucun_resultat(sandbox: Path) -> None:
    (sandbox / "a.txt").write_text("x")
    assert "Aucun résultat" in filesystem._find_files(sandbox, {"pattern": "*.xyz"})


# ---------------------------------------------------------------------------
# TICKET-05 — tools d'écriture + approbation liée au contenu
# ---------------------------------------------------------------------------


def test_fs_specs_six_tools_avec_confirmation() -> None:
    specs = filesystem._fs_specs(Path("/sandbox"))
    assert [s.name for s in specs] == [
        "read_file",
        "list_directory",
        "search_files",
        "find_files",
        "write_file",
        "edit_file",
    ]
    par_nom = {s.name: s for s in specs}
    # Les tools d'écriture déclarent un prédicat de confirmation (HITL) ; les
    # tools de lecture non.
    assert par_nom["write_file"].confirmation is not None
    assert par_nom["edit_file"].confirmation is not None
    assert par_nom["read_file"].confirmation is None


def test_empreinte() -> None:
    import hashlib

    attendu = hashlib.sha256(b"abc").hexdigest()
    assert filesystem._empreinte("abc") == attendu
    assert filesystem._empreinte(b"abc") == attendu


def test_diff_unifie_borne_identiques() -> None:
    assert filesystem._diff_unifie_borne("a\n", "a\n", "f") == "(aucun changement)"


def test_diff_unifie_borne_tronque() -> None:
    ancien = "".join(f"a{i}\n" for i in range(300))
    nouveau = "".join(f"b{i}\n" for i in range(300))
    diff = filesystem._diff_unifie_borne(ancien, nouveau, "f")
    assert "lignes de diff" in diff  # marqueur de troncature au-delà du plafond


def test_appliquer_edit() -> None:
    assert filesystem._appliquer_edit("aXb", "X", "Y", False) == ("aYb", None)
    _, erreur = filesystem._appliquer_edit("aXbXc", "X", "Y", False)
    assert erreur is not None and "ambigu" in erreur
    resultat, erreur = filesystem._appliquer_edit("aXbXc", "X", "Y", True)
    assert resultat == "aYbYc" and erreur is None
    _, erreur = filesystem._appliquer_edit("abc", "X", "Y", False)
    assert erreur is not None and "absent" in erreur
    _, erreur = filesystem._appliquer_edit("abc", "a", "a", False)
    assert erreur is not None and "identique" in erreur


def test_write_file_cree_avec_parents(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    args = {"path": "sous/a.txt", "content": "hello\n"}
    desc = filesystem._confirmation_write(sandbox, pending, args)
    assert desc is not None and "content_sha256" in desc and "création" in desc
    resultat = filesystem._write_file(sandbox, pending, args)
    assert "Créé" in resultat
    assert (sandbox / "sous" / "a.txt").read_text() == "hello\n"


def test_write_file_ecrase(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("v1\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "content": "v2\n"}
    desc = filesystem._confirmation_write(sandbox, pending, args)
    assert "écrasement" in desc
    assert "Écrasé" in filesystem._write_file(sandbox, pending, args)
    assert (sandbox / "f.txt").read_text() == "v2\n"


def test_write_file_sans_approbation_refuse(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    resultat = filesystem._write_file(
        sandbox, pending, {"path": "f.txt", "content": "X"}
    )
    assert "aucune approbation" in resultat
    assert not (sandbox / "f.txt").exists()  # aucune écriture sur disque


def test_write_file_payload_change_deny(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "content": "X"}
    filesystem._confirmation_write(sandbox, pending, args)  # approuve « X »
    args["content"] = "Y"  # payload modifié (injection / bug simulé)
    resultat = filesystem._write_file(sandbox, pending, args)
    assert "payload changed after approval" in resultat
    assert not (sandbox / "f.txt").exists()  # non exécuté


def test_write_file_expected_hash_ok(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("v1\n")
    pending: dict[str, str] = {}
    args = {
        "path": "f.txt",
        "content": "v2\n",
        "expected_hash": filesystem._empreinte("v1\n"),
    }
    filesystem._confirmation_write(sandbox, pending, args)
    assert "Écrasé" in filesystem._write_file(sandbox, pending, args)
    assert (sandbox / "f.txt").read_text() == "v2\n"


def test_write_file_expected_hash_divergent(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("v1\n")
    pending: dict[str, str] = {}
    args = {
        "path": "f.txt",
        "content": "v2\n",
        "expected_hash": filesystem._empreinte("AUTRE"),
    }
    filesystem._confirmation_write(sandbox, pending, args)
    resultat = filesystem._write_file(sandbox, pending, args)
    assert "expected_hash divergent" in resultat
    assert (sandbox / "f.txt").read_text() == "v1\n"  # inchangé


def test_write_file_refuse_contenu_binaire(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "content": "abc\x00def"}
    assert filesystem._confirmation_write(sandbox, pending, args) is None
    assert "binaire" in filesystem._write_file(sandbox, pending, args)


def test_write_file_refuse_hors_sandbox(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    args = {"path": "../secret.txt", "content": "X"}
    assert filesystem._confirmation_write(sandbox, pending, args) is None
    assert filesystem._write_file(sandbox, pending, args).startswith("Refusé")


def test_write_file_refuse_symlink_sortant(sandbox: Path, tmp_path: Path) -> None:
    """Écriture via symlink sortant : refusée, rien écrit hors sandbox.

    Non-régression fuite d'information (retour IRL 2026-12-16) : le message de
    refus ne doit **pas** divulguer la cible résolue du symlink (canal
    d'information potentiel pour un contenu injecté).
    """
    evil = tmp_path / "dehors"
    evil.mkdir()
    (sandbox / "link").symlink_to(evil)
    pending: dict[str, str] = {}
    args = {"path": "link/fichier.txt", "content": "X"}
    assert filesystem._confirmation_write(sandbox, pending, args) is None
    resultat = filesystem._write_file(sandbox, pending, args)
    assert resultat.startswith("Refusé")
    assert not (evil / "fichier.txt").exists()  # aucune écriture hors sandbox
    assert str(evil) not in resultat  # cible résolue non divulguée


def test_edit_file_remplace(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("ligne1\nligne2\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "ligne2", "new_string": "ligne2-bis"}
    desc = filesystem._confirmation_edit(sandbox, pending, args)
    assert desc is not None and "content_sha256" in desc
    assert "Modifié" in filesystem._edit_file(sandbox, pending, args)
    assert (sandbox / "f.txt").read_text() == "ligne1\nligne2-bis\n"


def test_edit_file_absent_refuse(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("abc\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "Z", "new_string": "Y"}
    assert filesystem._confirmation_edit(sandbox, pending, args) is None
    assert "absent" in filesystem._edit_file(sandbox, pending, args)


def test_edit_file_ambigu_refuse_sans_replace_all(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("x x x\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "x", "new_string": "y"}
    assert filesystem._confirmation_edit(sandbox, pending, args) is None
    assert "ambigu" in filesystem._edit_file(sandbox, pending, args)


def test_edit_file_replace_all(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("x x x\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "x", "new_string": "y", "replace_all": True}
    assert filesystem._confirmation_edit(sandbox, pending, args) is not None
    assert "Modifié" in filesystem._edit_file(sandbox, pending, args)
    assert (sandbox / "f.txt").read_text() == "y y y\n"


def test_edit_file_identique_refuse(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("abc\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "a", "new_string": "a"}
    assert filesystem._confirmation_edit(sandbox, pending, args) is None
    assert "identique" in filesystem._edit_file(sandbox, pending, args)


def test_edit_file_ne_cree_pas(sandbox: Path) -> None:
    pending: dict[str, str] = {}
    args = {"path": "nouveau.txt", "old_string": "a", "new_string": "b"}
    assert filesystem._confirmation_edit(sandbox, pending, args) is None
    assert "inexistant" in filesystem._edit_file(sandbox, pending, args)
    assert not (sandbox / "nouveau.txt").exists()


def test_edit_file_fichier_change_deny(sandbox: Path) -> None:
    (sandbox / "f.txt").write_text("a\nb\n")
    pending: dict[str, str] = {}
    args = {"path": "f.txt", "old_string": "b", "new_string": "B"}
    filesystem._confirmation_edit(
        sandbox, pending, args
    )  # approuve « a\nb\n » → « a\nB\n »
    (sandbox / "f.txt").write_text("a\nb\nc\n")  # fichier modifié depuis la proposition
    resultat = filesystem._edit_file(sandbox, pending, args)
    assert "payload changed after approval" in resultat
    assert (sandbox / "f.txt").read_text() == "a\nb\nc\n"  # inchangé
