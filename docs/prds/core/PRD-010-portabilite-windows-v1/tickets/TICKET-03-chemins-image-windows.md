# TICKET-03 — Détection des chemins d'image Windows

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : Core (KatIA — détection d'images)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

`core/images.py` reconnaît les chemins d'image Windows (lecteur `C:\…`, UNC
`\\serveur\…`, séparateur `\`, y compris avec espaces) comme candidats chemin,
sans régression sur les chemins POSIX (`/`, `~`, `.`).

## Périmètre

- `src/ai_studio/core/images.py` :
  - `_is_pathish` : reconnaître `\`, une lettre de lecteur (`C:`) et un préfixe
    UNC (`\\`) en plus de `/` et `~` ;
  - règle 1 de `detect_images` (question entière commençant par un chemin) :
    reconnaître un chemin absolu Windows (lecteur `X:\`/`X:/`, UNC `\\`) en
    plus de `/`, `~`, `.` — espaces inclus ;
- tests : logique pure de détection (plateforme-indépendante, ex. chaînes
  `C:\…`/`\\serveur\…` reconnues comme pathish) + test avec fichier réel
  (`tmp_path`) pour chemin Windows uniquement sous Windows si nécessaire
  (`pytest.mark.skipif(sys.platform != "win32")`), et non-régression des cas
  POSIX existants ; fichiers `tests/core/test_tools.py`/`tests/katia/test_chat.py`
  selon emplacement des tests `detect_images`.

Hors périmètre : autres heuristiques de chemins, `os.access`/ACL Windows,
traitement binaire ou multimodal, résolution des jonctions/symlinks.

## Critères d'acceptation

- [ ] `_is_pathish("C:\\Users\\x\\img.png")` et
      `_is_pathish("\\\\srv\\partage\\img.png")` → `True` ;
      `_is_pathish("photo")` → `False` ; cas POSIX inchangés.
- [ ] `detect_images` reconnaît une question commençant par `C:\…\img.png`
      (y compris avec espaces dans le chemin) — test logique pur au minimum,
      test disque conditionné Windows si le chemin doit exister.
- [ ] Tests POSIX existants (règle 1 `/ ~ .`, chemins à espaces, faux
      positifs `.png` isolé) non régressés.
- [ ] `./check.sh` au vert ; commit référencé `[PRD-010/TICKET-03]`.

## Plan d'attaque

1. Étendre `_is_pathish` et le test de préfixe de la règle 1 (constantes
   documentées : regex lecteur `^[A-Za-z]:[\\/]`, préfixe UNC `^\\\\`).
2. Ajouter les tests unitaires de détection pure (et un test `tmp_path`
   Windows-only si utile).
3. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

Constat ETUDE-001 §2.3 : `_is_pathish` actuel = `"/" in token or
token.startswith("~")` ; règle 1 = `startswith(("/", "~", "."))`. Aucune
détection Windows spécifique n'existait. PRD-010 §2.3 : détection seule, pas
de refonte de l'accessibilité (`os.access`).

- Implémenté le 2026-12-26 : `_WIN_ABS_RE` (lecteur `X:\`/`X:/` ou UNC `\\`)
  et `_WIN_DRIVE_RE` dans `core/images.py` ; `_is_pathish` reconnaît `\`,
  lecteur et UNC ; règle 1 reconnaît un chemin absolu Windows (espaces inclus).
  Tests ajoutés dans `tests/katia/test_chat.py` : lecteur absent pathish, UNC
  absent pathish, absolu Windows à espaces (règle 1), chemin Windows réel
  (skipif non-Windows). `./check.sh` vert (927 passed, 2 skipped).
