---
type: entity
title: React — bibliothèque UI : composants, état et écosystème (docs officielles)
summary: React.dev — composants, JSX, hooks, état ; frameworks recommandés (Next.js, React Router+Vite, Expo) ; CRA déprécié.
tags: [react, frontend, ui, framework, web, externe]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-react-docs-officiels.md]
---

# React — bibliothèque UI : composants, état et écosystème

Bibliothèque JavaScript d'UI (LF Projects), évaluée le 2026-12-15 dans le
cadre d'une étude « React + vibe coding » pour une éventuelle UI web du
projet. Source archivée : [React docs officielles](../raw/2026-12-15-react-docs-officiels.md).
Usage de l'IA avec React : [ai-coding-react-osmani](ai-coding-react-osmani.md) ;
pratique vibe coding pour l'UI : [vibe-coding-ui-web](vibe-coding-ui-web.md).

## Fondations (docs officielles)

- **Composants** : fonctions JavaScript retournant du markup (JSX) ; nom
  toujours en majuscule ; ne jamais définir un composant dans un autre
  composant (« very slow and causes bugs ») — données passées par props.
- **JSX** : plus strict que HTML (balises fermées, un seul parent — fragment
  `<>...</>`) ; accolades `{ }` pour intégrer des expressions JavaScript ;
  `className` pour le CSS (React ne prescrit aucune approche CSS).
- **État** : `useState` (convention `[x, setX]`) ; le setter déclenche un
  re-render ; chaque instance a son état propre ; partage par **lifting state
  up** (monter vers le parent commun, redescendre par props).
- **Listes** : `map()` avec `key` unique parmi les siblings (de préférence
  issue des données) ; React s'en sert pour insertion/suppression/réordonnance.
- **Hooks** : fonctions `use*`, appelées uniquement au top level ; pour un
  état conditionnel, extraire un composant.
- **Rendu conditionnel** : JavaScript standard (`if`, ternaire, `&&`).
- **Outils** : React Developer Tools (onglet Components), sandboxes CodeSandbox /
  StackBlitz / CodePen.

## Écosystème et choix de framework (react.dev)

- **Create React App est déprécié** — ne pas l'utiliser.
- Frameworks full-stack recommandés (CSR/SPA/SSG, déployables sans serveur,
  SSR optionnel par route) :
  - **Next.js (App Router)** (Vercel) — implémentation la plus complète de la
    spec React Server Components (composants `async` lisant directement la
    couche données) + fetching avec Suspense ;
  - **React Router v7** (Shopify) + Vite ;
  - **Expo** (apps natives + web) ;
  - montants : TanStack Start (beta), RedwoodSDK.
- À la mano : Vite, Parcel ou RSbuild (routing/fetching à choisir soi-même).

## Pertinence pour PolyStrata

Aucune décision n'est prise ici (C-007) : cette page ne cartographie que les
capacités et l'écosystème. Une UI web pour le serveur/client PolyStrata
relèverait d'une initiative à porter au `BACKLOG.md` puis, le cas échéant, à
un PRD.