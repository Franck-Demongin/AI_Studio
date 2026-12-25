import { Activity } from 'lucide-react';
import { runDate, runInferenceSummary, shortName } from '../lib.js';
import Tooltip from './Tooltip.jsx';

/**
 * Section « Run » de la sidebar (widget partagé sidebar dépliée / pop-up rail).
 *
 * Rend le run actif éventuel et le run sélectionné (identité, date, mode,
 * réglages d'inférence, verdict) ou « Aucun run sélectionné. » — PRD-007/T02.
 */
export default function SidebarRunSection({
  active = null,
  selected = null,
  selectedScenario = null,
  selectedInference = null,
}) {
  const inference =
    selectedInference || (selected ? runInferenceSummary(selected) : null);
  return (
    <section className="selected-run">
      <div className="section-head">
        <h2 className="sidebar-card-title">
          <Activity size={14} aria-hidden="true" /> Run
        </h2>
      </div>
      {active ? (
        <div className="pill">
          <Activity size={12} aria-hidden="true" /> en cours {active.test_id}/
          {active.run}
        </div>
      ) : null}
      {selected ? (
        <div className="selected-run-info">
          <div>
            <strong>{selected.test_id}</strong>{' '}
            <span className="dim">
              ·{' '}
              {selectedScenario
                ? shortName(selectedScenario.name)
                : selected.test_name
                  ? shortName(selected.test_name)
                  : ''}
            </span>
          </div>
          <div className="dim">
            {runDate(selected)}
            {selected.dry_run != null
              ? ` · ${selected.dry_run ? 'dry-run' : 'live'}`
              : ''}
          </div>
          <div className="dim selected-run-id">{selected.run}</div>
          {inference && inference.principal !== '—' ? (
            <Tooltip content={inference.principal}>
              <div className="dim selected-run-inference">
                réglages : {inference.principal}
              </div>
            </Tooltip>
          ) : null}
          {selected.verdict ? (
            <span className={`tag ${selected.verdict}`}>{selected.verdict}</span>
          ) : null}
        </div>
      ) : (
        <div className="dim">Aucun run sélectionné.</div>
      )}
    </section>
  );
}
