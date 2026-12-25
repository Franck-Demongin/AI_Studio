# Extraction curatée — openworker `selfwake.py` : l'agent programme son propre réveil (suspend/resume)

> **Extraction curatée fidèle** — source :
> https://github.com/andrewyng/openworker/blob/main/coworker/selfwake.py
> (dépôt `andrewyng/openworker`, module `coworker/selfwake.py`). Déposée le
> 2026-12-16 dans le cadre de ETUDE-003. Le module est court ; l'extraction
> conserve sa docstring, sa structure et la sémantique des tools.

## Thèse (docstring du module, verbatim)

« Self-wake — tools that let a long-running agent suspend and be re-invoked on
a trigger. Converts an always-on agent into suspend/resume (event-driven,
**~zero idle cost**): the session sleeps and the runtime re-invokes it when a
wake is due. Two triggers here: a **timer** (`sleep_for` / `sleep_until`) and
**on-completion** (`wake_on` a backgrounded job). This module owns the wake
records + the due/complete logic; the scheduler tick consumes `due()` /
`complete_job()` and resumes the session (shares the automation scheduler). »

Trois kinds de wake : `KIND_TIMER = "timer"`, `KIND_COMPLETION = "completion"`,
`KIND_EVENT = "event"` (wake quand un connecteur/webhook nommé se déclenche —
« Phase 3 »). États : `pending` → `due` → `fired`.

## Structure

```python
@dataclass
class Wake:
    id: str
    session_id: str
    kind: str
    state: str = STATE_PENDING
    fire_at: Optional[str] = None   # ISO, for timer wakes
    job_id: Optional[str] = None    # for completion wakes
    event_key: Optional[str] = None # for on-event wakes
    note: str = ""
    created_at: str = ...
```

`WakeStore` : persistance JSON optionnelle (`{"wakes": [...]}`), verrou
threading, méthodes :
- `add_timer(session_id, fire_at, note)`, `add_completion(session_id, job_id)`,
  `add_event(session_id, event_key)` — enregistrent un wake `pending` ;
- `due(now)` — « Timer wakes whose fire time has passed, plus completion/event
  wakes marked due. » ;
- `complete_job(job_id)` / `fire_event(event_key)` — marquent les wakes
  correspondants `due` (le job est sorti / l'événement a tiré) et les renvoient ;
- `mark_fired(wake_id)`, `pending(session_id)`.

## Les tools que l'agent appelle pour programmer sa propre reprise

```python
def sleep_for(seconds: int, note: str = "") -> dict:
    """Suspend and wake this session after `seconds`. Use for polling/waiting
    without burning context while idle."""

def sleep_until(when_iso: str, note: str = "") -> dict:
    """Suspend and wake this session at an ISO-8601 timestamp."""

def wake_on(job_id: str, note: str = "") -> dict:
    """Suspend and wake this session when a backgrounded job (`job_id`)
    completes."""

def wake_on_event(event_key: str, note: str = "") -> dict:
    """Suspend and wake this session when a named event (`event_key`) fires —
    e.g. a connector/webhook signal an Ops agent watches for."""
```

`selfwake_tools(store, session_id)` renvoie ces quatre tools ; le scheduler
partagé consomme `due()` / `complete_job()` à chaque tick et **reprend la
session** (le réveil réinjecte la session endormie, pas un run neuf).

## Lecture pour ETUDE-003

- Inverse le modèle « timer externe » : **c'est l'agent qui décide quand il
  veut être réveillé** (`sleep_for` est appelé par le modèle dans sa boucle),
  le runtime ne fait qu'honorer l'échéance. Le coût d'idle est ~nul (« without
  burning context while idle »).
- Les trois kinds couvrent le spectre discuté dans ETUDE-003 : tempo
  (timer), dépendance de travail (completion), signal externe (event).
- Simplicités assumées du module : wake records en JSON (pas de DB), pas de
  cap de budget par wake (cf. Aleph : `token_budget`, `max_iterations`),
  un seul processus (threading).