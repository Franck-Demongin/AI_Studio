# SCHEMA — conventions du second cerveau (brain/)

> Base de connaissances du projet AI Studio, inspirée du pattern « LLM Wiki »
> de Karpathy (`brain/raw/2026-12-14-llm-wiki-karpathy.md`). Adaptation vanilla :
> markdown + git + scripts Python, sans Obsidian ni moteur vectoriel.
> Ce fichier est le « schema » du pattern : il définit la structure, les
> conventions et les workflows. Il évolue avec la base (co-agné par
> l'utilisateur et l'agent).

## Trois couches

| Couche | Emplacement | Propriété | Règle |
| --- | --- | --- | --- |
| Sources brutes | `brain/raw/` | **immuable** | jamais modifiée après dépôt ; c'est la source de vérité |
| Wiki | `brain/notes/` | écrit par l'agent | l'utilisateur lit, l'agent écrit et maintient |
| Schéma | `brain/SCHEMA.md` | co-édité | conventions et workflows (ce fichier) |

Fichiers spéciaux : `brain/INDEX.md` (catalogue généré), `brain/LOG.md`
(journal chronologique append-only).

**Hors périmètre brain** : les **décisions** d'initiatives (arbitrages,
choix tranchés, périmètre) — elles vivent dans les PRD, pas ici (cf.
`CONVENTIONS.md` C-007). Le brain ne conserve que la connaissance ; les
décisions pré-PRD transitent par l'entrée du `BACKLOG.md`, puis sont
transcrites au PRD au lancement (note brain amincie, renvoi subsistant).

## Nommage et langue

- Notes en **français** ; fichiers en `kebab-case` (`subprocess-python.md`).
- Sources brutes : `AAAA-MM-DD-<slug>.md` (date de dépôt).
- Liens entre notes : chemins relatifs markdown (`[texte](../notes/autre.md)`
  depuis `notes/` : `[texte](autre.md)`).

## Frontmatter des notes (obligatoire)

```yaml
---
type: source | entity | concept | synthesis | experience
title: Titre lisible
summary: Une ligne pour l'index (≤ 120 caractères).
tags: [tag1, tag2]
created: AAAA-MM-DD
updated: AAAA-MM-DD
sources: [chemin/vers/raw, ou vide]
---
```

Types de pages :

- **source** — résumé structuré d'une source brute (thèse, points clés,
  citations utiles, limites) ;
- **entity** — une chose du projet ou de l'écosystème (le moteur/serveur PolyStrata,
  un endpoint, un outil) ;
- **concept** — un mécanisme général (gestion des subprocess, SSE, MoE) ;
- **synthesis** — une analyse comparative ou une réponse re-fichée (effet
  composé : les questions de l'utilisateur enrichissent la base) ;
- **experience** — une leçon vécue en session (bug, sémantique découvert) ;
  source = la session elle-même, citée dans `sources` si reproductible.

## Workflow « ingest » (dépôt d'une source)

1. Déposer la source dans `brain/raw/` (immuable dès le dépôt) ; pour le web,
   archiver d'abord le texte extrait dans `raw/`.
2. Lire la source, en extraire thèse, points clés, faits vérifiables.
3. Créer/mettre à jour les pages touchées : page `source`, pages `entity`/
   `concept` concernées, signaler les **contradictions** avec l'existant
   (ne jamais écraser une affirmation sans la comparer).
4. Mettre à jour les liens entrants/sortants ; `uv run python
   .agents/skills/documentaliste/scripts/index.py` régénère `INDEX.md`.
5. Ajouter une entrée à `LOG.md` : `## [AAAA-MM-DD] ingest | <titre>`.

## Workflow « query » (répondre à une demande)

Ordre de priorité **strict** :

1. `INDEX.md` → identifier les pages pertinentes ;
2. lire les pages `notes/` retenues → synthétiser avec citations (liens
   relatifs vers les notes et les sources brutes) ;
3. si insuffisant : `brain/raw/` ;
4. en dernier recours : recherche web — **toute recherche complémentaire est
   ensuite ingérée** (étape « ingest ») : la base ne fait que grossir.

Une réponse substantielle (synthèse, comparatif, connexion découverte) est
**re-fichée** comme page `synthesis` : les explorations composent.

## Workflow « lint » (santé de la base)

Script : `.agents/skills/documentaliste/scripts/lint.py`. Vérifie :
frontmatter complet, liens cassés, pages orphelines (aucun lien entrant),
désynchronisation `INDEX.md`, entrées de log parsables, notes périmées
(> 90 jours sans mise à jour — avertissement). Les contradictions sémantiques
et les pages manquantes pour les concepts cités relèvent du **jugement de
l'agent** (pas mécanisables) : les signaler dans le rapport.

## Journal (`LOG.md`)

Append-only, entrées parsables : `## [AAAA-MM-DD] <op> | <titre>` où
`<op>` ∈ {ingest, query, lint, revise, init}. Les 5 dernières :
`grep "^## \[" brain/LOG.md | tail -5`.

## Recherche

Grep + index structuré d'abord (échelle visée : centaines de pages).
Script : `.agents/skills/documentaliste/scripts/search.py "<requête>"`.
Une vectorisation (BM25/embeddings) ne se justifie que si le grep montre ses
limites — décision reportée, pas exclue.

## Ce que l'utilisateur garde

Curatelle des sources, orientation des analyses, bonnes questions, relecture.
Tout le reste (résumés, cross-références, index, log, cohérence) revient à
l'agent — c'est le principe fondateur du pattern : *les humains abandonnent
les wikis parce que la maintenance coûte plus cher que la valeur ; les LLM ne
s'ennuient pas.*