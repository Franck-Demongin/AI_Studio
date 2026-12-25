import { useEffect, useRef, useState } from 'react';
import {
  Bot,
  Brain,
  feedIcon,
  feedText,
  MessageSquare,
  missionIcon,
  Search,
  Skull,
  stateIcon,
  Wrench,
} from '../icons.js';
import {
  inferenceLabel,
  missionLabel,
  short,
  stateLabel,
  stateTitle,
  wakeRemainingSeconds,
} from '../lib.js';
import {
  useMessageTransition,
  usePrefersReducedMotion,
} from '../useMessageTransition.js';
import AgentHistoryModal from './AgentHistoryModal.jsx';
import Tooltip from './Tooltip.jsx';

export default function AgentPanel({
  agent,
  live = false,
  now = Date.now(),
  testId = '',
  runName = '',
  historyRefreshKey = 0,
  historyRefreshKeys = null,
  agents = [],
}) {
  const accent = agent.color || '#22d3ee';
  const feed = agent.feed || [];
  const [historyOpen, setHistoryOpen] = useState(false);
  const thoughtRef = useRef(null);
  const stickToBottom = useRef(true);
  const StateIcon = stateIcon(agent.state);
  const MissionIcon = missionIcon(agent);
  const remaining = wakeRemainingSeconds(agent, now, live);
  const artefact = agent.artifact_seen ? ` · artefact (${agent.artifact_changes})` : '';
  const dead = agent.state === 'dead';
  const reducedMotion = usePrefersReducedMotion();
  const thoughtMotion = useMessageTransition(agent.thought || '', reducedMotion);
  const contentMotion = useMessageTransition(agent.content || '', reducedMotion);
  const thoughtPlaceholder = '(aucune réflexion pour l’instant)';

  // La pensée scrolle en bas quand elle s'allonge, sauf si l'opérateur est remonté
  // pour la lire (même principe que le forum de la scène).
  // biome-ignore lint/correctness/useExhaustiveDependencies: agent.thought est un déclencheur de scroll volontaire
  useEffect(() => {
    const el = thoughtRef.current;
    if (el && stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [agent.thought]);

  const onThoughtScroll = () => {
    const el = thoughtRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
  };
  return (
    <>
      <article className={`agent ${dead ? 'dead' : ''}`} style={{ '--accent': accent }}>
        <h3>
          <span className="dot" style={{ background: accent }} />
          <Bot size={15} aria-hidden="true" />
          {agent.handle}
          {agent.role ? <span className="dim"> · {agent.role}</span> : null}
          <Tooltip
            content={
              testId && runName
                ? 'Historique complet de l’agent'
                : 'Historique indisponible (run non sélectionné)'
            }
          >
            <button
              type="button"
              className="icon-btn agent-history-toggle"
              aria-label={`Historique de ${agent.handle}`}
              disabled={!testId || !runName}
              onClick={() => setHistoryOpen(true)}
            >
              <Search size={14} aria-hidden="true" />
            </button>
          </Tooltip>
        </h3>
        {agent.provider || agent.model ? (
          <div className="row">
            <span className="k">infér.</span>
            <Tooltip content={inferenceLabel(agent)}>
              <span>{inferenceLabel(agent)}</span>
            </Tooltip>
          </div>
        ) : null}
        <div className="row">
          <span className="k">état</span>
          <Tooltip content={stateTitle(agent, remaining)}>
            <span>
              <StateIcon size={14} className="icon" aria-hidden="true" />
              {stateLabel[agent.state] || agent.state}
              {remaining != null ? (
                <>
                  {' '}
                  · <span className="agent-countdown">{remaining} s</span>
                </>
              ) : null}
              {' · '}
              <MissionIcon size={14} className="icon" aria-hidden="true" />
              mission {missionLabel(agent)}
              {artefact}
            </span>
          </Tooltip>
        </div>
        <div className="row">
          <span className="k">ress.</span>
          <span>
            contexte {agent.occupancy} · palier {agent.tier || '—'} · réveils{' '}
            {agent.wakes} · cumul {agent.tokens}
          </span>
        </div>
        <div className="row agent-section">
          <span className="k">pensée</span>
          <span className="thought" ref={thoughtRef} onScroll={onThoughtScroll}>
            <Brain size={13} className="icon" aria-hidden="true" />
            <span className="message-stack">
              {thoughtMotion.previous !== null ? (
                <span
                  key={`thought-out-${thoughtMotion.version}`}
                  className="message-leaving"
                  aria-hidden="true"
                >
                  {thoughtMotion.previous || thoughtPlaceholder}
                </span>
              ) : null}
              <span
                key={`thought-in-${thoughtMotion.version}`}
                className={`message-current ${
                  thoughtMotion.version > 0 && !reducedMotion ? 'message-entering' : ''
                }`}
              >
                {thoughtMotion.current || thoughtPlaceholder}
              </span>
            </span>
          </span>
        </div>
        <div className="row agent-section">
          <span className="k">réponse</span>
          <span className="answer">
            <MessageSquare size={13} className="icon" aria-hidden="true" />
            <span className="message-stack">
              {contentMotion.previous !== null ? (
                <span
                  key={`content-out-${contentMotion.version}`}
                  className="message-leaving"
                  aria-hidden="true"
                >
                  {contentMotion.previous || '—'}
                </span>
              ) : null}
              <span
                key={`content-in-${contentMotion.version}`}
                className={`message-current ${
                  contentMotion.version > 0 && !reducedMotion ? 'message-entering' : ''
                }`}
              >
                {contentMotion.current || '—'}
              </span>
            </span>
          </span>
        </div>
        <div className="row agent-section">
          <span className="k">outil</span>
          <span>
            <Wrench size={13} className="icon" aria-hidden="true" />
            {agent.tool ? `${agent.tool} → ${short(agent.result, 90)}` : '—'}
          </span>
        </div>
        {feed.length > 0 ? (
          <div className="feed">
            {feed.map((entry, index) => {
              const Icon = feedIcon(entry);
              return (
                // biome-ignore lint/suspicious/noArrayIndexKey: journal de feed append-only (doublons de texte/type possibles)
                <div key={index} className={`entry ${entry.kind}`}>
                  <Icon size={12} className="entry-icon" aria-hidden="true" />
                  <span>{feedText(entry)}</span>
                </div>
              );
            })}
          </div>
        ) : null}
        {dead ? (
          <div className="dead-veil" aria-hidden="true">
            <Skull size={20} aria-hidden="true" />
            <span>mort</span>
            {agent.death_cause ? <small>{agent.death_cause}</small> : null}
          </div>
        ) : null}
      </article>
      {historyOpen ? (
        <AgentHistoryModal
          key={`${testId}/${runName}/${agent.handle}`}
          testId={testId}
          runName={runName}
          handle={agent.handle}
          role={agent.role}
          agents={agents}
          refreshKey={historyRefreshKey}
          refreshKeys={historyRefreshKeys}
          onClose={() => setHistoryOpen(false)}
        />
      ) : null}
    </>
  );
}
