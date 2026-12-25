import { useEffect, useState } from 'react';
import {
  fmtNumber,
  formatDuration,
  inferenceLabel,
  latestEventTs,
  runStatusInfo,
} from '../lib.js';

/**
 * Ligne d'infos commune du run — PRD-006/T01.
 *
 * Affichée sur les onglets Console, Scène, Timeline et Forum :
 * titre du test, badge d'état (en cours / en pause / terminé), badge de mode
 * (live / dry-run), badge de verdict + cause quand terminé, chrono timebox
 * quand le run est actif. L'aspect du bloc reflète l'état du run (tons
 * running / paused / pass / warning / fail / interrupted…).
 *
 * Variante `console` : enrichie du résumé du test — paragraphe objectif
 * complet (sans tooltip superflu) et métriques (agents, inférence,
 * temps/tokens). Variante `compact` (défaut) : ligne compacte pour les autres
 * onglets.
 */
export default function RunInfoBar({
  meta,
  report,
  scenario,
  view,
  events,
  active = false,
  variant = 'compact',
}) {
  const { finished, verdict, stopped, interrupted } = runStatusInfo(report, active);
  const running = Boolean(active) && !finished;
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!running) return undefined;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);

  if (!meta && !scenario) return null;

  const testId = meta?.test_id || scenario?.test_id || '';
  const name = meta?.name || scenario?.name || '';
  const title = name || testId || '—';
  const objective = scenario?.question || '';
  const agents =
    meta?.agents?.length > 0
      ? meta.agents
      : (scenario?.agents || []).map((agent) => agent.handle);
  const bounds = meta?.bounds || scenario?.bounds || {};
  const inferenceEntries = Object.entries(meta?.inference?.agents || {});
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
  const end = finished ? (latestEventTs(events) ?? now) : now;
  const elapsed = Number.isNaN(start) ? null : formatDuration((end - start) / 1000);

  const stateLabel = running ? 'en cours' : finished ? 'terminé' : 'en pause';
  const tone = running
    ? 'running'
    : !finished
      ? 'paused'
      : interrupted
        ? 'interrupted'
        : verdict || 'finished';

  return (
    <section className={`run-info-bar ${variant} ${tone}`} aria-label="Résumé du run">
      <div className="run-info-main">
        <div className="run-info-head">
          <strong className="run-info-title">{title}</strong>
          {name && testId && name !== testId ? (
            <span className="dim run-info-id">{testId}</span>
          ) : null}
        </div>
        <div className="run-info-badges">
          <span className="run-info-state">{stateLabel}</span>
          {dryRun != null ? (
            <span className="chip">{dryRun ? 'dry-run' : 'live'}</span>
          ) : null}
          {finished && verdict ? (
            <span className={`tag ${verdict}`}>{verdict}</span>
          ) : null}
          {finished && stopped ? (
            <span className="dim run-info-cause">cause : {stopped}</span>
          ) : null}
          {running && timebox != null && variant !== 'console' ? (
            <span className="dim run-info-clock">
              temps {elapsed} / {timebox} s
            </span>
          ) : null}
        </div>
      </div>
      {variant === 'console' ? (
        <>
          {objective ? <p className="run-info-objective">{objective}</p> : null}
          <div className="run-info-metrics dim">
            <span>agents : {agents.length > 0 ? agents.join(', ') : '—'}</span>
            {inferenceEntries.length > 0 ? (
              <span className="run-info-inference">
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
        </>
      ) : null}
    </section>
  );
}
