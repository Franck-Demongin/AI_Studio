# Source : Addy Osmani — « How Good Is AI at Coding React (Really)? »

> Dépôt : 2026-12-15 (agent, recherche web « React + vibe », source de dev
> reconnue — keynote de clôture React Summit by GitNation, publié le
> 2025-12-29). **Immuable.**
> Extraction fidèle et structurée de l'article (addyosmani.com) ; les listes
> de prompts exemples sont résumées, les chiffres et recommandations sont
> archivés tels quels.

## Source d'origine

- https://addyosmani.com/blog/how-good-is-ai-at-coding-react-really/
  (Addy Osmani, Member of Technical Staff at Anthropic — Claude Code ;
  14 ans chez Google, Chrome DevEx puis IA/Gemini/coding agents)

---

## Thèse

« AI coding benchmarks show models excel at isolated React tasks like
scaffolding components or implementing explicit specs, achieving ~40% success
in benchmarks, but drops to ~25% on multi-step integrations due to a
"complexity cliff" in state management and design taste. The gap between "AI
helped me ship" and "AI gave me a mess" is context engineering and explicit
constraints. »

Deux angles : (1) ce que disent les données (benchmarks), (2) ce qu'on peut
contrôler (context engineering, spécificité des prompts, structure de
workflow, garde-fous).

## Vibe coding vs AI-assisted engineering

« I draw a hard line between AI-assisted vibe coding and AI-assisted
engineering. Vibe coding is trusting high-level prompts and prioritizing speed
over review. AI-assisted engineering is integrating AI inside a structured
process where the human stays in control and accountable for the output. »

React apps = product behavior, UX, fiabilité, sécurité, performance,
accessibilité, maintenance long terme. L'IA est utile « only if you treat it
like a teammate you're pairing with and have oversight over, not a vending
machine dispensing code ». « AI is a force multiplier. It amplifies everything:
good requirements, good architecture, good taste. It also amplifies the bad. »

## Le problème de la monoculture

« Most AI tools converge on a stack that looks like: React, TypeScript,
Tailwind, shadcn/ui. That stack dominates training data and tool optimization,
so models are competent there and noticeably shakier off the beaten path. »

Implications : (1) sur le stack mainstream, le « AI assistance ceiling » est
plus haut ; (2) hors stack, compenser par contexte, retrieval de docs et
contraintes strictes. Effet second : la monoculture ralentit l'innovation
(nouveaux frameworks en tête-à-tête jusqu'à ce que modèles et outils rattrapent).

## Le complexity cliff (chiffres)

- Next.js eval tasks : meilleurs modèles ~42 % de succès (~21/50).
- Web-Bench multi-step full-stack : ~25 % de tâches résolues.
- SWE-Bench Pro : ~20–43 % (set public) vs > 70 % sur SWE-Bench Verified.

Traduction pratique : « AI is great at first drafts; AI is mediocre at
integration; AI is unreliable at long multi-step changes unless you give it
strong tooling and context; AI gets you to "it works" faster than it gets you
to "it's a codebase I want to own". »

## Arenas (Design Arena, Web Dev Arena)

- Design Arena : préférences humaines agrégées (modèle Bradley-Terry, Elo),
  ~850 000 utilisateurs, 145 pays, leaderboard live. Web Dev Arena (LMArena) :
  apps web interactives, comparaisons anonymes side-by-side.
- Constat central : « AI has mastered logic, but not taste » — les modèles
  résolvent des problèmes difficiles mais produisent des UI avec défauts de
  design basiques (couleurs, espacements, hiérarchie). **Capability divide** :
  forts en logique/data flow/exigences explicites, faibles en goût,
  usability, jugement esthétique.
- Déléguer : boilerplate et implémentation mécanique ; garder le design
  intent, l'API design et l'architecture humain-led ; « treat "pretty" as an
  explicit requirement, not a default outcome ».
- Contre-intuitif : les agents généralistes sont plus variables que les
  spécialistes ; le scaffolding/workflow autour du modèle driver une grande
  part de l'écart de performance → levier même sans contrôler le modèle.

## Website Arena : checklist React teams

Avant génération : ancrer le layout (sections), spécifier stack et routing
(Next App Router, noms de fichiers, RSC vs client components), densité de
contenu, contraintes responsive (breakpoints), accessibilité (landmarks
sémantiques, skip links, labels, contrastes), convertir le HTML en vrais
fichiers React.

Après génération, avant confiance : retirer les scripts inline (logique DOM →
client components avec hooks et props typées), normaliser les primitives de
layout (div soup → Shell/Container/Stack), checks a11y et perf (lint,
Lighthouse, tests des flux critiques), figer le système visuel (palette,
spacing, typo dans la config Tailwind ou tokens), « keep the model on a leash »
(tranches et variantes, pas de réécritures complètes d'une page tunée).

Prompt faible : « Make a landing page for a SaaS product ». Prompt fort :
sections de layout numérotées, stack (Next.js 15, TypeScript, Tailwind),
densité, couleurs (« Avoid purple/pink gradients »), responsive (< 768px),
accessibilité (HTML sémantique, alt, WCAG AA).

Le « purple keeps happening » : convergence distributionnelle vers des motifs
sûrs et génériques (« purple gradient plus glassmorphism »). Solution :
scaffolding et contraintes (ex. Anthropic Skills, skill frontend-design)
plutôt que de meilleurs prompts éternels — « taste primitives »
répétables et partageables.

## Agent Arena : les échecs sont des échecs de contexte

« Most agent failures are context failures. If the agent doesn't see the
right logs, tests, or constraints, it makes confident but wrong changes.
Fixing context is often higher leverage than switching models. »

Protocole « agents like a React team lead » (agent = junior hire) : brief
écrit avec critères d'acceptation et contraintes ; sandbox déclarée (branche
jetable, DB de test, vars temporaires) ; **plan d'abord** (fichiers touchés,
outils appelés, risques) ; **blast radius borné** (accès en écriture limité à
app/, src/, config) ; tests comme partie des correctifs (reproduire le bug
puis patcher) ; petites PR (commits reviewables, pas de méga-diff).

Garde-fous opérationnels : pointer vers logs et moniteurs (build logs, Sentry,
Playwright) ; house style imposé (ESLint, Prettier, conventions de nommage) ;
**désactiver l'auto-merge, approbation humaine requise**.

## Context engineering

« The art and science of filling the context window with just the right
information to guide the agent's performance. » Deux tips : (1) le contexte
visuel est puissant (screenshots → solutions one-shot pour bugs UI/design) ;
(2) « structure beats volume » — les déversements non structurés confuse le
modèle. Principe : « the smallest possible set of high-signal tokens that
maximize the likelihood of your desired outcome ».

## Tooling / MCP

Si on ne contrôle pas le modèle de base, contrôler la couche autour :

- **Context7 MCP** — docs fraîches et versionnées injectées dans le working
  set du modèle (réduit guessing et snippets périmés).
- **Next.js DevTools MCP** — endpoint MCP du dev server : erreurs de build/runtime,
  routes et layouts, métadonnées de composants, server actions, dev logs,
  parcours Playwright.
- **Chrome DevTools MCP** — yeux et mains dans un vrai navigateur : ouvrir des
  pages, cliquer, lire console et network, screenshots, traces de perf (LCP,
  blocking time).
- Combinés : « you turn a guessing assistant into a closed-loop coder and
  debugger ».

## Builder Arena : vibe coding tools used responsibly

Les builders (Lovable & co) = modèle de base + scaffolding + UX +
post-processing ; ils optimisent cohésion et complétude perçue. Guidance :
builders comme générateurs d'idées (récolter layout, copy, micro-interactions
puis rebuild proprement) ; normaliser les APIs ; consolider le CSS (tokens,
pas de second design system) ; archiver les cas d'échec. Checklist « avant de
commencer » : spec produit écrite, design system verrouillé, « describe the
vibe in concrete terms » (sites de référence, adjectifs, niveaux de motion),
surface limitée (un flow, pas le shell entier). « If you treat builder output
as production code by default, you'll end up maintaining a foreign codebase
you never chose. »

## UI Components Arena

Le domaine le plus directement applicable : composants réutilisables isolés,
taux de succès élevé, sortie proche de la prod. Protocole : d'abord un
**Component contract** (noms/types/variantes/états des props, exemples et edge
cases, accessibilité par défaut — keyboard nav, ARIA, focus management,
messages d'erreur, structure sémantique, styling séparé, fichiers story) ;
puis l'intégration React que l'IA fait mal (état idiomatique via hooks et
props, comportement composable via hooks ownership, tests sur le contrat pas
l'implémentation, composants snapés dans le design system). « Let AI get you
70% of the way on structure, then deliberately take ownership of API shape,
composition, and design tokens. »

## Tips React opérationnels

- Commencer les prompts par l'API du composant (props, variantes, états) ;
- nommer explicitement les états interactifs (hover, focus, loading, disabled) ;
- demander un plan puis générer par étapes (petits incrémentats) ;
- codifier le goût (spacing, couleurs, composants dans la config Tailwind /
  design system) ;
- être explicite sur routes, layouts, server actions, loading et error
  boundaries ;
- coder les conventions dans le repo (defaults App Router, Server Components,
  Suspense documentés) ;
- checks sur ce qui change seulement (Husky + lint-staged) ;
- contrôle explicite du cache (fetch cache options, revalidation windows).

## Débogage : pipeline, pas modèle

Pipeline : 1) base model, 2) system prompt/instructions, 3) prompt utilisateur,
4) fine-tuning, 5) tools et retrieval (RAG), 6) agent loops, 7)
post-processing. Échec = maillon faible du pipeline ; la plupart des couches
sont sous le contrôle de l'utilisateur.

Workflow recommandé (« new flow state ») : 1) définir les requirements
(éventuellement tests), 2) prompter avec contexte (stack, docs, exemples),
3) demander un plan et le relire, 4) générer par petits pas, 5) run, test,
raffiner, 6) itérer jusqu'à la prod. « You're not just typing code anymore,
you're orchestrating code creation. »

## Verdict

✅ Fort : composants React isolés, scaffolding, exigences explicitement
spécifiées → code fonctionnel. ⚠️ Non fiable : intégration multi-étapes sans
tooling/contexte/itération forts. ❌ Faible : goût, hiérarchie, décisions UX
nuancées. 💡 Stratégie à plus fort levier : réduire les context failures,
codifier les conventions, forcer le travail par étapes. « You are still the
architect. » (Livres liés : « Beyond Vibe Coding », « Building large-scale web
apps with React ».)