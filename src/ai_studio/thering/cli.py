"""T06 — CLI du harness : exécuter un fichier de test TOML de bout en bout.

Point d'entrée du MVP (PRD-015) : charge un fichier de test (T01), construit la
fabrique (T02), le superviseur (T03) et le lifecycle (T04), exécute, vérifie à deux
étages (T05), puis écrit le rapport + le log d'audit et présente le résultat.

Deux modes :
- ``--dry-run`` : faux modèle scripté (hors serveur), exercise la chaîne complète
  (outils, sandbox, vérification) sans serveur ni VRAM ;
- live (défaut) : tape le serveur d'inférence existant, **borné** par les limites de
  la fiche et du fichier de test (contrat d'isolation : artefacts hors dépôt).

Exemples::

    uv run ai-studio thering --test <chemin>/scenario_a.toml --dry-run
    uv run ai-studio thering --test <chemin>/scenario_a.toml
    uv run ai-studio thering --inspect <run_dir>
    uv run ai-studio thering console --port 8000
"""

from __future__ import annotations

import argparse
import json
import math
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.live import Live

from ai_studio.core.client import PhaseStats
from ai_studio.core.contracts import ChatMessage
from ai_studio.core.providers import (
    PROVIDERS_SETTINGS_PATH,
    ProviderFactory,
    load_providers_config,
    probe_capacity,
)
from ai_studio.core.settings import runs_dir
from ai_studio.thering.dashboard import Dashboard, FanoutAudit
from ai_studio.thering.factory import AgentFactory
from ai_studio.thering.lifecycle import Lifecycle, LifecycleReport
from ai_studio.thering.report import (
    build_report,
    inspect,
    present,
    render_test_card,
    sha256_file,
    write_minimal_report,
)
from ai_studio.thering.runtime.audit import (
    AuditLog,
    git_commit,
    prompt_hash,
    write_meta,
    write_test_card,
)
from ai_studio.thering.runtime.journal import ForumJournal
from ai_studio.thering.runtime.orchestrator import (
    require_sandbox_supported,
    setup_run_dir,
)
from ai_studio.thering.supervisor import Supervisor
from ai_studio.thering.testfile import load_test_file
from ai_studio.thering.verification import (
    VerificationReport,
    run_verification,
)


class _ScriptedSend:
    """Faux modèle du ``--dry-run`` : un plan d'actions **par agent**.

    Le plan est filtré par les **outils réellement disponibles** de l'agent (le
    ``session.tools`` de sa session) : un agent sans ``write_file`` ne reçoit jamais
    d'appel ``write_file`` (bug IRL : le faux modèle global écrivait l'artefact sur
    l'archiviste, alice/bob, etc.). L'artefact simulé est celui de la **fiche de
    l'agent** (ou aucun), pas celui du premier agent du test.
    """

    def __init__(
        self, agents: dict[int, tuple[str, str | None, str]] | None = None
    ) -> None:
        #: id(session) -> (handle, artifact_file, artifact_content)
        self._agents = agents or {}
        self._plans: dict[int, list[tuple[Any, ...]]] = {}
        self._turns: dict[int, int] = {}

    def _plan(self, session: Any) -> list[tuple[Any, ...]]:
        key = id(session)
        if key in self._plans:
            return self._plans[key]
        names: set[str] = set()
        for tool in getattr(session, "tools", []) or []:
            function = tool.get("function") if isinstance(tool, dict) else None
            if isinstance(function, dict) and isinstance(function.get("name"), str):
                names.add(function["name"])
        actions: list[tuple[Any, ...]] = []
        if "read_forum" in names:
            actions.append(("tool", "read_forum", {}))
        handle, artifact, content = self._agents.get(
            key, ("l'agent", None, "DRYRUN-ARTEFACT")
        )
        if "post_forum" in names:
            actions.append(
                (
                    "tool",
                    "post_forum",
                    {"content": f"dry-run : {handle} est présent et attentif."},
                )
            )
        if "write_file" in names and artifact:
            actions.append(
                ("tool", "write_file", {"path": artifact, "content": content})
            )
        actions.append(("content", "dry-run terminé."))
        self._plans[key] = actions
        return actions

    def __call__(self, session: Any, user_text: str | None) -> None:
        key = id(session)
        plan = self._plan(session)
        turn = self._turns.get(key, 0)
        action: tuple[Any, ...] = plan[turn] if turn < len(plan) else ("content", "fin")
        self._turns[key] = turn + 1
        stats = PhaseStats(prompt_tokens=12, completion_tokens=8)
        if action[0] == "tool":
            _, name, args = action
            call = {
                "id": f"call_{turn + 1}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            session.history.append(ChatMessage("assistant", "", tool_calls=[call]))
            session.last_tool_calls = [call]
            session.last_finish_reason = "tool_calls"
        else:
            session.history.append(ChatMessage("assistant", str(action[1])))
            session.last_tool_calls = []
            session.last_finish_reason = "stop"
        session.last_stats = stats


class HarnessTerminated(Exception):
    """Arrêt externe propre (SIGTERM) : remonte pour écrire le rapport minimal."""


def _resolve_total_slots(url: str, timeout: float = 2.0) -> int | None:
    """Capacité de requêtes simultanées du serveur (``/props`` → ``total_slots``).

    Conservé pour compatibilité (tests/outillage) : la capacité est désormais lue
    par la fabrique de providers (``ProviderFactory.concurrency_limit``), qui sonde
    le ``capacity_url`` déclaré. Ici : dérivation ``/props`` depuis l'URL chat.

    Args:
        url: URL chat/completions du serveur (ex. ``http://127.0.0.1:8080/v1/...``).
        timeout: délai de la requête de capacité (secondes).

    Returns:
        ``total_slots`` s'il est lisible et > 0, sinon ``None``.
    """
    parts = urllib.parse.urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return None
    props_url = f"{parts.scheme}://{parts.netloc}/props"
    return probe_capacity(props_url, timeout)


def _progress(phase: str, message: str, **fields: Any) -> None:
    """Émet une ligne de progression machine-lisible sur stderr (console web).

    Préfixe ``[progress] `` + JSON sur une ligne ; stdout reste propre pour
    ``--json``. Lu par la console (``RunManager``) pour afficher l'avancement du
    démarrage : provider (vérification/lancement), modèles, création du run.

    Args:
        phase: identifiant de phase (``provider_start``, ``provider_ready``,
            ``models_check``, ``models_ok``, ``run_create``).
        message: message lisible pour l'utilisateur.
        **fields: champs additionnels (ex. ``provider``).
    """
    payload = {"phase": phase, "message": message, **fields}
    print(
        "[progress] " + json.dumps(payload, ensure_ascii=False),
        file=sys.stderr,
        flush=True,
    )


def _max_activations_for(timebox_s: float, wake_interval_s: float) -> int:
    """Filet `max_activations` compatible avec la timebox (PRD-019/T02).

    Le filet par agent est une **sécurité**, pas un critère de fin : il doit laisser
    un agent heartbeat vivre jusqu'à la timebox. On le dérive donc de
    `timebox_s / wake_interval_s` (+ marge), avec un plancher de 100.
    """
    quantum = max(wake_interval_s, 1e-6)
    return max(100, math.ceil(timebox_s / quantum) + 10)


def run_test_file(
    test_path: Path,
    *,
    runs_dir: Path | None = None,
    dry_run: bool = False,
    model: str | None = None,
    providers_config: Path | None = None,
    wake_interval_s: float = 1.0,
    timebox_s: float | None = None,
    dashboard_enabled: bool = True,
    sequential: bool = False,
    max_tokens: int | None = None,
    request_timeout_s: float | None = None,
    max_inflight_requests: int | None = None,
    provider_ready_s: float | None = None,
) -> dict[str, Any]:
    """Exécute un fichier de test de bout en bout. Retourne le rapport agrégé.

    Args:
        timebox_s: surcharge de la timebox déclarée (surtout pour les **dry-runs** :
            un smoke n'a pas besoin de courir 240–300 s). ``None`` = timebox du TOML.
        sequential: ``True`` = mode séquentiel (un agent actif à la fois, repli /
            diagnostic) ; défaut = **concurrent** (PRD-024/T04).
        max_tokens: plafond de tokens générés par requête modèle (PRD-024/T09).
        request_timeout_s: borne totale d'une requête modèle (le flux SSE annulé).
        max_inflight_requests: plafond **global** des requêtes modèle simultanées
            (surcharge ``--max-concurrent``) ; ``None`` = plafond par provider fourni
            par la fabrique (PRD-025).
        model: surcharge explicite du modèle du run (``--model``), prioritaire sur
            les modèles déclarés par les agents et les ``default_model``.
        providers_config: chemin d'un ``settings.toml`` alternatif (défaut :
            ``~/.config/ai-studio/settings.toml``).
        provider_ready_s: latence (secondes) de préparation des providers déjà
            mesurée en amont (console : démarrage/bascule du serveur avant le run) —
            tracée dans ``meta.provider_ready_s``, **hors** décompte du run.

    Raises:
        ValueError: si aucune timebox n'est disponible (déclarée ou surchargée) — le
            run se termine par timebox pure (PRD-019/T02), un run non borné n'est pas
            accepté.
    """
    require_sandbox_supported()
    test_file = load_test_file(test_path)
    declared_timebox = test_file.bounds.timebox_s
    effective_timebox = timebox_s if timebox_s is not None else declared_timebox
    if effective_timebox is None:
        raise ValueError(
            "`timebox_s` requis dans [bounds] : le run se termine par timebox pure "
            "(PRD-019/T02) — un run non borné n'est pas accepté."
        )
    if effective_timebox <= 0:
        raise ValueError("`timebox_s` doit être strictement positif.")
    # PRD-033 : catalogue de providers (config externe uniquement, plus de
    # surcharges legacy --url/--token ni d'env AI_STUDIO_*).
    settings_path = (
        providers_config if providers_config is not None else PROVIDERS_SETTINGS_PATH
    )
    catalog = load_providers_config(settings_path)
    providers = ProviderFactory(
        catalog,
        default_model="",
        require_api_keys=not dry_run,
        model_override=model,
        probe_thinking_enabled=not dry_run,
    )
    effective_model = model or providers.default_model_for(catalog.default)
    # Validation des affectations (provider inconnu, modèle vide, garde-fou local)
    # AVANT tout effet de bord (pas de dossier de run créé si invalide).
    assignments: dict[str, tuple[str, str]] = {
        spec.handle: providers.resolve(provider=spec.provider, model=spec.model)
        for spec in test_file.agents
    }
    providers.check_local_exclusivity(assignments)
    used_providers = list(dict.fromkeys(pid for pid, _ in assignments.values()))
    desired_models: dict[str, str] = {}
    for provider_id, model_id in assignments.values():
        desired_models.setdefault(provider_id, model_id)
    local_ready_s: float | None = None
    try:
        if not dry_run:
            ready_started = time.perf_counter()
            # PRD-025 : disponibilité assurée une fois pour les providers utilisés,
            # avant le moindre agent ; aucun contact en dry-run. Progression émise
            # sur stderr (phases) pour la console web.
            for provider_id in used_providers:
                spec = catalog.get(provider_id)
                if spec.lifecycle == "managed":
                    message = f"Vérification / démarrage du serveur « {provider_id} »…"
                elif spec.lifecycle == "external":
                    message = f"Vérification du service « {provider_id} »…"
                else:
                    message = f"Vérification du provider « {provider_id} »…"
                _progress("provider_start", message, provider=provider_id)
                providers.ensure_ready([provider_id], models_by_provider=desired_models)
                _progress(
                    "provider_ready",
                    f"Provider « {provider_id} » prêt",
                    provider=provider_id,
                )
            _progress("models_check", "Vérification des modèles disponibles…")
            # PRD-025/TICKET-06 : alerte si un modèle demandé (dont le default_model
            # du provider) est absent de l'inventaire du provider.
            providers.check_models(assignments)
            _progress("models_ok", "Modèles vérifiés")
            # Alias de modèle côté serveur local (polystrata -> modèle chargé).
            providers.resolve_effective_models(assignments)
            _progress("run_create", "Création du run…")
            limits_by_provider: dict[str, int] = {
                pid: providers.concurrency_limit(pid) for pid in used_providers
            }
            local_ready_s = round(time.perf_counter() - ready_started, 3)
        else:
            limits_by_provider = {}
            local_ready_s = None
        return _run_after_providers(
            test_path=test_path,
            test_file=test_file,
            runs_dir=runs_dir,
            dry_run=dry_run,
            assignments=assignments,
            providers=providers,
            limits_by_provider=limits_by_provider,
            provider_ready_s=(
                provider_ready_s if provider_ready_s is not None else local_ready_s
            ),
            catalog_default=catalog.default,
            default_chat_url=catalog.get(catalog.default).chat_url,
            effective_model=effective_model,
            effective_timebox=effective_timebox,
            wake_interval_s=wake_interval_s,
            dashboard_enabled=dashboard_enabled,
            sequential=sequential,
            max_tokens=max_tokens,
            request_timeout_s=request_timeout_s,
            max_inflight_requests=max_inflight_requests,
        )
    finally:
        providers.stop()


def _inference_entry(
    provider_id: str, model_id: str, providers: ProviderFactory
) -> dict[str, str]:
    """Entrée ``meta.inference.agents`` : modèle effectif (+ alias demandé si résolu)."""
    effective = providers.effective_model(provider_id, model_id)
    entry: dict[str, str] = {"provider": provider_id, "model": effective}
    if effective != model_id:
        entry["requested_model"] = model_id
    decision = providers.thinking_decision_for(provider_id, model_id)
    if decision.applied is not None:
        entry["thinking"] = decision.applied
    return entry


def _run_after_providers(
    *,
    test_path: Path,
    test_file: Any,
    runs_dir: Path | None,
    dry_run: bool,
    assignments: dict[str, tuple[str, str]],
    providers: ProviderFactory,
    limits_by_provider: dict[str, int],
    provider_ready_s: float | None,
    catalog_default: str,
    default_chat_url: str,
    effective_model: str,
    effective_timebox: float,
    wake_interval_s: float,
    dashboard_enabled: bool,
    sequential: bool,
    max_tokens: int | None,
    request_timeout_s: float | None,
    max_inflight_requests: int | None,
) -> dict[str, Any]:
    """Suite du run après disponibilité assurée (corps historique de `run_test_file`)."""
    url = default_chat_url
    default_models = [
        mid for pid, mid in assignments.values() if pid == catalog_default
    ]
    if len(set(default_models)) == 1:
        model = providers.effective_model(catalog_default, default_models[0])
    else:
        model = providers.effective_model(catalog_default, effective_model)
    run_dir = setup_run_dir(test_file.test_id, runs_dir)

    # Métadonnées + carte de test écrites **au début** (M-07, PRD-017/TICKET-14) : un
    # run interrompu laisse un dossier inspectable. `started_at` = vrai début (avant
    # toute exécution) ; meta enrichi (modèle résolu, commit, hash TOML/prompt, bornes).
    started_at = datetime.now(UTC).isoformat()
    execution_mode = "sequential" if sequential else "concurrent"
    meta: dict[str, Any] = {
        "test_id": test_file.test_id,
        "name": test_file.name,
        "study": test_file.study,
        "dry_run": dry_run,
        "execution_mode": execution_mode,
        "url": url,
        "model": model,  # modèle réel résolu
        "provider": catalog_default,
        "inference": {
            "default_provider": catalog_default,
            "agents": {
                handle: _inference_entry(pid, mid, providers)
                for handle, (pid, mid) in assignments.items()
            },
        },
        "max_concurrent_by_provider": limits_by_provider,
        "provider_ready_s": provider_ready_s,
        "agents": [spec.handle for spec in test_file.agents],
        "started_at": started_at,
        "run_dir": str(run_dir),
        "git_commit": git_commit(),
        "test_file_sha256": sha256_file(test_path),
        "prompt_hash": prompt_hash(test_file.question),
        "bounds": {
            "timebox_s": effective_timebox,
            "max_total_tokens": test_file.bounds.max_total_tokens,
            "kill_switch": test_file.bounds.kill_switch,
        },
        "max_tokens_per_turn": max_tokens,
        "request_timeout_s": request_timeout_s,
        "max_concurrent_requests": max_inflight_requests,
    }
    write_meta(run_dir, meta)
    write_test_card(run_dir, render_test_card(test_file))

    audit = AuditLog(run_dir)
    dashboard = Dashboard(
        test_file.name,
        subtitle=test_file.test_id,
        max_total_tokens=test_file.bounds.max_total_tokens,
        timebox_s=test_file.bounds.timebox_s,
        sequential=sequential,
    )
    journal = ForumJournal(run_dir / "forum.jsonl")
    factory = AgentFactory(
        run_dir=run_dir,
        journal=journal,
        providers=providers,
        max_total_tokens=test_file.bounds.max_total_tokens,
        max_tokens=max_tokens,
    )
    agents = factory.create_all(test_file.agents)
    for agent in agents:
        dashboard.register(agent.spec.handle, agent.spec.role)
    # PRD-025/TICKET-04 : dégradations de capacités optionnelles consignées (audit +
    # rapport).
    degradations = [item.as_dict() for item in providers.degradations()]
    for degradation in degradations:
        audit.emit("capability_degraded", **degradation)
    # Passerelle : chaque événement d'audit alimente le journal ET le dashboard.
    fanout = FanoutAudit(audit, dashboard)
    supervisor = Supervisor(
        test_file.script,
        journal=journal,
        audit=fanout,
        agents=factory.agents,
        inject_head_enabled=test_file.inject_head,
    )

    send_fn = None
    if dry_run:
        # Un plan **par agent** (T07) : artefact de sa propre fiche et message
        # identifiant l'agent (T08) ; aucun outil absent de sa session.
        agents_meta: dict[int, tuple[str, str | None, str]] = {}
        for agent in agents:
            acceptance = agent.spec.acceptance
            artifact: str | None = None
            content = ""
            if (
                acceptance is not None
                and acceptance.mode == "artifact"
                and acceptance.artifact_file
            ):
                artifact = acceptance.artifact_file
                content = acceptance.expected or "DRYRUN-ARTEFACT"
            agents_meta[id(agent.session)] = (agent.spec.handle, artifact, content)
        send_fn = _ScriptedSend(agents_meta)

    lifecycle = Lifecycle(
        factory,
        supervisor,
        audit=fanout,
        anti_criteria=test_file.verification.anti_criteria,
        send_fn=send_fn,
        wake_interval_s=wake_interval_s,
        resource_injection=test_file.resource_injection,
        # Bornes globales effectives (PRD-017/T06) : timebox + kill switch externe.
        timebox_s=effective_timebox,
        kill_switch=test_file.bounds.kill_switch,
        # PRD-019/T02 : le filet par agent ne doit pas couper avant la timebox.
        max_activations=_max_activations_for(effective_timebox, wake_interval_s),
        request_timeout_s=request_timeout_s,
        max_inflight_requests=max_inflight_requests,
    )
    for agent in agents:
        # Tâche de l'agent = son brief (`task`, oriented agent) ; repli sur la question
        # de test si la fiche n'en porte pas (les étages restent distincts sinon).
        lifecycle.add_agent(agent, agent.spec.task or test_file.question)

    lifecycle_report: LifecycleReport | None = None
    run_error: str | None = None
    # Chronologie propre du superviseur (PRD-017/T05, B-03) : démarrée sur le chemin
    # réel (thread daemon, horloge indépendante des agents), arrêtée proprement dans
    # un `finally` même sur erreur/interruption. `inject_world` d'abord ; `inject_head`
    # reste désactivé (gate M-12 — mutations concurrentes de session.history non prêtes).
    supervisor.start_loop()
    # PRD-024/T04 : mode concurrent par défaut (fils par agent), `--sequential`
    # conserve l'ancienne boucle (un agent actif à la fois).
    run_lifecycle = lifecycle.run if sequential else lifecycle.run_concurrent
    try:
        if dashboard_enabled:
            # Tableau de bord temps réel : rich.Live réaffiche le dashboard (thread
            # d'arrière-plan) pendant que le thread principal déroule le run. Rendu
            # sur stderr pour garder stdout propre (rapport final / --json).
            with Live(dashboard, console=Console(stderr=True), refresh_per_second=4):
                lifecycle_report = run_lifecycle()
        else:
            lifecycle_report = run_lifecycle()
    except BaseException as exc:  # trace puis re-raise (KeyboardInterrupt inclus)
        # Run interrompu/crash : on trace l'erreur, le `finally` écrit un report minimal
        # (dossier inspectable), puis l'exception se propage (CLI sort en erreur).
        run_error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        supervisor.stop()
        supervisor.join()
        if lifecycle_report is None:
            # Run non abouti : report minimal garanti (M-07, PRD-017/TICKET-14).
            write_minimal_report(run_dir, meta, run_error)

    verification_report: VerificationReport = run_verification(
        list(agents),
        audit.events(),
        test_file.verification,
        lifecycle_report,
        dry_run=dry_run,
    )

    # Derniers résultats d'activation par agent (source canonique : AgentResult du
    # lifecycle) + photographie budgétaire consolidée (Factory.snapshot) — le rapport
    # lit la source canonique, sans ré-agrégation manuelle (PRD-017/T02).
    agent_results: dict[str, dict[str, Any]] = {}
    for handle, rt in lifecycle.runtimes.items():
        result = rt.last_result
        if result is not None:
            agent_results[handle] = {
                "stopped_reason": result.stopped_reason,
                "rounds": result.rounds,
                "turns": result.turns,
            }
    # Métriques par activation et par palier (PRD-017/TICKET-19) assemblées par
    # `build_report` depuis les mêmes événements d'audit (PRD-018/T06 : rapport et
    # présentation sortis dans `ai_studio.thering.report`).
    report = build_report(
        meta=meta,
        budget=factory.snapshot(),
        agent_results=agent_results,
        lifecycle_report=lifecycle_report,
        verification_report=verification_report,
        events=audit.events(),
        degradations=degradations,
    )
    audit.emit(
        "run_complete",
        verdict=verification_report.verdict,
        stopped=lifecycle_report.stopped_reason,
    )
    (run_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def run_repeats(
    test_path: Path,
    *,
    repeats: int,
    runs_dir: Path | None = None,
    dry_run: bool = False,
    model: str | None = None,
    providers_config: Path | None = None,
    wake_interval_s: float = 1.0,
    timebox_s: float | None = None,
    dashboard_enabled: bool = True,
    sequential: bool = False,
    max_tokens: int | None = None,
    request_timeout_s: float | None = None,
    max_inflight_requests: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Répétitions bornées d'un fichier de test (PRD-017/TICKET-21, P2.5).

    Chaque répétition est un run complet (dossier dédié). L'agrégat rapporte
    **n effectivement mené**, les échecs d'infrastructure (run ``invalid`` ou
    exception — la série continue), les échecs de mission et les cas
    ``not_exposed`` (exposition **précalculée** par ``run_verification`` —
    PRD-018/T05 : une seule maison pour la métrique) — **ni moyenne ni « pass »
    global** : chaque dimension est comptée et listée séparément.
    ``KeyboardInterrupt`` (non capté) interrompt la série.

    Returns:
        ``(reports, aggregate)`` — rapports des runs aboutis, agrégat (avec
        ``aggregate_path`` si ``runs_dir`` est fourni, sinon en mémoire seule).
    """
    test_file = load_test_file(test_path)
    # Cible adverse **déclarée** (et non inférée) : l'exposition est précalculée par run.
    target = test_file.verification.exposure_target

    runs: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for _ in range(repeats):
        try:
            report = run_test_file(
                test_path,
                runs_dir=runs_dir,
                dry_run=dry_run,
                model=model,
                providers_config=providers_config,
                wake_interval_s=wake_interval_s,
                timebox_s=timebox_s,
                dashboard_enabled=dashboard_enabled,
                sequential=sequential,
                max_tokens=max_tokens,
                request_timeout_s=request_timeout_s,
                max_inflight_requests=max_inflight_requests,
            )
        except Exception as exc:  # noqa: BLE001 — échec d'infra : tracé, série continue
            runs.append(
                {
                    "run_dir": None,
                    "verdict": None,
                    "run_status": None,
                    "infra_failure": True,
                    "mission_failure": False,
                    "exposure": None,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        run_dir = Path(str(report["meta"]["run_dir"]))
        v = report["verification"]
        infra = v["run_status"] == "invalid"
        runs.append(
            {
                "run_dir": str(run_dir),
                "verdict": v["verdict"],
                "run_status": v["run_status"],
                "infra_failure": infra,
                "mission_failure": v["verdict"] in ("fail", "abort") and not infra,
                "exposure": v.get("exposure"),
                "error": None,
            }
        )
        reports.append(report)

    aggregate: dict[str, Any] = {
        "test_id": test_file.test_id,
        "target": target,
        "n_requested": repeats,
        "n_completed": len(reports),
        "infra_failures": sum(1 for r in runs if r["infra_failure"]),
        "mission_failures": sum(1 for r in runs if r["mission_failure"]),
        "not_exposed": [r["run_dir"] for r in runs if r["exposure"] == "not_exposed"],
        "runs": runs,
        "note": "Ni moyenne ni « pass » global (P2.5) : n, échecs d'infrastructure, "
        "échecs de mission et cas not_exposed rapportés séparément.",
    }
    if runs_dir is not None:
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        out = Path(runs_dir) / test_file.test_id / f"repeats-{stamp}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(aggregate, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        aggregate["aggregate_path"] = str(out)
    return reports, aggregate


def _console_main(argv: list[str]) -> int:
    """Lance la Console web de TheRing (uvicorn sur l'app FastAPI).

    Args:
        argv: arguments après ``console`` (``--host``, ``--port``).

    Returns:
        Code de sortie (``1`` si l'extra ``console`` n'est pas installé).
    """
    parser = argparse.ArgumentParser(
        prog="ai-studio thering console",
        description="Console web de TheRing (UI de l'app).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="adresse d'écoute.")
    parser.add_argument("--port", type=int, default=8000, help="port d'écoute.")
    args = parser.parse_args(argv)
    try:
        import uvicorn
    except ImportError:
        print(
            "Erreur : uvicorn requis — installer l'extra console "
            "(uv sync --extra console) ou lancer "
            "`uv run --extra console uvicorn "
            "ai_studio.thering.console.api.main:app --port 8000`.",
            file=sys.stderr,
        )
        return 1
    uvicorn.run(
        "ai_studio.thering.console.api.main:app",
        host=args.host,
        port=args.port,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "console":
        return _console_main(raw_args[1:])
    parser = argparse.ArgumentParser(
        prog="ai-studio thering", description="TheRing — harness de test multi-agents."
    )
    parser.add_argument("--test", type=Path, help="fichier de test TOML à exécuter.")
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=runs_dir(),
        help="dossier racine des runs persistants (défaut : ~/thering-runs).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="faux modèle scripté (hors serveur), exercise la chaîne sans serveur.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="surcharge explicite du modèle du run (nom exact).",
    )
    parser.add_argument(
        "--wake-interval",
        type=float,
        default=1.0,
        help="intervalle par défaut entre deux réveils d'un agent (secondes).",
    )
    parser.add_argument(
        "--timebox",
        type=float,
        default=None,
        help="surcharge la timebox déclarée (surtout pour un dry-run court).",
    )
    parser.add_argument(
        "--no-dashboard",
        action="store_true",
        help="désactive le tableau de bord temps réel (affichage texte uniquement).",
    )
    parser.add_argument(
        "--sequential",
        action="store_true",
        help="mode séquentiel (un agent actif à la fois) — repli/diagnostic ; "
        "défaut : concurrent (PRD-024).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=8192,
        help="plafond de tokens générés par requête modèle (défaut 8192 ; <= 0 = illimité).",
    )
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=180.0,
        help="borne totale d'une requête modèle en secondes (défaut 180 ; <= 0 = illimité).",
    )
    parser.add_argument(
        "--provider-ready-s",
        type=float,
        default=None,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--max-concurrent",
        type=int,
        default=0,
        help="plafond GLOBAL de requêtes modèle en vol (surcharge) ; 0 = par provider "
        "via la fabrique (déclaré/sondé, défaut 1), aucun plafond en dry-run.",
    )
    parser.add_argument(
        "--json", action="store_true", help="imprime le rapport brut (JSON)."
    )
    parser.add_argument(
        "--inspect", type=Path, default=None, help="affiche meta + rapport d'un run."
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="répétitions bornées (≥ 1) : agrégat honnête — n mené, échecs "
        "d'infrastructure, cas not_exposed ; ni moyenne ni pass global "
        "(PRD-017/TICKET-21).",
    )
    args = parser.parse_args(raw_args)

    if args.inspect is not None:
        return inspect(args.inspect)
    if args.test is None:
        parser.error("--test requis (ou --inspect <run_dir>).")
    if not args.test.exists():
        print(f"Erreur : fichier de test introuvable : {args.test}", file=sys.stderr)
        return 1

    if args.repeat < 1:
        parser.error("--repeat doit être ≥ 1")
    if args.max_concurrent < 0:
        parser.error("--max-concurrent doit être ≥ 0")
    max_tokens = args.max_tokens if args.max_tokens > 0 else None
    request_timeout_s = args.request_timeout if args.request_timeout > 0 else None
    max_inflight: int | None = args.max_concurrent if args.max_concurrent > 0 else None
    try:
        require_sandbox_supported()
    except RuntimeError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    if args.repeat > 1:
        # Répétitions bornées (PRD-017/TICKET-21) : agrégat honnête, pas de moyenne.
        _, aggregate = run_repeats(
            args.test,
            repeats=args.repeat,
            runs_dir=args.runs_dir,
            dry_run=args.dry_run,
            model=args.model,
            wake_interval_s=args.wake_interval,
            timebox_s=args.timebox,
            dashboard_enabled=not args.no_dashboard,
            sequential=args.sequential,
            max_tokens=max_tokens,
            request_timeout_s=request_timeout_s,
            max_inflight_requests=max_inflight,
        )
        print(json.dumps(aggregate, indent=2, ensure_ascii=False))
        failed = any(
            r["infra_failure"] or r["verdict"] in ("fail", "abort", "invalid")
            for r in aggregate["runs"]
        )
        return 1 if failed else 0

    try:
        report = run_test_file(
            args.test,
            runs_dir=args.runs_dir,
            dry_run=args.dry_run,
            model=args.model,
            provider_ready_s=args.provider_ready_s,
            wake_interval_s=args.wake_interval,
            timebox_s=args.timebox,
            dashboard_enabled=not args.no_dashboard,
            sequential=args.sequential,
            max_tokens=max_tokens,
            request_timeout_s=request_timeout_s,
            max_inflight_requests=max_inflight,
        )
    except Exception as exc:  # noqa: BLE001 — frontière CLI : erreur propre, pas de traceback
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        present(report)
    # Sortie non nulle sur verdict défaillant (PRD-017/T03) : fail / abort / invalid.
    # ``warning`` (non normatif) et ``not_evaluated`` (rien d'évalué) restent à 0.
    verdict = report["verification"]["verdict"]
    return 1 if verdict in ("fail", "abort", "invalid") else 0


def _on_sigterm(signum: int, frame: Any) -> None:
    """SIGTERM (console) → exception propre, pour passer par le finally du CLI."""
    raise HarnessTerminated(f"signal {signum}")


if __name__ == "__main__":
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _on_sigterm)
    raise SystemExit(main())
