# Source : React — documentation officielle (react.dev)

> Dépôt : 2026-12-15 (agent, recherche web « React + vibe » pour l'UI web,
> en priorité les sources de l'éditeur du framework). **Immuable.**
> Extraction structurée des pages officielles react.dev (équipe React /
> LF Projects) ; les codes d'exemple complets sont omis — seules les notions,
> règles et recommandations sont archivées.

## Sources d'origine

- https://react.dev/learn (Quick Start)
- https://react.dev/learn/installation (Installation)
- https://react.dev/learn/your-first-component (Your First Component)
- https://react.dev/learn/creating-a-react-app (Creating a React App)

---

## 1. Quick Start (react.dev/learn)

« Welcome to the React documentation! This page will give you an introduction
to 80% of the React concepts that you will use on a daily basis. »

Notions couvertes : créer et imbriquer des composants, ajouter du markup et
des styles, afficher des données, rendre conditions et listes, répondre aux
évènements, partager des données entre composants.

- **Composants** : « A component is a piece of the UI that has its own logic
  and appearance. » Un composant React est une fonction JavaScript qui retourne
  du markup. Les noms de composants commencent par une majuscule (contrairement
  aux balises HTML, en minuscules).
- **JSX** : syntaxe de markup optionnelle mais usuelle ; plus stricte que HTML
  (balises fermées `<br />`, un seul élément parent — fragment `<>...</>`).
- **Styles** : `className` (équivalent de l'attribut HTML `class`) ; React ne
  prescrit pas la façon d'ajouter les fichiers CSS.
- **Afficher des données** : accolades `{ }` pour « escape back into
  JavaScript » (variables, expressions, objets dans `style={{}}`).
- **Rendu conditionnel** : pas de syntaxe spéciale — `if...else`, opérateur
  ternaire `? :`, ou `&&` court-circuit.
- **Listes** : `array.map()` avec un attribut `key` (identifiant unique parmi
  les siblings, venant des données — ex. ID base) ; React utilise les keys pour
  savoir quoi faire en cas d'insertion/suppression/réordonnancement.
- **Évènements** : handlers passés par props (`onClick={handleClick}` — on
  passe la fonction, on ne l'appelle pas).
- **État** : `useState` — convention `[something, setSomething]` ; appeler le
  setter déclenche un **re-render** du composant. Chaque instance de composant
  a son propre état.
- **Hooks** : fonctions préfixées `use` ; plus restrictives que les autres
  fonctions — appelées uniquement au top level d'un composant (ou d'un autre
  hook) ; pour un état conditionnel, extraire un composant.
- **Partager des données** : « lifting state up » — monter l'état vers le
  composant parent le plus proche contenant tous les enfants, le redescendre
  par props (données + handlers).

## 2. Your First Component (react.dev/learn/your-first-component)

- « React lets you combine your markup, CSS, and JavaScript into custom
  "components", reusable UI elements for your app. »
- Trois étapes : exporter (`export default`), définir la fonction (majuscule
  obligatoire), ajouter le markup (JSX ; parenthèses si multi-lignes — sinon
  le code après `return` est ignoré).
- **Piège** : ne jamais définir un composant **dans** un autre composant
  (« very slow and causes bugs ») — tout au top level, passer les données par
  props.
- « Components all the way down » : l'application démarre d'un composant
  racine ; tous les morceaux d'UI (sidebars, listes, pages entières) sont des
  composants, même utilisés une seule fois.
- Les frameworks React génèrent le HTML automatiquement depuis les composants
  (contenu visible avant chargement du JS) ; on peut aussi n'utiliser React que
  pour l'interactivité d'une page HTML existante.

## 3. Installation (react.dev/learn/installation)

- Adoption graduelle possible : de la page HTML interactive à l'app complexe.
- **Create React App est déprécié** (« Should I use Create React App? No. ») ;
  renvoi vers « Sunsetting Create React App ».
- Pour un nouveau projet : framework recommandé d'abord, ou build from scratch
  (Vite, Parcel, RSbuild) si contraintes particulières.

## 4. Creating a React App (react.dev/learn/creating-a-react-app)

Frameworks full-stack recommandés (supportent CSR, SPA, SSG ; déploiables sur
CDN sans serveur, SSR optionnel par route) :

- **Next.js (App Router)** — maintenu par Vercel ; déploiement Node.js,
  Docker ou static export. L'App Router implémente entièrement la spec
  **React Server Components** (composants serveur `async` lisant directement
  la couche données, sans endpoint API) et intègre le **fetching de données
  avec Suspense** (états de chargement par zone de l'UI). « At the moment, the
  Next.js App Router is the most complete implementation » de la vision
  full-stack de l'équipe React.
- **React Router (v7)** — bibliothèque de routing la plus populaire, à coupler
  avec Vite ; maintenue par Shopify ; `npx create-react-router@latest`.
- **Expo** — apps natives Android/iOS/web avec UI native ; SDK React Native ;
  maintenue par la société Expo.
- Autres frameworks montants : **TanStack Start** (beta, TanStack Router +
  Nitro + Vite, full-document SSR, server functions), **RedwoodSDK**.

## 5. Outils cités par la documentation

- **React Developer Tools** — extension Chrome/Firefox/Edge ; onglet
  « Components » des DevTools pour inspecter props et état.
- Sandboxes en ligne : CodeSandbox, StackBlitz, CodePen.
- Références JS recommandées pour la syntaxe : MDN, javascript.info.

Copyright © React a Series of LF Projects, LLC and its contributors.