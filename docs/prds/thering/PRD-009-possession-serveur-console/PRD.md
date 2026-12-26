# PRD-009 — Possession serveur et message de confirmation (Console TheRing)

> Exigences d'une initiative. Dossier : `PRD.md` (+ `tickets/` après validation).
> Emplacement : `docs/prds/thering/PRD-009-possession-serveur-console/` (périmètre
> `thering`, nature `tech`). Point de reprise global : `STATUS.md`.
> État : **en cours** (2026-12-26) — points §5 tranchés ; T01–T03 validés
> (T03 = retour IRL) ; validation IRL du demandeur attendue (C-003 : aucun
> merge sans accord explicite).

## 1. Contexte et objectif

La Console TheRing peut déclarer plusieurs providers `kind = "polystrata"`
pointant vers le **même serveur local** (`http://127.0.0.1:8080/v1`, sonde
`/health`) avec des réglages de lancement différents — par exemple
`polystrata` (`parallel = 1`) et `polystrata-4` (`parallel = 4`). Les tests IRL
du 2026-12-26 (changements de provider/modèle, serveur possédé par
l'application) ont révélé un défaut du seul **message de confirmation** de la
Console, sans erreur moteur :

- en passant de `polystrata` à `polystrata-4`, la modale peut afficher
  « Le serveur « `polystrata-4` » n'a pas été démarré par l'application.
  Confirmer sa fermeture pour utiliser « `polystrata` / `qwen4-…` ». » ;
- dans l'autre sens, alors que l'application possède le serveur sous
  `polystrata-4`, elle affiche « Le serveur « `polystrata` » n'a pas été
  démarré par l'application… » pour utiliser `polystrata-4 / nemochonk-…`.

**Constat vérifié** (code `ai_studio/thering/console/api/inference.py`, 2026-12-26) :

- `InferenceManager._owned` suit la possession par `provider_id`.
- `preexisting_managed_running()` parcourt les providers `managed` absents de
  `_owned` et sonde leur `/health`. Deux providers partageant le port 8080
  rendent donc le provider « frère » non possédé visible comme un serveur
  préexistant, alors que c'est le même processus serveur possédé par l'app.
- `default_change_plan()` déclenche la modale dès que
  `preexisting_managed_running()` retourne un résultat, sans vérifier si le
  serveur est déjà possédé (directement ou via un endpoint partagé).
- Le message mélange `running_id` (id de provider arbitraire) et le couple
  cible `provider_id / model_id`.
- `apply_default_change()` ne fait pas ce que la modale annonce : si le
  provider cible est possédé, il effectue une bascule à chaud
  `/api/models/load` (les flags de lancement du provider sont conservés, ex.
  `--batch 4` sous `polystrata-4`, y compris pour Mistral — comportement voulu) ;
  si le provider cible diffère, il arrête le serveur possédé et le prochain run
  démarre la config cible avec son `parallel`.

**Preuves dans les logs serveur** (PolyStrata, 2026-12-26) : démarrages propres
sans erreur — Mistral sans `--batch` sous `polystrata` (09:50), Qwen4 sans
`--batch` après bascule à chaud dans le même provider (09:53), Qwen4 avec
`--batch 4` après changement de provider (09:54), Mistral avec `--batch 4`
après bascule à chaud sous `polystrata-4` (09:56). Les runs et `settings.toml`
confirment la séquence ; aucun log applicatif persistant n'existe côté Console.

**Objectif unique et vérifiable** : un serveur local possédé par l'application
n'est jamais présenté comme préexistant, quel que soit le nombre de providers
`polystrata` partageant son endpoint ; la confirmation modale est réservée au
**vrai serveur externe** non possédé, avec un message qui désigne l'endpoint/le
port concerné sans mélanger les ids de configuration.

## 2. Périmètre

### Inclus

1. **Possession suivie par endpoint local**
   - L'identité d'un serveur possédé couvre son endpoint local (URL/port
     normalisés dérivés de `chat_url`/`probe_url`), pas seulement le
     `provider_id` qui l'a lancé.
   - Un provider `managed` qui partage l'endpoint d'un serveur possédé par
     l'application n'est jamais retourné comme « serveur préexistant ».
   - La détection d'un vrai serveur externe reste possible quand l'application
     ne possède aucun serveur sur cet endpoint.

2. **Changement de modèle dans le provider possédé**
   - Aucune modale de confirmation.
   - Bascule à chaud `/api/models/load` comme aujourd'hui ; les réglages de
     lancement du provider sont conservés (`parallel`/`--batch` inchangés,
     y compris pour Mistral sous `polystrata-4`).

3. **Changement de provider partageant le même endpoint**
   - Aucune modale de confirmation : le serveur appartient à l'application.
   - L'application arrête son serveur possédé (comportement existant de
     `apply_default_change`) et le prochain run lance le provider cible avec sa
     propre config (`parallel` cible appliqué au démarrage).
   - Un changement de thinking seul reste sans effet sur le serveur.

4. **Confirmation pour un vrai serveur externe**
   - Si aucun serveur n'est possédé par l'application et qu'un serveur local
     répond déjà sur l'endpoint concerné, la modale de confirmation est
     conservée ; annuler ne persiste rien, confirmer arrête ce serveur une fois
     (via `stop_preexisting_server`).
   - Le message ne présente plus un `provider_id` arbitraire comme identité du
     serveur : il désigne l'endpoint/le port local préexistant (ex.
     `http://127.0.0.1:8080`) et le couple cible
     `provider / model` à utiliser.

5. **Cohérence et non-régression**
   - Le texte de la modale est explicite pour l'opérateur, sans contradiction
     avec l'action réellement appliquée.
   - Les comportements existants sont préservés : confirmation externe,
     bascule à chaud, rollback de `settings.toml` en cas d'échec d'application,
     verrouillage pendant un run, changement de thinking seul, résolution
     provider/modèle par la Console.
   - Tests backend/API et, si le message le nécessite, tests/mocks Console mis à
     jour ; pas de régression visuelle de la modale.
6. **Retour visuel de chargement du modèle (retour IRL TICKET-03)**
   - Pendant un changement de modèle depuis le sélecteur de la Console, une
     modale dédiée avec un petit spinner indique le chargement du modèle cible
     (`provider · model`) jusqu'à la fin de la requête `POST /api/defaults`
     (succès ou erreur) ; aucune superposition avec la modale de confirmation
     d'un serveur externe ; aucun changement pour un thinking seul.

### Exclus (hors périmètre)

- Modifier la politique de lancement, les valeurs `parallel`/`max_concurrent`
  ou une éventuelle restriction « Mistral interdit sous `polystrata-4` » : la
  combinaison reste permise avec `--batch 4` selon le provider choisi.
- Changer le schéma de `settings.toml` ou l'API publique des providers.
- Ajouter une modale informative de redémarrage ou de confirmation pour un
  serveur possédé (choix A validé au cadrage : aucune modale dans ce cas) ; le
  seul retour ajouté est la modale de **chargement** du modèle (spinner,
  TICKET-03), sans confirmation.
- Refondre le cycle de vie des serveurs `managed` ou ajouter une journalisation
  applicative persistante.
- Toute modification du moteur PolyStrata ou de ses run configs.

## 3. Contraintes techniques

- Python 3.13, typage complet, `mypy --strict` sur `src/ai_studio/`, ruff lint
  et format, tests pytest (un fichier par module miroir).
- Module principal : `src/ai_studio/thering/console/api/inference.py` ;
  réutiliser les helpers existants (`health_url`, `probe_ready`,
  `load_providers_config`, `stop_preexisting_server`) et préserver les contrats
  publics de `InferenceManager` (`owned_ids`, `default_change_plan`,
  `apply_default_change`, `prepare_test_file`, `stop_all`).
- La possession doit rester limitée au process Console (aucune détection de PID
  externe ajoutée) ; la normalisation d'endpoint doit gérer les variantes
  usuelles (`localhost`/`127.0.0.1`, slash final, chemin `/v1`).
- Tests à couvrir dans `tests/console/test_console_defaults_lifecycle_ui.py` (ou
  fichier console dédié) : deux providers `polystrata` partageant `base_url` ;
  modèle changé sous provider possédé → pas de confirmation + bascule à chaud ;
  provider frère → pas de confirmation + arrêt du possédé ; serveur externe
  sans possession → confirmation + message par endpoint + arrêt sur
  confirmation ; non-régression des cas existants (ollama externe, rollback,
  thinking seul).
- Frontend React/Vitest : aucun changement attendu si la modale reste générique
  (`ProviderMenu`/`ModelSettings` affichent `updated.message`) ; vérifier les
  tests existants et faire une recette Console (modale) via le skill
  `console-ui-check` ou test manuel ciblé.
- Gate de livraison : `./check.sh` au vert (ruff, format, mypy `--strict`,
  Biome, build Vite, Vitest, pytest). Un commit par ticket avec référence
  `[PRD-009/TICKET-NN]`.

## 4. Backlog

| Proposition | Statut | Note |
| --- | --- | --- |
| Modale informative « redémarrage du serveur possédé » | non retenue | Choix A validé au cadrage : pas de modale quand le serveur est possédé par l'application. |
| Résoudre le provider externe en interrogeant `/v1/models` et en le rapprochant des `default_model` | non retenue | Ambigu avec deux providers partageant le même serveur ; le message par endpoint/port est plus sûr et suffit à l'action. |
| Suivre les serveurs possédés par PID/port plutôt que par endpoint normalisé | différé | Complexité inutile pour ce correctif ; à réévaluer si les endpoints locaux multiples deviennent un cas d'usage. |
| Empêcher la combinaison Mistral × `polystrata-4` | non retenue | La combinaison est légitime avec les réglages du provider (`--batch 4`) et a donné des résultats corrects IRL. |
| Indicateur de chargement inline dans le menu (sans modale) | non retenue | Retour IRL 2026-12-26 : une modale dédiée avec spinner rend la latence de bascule perceptible sans ambiguïté (TICKET-03). |

## 5. Points tranchés (validation du 2026-12-26)

1. **Changement de provider sur un endpoint partagé possédé par l'app** —
   *tranché (choix A)* : aucune modale ; l'application arrête son serveur
   possédé et le prochain run lance la config cible. La modale reste réservée
   au vrai serveur externe non possédé.
2. **Formulation du message pour un serveur externe** — *tranché* :
   « Un serveur local préexistant (`http://127.0.0.1:8080`) n'a pas été
   démarré par l'application. Confirmer sa fermeture pour utiliser
   `provider / model` ? » ; conserver le titre actuel de la modale
   (« Confirmation fermeture du serveur »), sans `provider_id` comme identité
   du serveur.
3. **Portée de la détection externe avec plusieurs endpoints locaux** —
   *tranché* : conserver le comportement actuel (premier serveur `managed`
   non possédé qui sonde `ready`), en l'appliquant par endpoint lorsque
   plusieurs providers partagent le même ; ne pas élargir la chasse aux
   serveurs sur d'autres ports dans ce PRD.
4. **Découpage en tickets** — *tranché* : deux tickets atomiques,
   TICKET-01 (détection/plan/apply par endpoint + tests) et TICKET-02 (message
   de confirmation et recette Console) ; extension IRL : TICKET-03 (modale de
   chargement du modèle avec spinner, retour du 2026-12-26).
