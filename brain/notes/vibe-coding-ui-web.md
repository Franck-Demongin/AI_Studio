---
type: synthesis
title: React + vibe coding pour l'UI web — synthèse et pratiques recommandées
summary: React pour l'UI web pilotée par IA : prompting structuré, composants comme garde-fou, review humaine ciblée.
tags: [react, vibe-coding, frontend, ui, web, synthesis, externe]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-react-docs-officiels.md, raw/2026-12-15-osmani-ai-coding-react.md, raw/2026-12-15-vibe-coding-ui-web.md]
---

# React + vibe coding pour l'UI web — synthèse

Question utilisateur (2026-12-15) : existe-t-il quelque chose sur React et le
« vibe coding » en vue d'une UI web ? Réponse : la base ne couvrait rien ;
recherche web (sources privilégiées : éditeur du framework, sites de dev
reconnus) puis ingestion. Cette page re-fiche la synthèse ; les détails sont
dans [react-fondations](react-fondations.md),
[ai-coding-react-osmani](ai-coding-react-osmani.md) et les trois sources
archivées.

## Ce que la recherche a établi

1. **React est le candidat naturel pour une UI web** (docs officielles
   react.dev) : composants réutilisables, état par `useState`/lifting, écosystème
   outillé. Choix de framework à trancher le jour venu : Next.js App Router
   (RSC + Suspense, l'implémentation la plus complète), React Router v7 +
   Vite, ou build from scratch (Vite). **Create React App est déprécié.**
2. **« Vibe coding » = diriger l'IA par prompts, feedback et références**
   (MUI Recipes, Supabase) plutôt qu'écrire chaque ligne ; l'humain fournit le
   but, évalue, pilote l'itération. Osmani trace la ligne dure : vibe coding
   (vitesse avant review) ≠ ingénierie assistée par IA (processus structuré,
   humain responsable).
3. **Les limites sont connues et mesurées** (Osmani) : bon sur composants
   isolés et scaffolding (~40 %), ~25 % en intégration multi-étapes («
   complexity cliff »), faible en goût design ; les échecs d'agents sont
   surtout des échecs de contexte.

## Pratiques recommandées (convergentes entre les sources)

- **Prompt structuré en trois couches** (Supabase) : contexte technique et
  contraintes → exigences fonctionnelles → intégration et edge cases (états
  loading/error/empty, a11y, responsive, raccourcis).
- **Le système de composants dans le prompt** (MUI) : décrire l'écran avec les
  composants/patterns existants de l'équipe, pas sur une toile blanche —
  « AI should create within the system, not beside it » ; sinon design drift.
- **Contrat de composant avant le JSX** (Osmani) : props/types/variantes,
  états interactifs nommés, accessibilité par défaut ; l'IA fait la structure,
  l'humain ownership de l'API et des tokens.
- **Boucles courtes** : plan d'abord, génération par petits pas, un souci de
  raffinement à la fois, review à chaque étage (anti-pattern : le méga-prompt
  et le prompt chaining sans review).
- **Review humaine ciblée** : logique d'interaction, transitions d'état,
  accessibilité, limites de données, APIs réutilisables — pas chaque ligne.
- **Garde-fous agent** (Osmani) : blast radius borné, tests requis, petites
  PR, pas d'auto-merge ; contexte visuel (screenshots) quand c'est de l'UI.
- **Itération sécurité/edge cases** : « what could go wrong? », auto-review
  « comme si ça partait en prod demain ».

## Portée pour PolyStrata

Aucune initiative n'est lancée ici (C-007 : les décisions vivent dans les
PRD/BACKLOG). Cette synthèse ne fait que de la connaissance : si une UI web
devient un besoin (dashboard du serveur, client de test…), les pages
`react-fondations` + cette synthèse constituent la base de l'étude
d'espace, et le choix de stack se tranchera au PRD. Le lien avec les garde-fous déjà en place dans le projet (harness, bornes,
review — cf. `CONVENTIONS.md` et
[integration-tools-moe](integration-tools-moe.md)) est une **lecture de
l'auteur, pas une affirmation des sources** : elles restent compatibles en
philosophie (« bornes + validation autonome »).

## Historique

- 2026-12-15 — création : recherche web sur demande utilisateur (base vide sur
  le sujet), ingestion de trois sources (react.dev, Osmani, Supabase+MUI).