---
type: source
title: LLM Wiki (Karpathy) — pattern de base de connaissances pour LLM
summary: Pattern fondateur : wiki persistant tenu par l'agent, trois couches (raw/wiki/schema), ops ingest/query/lint.
tags: [second-cerveau, pattern, documentation, karpathy]
created: 2026-12-14
updated: 2026-12-14
sources: [raw/2026-12-14-llm-wiki-karpathy.md]
---

# LLM Wiki (Karpathy)

## Thèse

Plutôt que de redécouvrir le savoir à chaque question (RAG), l'agent construit
et maintient **incrémentalement un wiki persistant** entre l'utilisateur et les
sources brutes : le savoir est compilé une fois puis *maintenu à jour*. La base
est un artefact qui **compose** : les cross-références, les contradictions
signalées et les synthèses existent déjà au moment de la question.

## Points clés

- **Trois couches** : sources brutes (immuables, source de vérité), wiki
  (entièrement écrit par l'agent), schéma (fichier de configuration des
  conventions et workflows — le « CLAUDE.md » du pattern).
- **Operations** : *ingest* (lire → extraire → mettre à jour 10-15 pages →
  index → log), *query* (index d'abord, puis pages, avec citations ; les
  bonnes réponses sont **re-fichées** comme nouvelles pages), *lint*
  (contradictions, pages orphelines, affirmations périmées, trous de données).
- **index.md** orienté contenu (catalogue par catégorie) ; **log.md**
  chronologique append-only avec préfixe parsable (`## [date] op | titre`).
- À moderate scale (~100 sources, centaines de pages), **l'index suffit** —
  pas d'infrastructure d'embeddings ; un moteur de recherche (qmd ou script
  naïf, cf. [bm25](bm25.md)) ne se justifie que plus tard.
- Répartition du travail : l'utilisateur source, oriente, pose les questions ;
  l'agent fait tout le bookkeeping. « Les humains abandonnent les wikis parce
  que la maintenance coûte plus cher que la valeur ; les LLM ne s'ennuient pas. »
- Apparenté au Memex de Vannevar Bush (1945) : store curated avec trails
  associatifs — le problème non résolu de Bush (qui fait la maintenance ?) est
  résolu par l'agent.

## Limites / adaptations pour PolyStrata

- Le pattern suppose Obsidian dans la boucle pour la navigation — ici **vanilla**
  (markdown + git + scripts) : l'index fait office de vue graphique.
- L'ingestion « discuter avec l'utilisateur » est adaptée : en mode autonome,
  les takeaways sont consignés dans la réponse/le log plutôt que discutés en
  direct.
- Pas de gestion d'images (base textuelle) — option écartée explicitement.

## Relations

- Implémenté par la base [SCHEMA](../SCHEMA.md) et le skill
  [pi-skills](pi-skills.md) (mécanisme d'outillage du harness).
