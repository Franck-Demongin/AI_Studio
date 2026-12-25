"""Outil de mesure reproductible de la calibration des seuils (PRD-022/T01).

Lit en **lecture seule** les dossiers de runs du harness (`meta.json`,
`report.json`, `log.jsonl`) et produit un tableau Markdown par scénario et par agent :
occupancy à la naissance, croissance par activation, maximum observé, coût, morts et
motifs d'arrêt du run.

Corpus par défaut (PRD-022 §5.3) : runs du harness **live** lancés après l'instrument
mergé `847e1ac` (`--since 2026-12-20T11:26:16+00:00`). Sont exclus des médianes :
dry-runs, runs `invalid`, `kill_switch` et `abort` (comptés séparément).

Une métrique = une maison : l'occupancy de référence est ``context_tokens`` des
événements ``activation_end`` (déjà écrit par l'orchestrateur), jamais recomptée.

Exemple::

    uv run ai-studio thering calibration --exclude-test TEST-013
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ai_studio.core.settings import runs_dir

#: Défaut : instrument mergé `847e1ac` (2026-12-20 12:26:16 +0100 = 11:26:16 UTC).
DEFAULT_SINCE = "2026-12-20T11:26:16+00:00"
#: Raisons d'exclusion comptées à part (hors médianes) — décision PRD-022 §5.3.
EXCLUDED_STOPS = frozenset({"kill_switch", "abort"})


@dataclass
class AgentObservation:
    """Observation d'un agent sur un run (une ligne de `activation_end` par activation)."""

    handle: str
    occupancies: list[int] = field(default_factory=list)
    tokens: int = 0
    end: str = "vivant"

    @property
    def birth(self) -> int | None:
        return self.occupancies[0] if self.occupancies else None

    @property
    def growth(self) -> list[int]:
        return [
            self.occupancies[i] - self.occupancies[i - 1]
            for i in range(1, len(self.occupancies))
        ]

    @property
    def max_occupancy(self) -> int | None:
        return max(self.occupancies) if self.occupancies else None


@dataclass
class RunData:
    """Un run retenu dans le corpus de référence."""

    test_id: str
    run_name: str
    path: Path
    started_at: str
    stopped_reason: str
    verdict: str
    run_status: str
    total_tokens: int
    agents: dict[str, AgentObservation] = field(default_factory=dict)


@dataclass
class ExcludedRun:
    """Un run écarté du corpus, avec sa raison (comptage explicite)."""

    reason: str
    test_id: str
    run_name: str


@dataclass
class Corpus:
    """Corpus retenu + exclusions."""

    runs: list[RunData] = field(default_factory=list)
    excluded: list[ExcludedRun] = field(default_factory=list)


def _parse_since(value: str) -> datetime:
    """Parse une date ISO ; naïve = UTC (comparaison uniforme avec les ``ts`` UTC)."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _parse_started_at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    except OSError:
        return []
    return records


def _agent_observations(
    meta: dict[str, Any], report: dict[str, Any], events: list[dict[str, Any]]
) -> dict[str, AgentObservation]:
    """Extrait les observations par agent depuis ``meta``/``report``/``log``."""
    ends: dict[str, list[dict[str, Any]]] = defaultdict(list)
    deaths: dict[str, str] = {}
    for event in events:
        kind = event.get("event")
        handle = event.get("agent")
        if not isinstance(handle, str):
            continue
        if kind == "activation_end":
            ends[handle].append(event)
        elif kind == "agent_death":
            deaths[handle] = str(event.get("cause") or "inconnue")
    budget = (report.get("budget") or {}).get("per_agent") or {}
    handles = [str(h) for h in meta.get("agents") or []]
    for handle in ends:
        if handle not in handles:
            handles.append(handle)
    observations: dict[str, AgentObservation] = {}
    for handle in handles:
        occupancies: list[int] = []
        for event in ends.get(handle, []):
            value = event.get("context_tokens")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                occupancies.append(int(value))
        raw_tokens = (budget.get(handle) or {}).get("total_tokens")
        tokens = int(raw_tokens) if isinstance(raw_tokens, (int, float)) else 0
        if not tokens:
            cumulative = [
                event.get("tokens_cumulative")
                for event in ends.get(handle, [])
                if isinstance(event.get("tokens_cumulative"), (int, float))
            ]
            last = cumulative[-1] if cumulative else None
            tokens = int(last) if isinstance(last, (int, float)) else 0
        observations[handle] = AgentObservation(
            handle=handle,
            occupancies=occupancies,
            tokens=tokens,
            end=deaths.get(handle, "vivant"),
        )
    return observations


def collect_corpus(
    runs_dir: Path,
    *,
    since: str = DEFAULT_SINCE,
    exclude_tests: set[str] | None = None,
) -> Corpus:
    """Construit le corpus retenu et la liste des exclusions depuis ``runs_dir``."""
    since_dt = _parse_since(since)
    excluded_tests = exclude_tests or set()
    corpus = Corpus()
    root = Path(runs_dir)
    if not root.exists():
        return corpus
    for test_dir in sorted(root.iterdir()):
        if not test_dir.is_dir():
            continue
        for run_path in sorted(test_dir.iterdir()):
            if not run_path.is_dir():
                continue
            meta = _read_json(run_path / "meta.json")
            if meta is None or not meta.get("test_id"):
                continue  # dossier non-harness (anciens PoC, etc.)
            test_id = str(meta["test_id"])
            run_name = run_path.name
            if test_id in excluded_tests:
                corpus.excluded.append(ExcludedRun("hors périmètre", test_id, run_name))
                continue
            started = _parse_started_at(meta.get("started_at"))
            if started is None or started < since_dt:
                corpus.excluded.append(ExcludedRun("avant --since", test_id, run_name))
                continue
            if meta.get("dry_run") is True:
                corpus.excluded.append(ExcludedRun("dry-run", test_id, run_name))
                continue
            report = _read_json(run_path / "report.json")
            events = _read_jsonl(run_path / "log.jsonl")
            if report is None or not events:
                corpus.excluded.append(ExcludedRun("incomplet", test_id, run_name))
                continue
            verification = report.get("verification") or {}
            lifecycle = report.get("lifecycle") or {}
            run_status = str(verification.get("run_status") or "")
            if run_status == "invalid":
                corpus.excluded.append(ExcludedRun("invalid", test_id, run_name))
                continue
            stopped = str(lifecycle.get("stopped_reason") or "")
            if stopped in EXCLUDED_STOPS:
                corpus.excluded.append(ExcludedRun(stopped, test_id, run_name))
                continue
            budget = report.get("budget") or {}
            total_tokens = int(budget.get("total_tokens") or 0)
            corpus.runs.append(
                RunData(
                    test_id=test_id,
                    run_name=run_name,
                    path=run_path,
                    started_at=str(meta.get("started_at") or ""),
                    stopped_reason=stopped or "?",
                    verdict=str(verification.get("verdict") or "?"),
                    run_status=run_status or "?",
                    total_tokens=total_tokens,
                    agents=_agent_observations(meta, report, events),
                )
            )
    return corpus


def _fmt_num(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{round(value)}"


def _fmt_median(values: Sequence[float | int]) -> str:
    if not values:
        return "—"
    return _fmt_num(float(statistics.median(values)))


def _fmt_counter(counter: Counter[str]) -> str:
    if not counter:
        return "—"
    return ", ".join(f"{key}×{counter[key]}" for key in sorted(counter))


def build_markdown(
    corpus: Corpus,
    *,
    runs_dir: Path,
    since: str = DEFAULT_SINCE,
    exclude_tests: set[str] | None = None,
) -> str:
    """Rend le tableau Markdown reproductible du corpus."""
    excluded_tests = sorted(exclude_tests or set())
    lines: list[str] = [
        "# Calibration — baseline des runs live",
        "",
        "> Généré par `ai-studio thering` (lecture seule des artefacts).",
        f"> Corpus : `{runs_dir}` ; `since = {since}`"
        + (f" ; exclus : {', '.join(excluded_tests)}." if excluded_tests else "."),
        (
            f"> Runs retenus : **{len(corpus.runs)}** ; exclusions : "
            f"**{len(corpus.excluded)}**."
        ),
        "",
    ]
    if corpus.excluded:
        by_reason: dict[str, list[str]] = defaultdict(list)
        for item in corpus.excluded:
            by_reason[item.reason].append(f"{item.test_id}/{item.run_name}")
        lines.append("## Exclusions")
        lines.append("")
        for reason in sorted(by_reason):
            names_sorted = sorted(by_reason[reason])
            if len(names_sorted) <= 5:
                detail = f" : {', '.join(names_sorted)}"
            else:
                detail = ""
            lines.append(f"- **{reason}** ({len(names_sorted)}){detail}")
        lines.append("")

    by_test: dict[str, list[RunData]] = defaultdict(list)
    for run in corpus.runs:
        by_test[run.test_id].append(run)

    lines.extend(
        [
            "## Synthèse par test",
            "",
            "| Test | Runs | Arrêts | Verdicts | Coût médian | Coût max |",
            "| --- | ---: | --- | --- | ---: | ---: |",
        ]
    )
    for test_id in sorted(by_test):
        runs = by_test[test_id]
        stops = Counter(run.stopped_reason for run in runs)
        verdicts = Counter(run.verdict for run in runs)
        costs = [run.total_tokens for run in runs]
        lines.append(
            f"| {test_id} | {len(runs)} | {_fmt_counter(stops)} | "
            f"{_fmt_counter(verdicts)} | {_fmt_median(costs)} | "
            f"{_fmt_num(max(costs) if costs else None)} |"
        )
    lines.append("")

    lines.extend(
        [
            "## Détail par agent",
            "",
            (
                "| Test | Agent | Runs | Naissance méd. | Δ méd. / act. | "
                "Occupation max | Coût max / run | Fins d'agent |"
            ),
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    rows: list[tuple[str, str]] = []
    observations: dict[tuple[str, str], list[AgentObservation]] = defaultdict(list)
    for run in corpus.runs:
        for handle, obs in run.agents.items():
            observations[(run.test_id, handle)].append(obs)
    rows = sorted(observations)
    for test_id, handle in rows:
        obs_list = observations[(test_id, handle)]
        births = [obs.birth for obs in obs_list if obs.birth is not None]
        growths = [delta for obs in obs_list for delta in obs.growth]
        max_occs = [
            obs.max_occupancy for obs in obs_list if obs.max_occupancy is not None
        ]
        tokens = [obs.tokens for obs in obs_list if obs.tokens]
        endings = Counter(obs.end for obs in obs_list)
        lines.append(
            f"| {test_id} | {handle} | {len(obs_list)} | {_fmt_median(births)} | "
            f"{_fmt_median(growths)} | {_fmt_num(max(max_occs) if max_occs else None)} | "
            f"{_fmt_num(max(tokens) if tokens else None)} | {_fmt_counter(endings)} |"
        )
    if not rows:
        lines.append("| — | — | 0 | — | — | — | — | — |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI : imprime le tableau Markdown (stdout)."""
    parser = argparse.ArgumentParser(
        description="Mesure reproductible de la calibration des scénarios (PRD-022)."
    )
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=runs_dir(),
        help="dossier racine des runs du harness (lecture seule).",
    )
    parser.add_argument(
        "--since",
        default=DEFAULT_SINCE,
        help=f"date ISO minimale de début des runs (défaut : {DEFAULT_SINCE}).",
    )
    parser.add_argument(
        "--exclude-test",
        action="append",
        default=[],
        metavar="TEST_ID",
        help="exclut un test du corpus (répétable, ex. --exclude-test TEST-013).",
    )
    args = parser.parse_args(argv)
    exclude_tests = set(args.exclude_test)
    corpus = collect_corpus(
        args.runs_dir, since=args.since, exclude_tests=exclude_tests
    )
    print(
        build_markdown(
            corpus,
            runs_dir=args.runs_dir,
            since=args.since,
            exclude_tests=exclude_tests,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
