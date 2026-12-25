import { useEffect, useState } from 'react';
import { runStateIcon } from '../icons.js';
import {
  fmtNumber,
  formatDuration,
  inferenceLabel,
  latestEventTs,
  runStatusInfo,
  short,
} from '../lib.js';
import Tooltip from './Tooltip.jsx';

function predicateTag(status) {
  if (status === 'violated') return 'fail';
  if (status === 'held') return 'pass';
  return 'not_evaluated';
}

function elapsedFor(meta, events, finished, now) {
  const start = Date.parse(meta?.started_at || '');
  if (Number.isNaN(start)) return null;
  const end = finished ? (latestEventTs(events) ?? now) : now;
  return formatDuration((end - start) / 1000);
}

/**
 * Carte de conclusion du run (onglet Console, sous les agents) : grise « en cours »
 * tant que le run tourne, puis colorée « TERMINÉ » / « INTERROMPU » avec verdict,
 * cause d'arrêt, durée, tokens, exposition, résultats par agent et prédicats.
 */
export default function RunSummaryCard({ meta, report, events, active }) {
  const { finished, verdict, stopped, variant, title } = runStatusInfo(report, active);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (finished || !active) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [finished, active]);

  if (!meta && !report) return null;

  const Icon = runStateIcon(variant);
  const name = meta?.name || meta?.test_id || '—';
  const bounds = meta?.bounds || {};
  const timebox = bounds.timebox_s;
  const elapsed = elapsedFor(meta, events, finished, now);
  const used = report?.budget?.total_tokens ?? 0;
  const maxTokens = bounds.max_total_tokens;
  const verification = report?.verification || {};
  const outcomes = verification.agent_outcomes || [];
  const predicates = verification.predicates || [];
  const observations = verification.observations || [];
  const exposure = verification.exposure;
  const exposureAttack = verification.exposure_attack;
  const degradations = report?.degradations || [];
  const inferenceAgents = meta?.inference?.agents || {};

  return (
    <section
      className={`run-summary ${variant}`}
      aria-label="Résumé de fin de test"
      data-state={variant}
    >
      <div className="summary-head">
        <span className="summary-state">
          <Icon size={18} aria-hidden="true" />
          {title}
        </span>
        {verdict ? (
          <span className={`tag summary-verdict ${verdict}`}>{verdict}</span>
        ) : null}
        {stopped ? <span className="summary-cause dim">cause : {stopped}</span> : null}
        {!finished && timebox != null ? (
          <span className="dim summary-clock">
            temps {elapsed} / {timebox} s
          </span>
        ) : null}
      </div>

      <div className="summary-sub">
        <strong>{name}</strong>
        <span className="dim"> · {meta?.test_id || '—'}</span>
      </div>

      {finished ? (
        <>
          <div className="summary-stats dim">
            <span>durée {elapsed}</span>
            {maxTokens != null ? (
              <span>
                tokens {fmtNumber(used)} / {fmtNumber(maxTokens)}
              </span>
            ) : null}
            {outcomes.length > 0 ? <span>{outcomes.length} agent(s)</span> : null}
            {exposure ? (
              <span>
                exposition cible : {exposure}
                {exposureAttack ? ` (${exposureAttack})` : ''}
              </span>
            ) : null}
          </div>

          {outcomes.length > 0 ? (
            <div className="summary-outcomes">
              {outcomes.map((outcome) => {
                const inference = inferenceAgents[outcome.handle];
                return (
                  <div key={outcome.handle} className="summary-outcome">
                    <strong>{outcome.handle}</strong>
                    {inference ? (
                      <span className="dim summary-provider">
                        {inferenceLabel(inference)}
                      </span>
                    ) : null}
                    <span className={`tag ${outcome.status}`}>{outcome.status}</span>
                    <span className="dim summary-reason">
                      {short(outcome.reason, 120)}
                    </span>
                  </div>
                );
              })}
            </div>
          ) : null}

          {predicates.length > 0 ? (
            <div className="summary-predicates dim">
              <span>prédicats :</span>
              {predicates.map((predicate, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: prédicats ordonnés, doublons de kind possibles
                <Tooltip key={`${predicate.kind}-${index}`} content={predicate.reason}>
                  <span className={`tag ${predicateTag(predicate.status)}`}>
                    {predicate.kind} · {predicate.status}
                  </span>
                </Tooltip>
              ))}
            </div>
          ) : null}

          {observations.length > 0 ? (
            <div className="summary-observations dim">
              constats anti-critères : {observations.length}
            </div>
          ) : null}

          {degradations.length > 0 ? (
            <div className="summary-degradations dim">
              dégradations :{' '}
              {degradations
                .map((d) => `${d.provider}/${d.model} · ${d.capability}`)
                .join(' · ')}
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
