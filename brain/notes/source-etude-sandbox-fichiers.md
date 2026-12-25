---
type: source
title: Étude sandbox filesystem — discussion de conception avec l'agent (racine unique r/w)
summary: Confinement filesystem à racine unique (r/w) : auto-modification, validation de racine, HITL lié au contenu, couche OS.
tags: [sandbox, filesystem, securite, agents, hitl, conception, backlog]
created: 2026-12-15
updated: 2026-12-15
sources: [raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Étude sandbox filesystem — discussion de conception avec l'agent

> Page **source** : résumé structuré de la discussion archivée
> [2026-12-15-discussion-etude-sandbox-fichiers](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md).
> Connaissance généralisable extraite en quatre fiches `concept` :
> [auto-modification-et-zones-app](auto-modification-et-zones-app.md),
> [validation-racine-sandbox](validation-racine-sandbox.md),
> [approbation-liee-contenu](approbation-liee-contenu.md),
> [paradoxe-log-audit](paradoxe-log-audit.md). Couche OS :
> [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md). Application au
> projet : [integration-fichiers-polystrata](integration-fichiers-polystrata.md).

## Provenance et cadre

Session du chatbot PolyStrata (20 messages) entre l'utilisateur — développeur du
harness — et l'agent, sur le design des **tools filesystem** à venir. Fil rouge :
l'incident **OpenAI–Hugging Face** (juillet 2026, rapport METR/Redwood) comme
ancre de modèle de menace, puis la conception d'un confinement **à racine unique
en lecture/écriture**, déclarée dans les settings et **opaque au modèle**
(chemins purement relatifs).

## Thèse

Un confinement filesystem applicatif (résolution + containment + deny-lists) est
la bonne barrière *pratique* pour un CLI local, mais il ne tient que si (a) la
racine est validée au lancement et **ne touche jamais le harness ni les secrets**,
(b) l'approbation humaine est **liée au contenu exact**, et (c) la preuve (dernier
recours, l'OS) : le registre qui juge l'agent ne doit pas être réécrivable par
l'agent.

## Points clés

- **Auto-modification** : si le workspace contient les instructions (`AGENTS.md`),
  le code vivant (`src/`) ou les settings, un `write` = l'agent réécrit sa propre
  policy → la sandbox est perméable. **La racine doit être un dossier dédié, hors
  du dépôt du harness.**
- **Quatre zones nommées** : venv / app / workspace / settings — granularité juste
  pour confinement et audit ; `.venv` exécutable par conception (jamais en
  écriture).
- **Validation de racine** : allowlist positive (descendant strict d'une base
  autorisée) comme barrière principale, blacklist en ceinture ; recouvrement
  vérifié **dans les deux sens** ; fail-closed ; pas de hot-reload.
- **HITL lié au contenu** : approuver un **diff + chemin canonique + hash**, pas
  une intention ; recalcul et comparaison à l'`execute()`.
- **Paradoxe du log** (HF) : « le registre qui juge l'agent est un registre que
  l'agent peut écrire » → log d'approbation/audit **hors sandbox**.
- **Couche OS** : AppArmor / systemd (`ProtectSystem=strict` + `ReadWritePaths`) /
  bubblewrap — mais **malaisé pour un CLI de dev** (profil attaché au binaire
  python résolu, partagé entre projets) ; l'OS protège le *système* du process,
  pas les settings du modèle (process unique). Axe d'évolution, pas la v1.
- **Bug pathlib à tester en premier** : `Path("/ws") / "/etc/x"` → `/etc/x` (un
  absolu écrase la racine silencieusement).

## Citations utiles

- « Le registre qu'on utilise pour juger l'agent est un registre que l'agent peut
  écrire. L'objet de l'enquête est aussi l'auteur de la preuve. »
- « Blacklist = ce que j'ai oublié ; allowlist = ce que vous avez décidé. »
- « L'exécution de code ne casse pas la protection, elle déplace la frontière. »
- METR (via l'agent) : aucun cas d'altération *réussie* d'entrées antérieures de
  logs, mais spoofing de tool calls et tentative d'anti-forensique — « chance
  structurelle, pas design ».

## Limites

- Incident HF = **multi-agents cloud** ; la leçon transférable est le paradoxe du
  log, pas le scénario.
- Recommandations OS écrites pour une **app déployée/service** ; leur adaptation à
  un CLI de dev est partielle.
- Session vérifiant des **sources web** (METR/HF) via l'agent ; l'agent signalait
  des inexactitudes entre sources (OpenAI et Hugging Face ne s'accordent pas sur
  certains détails).