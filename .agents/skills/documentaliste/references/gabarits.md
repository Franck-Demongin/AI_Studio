# Gabarits de pages du wiki (brain/notes/)

Les frontmatter respectent `brain/SCHEMA.md` (champs obligatoires :
type, title, summary, tags, created, updated).

## Page source

```markdown
---
type: source
title: <Titre de la source>
summary: <une ligne>
tags: [<sujet>, ...]
created: AAAA-MM-DD
updated: AAAA-MM-DD
sources: [brain/raw/AAAA-MM-DD-<slug>.md]
---

# <Titre>

## Thèse
<la position défendue, en une phrase>

## Points clés
- <fait vérifiable, avec localisation dans la source si utile>

## Citations utiles
> <citation courte>

## Limites / contradictions avec la base
- <ce que la source ne couvre pas, ou contredit avec une note existante>
```

## Page entity / concept

```markdown
---
type: entity | concept
title: <Nom>
summary: <une ligne>
tags: [...]
created: AAAA-MM-DD
updated: AAAA-MM-DD
sources: []
---

# <Nom>

<Définition / rôle en une phrase, avec lien vers la première source si elle existe.>

## Faits clés
- <fait, daté si vérifiable>

## Relations
- lié à [autre page](autre.md) : <nature du lien>

## Historique
- AAAA-MM-DD — <dernière évolution de la page>
```

## Page synthesis (réponse re-fichée)

```markdown
---
type: synthesis
title: <Question traitée>
summary: <une ligne>
tags: [...]
created: AAAA-MM-DD
updated: AAAA-MM-DD
sources: []
---

# <Question>

<Réponse synthétique, avec citations (liens vers notes et sources brutes).>

## Ouvertures
- <questions nouvelles soulevées, sources à chercher>
```

## Page experience (leçon de session)

```markdown
---
type: experience
title: <Ce qui a été appris>
summary: <une ligne>
tags: [...]
created: AAAA-MM-DD
updated: AAAA-MM-DD
sources: []
---

# <Titre de la leçon>

## Contexte
<la tâche, le PRD/ticket, la date>

## Ce qui s'est passé
<symptôme, cause racine>

## Ce qu'il faut retenir
<règle applicable, en une phrase impérative>
```