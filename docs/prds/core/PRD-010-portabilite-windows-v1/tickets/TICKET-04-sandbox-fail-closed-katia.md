# TICKET-04 — Garde plateforme sandbox et désactivation fail-closed KatIA

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : Core + KatIA
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

Hors Linux, la sandbox fichiers n'est pas supportée : un garde plateforme
unique et testable fait que `enregistrer_fs` n'enregistre **aucun** tool
filesystem et la CLI KatIA affiche un message explicite distinct (« sandbox non
supportée sur cette plateforme — utiliser WSL2 »), au lieu du message
« non configurée ou invalide ».

## Périmètre

- `src/ai_studio/core/filesystem.py` :
  - fonction publique `sandbox_supported() -> bool` retournant
    `sys.platform == "linux"` (monkeypatchable en test) ;
  - `enregistrer_fs(registre)` : si `not sandbox_supported()` → retourne
    `False` sans lire la config ni valider de racine ni enregistrer de tool
    (fail-closed) ;
- `src/ai_studio/katia/cli.py` : message dédié quand la plateforme n'est pas
  supportée (distinct de « sandbox non configurée ou invalide ») :
  « filesystem : sandbox non supportée sur cette plateforme (Windows) — utiliser
  WSL2 — tools filesystem indisponibles » (style `dim`, ligne unique) ;
- tests : `tests/core/test_filesystem.py` (ou
  `tests/core/test_filesystem_integration.py`) via
  `monkeypatch.setattr(... "sandbox_supported", lambda: False)` :
  `enregistrer_fs` retourne `False` et le registre ne contient aucun tool
  filesystem ; test CLI du message (`tests/katia/test_cli.py` ou test unitaire
  dédié) ; cas Linux inchangé.

Hors périmètre : TheRing runtime (TICKET-05), contrôle serveur préexistant
(TICKET-06), portage complet de la sandbox Windows (chemins UNC/ADS/noms
réservés/jonctions/isolation OS), modification de `valider_racine` /
`safe_resolve` (conservés pour Linux ; non utilisés hors Linux par les tools).

## Critères d'acceptation

- [ ] `sandbox_supported()` renvoie `True` sur Linux, `False` sinon
      (test via monkeypatch de `sys.platform` ou de la fonction).
- [ ] Hors Linux simulé : `enregistrer_fs` retourne `False`, aucun tool
      filesystem n'est enregistré (même si `[sandbox] root` est configurée et
      valide), `charger_racine_sandbox`/`valider_racine` ne sont pas appelés.
- [ ] La CLI KatIA affiche le message « sandbox non supportée sur cette
      plateforme (Windows) — utiliser WSL2 » (et non « non configurée ou
      invalide ») quand la plateforme n'est pas supportée ; le message existant
      reste pour Linux sans config valide.
- [ ] Comportement et tests Linux inchangés ; `./check.sh` au vert ; commit
      référencé `[PRD-010/TICKET-04]`.

## Plan d'attaque

1. Ajouter `sandbox_supported()` dans `core/filesystem.py` (docstring Google,
   référence PRD-010 AI Studio qualifiée, C-012).
2. Garder `enregistrer_fs` en tête (`if not sandbox_supported(): return False`)
   puis adapter la condition d'affichage dans `katia/cli.py`.
3. Tests : monkeypatch de `sandbox_supported` ; vérifier le libellé CLI.
4. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

PRD-010 §5 pts 3–5 validés : fonction publique monkeypatchable dans
`core/filesystem.py` ; gate strict `sys.platform == "linux"` (macOS aussi
fail-closed) ; libellé du message CLI retenu tel que proposé. Décision
ETUDE-001 §5 n°4 : aucune exposition des tools fichiers hors Linux.

- Implémenté le 2026-12-26 : `sandbox_supported()` (`core/filesystem.py`,
  `sys.platform == "linux"`) ; `enregistrer_fs` court-circuite (retour `False`,
  aucune lecture config/validation) hors Linux ; `katia/cli.py` :
  `_message_fs_indispo()` (message dédié « sandbox non supportée sur cette
  plateforme (Windows) — utiliser WSL2 ») utilisé par `_repl`. Tests ajoutés :
  `test_sandbox_supported_selon_plateforme`,
  `test_enregistrer_fs_plateforme_non_supportee_aucun_tool` (core) et
  `test_message_fs_indispo_plateforme_non_supportee`,
  `test_message_fs_indispo_linux_sans_config` (katia). `./check.sh` vert
  (931 passed, 2 skipped).
