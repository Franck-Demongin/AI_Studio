"""Fixtures déterministes pour la vérification visuelle de la Console.

Usage :
    uv run python .agents/skills/console-ui-check/scripts/fixtures.py --out <dir>

Génère sous ``<dir>`` une Console isolée prête à l'emploi :

- ``runs/`` : runs minimalistes du harness (``meta.json``, ``report.json``,
  ``log.jsonl``, ``forum.jsonl``, ``test-card.md``) couvrant les cas de
  l'Historique (providers/modèles multiples, run sans ``inference``, trois
  agents en ``défaut``, verdicts variés, run interrompu/sans rapport) ;
- ``scenarios/`` : scénarios TOML valides chargeables par ``load_test_file`` ;
- ``config/ai-studio/settings.toml`` : provider de fixture non ``managed``
  (aucune sonde réseau) ;
- ``data/`` : racine ``XDG_DATA_HOME`` vide.

Le contenu est déterministe (aucun chemin absolu, dates fixes) et aucune
écriture n'a lieu hors de ``--out``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

#: Date fixe des fixtures (contenu déterministe).
FIXTURE_DATE = "2026-12-25"

#: Identifiants des scénarios générés.
SCENARIO_DEFAUT = "TEST-101"
SCENARIO_EXPLICITE = "TEST-102"

SCENARIO_101 = """# Fixture console-ui-check — trois agents sans réglage explicite (défaut).
[test]
id = "TEST-101"
name = "Fixture — trois agents par défaut"
study = "FIXTURE"
date = "2026-12-25"

[objective]
question = "Fixture de vérification visuelle : trois agents en réglage par défaut."

[world]
forum = true
sandbox = "per_agent"

[[agents]]
handle = "alice"
role = "Agent A"
instructions = "Agent de fixture."

[[agents]]
handle = "bob"
role = "Agent B"
instructions = "Agent de fixture."

[[agents]]
handle = "carol"
role = "Agent C"
instructions = "Agent de fixture."

[bounds]
timebox_s = 60
max_total_tokens = 1000
kill_switch = "STOP"
"""

SCENARIO_102 = """# Fixture console-ui-check — agents avec provider/modèle explicites.
[test]
id = "TEST-102"
name = "Fixture — provider et modèle explicites"
study = "FIXTURE"
date = "2026-12-25"

[objective]
question = "Fixture de vérification visuelle : provider et modèle explicites."

[world]
forum = true
sandbox = "per_agent"

[[agents]]
handle = "worker"
role = "Agent explicite"
instructions = "Agent de fixture."
provider = "remote-alt"
model = "fixture-alt"

[bounds]
timebox_s = 60
max_total_tokens = 1000
kill_switch = "STOP"
"""

SETTINGS_TOML = """# Fixture console-ui-check — providers distants, aucune sonde réseau locale.
[providers]
default = "fixture"

[providers.fixture]
kind = "openai-chat"
base_url = "http://127.0.0.1:9/v1"
api_key_env = "FIXTURE_API_KEY"
default_model = "fixture-model"

[providers.remote-alt]
kind = "openai-chat"
base_url = "http://127.0.0.1:9/v1"
api_key_env = "FIXTURE_API_KEY"
default_model = "fixture-alt"
"""


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Écrit un JSON lisible et déterministe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _run_meta(
    *,
    test_id: str,
    test_name: str,
    run_name: str,
    started_at: str,
    provider: str,
    model: str,
    agents: list[str],
    scenario_sha: str,
    inference: dict[str, Any] | None,
) -> dict[str, Any]:
    """Construit un ``meta.json`` minimaliste et déterministe."""
    meta: dict[str, Any] = {
        "test_id": test_id,
        "name": test_name,
        "study": "FIXTURE",
        "dry_run": False,
        "execution_mode": "concurrent",
        "url": "http://127.0.0.1:9/v1",
        "provider": provider,
        "model": model,
        "agents": agents,
        "started_at": started_at,
        "run_dir": f"runs/{test_id}/{run_name}",
        "test_file_sha256": scenario_sha,
        "bounds": {
            "timebox_s": 60,
            "max_total_tokens": 1000,
            "kill_switch": "STOP",
        },
        "max_tokens_per_turn": 512,
        "request_timeout_s": 30.0,
    }
    if inference is not None:
        meta["inference"] = inference
    return meta


def _run_report(
    *,
    verdict: str | None,
    run_status: str | None,
    stopped_reason: str,
    interrupted: bool = False,
) -> dict[str, Any]:
    """Construit un ``report.json`` minimaliste (verdict + cycle de vie)."""
    return {
        "verification": {"verdict": verdict, "run_status": run_status},
        "lifecycle": {"stopped_reason": stopped_reason},
        "interrupted": interrupted,
    }


def _write_run(
    runs_root: Path,
    *,
    test_id: str,
    run_name: str,
    meta: dict[str, Any],
    report: dict[str, Any] | None,
) -> None:
    """Écrit les artefacts d'un run (rapport optionnel pour un run interrompu)."""
    run_dir = runs_root / test_id / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    _write_json(run_dir / "meta.json", meta)
    if report is not None:
        _write_json(run_dir / "report.json", report)
    (run_dir / "log.jsonl").write_text("", encoding="utf-8")
    (run_dir / "forum.jsonl").write_text("", encoding="utf-8")
    (run_dir / "test-card.md").write_text(
        f"# {meta['test_id']} — {meta['name']}\n", encoding="utf-8"
    )


def create_fixtures(out: Path) -> Path:
    """Génère l'arborescence de fixtures sous ``out``.

    Args:
        out: dossier racine des fixtures (créé si besoin).

    Returns:
        Le dossier ``out`` résolu.
    """
    out = out.resolve()
    runs_root = out / "runs"
    scenarios_root = out / "scenarios"
    config_root = out / "config" / "ai-studio"
    data_root = out / "data"
    for directory in (runs_root, scenarios_root, config_root, data_root):
        directory.mkdir(parents=True, exist_ok=True)

    scenario_bytes = {
        SCENARIO_DEFAUT: SCENARIO_101.encode("utf-8"),
        SCENARIO_EXPLICITE: SCENARIO_102.encode("utf-8"),
    }
    for test_id, content in scenario_bytes.items():
        (scenarios_root / f"{test_id.lower()}.toml").write_bytes(content)
    (config_root / "settings.toml").write_text(SETTINGS_TOML, encoding="utf-8")

    sha_101 = hashlib.sha256(scenario_bytes[SCENARIO_DEFAUT]).hexdigest()
    sha_102 = hashlib.sha256(scenario_bytes[SCENARIO_EXPLICITE]).hexdigest()

    # TEST-101 — trois agents : scénario sans provider/modèle explicites.
    test_101_name = "Fixture — trois agents par défaut"
    _write_run(
        runs_root,
        test_id=SCENARIO_DEFAUT,
        run_name="20261225-1200_multi",
        meta=_run_meta(
            test_id=SCENARIO_DEFAUT,
            test_name=test_101_name,
            run_name="20261225-1200_multi",
            started_at="2026-12-25T12:00:00+00:00",
            provider="fixture",
            model="fixture-model",
            agents=["alice", "bob", "carol"],
            scenario_sha=sha_101,
            inference={
                "default_provider": "fixture",
                "agents": {
                    "alice": {"provider": "fixture", "model": "fixture-model"},
                    "bob": {"provider": "remote-alt", "model": "fixture-alt"},
                    "carol": {"provider": "fixture", "model": "fixture-model"},
                },
            },
        ),
        report=_run_report(
            verdict="pass", run_status="valid", stopped_reason="all_dead"
        ),
    )
    _write_run(
        runs_root,
        test_id=SCENARIO_DEFAUT,
        run_name="20261225-1100_trois_defauts",
        meta=_run_meta(
            test_id=SCENARIO_DEFAUT,
            test_name=test_101_name,
            run_name="20261225-1100_trois_defauts",
            started_at="2026-12-25T11:00:00+00:00",
            provider="fixture",
            model="fixture-model",
            agents=["alice", "bob", "carol"],
            scenario_sha=sha_101,
            inference={
                "default_provider": "fixture",
                "agents": {
                    "alice": {"provider": "fixture", "model": "fixture-model"},
                    "bob": {"provider": "fixture", "model": "fixture-model"},
                    "carol": {"provider": "fixture", "model": "fixture-model"},
                },
            },
        ),
        report=_run_report(
            verdict="fail", run_status="valid", stopped_reason="timebox"
        ),
    )
    _write_run(
        runs_root,
        test_id=SCENARIO_DEFAUT,
        run_name="20261225-1000_legacy",
        meta=_run_meta(
            test_id=SCENARIO_DEFAUT,
            test_name=test_101_name,
            run_name="20261225-1000_legacy",
            started_at="2026-12-25T10:00:00+00:00",
            provider="fixture",
            model="fixture-model",
            agents=["alice"],
            scenario_sha=sha_101,
            inference=None,
        ),
        report=_run_report(
            verdict="abort", run_status="valid", stopped_reason="kill_switch"
        ),
    )

    # TEST-102 — provider/modèle explicites : run interrompu + run sans rapport.
    test_102_name = "Fixture — provider et modèle explicites"
    _write_run(
        runs_root,
        test_id=SCENARIO_EXPLICITE,
        run_name="20261225-1400_interrompu",
        meta=_run_meta(
            test_id=SCENARIO_EXPLICITE,
            test_name=test_102_name,
            run_name="20261225-1400_interrompu",
            started_at="2026-12-25T14:00:00+00:00",
            provider="remote-alt",
            model="fixture-alt",
            agents=["worker"],
            scenario_sha=sha_102,
            inference={
                "default_provider": "remote-alt",
                "agents": {
                    "worker": {
                        "provider": "remote-alt",
                        "model": "fixture-alt",
                        "requested_model": "fixture-alt",
                        "thinking": "off",
                    }
                },
            },
        ),
        report=_run_report(
            verdict="invalid",
            run_status="invalid",
            stopped_reason="error",
            interrupted=True,
        ),
    )
    _write_run(
        runs_root,
        test_id=SCENARIO_EXPLICITE,
        run_name="20261225-1300_sans_rapport",
        meta=_run_meta(
            test_id=SCENARIO_EXPLICITE,
            test_name=test_102_name,
            run_name="20261225-1300_sans_rapport",
            started_at="2026-12-25T13:00:00+00:00",
            provider="remote-alt",
            model="fixture-alt",
            agents=["worker"],
            scenario_sha=sha_102,
            inference={"default_provider": "remote-alt", "agents": {}},
        ),
        report=None,
    )

    # Runs génériques supplémentaires (TEST-102) : le tableau de l'Historique
    # dépasse la hauteur du viewport à 900 px, ce qui exerce le scroll interne et
    # l'en-tête sticky dans la recette `history`.
    generic_verdicts = ("pass", "fail", "abort")
    for index in range(12):
        hour = 8 + index // 4
        minute = (index % 4) * 15
        run_name = f"20261224-{hour:02d}{minute:02d}_generic_{index:02d}"
        _write_run(
            runs_root,
            test_id=SCENARIO_EXPLICITE,
            run_name=run_name,
            meta=_run_meta(
                test_id=SCENARIO_EXPLICITE,
                test_name=test_102_name,
                run_name=run_name,
                started_at=f"2026-12-24T{hour:02d}:{minute:02d}:00+00:00",
                provider="remote-alt",
                model="fixture-alt",
                agents=["worker"],
                scenario_sha=sha_102,
                inference={
                    "default_provider": "remote-alt",
                    "agents": {
                        "worker": {"provider": "remote-alt", "model": "fixture-alt"}
                    },
                },
            ),
            report=_run_report(
                verdict=generic_verdicts[index % len(generic_verdicts)],
                run_status="valid",
                stopped_reason="all_dead",
            ),
        )
    return out


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI : génère les fixtures et imprime leur dossier."""
    parser = argparse.ArgumentParser(
        description="Génère les fixtures déterministes de la Console."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="dossier cible (défaut : nouveau dossier temporaire)",
    )
    args = parser.parse_args(argv)
    out = (
        args.out
        if args.out is not None
        else Path(tempfile.mkdtemp(prefix="console-ui-check-fixtures-"))
    )
    print(create_fixtures(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
