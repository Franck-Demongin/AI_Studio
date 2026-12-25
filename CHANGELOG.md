# Changelog

Toutes les évolutions notables d'AI Studio sont consignées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [Unreleased] — 0.1.0 (bootstrap, non taggué)

Version initiale du reboot AI Studio (ETUDE-009, legacy PolyStrata gelé au tag
`legacy-final`) : nouveau dépôt local, socle revu, procédures reproductibles.

### Ajouté

- **Bootstrap P1** : projet uv `ai-studio` (paquet `ai_studio`, Python 3.13),
  squelette `core/`, `katia/`, `thering/` (`runtime/`, `scenarios/`,
  `console/api/`, `console/web/`), dispatcher `ai-studio`
  (`ai-studio katia`, `ai-studio thering`, `ai-studio thering console`).
- Gate racine `./check.sh` (ruff, format, mypy `--strict`, pytest) ; tests
  d'architecture (règles de dépendance core ← apps, zéro `sys.path`, zéro
  nom/chemin legacy).
- Procédures et savoir : `AGENTS.md`, `CONVENTIONS.md` (C-001…C-011),
  `GLOSSARY.md` refondu (AI Studio, KatIA, TheRing, Console = UI de TheRing),
  templates PRD/TICKET/ETUDE, `docs/ARCHITECTURE.md`, `docs/LEGACY.md`,
  `docs/CONFIG.md`, `_pending/`, hook `.githooks/pre-commit`, `LICENSE`.
- Brain : `SCHEMA.md`, skills `documentaliste` + `relecteur`, 22 sources `raw/`,
  34 notes, `INDEX.md`, `LOG.md` (entrée `init`).
- Vivier `BACKLOG.md` curé ; PRD-001 (portage legacy, T01–T10).

### Notes

- `0.1.0` n'est pas taggué : le tag `v0.1.0` est posé au cutover (PRD-001/T10),
  après validation IRL des deux apps.
- Le portage fonctionnel (core, KatIA, TheRing, Console) suit dans PRD-001.

[Unreleased]: https://example.invalid/ai-studio — dépôt local sans remote
