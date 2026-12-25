---
type: source
title: Osmani — l'IA code-t-elle bien React ? (benchmarks, complexity cliff, garde-fous)
summary: React Summit 2025 : ~40 % tâches isolées, ~25 % intégration ; contexte > modèle ; garde-fous agent.
tags: [react, ai-coding, vibe-coding, benchmarks, frontend, externe]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-osmani-ai-coding-react.md]
---

# Osmani — l'IA code-t-elle bien React ?

Résumé structuré de « How Good Is AI at Coding React (Really)? » (Addy
Osmani, 2025-12-29, keynote React Summit by GitNation). Source archivée :
[Osmani — AI coding React](../raw/2026-12-15-osmani-ai-coding-react.md).
Cadre général : [react-fondations](react-fondations.md),
[vibe-coding-ui-web](vibe-coding-ui-web.md).

## Thèse

L'IA excelle sur les tâches React **isolées** (scaffolding, composants, specs
explicites — ~40 % de succès en benchmark) mais s'effondre en **intégration
multi-étapes** (~25 %) à cause d'un « complexity cliff » (state management,
goût design). L'écart entre « AI helped me ship » et « AI gave me a mess »
tient au **context engineering et aux contraintes explicites**, pas au choix
du modèle.

## Chiffres clés

- Next.js eval : ~42 % (meilleurs modèles) ; Web-Bench multi-step : ~25 % ;
  SWE-Bench Pro : 20–43 % vs > 70 % sur Verified.
- Design Arena / Web Dev Arena (préférences humaines, ~850 k utilisateurs) :
  « AI has mastered logic, but not taste » — forts en logique et exigences
  explicites, faibles en goût, hiérarchie, UX nuancée.
- Convergence distributionnelle : stack dominant React + TypeScript +
  Tailwind + shadcn/ui (plafond d'assistance IA plus haut dessus) ; motif
  « purple gradient + glassmorphism » par défaut.

## Distinction operative

**Vibe coding** = prompts de haut niveau, vitesse avant review.
**AI-assisted engineering** = IA dans un processus structuré où l'humain reste
responsable. L'IA est un multiplicateur de force : elle amplifie les bonnes
exigences comme les mauvaises.

## Recommandations opérationnelles (les plus transposables)

1. **Déléguer** boilerplate et implémentation mécanique ; **garder** design
   intent, API design, architecture — « treat "pretty" as an explicit
   requirement ».
2. **Agent = junior hire** : brief écrit + critères d'acceptation, plan avant
   code, blast radius borné (écriture limitée), tests requis (reproduire le
   bug d'abord), petites PR, auto-merge désactivé.
3. **Context engineering** : « structure beats volume », contexte visuel
   (screenshots) puissant, « smallest possible set of high-signal tokens ».
   La plupart des échecs d'agents sont des échecs de contexte, pas de modèle.
4. **MCP** : Context7 (docs fraîches), Next.js DevTools MCP (état de l'app),
   Chrome DevTools MCP (vrai navigateur) → coder en boucle fermée.
5. **Builders** (Lovable & co) : générateurs d'idées à rebuild proprement,
   jamais du code de prod par défaut ; surface limitée à un flow.
6. **Contrat de composant** avant JSX (props/types/variantes/états, a11y,
   états visuels) ; l'IA fait ~70 % de la structure, l'humain prend ownership
   de l'API, de la composition et des tokens.
7. Débogage en **pipeline** (modèle → instructions → prompt → retrieval →
   loops → post-traitement) : chercher le maillon faible, pas le modèle.
8. Workflow « new flow state » : requirements → prompt avec contexte → plan
   relu → génération par petits pas → run/test/raffine → itérer.

## Limites de la source

Benchmarks et arenas mesurent des moyennes globales ; l'auteur écrit aussi
des livres « Beyond Vibe Coding » (position éditoriale). Les chiffres
évoluent vite (modèles et outils changent rapidement).