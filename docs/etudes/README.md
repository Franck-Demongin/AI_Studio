# docs/etudes/ — le mécanisme « étude »

Études exploratoires, plus légères qu'un PRD : **pas de tickets**, le livrable est
un document de synthèse (+ l'implémentation si elle est validée). Ce fichier
rappelle la conduite ; il **oriente et renvoie** — il ne duplique ni
`templates/ETUDE.md` ni `CONVENTIONS.md`.

- **Template** : `templates/ETUDE.md` — 7 sections (Demande, Recherches, Analyse
  de faisabilité, Proposition, Décisions, Implémentation et tests, Suites
  possibles).
- **Numérotation** : `ETUDE-NNN`, **compteur propre** (distinct du `PRD-NNN`
  partagé, cf. C-008), attribuée **au lancement** (prochain libre = max existant + 1).
- **Emplacement** : un dossier par étude — `ETUDE-NNN-<slug>/ETUDE.md`.
- **Provenance** : numérotation neuve dans AI Studio ; les études du legacy
  (`ETUDE-001..009` dans `~/Dev/python/PolyStrata/docs/etudes/`) restent
  consultables là-bas (cf. `docs/LEGACY.md`).

## Quand une étude, quand un PRD ?

| | **Étude** (ici) | **PRD** (`docs/prds/{core,katia,thering,process}/`) |
| --- | --- | --- |
| Intention | creuser, comprendre, arbitrer (exploratoire) | construire une initiative définie |
| Périmètre | méthode, outillage transverse, design d'app à trancher | apps produit (KatIA, TheRing, Console) ou process transverse |
| Tickets | non | oui (atomiques) |
| Livrable | document de synthèse (+ implémentation si validée) | code + tests |

L'étude sert aux idées **trop vastes, floues, ou explorant des directions
intactes** — ou aux notions complexes à creuser **avant** tout PRD. **Garde-fou** :
l'étude ne doit pas devenir le moyen de *différer* une décision qu'on pourrait
trancher maintenant. Le choix étude-vs-PRD émerge de la discussion à la saisie
(jugement, pas règle mécanique) ; une entrée du `BACKLOG.md` peut porter une
« suite suggérée » (PRD direct ou étude préalable).

**Pourquoi les études restent à plat** — contrairement aux PRD, `docs/etudes/`
n'est **pas** segmenté par périmètre : chaque étude définit son propre périmètre,
qui peut être transverse à plusieurs dossiers PRD (`core/`, `katia/`, `thering/`,
`process/`) et déboucher sur plusieurs PRD distincts. Une segmentation symétrique
serait donc artificielle (et overkill).

**Étude de capacité** — si l'objet de l'étude est une *capacité* qui pourrait
devenir produit (ex. une boucle d'agent autonome), l'étude reste légitime : le
PoC demeure hors périmètre produit tant qu'un PRD ne le promeut pas, la question
produit est arbitrée en §7, et un PRD capacité peut être lancé après validation.

## Cycle de vie

1. **Lancement** — créer `ETUDE-NNN-<slug>/ETUDE.md` depuis `templates/ETUDE.md`,
   remplir §1 (Demande) ; retirer l'entrée du `BACKLOG.md` le cas échéant.
2. **Recherches** (§2) — via le skill `documentaliste` : brain d'abord
   (`INDEX.md` → `notes/`), puis `brain/raw/`, puis web (toute recherche web est
   **ré-ingérée**). Citer les notes/sources dans §2. **Ordre d'ingestion** : toute
   recherche web est ingérée *avant* d'être citée (raw + note) ; pour une source
   web longue, l'archivage `raw/` peut être une **extraction curatée fidèle**,
   marquée comme telle dans son en-tête.
3. **Analyse** (§3) — faisabilité, contraintes, risques, options. Tâche ardue :
   cf. C-004 (plan validé avant code) et C-006 (vision globale, pas de « fixette »).
4. **Proposition + décisions** (§4-§5) — solution retenue, arbitrages ; **les
   décisions vivent au §5, pas dans le brain** (principe C-007). Le demandeur
   tranche (cf. C-003 : feu vert explicite).
5. **Implémentation** (§6) si validée — PRD si l'initiative est définie (surtout
   avec impact produit), sinon implémentation légère ; tests.
6. **Suites possibles** (§7) — renvois vers PRD/BACKLOG si la demande déborde
   sur le produit.

**Granularité des tours** — un lancement ne se limite pas à §1 : selon la demande,
l'agent peut enchaîner §1–§4 dans la foulée en laissant §5 (décisions) ouvert. À
l'intake, trier les points ouverts — **bloquants** (le travail change selon la
réponse → demander), **non bloquants** (procéder avec un défaut documenté + §5),
**arbitrages** (résoudre et surfacer, veto-able) — et lancer §1 **en parallèle**,
sans blocage. Les contraintes du demandeur se formulent en §1 et se traitent en §3.

## Ce que l'utilisateur garde

Curatelle des sources, orientation des analyses, bonnes questions, relecture,
décisions finales. Le reste (résumés, index, log, cohérence du brain) revient à
l'agent — cf. `brain/SCHEMA.md`.
