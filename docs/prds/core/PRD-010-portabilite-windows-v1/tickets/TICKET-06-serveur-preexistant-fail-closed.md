# TICKET-06 — Contrôle des serveurs préexistants fail-closed hors Linux

- PRD : `PRD-010-portabilite-windows-v1`
- App / périmètre : Console (TheRing)
- Statut : validé
- Dépend de : —
- Dernière maj : 2026-12-26

## Objectif (atomique)

Hors Linux, `stop_preexisting_server` échoue immédiatement avec une
`ProviderUnavailableError` explicite (« non supporté sur cette plateforme —
WSL2 requis ») au lieu de lancer `ss`/lire `/proc` et de produire un message
« introuvable » ou un timeout trompeur.

## Périmètre

- `src/ai_studio/thering/console/api/inference.py` :
  - garde de plateforme explicite dans `stop_preexisting_server` **avant**
    `_listening_pids` (proposition : condition `sys.platform != "linux"`, ou
    helper local monkeypatchable `_preexisting_stop_supported()`) ; message
    `ProviderUnavailableError` contenant « non supporté » et « WSL2 » ;
  - documenter `_listening_pids` comme Linux-only (`ss` + `/proc`) ;
- tests : `tests/console/test_console_inference.py` — hors Linux simulé
  (monkeypatch du helper/`sys.platform`) : `stop_preexisting_server` lève
  `ProviderUnavailableError` sans invoquer `subprocess.run` (`ss`) ; cas Linux
  inchangé (tests existants ou ajout d'un test de non-régression ciblé).

Hors périmètre : adaptateur Windows réel (WMI/PowerShell/psutil, Job Objects,
`CTRL_BREAK_EVENT` — hors v1), démarrage/arrêt des serveurs possédés par la
Console (hors support moteur local), TICKET-05 (runs TheRing), modification du
flux de confirmation UI.

## Critères d'acceptation

- [ ] Hors Linux simulé : `stop_preexisting_server("http://127.0.0.1:8080/…")`
      lève `ProviderUnavailableError` avec un message mentionnant la plateforme
      non supportée et WSL2, **sans** appeler `subprocess.run`/`ss` ni lire
      `/proc`.
- [ ] Sous Linux : comportement inchangé (détection PID via `ss`,
      reconnaissance du serveur, SIGTERM, boucle d'attente) ; tests existants
      verts.
- [ ] `./check.sh` au vert ; commit référencé `[PRD-010/TICKET-06]`.

## Plan d'attaque

1. Ajouter la garde de plateforme en tête de `stop_preexisting_server`
   (message explicite).
2. Documenter `_listening_pids` Linux-only.
3. Ajouter le test plateau simulé (monkeypatch) + vérifier la non-régression
   Linux.
4. Lancer `./check.sh`, consigner dans les notes.

## Notes / décisions

ETUDE-001 §2.3 / PRD-010 §2.5 : `_listening_pids` utilise
`["ss", "-ltnpH", …]` et `/proc/<pid>/cmdline`, absents sous Windows ; le
`OSError` est actuellement avalé en `set()` → message trompeur ou timeout via
`Path(f"/proc/{pid}").exists()`. Le contrôle serveur local est hors support
natif (ETUDE-001 §5 n°1–2) ; seule l'erreur explicite est traitée ici.

- Implémenté le 2026-12-26 : `_preexisting_stop_supported()` (`sys.platform ==
  "linux"`) dans `thering/console/api/inference.py` ; `stop_preexisting_server`
  lève `ProviderUnavailableError` (« fermeture d'un serveur préexistant non
  supportée sur cette plateforme — utiliser WSL2 ») avant tout `ss`/`/proc` ;
  `_listening_pids` documenté Linux-only. Test ajouté
  `test_stop_preexisting_server_non_supporte_hors_linux`
  (`tests/console/test_console_inference.py`) : refus sans lancer `ss`.
  `./check.sh` vert (936 passed, 2 skipped).
