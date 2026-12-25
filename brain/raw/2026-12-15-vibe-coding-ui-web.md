# Source : Vibe coding pour l'UI web — pratiques de prompting (Supabase) et de garde-fous composants (MUI)

> Dépôt : 2026-12-15 (agent, recherche web « React + vibe » pour l'UI web ;
> sites reconnus de l'écosystème). **Immuable.**
> Extraction structurée de deux articles ; les templates de prompts complets
> sont résumés (champs exigés), les principes archivés tels quels.

## Sources d'origine

- https://supabase.com/blog/vibe-coding-best-practices-for-prompting
  (Supabase, 16 août 2025 — Prashant Sridharan, Product Marketing)
- https://recipes.mui.com/blog/vibe-coding-fast-ui-work-without-losing-control
  (MUI Recipes, 8 août 2026)

---

## 1. Supabase — « Vibe Coding: Best Practices for Prompting »

### Définition et posture

Les outils IA (Lovable, Cursor, Claude Code) transforment les idées en apps
fonctionnelles ; la compétence décisive est la communication avec l'assistant.
L'assistant n'est pas devin : « It's more like a skilled developer who just
joined your project » — il connaît les patterns mais pas l'application, les
utilisateurs ni les décisions des prompts précédents. Le contexte s'accumule
en session mais l'assistant repart à neuf à chaque conversation : tisser le
contexte dans les prompts (« We have the login and task list working. Now
implement filtering and archiving… »).

Vague : « Build me a login page ». Spécifique : « Create a login form in React
using Tailwind, connected to Supabase Auth, with error handling for expired
tokens and social login options ».

### Structure de prompt en trois couches

- **Couche 1 — contexte technique et contraintes** : stack, framework de
  styling, patterns d'architecture (comment le code doit ressembler dans le
  projet existant).
- **Couche 2 — exigences fonctionnelles et user stories** : ce que la feature
  fait du point de vue utilisateur (comportements, interactions).
- **Couche 3 — intégration et edge cases** : comment le code se connecte à
  l'application existante et gère les scénarios réels (qui séparent démo et
  prod).

Exemple (composant TodoItem) : couche 1 = React + TypeScript, Tailwind, Lucide
React, patterns de props existants ; couche 2 = affichage texte/checkbox,
édition inline, suppression avec confirmation, distinction fait/à-faire,
transitions ; couche 3 = intégration Supabase, texte vide/whitespace, updates
optimistes, raccourcis clavier (Enter/Escape), états loading, anti-double-clic.

### Prompting itératif

Cycle : « Prompt → Review → Ask for explanation/refactor → Build next step ».
Le code généré est un brouillon solide à sculpter. Techniques :

- **« What could go wrong? »** — identifier edge cases manquants (réponses
  vides, JSON invalide, timeouts, champs absents).
- **Itération sécurité** — demander explicitement les bonnes pratiques
  sécurité (clés API en variables d'env, rate limiting, validation
  d'entrée).
- **Faire enseigner / auto-review** — « Why did you choose this approach? »,
  « What potential problems should I watch for in production? », « Review this
  code as if it's going live tomorrow » (sécurité, perf, error handling).

### Template de prompt « UI component » (champs exigés)

Contexte technique (framework, styling, state management, icônes) ;
spécification du composant (purpose, props interface, interactions
utilisateur, **états visuels** — loading, error, empty, success —
accessibilité ARIA/keyboard) ; considérations d'intégration (intégration
parent, performance — mémoïsation/lazy loading, error boundaries,
responsive, comportements à tester).

### Conclusion

« Why context matters more than cleverness » : les assistants sont des
pattern matchers entraînés sur du code propre et happy-path ; sans demande
explicite, ils produisent du code « good enough to run » et non
« ready for production ». Le prompting structuré n'est pas optionnel pour le
vibe coding sérieux.

## 2. MUI Recipes — « Vibe Coding: Fast UI Work Without Losing Control »

### Définition

« Vibe coding describes building software by directing an AI with
natural-language prompts, feedback, and references rather than manually
writing every line from the first step. » Le développeur fournit le but,
évalue la sortie, pilote l'itération suivante. Screenshots, maquettes, code
existant et contexte de chat peuvent faire partie de la direction.

Pour l'UI, un prompt utile décrit le **travail que l'écran doit faire** : qui
l'utilise, quelle décision prendre, quelles actions comptent, que se passe-t-il
données vides/loading/invalides/indisponibles. « Interfaces are systems of
decisions » : le polish visuel ne dit pas si les bulk actions ont des états de
confirmation, si les filtres persistent, si les utilisateurs clavier peuvent
opérer un tableau.

### Pourquoi la génération générique casse en production

La sortie IA part souvent d'une toile blanche ; une app React a déjà des
conventions (spacing, typo, formulaires, navigation, state, tests, theming).
Sans contraintes, l'UI générée invente : couleurs arbitraires, boutons
one-off, valeurs de layout hardcodées, composants custom pour des comportements
déjà résolus. Répété sur des dizaines d'écrans → **design drift** et dette.
Il faut du code qui « belongs » : structure sémantique, labels accessibles,
focus sensé, layouts responsive, error handling, APIs de composants comprises.

« AI should create within the system, not beside it. »

### Mettre le système de composants dans le prompt

Au lieu de « a settings page », demander une page construite à partir des
composants et patterns déjà fiables de l'équipe : contraintes de layout,
contrôles attendus, hiérarchie visuelle ; pour une app existante, fournir le
contexte environnant. Décrire l'interface en termes de composants MUI et de
comportement de thème ; préciser vue desktop dense vs flow mobile-first ; dire
ce qui doit être dialog, drawer, card ou section inline. Le prompt n'a pas
besoin d'être un document d'exigences — juste assez de spécificité pour que le
modèle ne prenne pas les décisions produit/système seul. Inputs visuels
(screenshot = hiérarchie et densité, maquette = intention, UI existante =
conventions locales).

### Boucle pratique

1. **Purpose de l'écran** : utilisateur primaire, action la plus importante,
   informations nécessaires avant d'agir ; puis structure de page (navigation,
   contenu principal, actions secondaires, états clés) — hiérarchie d'abord.
2. **Première implémentation avec le système de composants** ; review contre
   l'exigence produit, pas contre le screenshot (action principale évidente ?
   layout tient avec des labels longs ? champs groupés ? tableau avec état vide
   ? variations de rôles explicites ?).
3. **Raffiner un souci à la fois** (spacing/densité, mobile, feedback
   loading/error/success, remplacer tout élément improvisé par le composant
   existant approprié).
4. **Checks d'ingnierie classiques** : run de l'app, inspection DOM,
   navigation clavier, breakpoints responsive, données réelles.

### Où la review humaine a la plus grande valeur

Reviewer les endroits où le code généré cache le plus d'erreurs coûteuses :
**logique d'interaction, transitions d'état, accessibilité, limites de
données, APIs réutilisables**. Exemple checkout : l'IA compose champs/labels/
layout ; le risqué = timing de validation, échecs de paiement, double
submission, préservation des valeurs, clarté des erreurs. Tables de données :
sorting, persistance de sélection, filtering serveur, actions par permission,
perf sur gros datasets. La review protège aussi le design system : un pattern
inexistant doit être une décision consciente, pas un accident de prompt.

### Trade-off vitesse / cohérence

Le vibe coding n'est pas automatiquement rapide : il est rapide quand le
contexte de génération est fort et que l'équipe reconnaît vite l'acceptable.
Exploration produit initiale → contraintes lâches productives ; application établie
→ contraintes serrées (réutilisation de patterns, theme tokens, minimum de
nouvelles décisions). « Component-based generation » connecte la vitesse
créative du prompting à la discipline du système de partage.