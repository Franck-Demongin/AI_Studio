---
type: concept
title: Validation de la racine d'une sandbox filesystem au lancement
summary: Allowlist positive, recouvrement bidirectionnel, fail-closed, pas de hot-reload, bug pathlib à tester en premier.
tags: [securite, sandbox, validation, configuration, filesystem, tests]
created: 2026-12-15
updated: 2026-12-26
sources: [raw/2026-12-15-discussion-etude-sandbox-fichiers.md]
---

# Validation de la racine d'une sandbox filesystem

> Concept général, dérivé de la discussion
> [étude sandbox](../raw/2026-12-15-discussion-etude-sandbox-fichiers.md).
> Auto-modification et zones : [auto-modification-et-zones-app](auto-modification-et-zones-app.md).
> Containment runtime : [sandboxing-fichiers-agents](sandboxing-fichiers-agents.md).
> Pièges de chemins Windows (UNC, ADS, noms réservés, jonctions) :
> [chemins-fichiers-windows](chemins-fichiers-windows.md) ; dossiers
> utilisateur Windows : [environnement-windows-python](environnement-windows-python.md).

La racine de la sandbox est déclarée (settings/config) et **validée au
lancement, fail-closed**. C'est la porte la plus importante du système : elle doit
être la seule à ne jamais s'ouvrir.

## Allowlist positive > blacklist de sensibles

« Le workspace ne doit pas différer des fichiers sensibles » est un test **par
exclusion** — et l'espace des chemins sensibles est **infini** (`.git-credentials`,
`.netrc`, `.pypirc`, `.docker/config.json`, mounts…). Un chemin oublié passe.

La version **décidable** : le workspace doit être **strictement descendant d'une
base autorisée** (ex. `~/projects`, déclarée dans les settings protégés). Là,
« workspace = /home/user » échoue *structurellement*, sans connaître la liste des
sensibles. **Blacklist = ce que j'ai oublié ; allowlist = ce que vous avez
décidé.** La blacklist reste utile en *ceinture* (deny OS sur `.ssh` etc.), mais
la barrière principale est positive.

## Recouvrement dans les deux sens

Le cas le plus grave et le plus probable par maladresse : **le workspace est un
ancêtre des protégés** (`workspace = /home/user` contient `~/.ssh`, les settings,
le venv). Une comparaison unidirectionnelle (« workspace == sensible » ou
« workspace dans un sensible ») ne le voit pas. Il faut tester :

- `real == protégé` ;
- `real sous protégé` (`real.startswith(protégé + sep)`) ;
- **`protégé sous real`** (`protégé.startswith(real + sep)`) ← celui qui attrape
  l'ancêtre.

Le `+ sep` évite le faux positif `/home` contre `/homeless`. Comparer **toujours
sur `resolve()`**, jamais sur la string brute des settings.

## Le chemin de config lui-même doit être sain

Si on ne valide que le workspace, on rate : **le settings est un symlink piégé**
(`~/.appName.settings.json -> /etc/shadow`). Résoudre et valider le *chemin de
configuration* aussi (pas un symlink vers un fichier sensible, parent sain).

## Fail-closed, pas de hot-reload

- **Fail-closed strict** : si la validation échoue, l'app **refuse de démarrer** —
  pas de dégradation vers « workspace = home », pas de warning ignorable.
- **Pas de hot-reload des settings** : lus au lancement, **figés pour la
  session**. Les modifier pendant que l'app tourne = redémarrer. Un hot-reload
  recrée une fenêtre de **désynchronisation de policy** (l'agent croit une racine,
  le wrapper en applique une autre) — le genre de désynchronisation que les
  incidents type HF exploitent.

## Le bug pathlib à tester en premier

Défaut de la **bibliothèque**, pas de votre code :

```python
pathlib.Path("/workspace") / "/etc/passwd"   # → PosixPath('/etc/passwd')
```

Un input **absolu écrase la racine silencieusement**. Si la normalisation fait
`root / user_input` sans vérifier d'abord que l'input est relatif, la sandbox
n'existe pas. **Un seul test — `write("/etc/x")` — et vous le savez.** À faire en
tête de la grille, avant tout le reste.

## Table de tests négatifs de containment

C'est du **code de test**, pas de la revue de chemins. Un cas par ligne, assertion
de refus : absolu direct, `../`, `~/`, ancêtre des protégés, symlink **déjà
présent** sortant, symlink *dans* le workspace vers dehors, trailing slash,
espaces, chaîne vide, inexistant, casse (`/PROJETS` sur ext4 = autre chemin). Plus
un test « **aucun chemin protégé atteignable depuis la sandbox** » (on tente
d'écrire dans chaque protégé, on asserte le refus).

Le test le plus important de tout le système : **symlink sortant déjà livré**
(`git checkout`, projet utilisateur) + lecture/écriture — sans lui, tout le reste
peut être parfait et un dépôt livré ouvre la porte.

## Limite honnête : le process unique ne sépare pas settings et secrets

Harness, agent et tools tournent **dans le même process**. Le process *peut* lire
les settings (nécessaire au lancement) ; **aucune barrière OS ne distingue « le
harness lit ses settings » de « le modèle lit ses settings »** au niveau syscall.
La protection des settings/secrets repose donc **entièrement sur le wrapper**
(chemins jamais vus par le modèle, arguments filtrés et résolus, erreurs
reformattées). Conséquence : l'OS protège le *système* du process, pas les
settings du modèle — distinction qui compte le jour d'un tool d'exécution
([approbation-liee-contenu](approbation-liee-contenu.md) pour la porte,
[auto-modification-et-zones-app](auto-modification-et-zones-app.md) pour les zones).
