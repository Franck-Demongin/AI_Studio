export const stateLabel = {
  active: 'actif',
  waiting_timer: 'réveil programmé',
  waiting_fallback: 'en attente',
  dead: 'mort',
  error: 'erreur',
  attente: 'en attente',
};

export function missionLabel(agent) {
  if (!agent || !agent.artifact_seen) return '—';
  return agent.mission_satisfied ? 'satisfaite' : 'non satisfaite';
}

/** Libellés compacts des badges de la scène (le détail vit dans le tooltip). */
export const shortStateLabel = {
  active: 'actif',
  waiting_timer: 'réveil',
  waiting_fallback: 'attente',
  attente: 'attente',
  dead: 'mort',
  error: 'erreur',
};

export function shortMissionLabel(agent) {
  if (!agent || !agent.artifact_seen) return '—';
  return agent.mission_satisfied ? 'ok' : 'non ok';
}

export function isWaitingForWake(agent) {
  const waiting =
    agent?.state === 'waiting_timer' || agent?.state === 'waiting_fallback';
  return waiting && Number.isFinite(Date.parse(agent?.next_wake_at || ''));
}

/**
 * Secondes restantes avant l'échéance du prochain réveil (compte à rebours **live**).
 * Renvoie `null` hors run actif ou hors attente : en replay/fini la durée planifiée
 * reste figée dans `next_wake_in_s` (pas de faux décompte).
 */
export function wakeRemainingSeconds(agent, now, live) {
  if (!live || !isWaitingForWake(agent)) return null;
  const deadline = Date.parse(agent.next_wake_at);
  return Math.max(0, Math.ceil((deadline - now) / 1000));
}

export function sceneStateLabel(agent) {
  return shortStateLabel[agent?.state] || agent?.state || '—';
}

export function stateTitle(agent, remaining = null) {
  const label = stateLabel[agent?.state] || agent?.state || 'état inconnu';
  if (agent?.state === 'dead') {
    return `État : mort${agent.death_cause ? ` — cause : ${agent.death_cause}` : ''}`;
  }
  if (agent?.state === 'error') {
    return `État : erreur${agent.stopped_reason ? ` — ${agent.stopped_reason}` : ''}`;
  }
  if (agent?.state === 'waiting_timer' || agent?.state === 'waiting_fallback') {
    const reason = agent.stopped_reason ? ` — arrêt ${agent.stopped_reason}` : '';
    let delay = '';
    if (remaining != null) {
      delay =
        remaining > 0
          ? ` — prochain réveil prévu dans ${remaining} s`
          : ' — réveil imminent';
    } else if (typeof agent.next_wake_in_s === 'number') {
      delay = ` — prochain réveil dans ${agent.next_wake_in_s} s`;
    }
    return `État : ${label}${reason}${delay}`;
  }
  if (agent?.state === 'active') return 'État : actif — activation en cours';
  return `État : ${label}`;
}

export function missionTitle(agent) {
  if (!agent || !agent.artifact_seen) {
    return 'Mission : aucun artefact observé';
  }
  return agent.mission_satisfied
    ? 'Mission satisfaite — artefact conforme observé'
    : 'Mission non satisfaite — artefact présent mais non conforme';
}

export function short(text, limit = 120) {
  const flat = String(text ?? '').replace(/\s+/g, ' ').trim();
  return flat.length <= limit ? flat : `${flat.slice(0, limit - 1)}…`;
}

export function fmtNumber(value) {
  return Number(value || 0).toLocaleString('fr-FR');
}


export const shortName = (name) =>
  (String(name || '').split(/[—–]/)[0] || '').trim();

export function runDate(run) {
  if (run?.started_at) {
    const date = new Date(run.started_at);
    if (!Number.isNaN(date.getTime())) {
      const pad = (value) => String(value).padStart(2, '0');
      return `${pad(date.getDate())}/${pad(date.getMonth() + 1)} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
    }
  }
  const match = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(String(run?.run || ''));
  if (match) {
    return `${match[3]}/${match[2]} ${match[4]}:${match[5]}`;
  }
  return run?.run || '—';
}

/** Libellé d'un couple d'inférence archivé (provider/modèle + thinking). */
export function inferenceLabel(info) {
  if (!info) return 'Défaut';
  const provider = info.provider || '';
  const model = info.model || '';
  const thinking =
    info.thinking != null && info.thinking !== ''
      ? ` · thinking ${info.thinking}`
      : '';
  if (!provider && !model) return `Défaut${thinking}`;
  const providerLabel = provider || 'Défaut';
  const modelLabel = model ? `/${model}` : '';
  const requested =
    info.requested_model && info.requested_model !== info.model
      ? ` (demandé ${info.requested_model})`
      : '';
  return `${providerLabel}${modelLabel}${requested}${thinking}`;
}

/** Infobulle de la colonne Agents : ``handle: provider/modèle`` ou ``Défaut``. */
export function runAgentsDetail(run, scenario = null) {
  const agents = run?.inference?.agents || {};
  const handles = [
    ...new Set([
      ...Object.keys(agents),
      ...(Array.isArray(run?.agents) ? run.agents : []),
    ]),
  ];
  const specs = scenario?.agent_specs || {};
  const hashMatches =
    scenario?.test_file_sha256 &&
    run?.test_file_sha256 &&
    scenario.test_file_sha256 === run.test_file_sha256;
  return handles
    .map((handle) => {
      const info = agents[handle] || {};
      const spec = hashMatches ? specs[handle] : null;
      if (spec && !spec.provider && !spec.model) return `${handle}: Défaut`;
      const provider = info?.provider || spec?.provider || '';
      const model = info?.model || spec?.model || '';
      if (!provider && !model) return `${handle}: Défaut`;
      return `${handle}: ${provider || 'Défaut'}/${model || 'Défaut'}`;
    })
    .join('\n');
}

/** Résumé provider/modèle d'un run (principal + détail par agent pour infobulle). */
export function runInferenceSummary(run) {
  const agents = run?.inference?.agents || {};
  const handles = [
    ...new Set([
      ...Object.keys(agents),
      ...(Array.isArray(run?.agents) ? run.agents : []),
    ]),
  ];
  const entries = handles.map((handle) => {
    const info = agents[handle] || {};
    return {
      handle,
      provider: info?.provider || '',
      model: info?.model || '',
      requested_model: info?.requested_model || '',
      thinking: info?.thinking ?? null,
    };
  });
  const pairs = [
    ...new Set(
      entries
        .map((entry) => `${entry.provider}/${entry.model}`)
        .filter((pair) => pair !== '/'),
    ),
  ];
  const principal =
    run?.provider && run?.model
      ? `${run.provider}/${run.model}`
      : run?.model || run?.provider || '—';
  const additional = Math.max(
    0,
    pairs.length - (pairs.includes(principal) ? 1 : 0),
  );
  const detail = entries
    .map((entry) => `${entry.handle}: ${inferenceLabel(entry)}`)
    .join('\n');
  return { principal, additional, detail, entries };
}

export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return '—';
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total} s`;
  return `${Math.floor(total / 60)} min ${String(total % 60).padStart(2, '0')} s`;
}

/**
 * Chrono de lancement (démarrage run/serveur) : **toujours une décimale**.
 * Sans cela, une valeur entière (`6.0`) s'affiche « 6 » puis « 6.1 » au tick
 * suivant : le badge gagne et perd un caractère et scintille (retour IRL ;
 * cf. TICKET-38 pour le même phénomène sur le compte à rebours de la scène).
 */
export function formatLaunchElapsed(seconds) {
  const value = Number(seconds);
  return (Number.isFinite(value) ? Math.max(0, value) : 0).toFixed(1);
}

export function latestEventTs(events) {
  for (let index = (events || []).length - 1; index >= 0; index -= 1) {
    const ts = events[index]?.ts;
    const parsed = Date.parse(ts || '');
    if (!Number.isNaN(parsed)) return parsed;
  }
  return null;
}

const INTERRUPTED_REASONS = new Set(['kill_switch', 'abort', 'supervisor_stop']);

export function runStatusInfo(report, active) {
  const finished = Boolean(report && (report.verification || report.lifecycle));
  const verdict = report?.verification?.verdict || null;
  const stopped = report?.lifecycle?.stopped_reason || null;
  const interrupted =
    Boolean(report?.interrupted) || INTERRUPTED_REASONS.has(String(stopped));
  const variant = !finished
    ? 'running'
    : interrupted
      ? 'interrupted'
      : verdict || 'finished';
  const title = finished
    ? interrupted
      ? 'TEST INTERROMPU'
      : 'TEST TERMINÉ'
    : active
      ? 'TEST EN COURS…'
      : 'TEST SANS RAPPORT';
  return { finished, verdict, stopped, interrupted, variant, title };
}
