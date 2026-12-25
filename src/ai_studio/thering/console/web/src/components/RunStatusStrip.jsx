import { useEffect, useState } from 'react';
import { runStateIcon } from '../icons.js';
import { formatDuration, latestEventTs, runStatusInfo } from '../lib.js';

/**
 * Bandeau minimaliste d'état du run (onglets Scène et Timeline) : une ligne, même
 * code couleur que la carte de conclusion de l'onglet Console (qui reste le vrai
 * récapitulatif).
 */
export default function RunStatusStrip({ meta, report, events, active }) {
  const { finished, verdict, stopped, variant, title } = runStatusInfo(report, active);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (finished || !active) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [finished, active]);

  if (!meta && !report) return null;

  const Icon = runStateIcon(variant);
  const timebox = meta?.bounds?.timebox_s ?? null;
  const start = Date.parse(meta?.started_at || '');
  const end = finished ? (latestEventTs(events) ?? now) : now;
  const elapsed = Number.isNaN(start) ? null : formatDuration((end - start) / 1000);

  return (
    <div
      className={`run-status-strip ${variant}`}
      role="status"
      aria-label="État du test"
    >
      <Icon size={14} aria-hidden="true" />
      <strong>{title}</strong>
      {verdict ? <span className={`tag ${verdict}`}>{verdict}</span> : null}
      {stopped ? <span className="dim">cause : {stopped}</span> : null}
      {!finished && timebox != null ? (
        <span className="dim strip-clock">
          temps {elapsed} / {timebox} s
        </span>
      ) : null}
    </div>
  );
}
