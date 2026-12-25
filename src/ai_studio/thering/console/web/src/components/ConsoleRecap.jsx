import { useEffect, useState } from 'react';
import Tooltip from './Tooltip.jsx';
import { inferenceLabel, fmtNumber, formatDuration, latestEventTs, short } from '../lib.js';

export { formatDuration } from '../lib.js';

/**
 * Bandeau récapitulatif compact du run affiché (onglet Console) : identité du test,
 * objectif résumé, mode, agents, bornes et état (en cours / terminé + verdict).
 */
export default function ConsoleRecap({
  meta,
  report,
  scenario,
  view,
  events,
  active,
}) {
  const finished = Boolean(report && (report.verification || report.lifecycle));
  const running = Boolean(active) && !finished;
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!running) return undefined;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);

  if (!meta && !scenario) return null;

  const testId = meta?.test_id || scenario?.test_id || '—';
  const name = meta?.name || scenario?.name || '';
  const objective = scenario?.question || '';
  const agents =
    meta?.agents?.length > 0
      ? meta.agents
      : (scenario?.agents || []).map((agent) => agent.handle);
  const bounds = meta?.bounds || scenario?.bounds || {};
  const inferenceEntries = Object.entries(meta?.inference?.agents || {});
  const verdict = report?.verification?.verdict;
  const stopped = report?.lifecycle?.stopped_reason;
  const dryRun = meta?.dry_run ?? scenario?.dry_run;
  const used =
    report?.budget?.total_tokens ??
    Object.values(view?.agents || {}).reduce(
      (sum, agent) => sum + (agent.tokens || 0),
      0,
    );
  const maxTokens = bounds.max_total_tokens ?? view?.max_total_tokens;
  const timebox = bounds.timebox_s ?? view?.timebox_s;
  const start = Date.parse(meta?.started_at || '');
  const end = finished ? latestEventTs(events) ?? now : now;
  const elapsed = Number.isNaN(start)
    ? null
    : formatDuration((end - start) / 1000);
  const status = running ? 'en cours' : finished ? 'terminé' : '—';

  return (
    <section className="console-recap" aria-label="Récapitulatif du run">
      <div className="recap-main">
        <strong>{testId}</strong>
        <Tooltip content={name}>
          <span className="recap-name">{short(name, 90)}</span>
        </Tooltip>
        {dryRun != null ? (
          <span className="chip">{dryRun ? 'dry-run' : 'live'}</span>
        ) : null}
        <span className={`recap-status ${running ? 'on' : ''}`}>
          {status}
          {stopped ? ` · ${stopped}` : ''}
        </span>
        {verdict ? <span className={`tag ${verdict}`}>{verdict}</span> : null}
      </div>
      <div className="recap-sub dim">
        {objective ? (
          <Tooltip content={objective}>
            <span className="recap-objective">
              objectif : {short(objective, 120)}
            </span>
          </Tooltip>
        ) : null}
        <span>agents : {agents.length > 0 ? agents.join(', ') : '—'}</span>
        {inferenceEntries.length > 0 ? (
          <span className="recap-inference">
            infér. :{' '}
            {inferenceEntries
              .map(([handle, inf]) => `${handle}: ${inferenceLabel(inf)}`)
              .join(' · ')}
          </span>
        ) : null}
        {timebox != null ? (
          <span>
            {elapsed ? `temps ${elapsed} / ${timebox} s` : `timebox ${timebox} s`}
          </span>
        ) : null}
        {maxTokens != null ? (
          <span>
            tokens {fmtNumber(used)} / {fmtNumber(maxTokens)}
          </span>
        ) : null}
      </div>
    </section>
  );
}
