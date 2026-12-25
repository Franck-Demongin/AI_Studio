// biome-ignore-all lint/a11y/noAutofocus: focus initial du dialogue modal (accessibilité clavier)
import { useCallback, useEffect, useRef, useState } from 'react';
import { getJson } from '../api.js';
import {
  Brain,
  ChevronDown,
  ChevronRight,
  FileText,
  MessageSquare,
  Square,
  TriangleAlert,
  Wrench,
  X,
} from '../icons.js';
import { short } from '../lib.js';
import Select from './Select.jsx';
import Tooltip from './Tooltip.jsx';

const ENTRY_META = {
  brief: { label: 'Brief', Icon: FileText },
  thought: { label: 'Pensée', Icon: Brain },
  tool: { label: 'Outil', Icon: Wrench },
  response: { label: 'Réponse', Icon: MessageSquare },
  cancelled: { label: 'Annulé', Icon: Square },
  error: { label: 'Erreur', Icon: TriangleAlert },
};

function activationLabel(activation, index) {
  if (activation.kind === 'wake' && activation.wake != null) {
    return `Réveil ${activation.wake}`;
  }
  if (activation.kind === 'init') return 'Activation initiale';
  return `Activation ${activation.activation_id || index + 1}`;
}

function toolArguments(entry) {
  const args = entry.arguments ?? {};
  return JSON.stringify(args, null, 2);
}

function entrySummary(entry) {
  if (entry.kind === 'tool') {
    const args = short(JSON.stringify(entry.arguments ?? {}), 70);
    const result = entry.result == null ? 'non exécuté' : short(entry.result, 90);
    return `${entry.name || 'outil'}(${args}) → ${result}`;
  }
  if (entry.kind === 'cancelled') {
    const reason = entry.reason || 'annulé';
    return entry.content ? `${reason} · ${short(entry.content, 90)}` : reason;
  }
  if (entry.kind === 'error') {
    const retry = entry.retry != null ? ` · tentative ${entry.retry}` : '';
    return `${short(entry.content || '', 110)}${retry}`;
  }
  return short(entry.content || '', 130);
}

function EntryDetails({ entry }) {
  if (entry.kind === 'tool') {
    return (
      <div className="history-detail">
        <div className="history-detail-label">arguments</div>
        <pre className="history-content">{toolArguments(entry)}</pre>
        <div className="history-detail-label">résultat</div>
        <pre className="history-content">
          {entry.result == null ? '(appel non exécuté)' : String(entry.result)}
        </pre>
      </div>
    );
  }
  if (entry.kind === 'cancelled') {
    return (
      <div className="history-detail">
        <div className="history-detail-label">motif</div>
        <pre className="history-content">{entry.reason || 'annulé'}</pre>
        {entry.content ? (
          <>
            <div className="history-detail-label">CoT partiel</div>
            <pre className="history-content">{entry.content}</pre>
          </>
        ) : null}
      </div>
    );
  }
  if (entry.kind === 'error') {
    return (
      <div className="history-detail">
        <pre className="history-content">{entry.content || ''}</pre>
        {entry.retry != null ? (
          <div className="history-detail-label">tentative {entry.retry}</div>
        ) : null}
      </div>
    );
  }
  return (
    <div className="history-detail">
      <pre className="history-content">{entry.content || ''}</pre>
    </div>
  );
}

/**
 * Modal d'historique exhaustif d'un agent (briefs, CoT, outils, réponses,
 * annulations/erreurs), lignes repliables et liste scrollable — PRD-029/T02.
 */
export default function AgentHistoryModal({
  testId,
  runName,
  handle,
  role = '',
  agents = [],
  onClose,
  refreshKey = 0,
  refreshKeys = null,
}) {
  const [selectedHandle, setSelectedHandle] = useState(handle);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expanded, setExpanded] = useState(() => new Set());
  const requestSeq = useRef(0);

  useEffect(() => {
    setSelectedHandle(handle);
  }, [handle]);

  const options = [];
  for (const agent of Array.isArray(agents) ? agents : []) {
    if (
      agent &&
      typeof agent.handle === 'string' &&
      !options.some((item) => item.handle === agent.handle)
    ) {
      options.push({
        handle: agent.handle,
        role: agent.role || '',
        color: agent.color || '',
      });
    }
  }
  if (!options.some((item) => item.handle === handle)) {
    options.unshift({ handle, role, color: '' });
  }
  const selected = options.find((item) => item.handle === selectedHandle) || options[0];
  const activeHandle = selected.handle;
  const activeRole = selected.role || '';
  const activeRefreshKey =
    refreshKeys && Object.hasOwn(refreshKeys, activeHandle)
      ? refreshKeys[activeHandle]
      : refreshKey;
  const lastRefreshKey = useRef(activeRefreshKey);

  const load = useCallback(
    (silent = false) => {
      const seq = ++requestSeq.current;
      if (!silent) {
        setLoading(true);
        setError('');
      }
      const url = `/api/runs/${encodeURIComponent(testId)}/${encodeURIComponent(
        runName,
      )}/agents/${encodeURIComponent(activeHandle)}/history`;
      getJson(url)
        .then((payload) => {
          if (seq !== requestSeq.current) return;
          setData(payload);
          setError('');
          setLoading(false);
        })
        .catch((err) => {
          if (seq !== requestSeq.current) return;
          if (!silent) setData(null);
          setError(String(err).replace(/^Error:\s*/, ''));
          setLoading(false);
        });
    },
    [testId, runName, activeHandle],
  );

  // activeRefreshKey n'est pas une dépendance ici : le changement d'agent
  // charge immédiatement, puis les changements de refreshKey déclenchent un
  // refetch débouncé silencieux (effet suivant).
  // biome-ignore lint/correctness/useExhaustiveDependencies: rechargement volontaire sur load uniquement (le refreshKey est géré par l'effet débouncé)
  useEffect(() => {
    lastRefreshKey.current = activeRefreshKey;
    setExpanded(new Set());
    load(false);
    return () => {
      requestSeq.current += 1;
    };
  }, [load]);

  useEffect(() => {
    if (lastRefreshKey.current === activeRefreshKey) return undefined;
    lastRefreshKey.current = activeRefreshKey;
    const timer = setTimeout(() => load(true), 200);
    return () => clearTimeout(timer);
  }, [activeRefreshKey, load]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose?.();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const toggle = (key) => {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const activations = Array.isArray(data?.activations) ? data.activations : [];

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: backdrop non interactif au clavier, fermeture par clic extérieur ou Échap
    // biome-ignore lint/a11y/useKeyWithClickEvents: la fermeture clavier est gérée par le gestionnaire Échap du dialogue
    <div
      className="modal-overlay"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose?.();
      }}
    >
      <div
        className="modal agent-history-modal"
        role="dialog"
        aria-modal="true"
        aria-label={`Historique de ${activeHandle}`}
      >
        <header className="agent-history-head">
          <div>
            <h3>Historique · {activeHandle}</h3>
            {activeRole ? <div className="dim">{activeRole}</div> : null}
          </div>
          <Tooltip content="Fermer">
            <button
              type="button"
              className="icon-btn history-close"
              aria-label="Fermer l'historique"
              onClick={() => onClose?.()}
              autoFocus
            >
              <X size={15} aria-hidden="true" />
            </button>
          </Tooltip>
        </header>
        <div className="agent-history-switcher">
          {options.length < 5 ? (
            <fieldset className="agent-history-badges" aria-label="Choix de l'agent">
              {options.map((agent) => {
                const isActive = agent.handle === activeHandle;
                return (
                  <Tooltip key={agent.handle} content={agent.role || agent.handle}>
                    <button
                      type="button"
                      className={`agent-history-badge ${isActive ? 'on' : ''}`}
                      aria-pressed={isActive}
                      onClick={() => setSelectedHandle(agent.handle)}
                    >
                      <span
                        className="agent-history-badge-dot"
                        style={{ background: agent.color || 'var(--accent)' }}
                        aria-hidden="true"
                      />
                      {agent.handle}
                    </button>
                  </Tooltip>
                );
              })}
            </fieldset>
          ) : (
            <div className="agent-history-select-label">
              <span className="dim">agent</span>
              <Select
                ariaLabel="Choix de l'agent"
                value={activeHandle}
                onChange={setSelectedHandle}
                options={options.map((agent) => ({
                  value: agent.handle,
                  label: agent.handle,
                  hint: agent.role,
                  color: agent.color,
                }))}
              />
            </div>
          )}
        </div>
        <div className="agent-history-body">
          {loading ? <div className="dim">Chargement de l’historique…</div> : null}
          {error ? (
            <div className="provider-error" role="alert">
              {error}
            </div>
          ) : null}
          {!loading && !error && activations.length === 0 ? (
            <div className="dim">Aucun message pour cet agent.</div>
          ) : null}
          {!loading && !error
            ? activations.map((activation, activationIndex) => {
                const entries = Array.isArray(activation.entries)
                  ? activation.entries
                  : [];
                const activationKey =
                  activation.activation_id || `activation-${activationIndex}`;
                return (
                  <section
                    key={activationKey}
                    className="history-activation"
                    aria-label={activationLabel(activation, activationIndex)}
                  >
                    <div className="history-activation-head">
                      <strong>{activationLabel(activation, activationIndex)}</strong>
                      {activation.stopped_reason ? (
                        <span className="dim">· arrêt {activation.stopped_reason}</span>
                      ) : null}
                    </div>
                    {entries.length === 0 ? (
                      <div className="dim history-empty-activation">
                        (aucun message)
                      </div>
                    ) : (
                      <ul className="history-list">
                        {entries.map((entry, entryIndex) => {
                          const meta = ENTRY_META[entry.kind] || {
                            label: entry.kind || 'message',
                            Icon: FileText,
                          };
                          const Icon = meta.Icon;
                          const key = `${activationKey}-${entryIndex}`;
                          const isOpen = expanded.has(key);
                          return (
                            <li key={key} className="history-item">
                              <button
                                type="button"
                                className="history-item-head"
                                aria-expanded={isOpen}
                                onClick={() => toggle(key)}
                              >
                                <span className="history-chevron" aria-hidden="true">
                                  {isOpen ? (
                                    <ChevronDown size={13} />
                                  ) : (
                                    <ChevronRight size={13} />
                                  )}
                                </span>
                                <span className={`history-kind ${entry.kind}`}>
                                  <Icon size={13} aria-hidden="true" />
                                  {meta.label}
                                </span>
                                {entry.turn != null ? (
                                  <span className="history-turn dim">
                                    tour {entry.turn}
                                  </span>
                                ) : null}
                                <span className="history-summary">
                                  {entrySummary(entry)}
                                </span>
                              </button>
                              {isOpen ? <EntryDetails entry={entry} /> : null}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </section>
                );
              })
            : null}
        </div>
      </div>
    </div>
  );
}
