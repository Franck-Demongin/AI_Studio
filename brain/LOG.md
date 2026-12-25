# LOG — second cerveau (brain/)

Journal chronologique append-only. Format : `## [AAAA-MM-DD] <op> | <titre>`,
op ∈ {ingest, query, lint, revise, init}.

## [2026-12-25] init | Reboot AI Studio — brain transporté du legacy PolyStrata

Base recréée dans AI Studio (`/home/franck/Dev/python/AI_Studio`) à partir du
brain du legacy PolyStrata gelé (tag `legacy-final`, cf. `docs/LEGACY.md`,
ETUDE-009 §5.5) : `SCHEMA.md` adapté (AI Studio), skills `documentaliste` et
`relecteur` adaptés (chemins, `.githooks/pre-commit`), `raw/` copié tel quel
(22 sources immuables), `notes/` copié (34 notes — connaissance réutilisable
conservée). `INDEX.md` régénéré. Curation : les références historiques aux
`PRD-NNN` / `ETUDE-NNN` du legacy (citées dans certaines notes) restent
consultables dans le dépôt legacy ; le mapping des chemins de modules legacy vers
`ai_studio.*` sera précisé au fil du portage (PRD-001). Lint : voir `lint.py`.
