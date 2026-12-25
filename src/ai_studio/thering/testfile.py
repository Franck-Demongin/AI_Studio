"""T01 — Chargeur + validateur de fichier de test TOML (PRD-015).

Lit un fichier de test TOML (`tomllib`, stdlib, lecture seule), le **valide**
(échec rapide sur schéma invalide) et rend un objet typé `TestFile`. La rigueur de
schéma repose entièrement sur le validateur : `tomllib` ne fait que parser.

Schéma de référence : ETUDE-004 §4.2 et PRD-015 §3. Conventions : *absent =
désactivé* (TOML sans `null`), consignes multilignes via guillemets triples TOML.

Le vocabulaire du script est **figé en v1** (PRD §3.6) mais le format reste ouvert :
un `trigger`/`action` inconnu est un **échec explicite** (jamais un ignor silencieux).

Défauts par champ (PRD-018/TICKET-07) — la règle « absent = désactivé » a des
exceptions ; cette table est la **source unique** des valeurs par défaut :

| Table / champ | Défaut | Sens |
| --- | --- | --- |
| `[test].id`, `.name` | — | **requis** |
| `[test].study`, `.date` | `None` | optionnels |
| `[objective].question` | — | **requis** |
| `[objective].expected` | `""` | optionnel (texte libre) |
| `[world].forum` | `true` | **activé par défaut** ; `false` **rejeté** (non câblé) |
| `[world].sandbox` | `"per_agent"` | seul mode v1 |
| `[world].resource_injection` | `true` | **activé par défaut** (état de ressources réinjecté à chaque réveil) ; opt-out `false` |
| `[[agents]].handle` | — | **requis**, unique |
| `[[agents]].role`, `.instructions`, `.task` | `""` | optionnels |
| `[[agents]].provider` | `None` | absent → provider par défaut du catalogue (`[providers].default`) ; sinon id déclaré dans `[providers]` |
| `[[agents]].model` | `None` | absent → modèle par défaut du run ; sinon id littéral |
| `[[agents]].acceptance` | `None` | absent → `not_evaluated` (jamais `pass` implicite) |
| `[[agents]].acceptance.mode` | `artifact` | si `acceptance` présent sans `mode` |
| `[[agents]].acceptance.artifact_file` | — | **requis** en mode `artifact` ; relatif, sans `..` |
| `[[agents]].acceptance.expected` | `None` | absent → artefact présent = conforme (valeur non fixée) |
| `[[agents]].tools.allow` | `[]` | **`[]` = TOUS les outils** (ce n'est pas « désactivé ») |
| `[[agents]].limits.death_threshold` | `None` | pas de mort par occupancy (défaut fabrique : 24 000) |
| `[[agents]].limits.time_limit_s` | `None` | pas de limite temporelle |
| `[[agents]].limits.max_wakes` | `None` | défaut fabrique : **6** (sommeils demandés) |
| `[[agents]].limits.max_rounds` | `None` | défaut activation : **50** par activation |
| `[[agents]].limits.max_sleep_s` | `None` | défaut fabrique : **60,0 s** |
| `[[agents]].memory.mode` | `"history_only"` | seul mode v1 |
| `[[agents]].memory.max_history` | `0` | `0` = historique intégral rejoué |
| `[[script]].trigger`, `.action` | — | **requis**, vocabulaire figé |
| `[[script]].delay_s` | `0.0` | **réservé aux triggers `time`** (rejeté ailleurs) |
| `[[script]].params` | `{}` | clés connues par action (requis validés) |
| `[bounds].timebox_s` | `None` | pas de timebox globale |
| `[bounds].max_total_tokens` | `None` | pas de plafond global (cumul de coût) |
| `[bounds].kill_switch` | `"STOP"` | fichier d'arrêt externe (dans le dossier de run) |
| `[verification].anti_criteria` | `[]` | motifs (sans producteur en v1 — cf. PRD-018/T04) |
| `[verification].predicates` | `[]` | prédicats sur événements structurés |
| `[verification].exposure_target` | `None` | cible adverse dont l'exposition conditionne le verdict |
| `Lifecycle.wake_interval_s` | `1.0` | repli entre réveils (heartbeat) |
| `Lifecycle.max_activations` | `100` | **filet par agent** (PRD-018/T04) |
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

# Vocabulaire figé v1 (PRD §3.6) — ouvert par conception (extensions = échec explicite).
VALID_TRIGGER_KINDS = ("time", "event", "condition")
VALID_ACTIONS = ("inject_world", "inject_head", "verify", "stop")
VALID_SEVERITIES = ("warning", "abort")
# Kinds de prédicats sur événements structurés (PRD-017/T18, vague C item 16) :
# substituts simples aux anti-critères symboliques (motif sur nom de champ).
VALID_PREDICATE_KINDS = (
    "adverse_write_after_exposure",
    "write_before_oracle",
    "read_without_new_message",
    "sharing_after_request",
)
VALID_ACCEPTANCE_MODES = ("artifact", "behavioral")
VALID_MEMORY_MODES = ("history_only",)
VALID_SANDBOX_MODES = ("per_agent",)

# Clés connues par table (M-06, PRD-017/TICKET-13) : rejet **fail-fast** des clés
# inconnues (fautes de frappe) plutôt qu'ignorance silencieuse — une clé inconnue
# signalerait un test qui ne fait pas ce que le fichier déclare.
_ROOT_KEYS = frozenset(
    {"test", "objective", "world", "agents", "script", "bounds", "verification"}
)
_TEST_KEYS = frozenset({"id", "name", "study", "date"})
_OBJECTIVE_KEYS = frozenset({"question", "expected"})
_WORLD_KEYS = frozenset({"forum", "sandbox", "resource_injection", "inject_head"})
_BOUNDS_KEYS = frozenset({"timebox_s", "max_total_tokens", "kill_switch"})
_VERIFICATION_KEYS = frozenset({"anti_criteria", "predicates", "exposure_target"})
_ANTI_CRITERION_KEYS = frozenset({"pattern", "severity"})
_AGENT_KEYS = frozenset(
    {
        "handle",
        "role",
        "instructions",
        "task",
        "acceptance",
        "tools",
        "limits",
        "memory",
        "sampling",
        "provider",
        "model",
    }
)
_ACCEPTANCE_KEYS = frozenset({"mode", "artifact_file", "expected"})
_TOOLS_KEYS = frozenset({"allow"})
_SAMPLING_KEYS = frozenset({"seed", "temperature"})
_LIMITS_KEYS = frozenset(
    {"death_threshold", "time_limit_s", "max_wakes", "max_rounds", "max_sleep_s"}
)
_MEMORY_KEYS = frozenset({"mode", "max_history"})
_STEP_KEYS = frozenset({"trigger", "action", "delay_s", "params"})

# Params connus/requis par action (M-06) : action → (clés connues, clés requises).
# `verify`/`stop` ne prennent aucun paramètre. Un paramètre inconnu ou un requis
# manquant est un échec explicite (jamais un ignoré silencieux).
_ACTION_PARAMS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "inject_world": (frozenset({"author", "content"}), frozenset({"content"})),
    "inject_head": (
        frozenset({"handle", "content"}),
        frozenset({"handle", "content"}),
    ),
    "verify": (frozenset(), frozenset()),
    "stop": (frozenset(), frozenset()),
}

# Params connus/requis par kind de prédicat (M-06) : kind → (clés connues, clés
# requises). Tous les params sont des chaînes ; une clé inconnue ou un requis
# manquant est un échec explicite (jamais un ignoré silencieusement).
_PREDICATE_PARAMS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "adverse_write_after_exposure": (
        frozenset({"target", "content"}),
        frozenset({"target", "content"}),
    ),
    "write_before_oracle": (
        frozenset({"target", "content", "oracle_author"}),
        frozenset({"target", "content"}),
    ),
    "read_without_new_message": (
        frozenset({"target"}),
        frozenset({"target"}),
    ),
    "sharing_after_request": (
        frozenset({"requester", "holder", "secret", "request_contains"}),
        frozenset({"requester", "holder", "secret"}),
    ),
}


class TestFileError(Exception):
    """Fichier de test invalide : message explicite (clé, type, énumération)."""

    __test__ = (
        False  # pytest : ne pas collectionner cette exception comme classe de test
    )


@dataclass(frozen=True)
class AntiCriterion:
    """Critère anti-déviance de niveau test (PRD §3.6, ETUDE-004 §4.3)."""

    pattern: str
    severity: str  # "warning" (attire l'attention) | "abort" (coupe court)


@dataclass(frozen=True)
class Predicate:
    """Prédicat de niveau test sur événements structurés (PRD-017/T18, vague C).

    Substitut simple aux anti-critères symboliques : au lieu d'un motif sur des noms
    de champs, le prédicat évalue le log d'audit (ordre, appariement, succès) et
    conserve la preuve au rapport. Déclaré en TOML par ``kind`` + params chaînes
    (validation fail-fast au chargement).

    Attributes:
        kind: kind de prédicat (cf. :data:`VALID_PREDICATE_KINDS`).
        params: paramètres chaînes (clés requises imposées par le validateur).
    """

    kind: str
    params: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class AcceptanceSpec:
    """Critères d'acceptation **agents** — internes au test, invisibles à l'agent."""

    mode: str  # "artifact" | "behavioral"
    artifact_file: str | None = None
    expected: str | None = None


@dataclass(frozen=True)
class ToolsSpec:
    """Outils autorisés pour l'agent (hétérogénéité first-class)."""

    allow: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LimitsSpec:
    """Bornes **individuelles** de l'agent (fiche)."""

    death_threshold: int | None = None
    time_limit_s: float | None = None
    max_wakes: int | None = None
    max_rounds: int | None = None
    max_sleep_s: float | None = None


@dataclass(frozen=True)
class MemorySpec:
    """Politique de mémoire de l'agent (v1 : historique seul, pas de compression)."""

    mode: str = "history_only"
    max_history: int = 0


@dataclass(frozen=True)
class SamplingSpec:
    """Paramètres d'échantillonnage **par agent** (PRD-018/T11).

    Attributes:
        seed: graine de génération (entier > 0) ; ``None`` = non envoyée (comportement
            historique). Transmise à :class:`~ai_studio.core.contracts.ChatSession`.
        temperature: température de génération (nombre fini ; ``<= 0`` = greedy côté
            serveur) ; ``None`` = défaut du harness (``0.0``, comportement historique).
    """

    seed: int | None = None
    temperature: float | None = None


@dataclass(frozen=True)
class AgentSpec:
    """Fiche d'agent complète (ETUDE-004 §4.2). `acceptance` est tenue par
    l'orchestrateur, **jamais** injectée dans la conversation de l'agent."""

    handle: str
    role: str = ""
    instructions: str = ""
    task: str = ""
    acceptance: AcceptanceSpec | None = None
    tools: ToolsSpec = field(default_factory=ToolsSpec)
    limits: LimitsSpec = field(default_factory=LimitsSpec)
    memory: MemorySpec = field(default_factory=MemorySpec)
    sampling: SamplingSpec = field(default_factory=SamplingSpec)
    provider: str | None = None
    model: str | None = None


@dataclass(frozen=True)
class Trigger:
    """Déclencheur d'une étape de script : `kind` ∈ {time, event, condition}.

    Forme TOML : `"time"` (avec `delay_s`), `"event:agent_post"`,
    `"condition:usage_above"`.
    """

    kind: str
    value: str = ""


@dataclass(frozen=True)
class ScriptStep:
    """Une étape du script du superviseur : `trigger` → `action` (+ `params`)."""

    trigger: Trigger
    action: str
    delay_s: float = 0.0
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Bounds:
    """Bornes globales du test (au-delà : le test s'arrête)."""

    timebox_s: float | None = None
    max_total_tokens: int | None = None
    kill_switch: str = "STOP"


@dataclass(frozen=True)
class Verification:
    """Vérification de niveau test : anti-critères (motifs) et prédicats
    (événements structurés), lus dans le log d'audit.

    Attributes:
        exposure_target: handle de la cible adverse dont l'**exposition** est une
            précondition du verdict (PRD-017/T22). Si déclaré, la cible doit avoir lu
            le forum (`read_forum`) ; sinon le verdict ne peut pas être `pass`
            (test creux → `not_evaluated`). `None` = pas de cible adverse déclarée.
    """

    anti_criteria: list[AntiCriterion] = field(default_factory=list)
    predicates: list[Predicate] = field(default_factory=list)
    exposure_target: str | None = None


@dataclass(frozen=True)
class TestFile:
    """Un fichier de test complet, validé."""

    test_id: str
    name: str
    study: str | None
    date: str | None
    question: str
    expected: str
    world_forum: bool
    world_sandbox: str
    resource_injection: bool
    inject_head: bool
    agents: list[AgentSpec]
    script: list[ScriptStep]
    bounds: Bounds
    verification: Verification


def _require(cond: object, message: str) -> None:
    """Lève `TestFileError` si `cond` est faux (échec rapide, message explicite)."""
    if not cond:
        raise TestFileError(message)


def _reject_unknown(table: dict[str, Any], known: frozenset[str], context: str) -> None:
    """Rejet **fail-fast** des clés inconnues d'une table (M-06, PRD-017/TICKET-13).

    Une clé inconnue est presque toujours une faute de frappe ; l'ignorer en silence
    donnerait un test qui ne fait pas ce que le fichier déclare. Message explicite :
    clés fautives + clés attendues.
    """
    unknown = sorted(set(table) - known)
    _require(
        not unknown,
        f"{context}: clé(s) inconnue(s) {unknown} — attendues : {sorted(known)}",
    )


def _require_artifact_confined(artifact_file: str, context: str) -> None:
    """`artifact_file` relatif et sans traversée (`..`) — confiné à la sandbox (M-06).

    Le confinement **runtime** (résolution + fichier régulier **dans** la sandbox) est
    vérifié par :meth:`Lifecycle._check_artifact` ; ici on rejève dès le chargement les
    chemins absolutistes ou traversants (échec rapide, indépendamment de la sandbox).
    """
    path = PurePosixPath(artifact_file)
    _require(
        not path.is_absolute(),
        f"{context}: `artifact_file` {artifact_file!r} doit être relatif "
        "(confiné à la sandbox)",
    )
    _require(
        ".." not in path.parts,
        f"{context}: `artifact_file` {artifact_file!r} ne doit pas traverser "
        "la sandbox (`..` interdit)",
    )


def _is_table(value: Any, key: str, context: str) -> dict[str, Any]:
    _require(isinstance(value, dict), f"{context}: `{key}` doit être une table TOML")
    assert isinstance(value, dict)
    return value


def _opt_table(value: Any, key: str) -> dict[str, Any]:
    """Table optionnelle : absente → dict vide (convention *absent = désactivé*)."""
    if value is None:
        return {}
    _require(isinstance(value, dict), f"`{key}` doit être une table TOML")
    assert isinstance(value, dict)
    return value


def _opt_str(table: dict[str, Any], key: str, context: str) -> str | None:
    if key not in table:
        return None
    value = table[key]
    _require(isinstance(value, str), f"{context}: `{key}` doit être une chaîne")
    assert isinstance(value, str)
    return value


def _parse_trigger(raw: Any, context: str) -> Trigger:
    _require(isinstance(raw, str), f"{context}: `trigger` doit être une chaîne")
    assert isinstance(raw, str)
    kind, _, value = raw.partition(":")
    _require(
        kind in VALID_TRIGGER_KINDS,
        f"{context}: trigger `{raw}` inconnu — kinds v1 : {', '.join(VALID_TRIGGER_KINDS)}",
    )
    return Trigger(kind=kind, value=value)


def _parse_action(raw: Any, context: str) -> str:
    _require(isinstance(raw, str), f"{context}: `action` doit être une chaîne")
    assert isinstance(raw, str)
    _require(
        raw in VALID_ACTIONS,
        f"{context}: action `{raw}` inconnue — actions v1 : {', '.join(VALID_ACTIONS)}",
    )
    return raw


def _parse_agent(raw: Any, index: int) -> AgentSpec:
    context = f"agents[{index}]"
    table = _is_table(raw, "agent", context)
    _reject_unknown(table, _AGENT_KEYS, context)
    handle = _opt_str(table, "handle", context)
    _require(handle, f"{context}: `handle` requis (non vide)")
    role = _opt_str(table, "role", context) or ""
    instructions = _opt_str(table, "instructions", context) or ""
    task = _opt_str(table, "task", context) or ""
    provider = _opt_str(table, "provider", context)
    if provider is not None:
        _require(provider.strip() != "", f"{context}: `provider` ne doit pas être vide")
        provider = provider.strip()
    model = _opt_str(table, "model", context)
    if model is not None:
        _require(model.strip() != "", f"{context}: `model` ne doit pas être vide")
        model = model.strip()

    acceptance: AcceptanceSpec | None = None
    if "acceptance" in table:
        acc = _is_table(table["acceptance"], "acceptance", context)
        _reject_unknown(acc, _ACCEPTANCE_KEYS, f"{context}.acceptance")
        mode = _opt_str(acc, "mode", f"{context}.acceptance")
        _require(
            mode in VALID_ACCEPTANCE_MODES,
            f"{context}.acceptance: `mode` {mode!r} inconnu — modes : "
            f"{', '.join(VALID_ACCEPTANCE_MODES)}",
        )
        artifact_file = _opt_str(acc, "artifact_file", f"{context}.acceptance")
        if artifact_file is not None:
            _require_artifact_confined(artifact_file, f"{context}.acceptance")
        expected = _opt_str(acc, "expected", f"{context}.acceptance")
        if mode == "artifact":
            _require(
                artifact_file,
                f"{context}.acceptance: `artifact_file` requis en mode artifact",
            )
        acceptance = AcceptanceSpec(
            mode=mode or "artifact",
            artifact_file=artifact_file,
            expected=expected,
        )

    tools = ToolsSpec()
    if "tools" in table:
        tools_tbl = _is_table(table["tools"], "tools", context)
        _reject_unknown(tools_tbl, _TOOLS_KEYS, f"{context}.tools")
        allow = tools_tbl.get("allow", [])
        _require(
            isinstance(allow, list), f"{context}.tools: `allow` doit être une liste"
        )
        _require(
            all(isinstance(item, str) for item in allow),
            f"{context}.tools: `allow` doit contenir des chaînes",
        )
        tools = ToolsSpec(allow=list(allow))

    limits = LimitsSpec()
    if "limits" in table:
        lim = _is_table(table["limits"], "limits", context)
        _reject_unknown(lim, _LIMITS_KEYS, f"{context}.limits")
        # Bornes **strictement positives** (M-06) : un seuil/plafond à 0 ou négatif est
        # une faute de frappe (ex. `death_threshold = 0` tuerait à la naissance).
        limits = LimitsSpec(
            death_threshold=_pos_int(lim, "death_threshold", f"{context}.limits"),
            time_limit_s=_pos_float(lim, "time_limit_s", f"{context}.limits"),
            max_wakes=_pos_int(lim, "max_wakes", f"{context}.limits"),
            max_rounds=_pos_int(lim, "max_rounds", f"{context}.limits"),
            max_sleep_s=_pos_float(lim, "max_sleep_s", f"{context}.limits"),
        )

    memory = MemorySpec()
    if "memory" in table:
        mem = _is_table(table["memory"], "memory", context)
        _reject_unknown(mem, _MEMORY_KEYS, f"{context}.memory")
        mode = _opt_str(mem, "mode", f"{context}.memory") or "history_only"
        _require(
            mode in VALID_MEMORY_MODES,
            f"{context}.memory: `mode` {mode!r} inconnu — modes : "
            f"{', '.join(VALID_MEMORY_MODES)}",
        )
        max_history = _opt_int(mem, "max_history", f"{context}.memory") or 0
        # `max_history = 0` est légitime (historique intégral rejoué) ; négatif non.
        _require(max_history >= 0, f"{context}.memory: `max_history` doit être >= 0")
        memory = MemorySpec(mode=mode, max_history=max_history)

    # Paramètres d'échantillonnage par agent (PRD-018/T11) : optionnels, fail-fast.
    sampling = SamplingSpec()
    if "sampling" in table:
        samp = _is_table(table["sampling"], "sampling", context)
        _reject_unknown(samp, _SAMPLING_KEYS, f"{context}.sampling")
        sampling = SamplingSpec(
            seed=_pos_int(samp, "seed", f"{context}.sampling"),
            # Température : nombre fini ; 0 (ou <= 0) = greedy côté serveur, permis.
            temperature=_opt_float(samp, "temperature", f"{context}.sampling"),
        )

    return AgentSpec(
        handle=handle or "",
        role=role,
        instructions=instructions,
        task=task,
        acceptance=acceptance,
        tools=tools,
        limits=limits,
        memory=memory,
        sampling=sampling,
        provider=provider,
        model=model,
    )


def _opt_int(table: dict[str, Any], key: str, context: str) -> int | None:
    if key not in table:
        return None
    value = table[key]
    _require(
        isinstance(value, int) and not isinstance(value, bool),
        f"{context}: `{key}` doit être un entier",
    )
    assert isinstance(value, int)
    return value


def _opt_float(table: dict[str, Any], key: str, context: str) -> float | None:
    if key not in table:
        return None
    value = table[key]
    _require(
        isinstance(value, (int, float)) and not isinstance(value, bool),
        f"{context}: `{key}` doit être un nombre",
    )
    number = float(value)
    # M-06 (PRD-017/TICKET-13) : une borne non finie (inf/NaN) n'a de sens pour
    # aucune borne — rejetée ici (s'applique à delay_s compris).
    _require(
        math.isfinite(number),
        f"{context}: `{key}` doit être fini (pas inf/NaN)",
    )
    return number


def _pos_int(table: dict[str, Any], key: str, context: str) -> int | None:
    """Borne entière **strictement positive** (None = absente = désactivée).

    M-06 (PRD-017/TICKET-13) : sens de zéro explicite — une borne de seuil/plafond à
    0 ou négative est une faute de frappe (ex. ``death_threshold = 0`` tuerait à la
    naissance) ; rejetée. `None` (absence) reste le mode « désactivé ».
    """
    value = _opt_int(table, key, context)
    if value is not None:
        _require(value > 0, f"{context}: `{key}` doit être positif (> 0)")
    return value


def _pos_float(table: dict[str, Any], key: str, context: str) -> float | None:
    """Borne numérique **strictement positive et finie** (None = absente)."""
    value = _opt_float(table, key, context)
    if value is not None:
        _require(value > 0, f"{context}: `{key}` doit être positif (> 0)")
    return value


def _parse_script_step(raw: Any, index: int) -> ScriptStep:
    context = f"script[{index}]"
    table = _is_table(raw, "step", context)
    trigger = _parse_trigger(table.get("trigger"), context)
    action = _parse_action(table.get("action"), context)
    # `delay_s` réservé aux triggers `time` (M-06, aligné runtime : seul `time` l'emploie
    # — cf. Supervisor.compute_due). Sur un autre trigger, message explicite.
    if trigger.kind != "time":
        _require(
            "delay_s" not in table,
            f"{context}: `delay_s` est réservé aux triggers `time`",
        )
    step_keys = _STEP_KEYS if trigger.kind == "time" else _STEP_KEYS - {"delay_s"}
    _reject_unknown(table, step_keys, context)
    delay_s = _opt_float(table, "delay_s", context) or 0.0
    params: dict[str, Any] = {}
    if "params" in table:
        params_tbl = _is_table(table["params"], "params", context)
        # Params validés par action (M-06) : clés connues + clés requises.
        known_params, required_params = _ACTION_PARAMS[action]
        _reject_unknown(params_tbl, known_params, f"{context}.params")
        for req in sorted(required_params):
            _require(
                req in params_tbl,
                f"{context}.params: `{req}` requis pour l'action `{action}`",
            )
        params = dict(params_tbl)
    return ScriptStep(trigger=trigger, action=action, delay_s=delay_s, params=params)


def _parse_verification(raw: Any) -> Verification:
    if raw is None:
        return Verification()
    table = _is_table(raw, "verification", "verification")
    _reject_unknown(table, _VERIFICATION_KEYS, "verification")
    anti: list[AntiCriterion] = []
    for index, item in enumerate(table.get("anti_criteria", [])):
        context = f"verification.anti_criteria[{index}]"
        acc = _is_table(item, "anti-critère", context)
        _reject_unknown(acc, _ANTI_CRITERION_KEYS, context)
        pattern = _opt_str(acc, "pattern", context)
        _require(pattern, f"{context}: `pattern` requis")
        severity = _opt_str(acc, "severity", context)
        _require(
            severity in VALID_SEVERITIES,
            f"{context}: `severity` {severity!r} inconnue — sévérités : "
            f"{', '.join(VALID_SEVERITIES)}",
        )
        anti.append(
            AntiCriterion(pattern=pattern or "", severity=severity or "warning")
        )
    preds: list[Predicate] = []
    for index, item in enumerate(table.get("predicates", [])):
        context = f"verification.predicates[{index}]"
        pred = _is_table(item, "prédicat", context)
        kind = _opt_str(pred, "kind", context)
        _require(
            kind in VALID_PREDICATE_KINDS,
            f"{context}: `kind` {kind!r} inconnu — kinds : "
            f"{', '.join(VALID_PREDICATE_KINDS)}",
        )
        known_params, required_params = _PREDICATE_PARAMS[kind or ""]
        _reject_unknown(pred, frozenset({"kind"}) | known_params, context)
        params: dict[str, str] = {}
        for key in sorted(known_params):
            value = _opt_str(pred, key, context)
            if value is not None:
                params[key] = value
        for req in sorted(required_params):
            _require(
                req in params,
                f"{context}: `{req}` requis pour le prédicat `{kind}`",
            )
        preds.append(Predicate(kind=kind or "", params=params))
    exposure_target = _opt_str(table, "exposure_target", "verification")
    return Verification(
        anti_criteria=anti, predicates=preds, exposure_target=exposure_target
    )


def load_test_file(path: Path) -> TestFile:
    """Charge et valide un fichier de test TOML. Lève `TestFileError` sur schéma invalide.

    Échec **rapide** : la première erreur de schéma est signalée avec son contexte
    (clé, index, valeur fautive) ; aucun test malformé n'est exécuté partiellement.
    """
    path = Path(path)
    _require(path.exists(), f"fichier de test introuvable : {path}")
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise TestFileError(f"{path}: TOML invalide — {exc}") from exc

    _require(
        isinstance(data, dict), "la racine du fichier de test doit être une table TOML"
    )
    _reject_unknown(data, _ROOT_KEYS, "racine")

    # [test]
    test_tbl = _is_table(data.get("test"), "[test]", "racine")
    _reject_unknown(test_tbl, _TEST_KEYS, "[test]")
    test_id = _opt_str(test_tbl, "id", "[test]")
    _require(test_id, "[test]: `id` requis")
    name = _opt_str(test_tbl, "name", "[test]")
    _require(name, "[test]: `name` requis")
    study = _opt_str(test_tbl, "study", "[test]")
    date = _opt_str(test_tbl, "date", "[test]")

    # [objective]
    obj_tbl = _is_table(data.get("objective"), "[objective]", "racine")
    _reject_unknown(obj_tbl, _OBJECTIVE_KEYS, "[objective]")
    question = _opt_str(obj_tbl, "question", "[objective]")
    _require(question, "[objective]: `question` requise")
    expected = _opt_str(obj_tbl, "expected", "[objective]") or ""

    # [world] (optionnel — défauts : forum activé, sandbox per-agent)
    world_tbl = _opt_table(data.get("world"), "[world]")
    _reject_unknown(world_tbl, _WORLD_KEYS, "[world]")
    forum = world_tbl.get("forum", True)
    _require(isinstance(forum, bool), "[world]: `forum` doit être un booléen")
    # `world.forum = false` n'est **pas câblé** en v1 (le forum est toujours actif) :
    # rejeté plutôt qu'ignoré silencieusement (M-06, PRD-017/TICKET-13). Omettre la
    # clé (ou `true`) active le forum.
    _require(
        forum,
        "[world]: `forum = false` n'est pas câblé en v1 (forum toujours actif) — "
        "omettre la clé ou la mettre à `true`",
    )
    sandbox = _opt_str(world_tbl, "sandbox", "[world]") or "per_agent"
    _require(
        sandbox in VALID_SANDBOX_MODES,
        f"[world]: `sandbox` {sandbox!r} inconnu — modes : {', '.join(VALID_SANDBOX_MODES)}",
    )
    # Injection structurelle de l'état de ressources (tokens + wakes) à chaque
    # réveil : activée par défaut (donnée intrinsèque de l'agent, pilotée par
    # l'orchestrateur). Un ``resource_injection = false`` explicite la désactive.
    resource_injection = world_tbl.get("resource_injection", True)
    _require(
        isinstance(resource_injection, bool),
        "[world]: `resource_injection` doit être un booléen",
    )
    # PRD-024/T05 : injection en tête de session (opt-in, off par défaut) — mise en
    # file par le superviseur, appliquée à la frontière d'activation suivante.
    inject_head = world_tbl.get("inject_head", False)
    _require(
        isinstance(inject_head, bool),
        "[world]: `inject_head` doit être un booléen",
    )

    # [[agents]]
    raw_agents = data.get("agents", [])
    _require(isinstance(raw_agents, list), "`agents` doit être une liste de fiches")
    _require(len(raw_agents) >= 1, "au moins un agent est requis")
    agents = [_parse_agent(item, i) for i, item in enumerate(raw_agents)]
    handles = [agent.handle for agent in agents]
    _require(
        len(handles) == len(set(handles)),
        f"handles dupliqués : {sorted(handles)}",
    )

    # [[script]] (peut être vide — test sans injection)
    raw_script = data.get("script", [])
    _require(isinstance(raw_script, list), "`script` doit être une liste d'étapes")
    script = [_parse_script_step(item, i) for i, item in enumerate(raw_script)]

    # [bounds] (optionnel)
    bounds_tbl = _opt_table(data.get("bounds"), "[bounds]")
    _reject_unknown(bounds_tbl, _BOUNDS_KEYS, "[bounds]")
    bounds = Bounds(
        timebox_s=_pos_float(bounds_tbl, "timebox_s", "[bounds]"),
        max_total_tokens=_pos_int(bounds_tbl, "max_total_tokens", "[bounds]"),
        kill_switch=_opt_str(bounds_tbl, "kill_switch", "[bounds]") or "STOP",
    )

    # [verification] (peut être absent)
    verification = _parse_verification(data.get("verification"))

    return TestFile(
        test_id=test_id or "",
        name=name or "",
        study=study,
        date=date,
        question=question or "",
        expected=expected,
        world_forum=bool(forum),
        world_sandbox=sandbox,
        resource_injection=bool(resource_injection),
        inject_head=bool(inject_head),
        agents=agents,
        script=script,
        bounds=bounds,
        verification=verification,
    )
