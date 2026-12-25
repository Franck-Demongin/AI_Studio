import { useMemo, useState } from 'react';
import {
  Circle,
  CircleCheck,
  CircleX,
  Eye,
  FileText,
  Play,
  RefreshCw,
  Square,
  TriangleAlert,
} from 'lucide-react';
import Select from './Select.jsx';
import Tooltip from './Tooltip.jsx';
import {
  runAgentsDetail,
  runDate,
  runInferenceSummary,
  short,
  shortName,
} from '../lib.js';

export default function RunHistory({
  runs,
  scenarios,
  selected,
  active,
  onOpen,
  onLive,
  onStop,
  onRefresh,
}) {
  const [testFilter, setTestFilter] = useState('all');
  const [modeFilter, setModeFilter] = useState('all');
  const [verdictFilter, setVerdictFilter] = useState('all');
  const scenarioById = useMemo(
    () => Object.fromEntries(scenarios.map((s) => [s.test_id, s])),
    [scenarios],
  );
  const scenarioShortById = useMemo(
    () =>
      Object.fromEntries(
        scenarios.map((s) => [s.test_id, shortName(s.name)]),
      ),
    [scenarios],
  );
  const testIds = useMemo(
    () => [...new Set(runs.map((run) => run.test_id))].sort(),
    [runs],
  );
  const verdicts = useMemo(
    () => [...new Set(runs.map((run) => run.verdict).filter(Boolean))].sort(),
    [runs],
  );
  const filtered = runs.filter((run) => {
    if (testFilter !== 'all' && run.test_id !== testFilter) return false;
    if (modeFilter === 'dry' && !run.dry_run) return false;
    if (modeFilter === 'live' && run.dry_run) return false;
    if (verdictFilter !== 'all' && run.verdict !== verdictFilter) return false;
    return true;
  });
  const testOptions = [
    { value: 'all', label: 'Tous les tests', icon: FileText },
    ...testIds.map((testId, index) => ({
      value: testId,
      label: `${testId}${
        scenarioShortById[testId] ? ` — ${scenarioShortById[testId]}` : ''
      }`,
      icon: FileText,
      separatorBefore: index === 0,
    })),
  ];
  const modeOptions = [
    { value: 'all', label: 'Tous modes', icon: Circle },
    { value: 'dry', label: 'dry-run', icon: Square, separatorBefore: true },
    { value: 'live', label: 'live', icon: Play },
  ];
  const verdictIcon = (verdict) => {
    if (verdict === 'pass') return CircleCheck;
    if (['fail', 'abort', 'invalid'].includes(verdict)) return CircleX;
    return TriangleAlert;
  };
  const verdictOptions = [
    { value: 'all', label: 'Tous verdicts', icon: Circle },
    ...verdicts.map((verdict, index) => ({
      value: verdict,
      label: verdict,
      icon: verdictIcon(verdict),
      separatorBefore: index === 0,
    })),
  ];
  const selectedKey = selected ? `${selected.test_id}/${selected.run}` : null;
  const isActive = (run) =>
    active !== null &&
    active.test_id === run.test_id &&
    active.run === run.run;

  return (
    <section className="history">
      <div className="history-toolbar">
        <div className="history-filters">
          <Select
            value={testFilter}
            onChange={setTestFilter}
            tooltip="Filtrer par test"
            ariaLabel="Filtrer par test"
            options={testOptions}
          />
          <Select
            value={modeFilter}
            onChange={setModeFilter}
            tooltip="Filtrer par mode"
            ariaLabel="Filtrer par mode"
            options={modeOptions}
          />
          <Select
            value={verdictFilter}
            onChange={setVerdictFilter}
            tooltip="Filtrer par verdict"
            ariaLabel="Filtrer par verdict"
            options={verdictOptions}
          />
          <span className="dim">{filtered.length} run(s)</span>
        </div>
        <button className="ghost small" onClick={onRefresh}>
          <RefreshCw size={13} aria-hidden="true" /> Rafraîchir
        </button>
      </div>

      <div className="history-table-wrap">
        <table className="history-table">
          <thead>
            <tr>
              <th>Test · scénario</th>
              <th>Quand</th>
              <th>Mode</th>
              <th>Provider / modèle</th>
              <th>Verdict</th>
              <th>Arrêt</th>
              <th>Agents</th>
              <th className="history-actions-head">Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((run) => {
              const key = `${run.test_id}/${run.run}`;
              const selectedRow = selectedKey === key;
              const activeRow = isActive(run);
              const running = activeRow && !run.report;
              const inference = runInferenceSummary(run);
              const agentsDetail = runAgentsDetail(
                run,
                scenarioById[run.test_id] || null,
              );
              return (
                <tr key={key} className={selectedRow ? 'selected' : ''}>
                  <td className="history-test">
                    <strong>{run.test_id}</strong>
                    <div className="dim">
                      {scenarioShortById[run.test_id] ||
                        (run.test_name ? shortName(run.test_name) : 'scénario inconnu')}
                    </div>
                    <div className="history-run-id dim">{run.run}</div>
                  </td>
                  <td className="history-date">{runDate(run)}</td>
                  <td className="history-mode">
                    <span className="chip">{run.dry_run ? 'dry-run' : 'live'}</span>
                  </td>
                  <td className="history-provider">
                    <Tooltip content={inference.principal}>
                      <span className="provider-name">
                        {inference.principal}
                      </span>
                    </Tooltip>
                  </td>
                  <td>
                    {running ? (
                      <span className="tag running">en cours</span>
                    ) : run.interrupted || !run.report ? (
                      <span className="tag interrupted">interrompu</span>
                    ) : run.verdict ? (
                      <span className={`tag ${run.verdict}`}>{run.verdict}</span>
                    ) : (
                      <span className="tag finished">terminé</span>
                    )}
                  </td>
                  <td className="dim">{run.stopped_reason || '—'}</td>
                  <td className="dim history-agents">
                    <Tooltip content={agentsDetail}>
                      <span>{short((run.agents || []).join(', '), 36) || '—'}</span>
                    </Tooltip>
                  </td>
                  <td className="history-actions-cell">
                    <div className="history-actions">
                      {running ? (
                        <Tooltip content="Suivre le flux SSE (run en cours)">
                          <button type="button" onClick={() => onLive(run)}>
                            <Play size={13} aria-hidden="true" /> Live
                          </button>
                        </Tooltip>
                      ) : (
                        <Tooltip content="Ouvrir (replay)">
                          <button type="button" onClick={() => onOpen(run)}>
                            <Eye size={13} aria-hidden="true" /> Ouvrir
                          </button>
                        </Tooltip>
                      )}
                      {activeRow ? (
                        <Tooltip content="Arrêter ce run">
                          <button
                            type="button"
                            className="danger history-action-icon"
                            aria-label="Arrêter"
                            onClick={() => onStop(run)}
                          >
                            <Square size={13} aria-hidden="true" />
                          </button>
                        </Tooltip>
                      ) : null}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {filtered.length === 0 ? (
          <div className="empty">Aucun run pour ces filtres.</div>
        ) : null}
      </div>
    </section>
  );
}
