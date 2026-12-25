---
type: entity
title: Skills de Pi (harness) — mécanisme et usage projet
summary: Comment Pi découvert, charge et exécute les skills (SKILL.md + scripts), et comment le skill documentaliste s'y intègre.
tags: [harness, pi, skills, outillage]
created: 2026-12-14
updated: 2026-12-14
sources: []
---

# Skills de Pi (harness) — mécanisme et usage projet

## Mécanisme (docs pi, `docs/skills.md`)

- Un skill = un **dossier avec `SKILL.md`** (frontmatter `name` +
  `description`, puis instructions), optionnellement `scripts/`, `references/`,
  `assets/`.
- Pi scanne les emplacements au démarrage : `~/.agents/skills/` et
  `.agents/skills/` (découvert du répertoire courant jusqu'à la racine du
  dépôt). Seul name+description va au system prompt ; le `SKILL.md` complet est
  lu **quand la tâche correspond** (routage par description) — ou forcé via
  `/skill:name`.
- Les scripts embarqués s'exécutent via bash (pas de codemode nécessaire ; le
  codemode est réservé aux modèles non-LLM).
- `/reload` après édition en cours de session.

## Usage dans PolyStrata

- Skill projet : `.agents/skills/documentaliste/` — versionné dans le dépôt,
  dans le périmètre autorisé (AGENTS.md). Décrit les workflows ingest/query/lint
  du second cerveau ([source-llm-wiki](source-llm-wiki.md)).
- La **description** du frontmatter fait le routage : elle doit dire *quoi* et
  *quand* (toute demande documentaire/recherche).
- Garde-fou projet : les skills projet peuvent exécuter des scripts — relire
  les fichiers avant de faire confiance (docs pi). Ici, scripts maison, revus.

## Relations

- Base de connaissances gérée : `brain/` (cf. [SCHEMA](../SCHEMA.md)).
- Mécanisme documentaire du projet : PRD-006 (BACKLOG), CONVENTIONS.md.

## Historique

- 2026-12-14 — création (ETUDE-001).