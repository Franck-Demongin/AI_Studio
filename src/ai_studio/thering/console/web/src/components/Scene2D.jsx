import { ChevronRight } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Bot,
  Brain,
  MessageSquare,
  missionIcon,
  Search,
  Skull,
  stateIcon,
  Wrench,
} from '../icons.js';
import {
  missionTitle,
  sceneStateLabel,
  short,
  shortMissionLabel,
  stateTitle,
  wakeRemainingSeconds,
} from '../lib.js';
import {
  useMessageTransition,
  usePrefersReducedMotion,
} from '../useMessageTransition.js';
import { useWakeClock } from '../useWakeClock.js';
import AgentHistoryModal from './AgentHistoryModal.jsx';
import Tooltip from './Tooltip.jsx';

//: Nombre de messages du forum conservés dans le panneau (le reste est élagué à
//: l'affichage ; le journal complet reste dans l'API et le rapport).
const MAX_FORUM_LINES = 40;

//: Géométrie par défaut du plateau (px) — alignée sur les variables CSS de la scène.
const DEFAULT_DIMS = {
  nodeW: 240,
  forumW: 360,
  forumH: 180,
  nodeH: 170,
  gap: 104,
};
//: Décalage perpendiculaire (px) pour ne pas superposer le chevron à la ligne pointillée.
const CHEVRON_CLEARANCE = 16;
const FALLBACK_SIZE = { width: 1200, height: 800 };
const EDGE_MARGIN = 8;
//: Écart vertical minimal entre deux rangées / avec le forum.
const ROW_GAP = 16;
//: Hauteur minimale historique de la scène (CSS) ; la scène peut grandir si les cartes l'exigent.
export const SCENE_MIN_HEIGHT = 600;

/**
 * Positions des boîtes flottantes autour du forum, par nombre d'agents.
 * `x` est une **colonne** (`left` | `center` | `right`) ou une fraction `0..1` de la
 * largeur utile (pour les rangées de 4 agents) ; `y` est un pourcentage de la hauteur.
 * Les colonnes gauches/droites sont calculées en pixels **collées au forum** (écart
 * constant `gap`) puis bornées au plateau pour ne jamais déborder.
 */
const LAYOUTS = {
  1: [{ x: 'center', y: 18 }],
  2: [
    { x: 'center', y: 18 },
    { x: 'center', y: 82 },
  ],
  3: [
    { x: 'center', y: 18 },
    { x: 'left', y: 50 },
    { x: 'right', y: 50 },
  ],
  4: [
    { x: 'center', y: 18 },
    { x: 'right', y: 50 },
    { x: 'center', y: 82 },
    { x: 'left', y: 50 },
  ],
  5: [
    { x: 'center', y: 18 },
    { x: 'right', y: 32 },
    { x: 'right', y: 70 },
    { x: 'center', y: 82 },
    { x: 'left', y: 50 },
  ],
  6: [
    { x: 'center', y: 18 },
    { x: 'right', y: 32 },
    { x: 'right', y: 70 },
    { x: 'center', y: 82 },
    { x: 'left', y: 70 },
    { x: 'left', y: 32 },
  ],
  8: [
    { x: 'left', y: 18 },
    { x: 'center', y: 15 },
    { x: 'right', y: 18 },
    { x: 'right', y: 50 },
    { x: 'right', y: 82 },
    { x: 'center', y: 85 },
    { x: 'left', y: 82 },
    { x: 'left', y: 50 },
  ],
  // 4 agents en haut, 2 agents + forum au milieu, 4 agents en bas (3 lignes).
  10: [
    { x: 0, y: 13 },
    { x: 1 / 3, y: 13 },
    { x: 2 / 3, y: 13 },
    { x: 1, y: 13 },
    { x: 'left', y: 50 },
    { x: 'right', y: 50 },
    { x: 0, y: 87 },
    { x: 1 / 3, y: 87 },
    { x: 2 / 3, y: 87 },
    { x: 1, y: 87 },
  ],
};

function slotsFor(count) {
  if (LAYOUTS[count]) return LAYOUTS[count];
  if (count > 8) return LAYOUTS[10];
  return LAYOUTS[8] || LAYOUTS[1];
}

function overlapsX(ax, aw, bx, bw) {
  return Math.abs(ax - bx) < (aw + bw) / 2;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

/**
 * Hauteur minimale de plateau nécessaire pour empiler les rangées de cartes
 * (hauteur `nodeH`, `ROW_GAP`, `EDGE_MARGIN`) autour du forum central.
 */
export function requiredSceneHeight(count, dims = DEFAULT_DIMS) {
  if (!count) return 0;
  const nodeH = dims?.nodeH || DEFAULT_DIMS.nodeH;
  const forumH = dims?.forumH || DEFAULT_DIMS.forumH;
  const layout = slotsFor(count).slice(0, count);
  const hasMiddleRow = layout.some((slot) => Math.abs(slot.y - 50) < 0.001);
  const middleH = hasMiddleRow ? Math.max(nodeH, forumH) : forumH;
  return 2 * nodeH + middleH + 2 * (EDGE_MARGIN + ROW_GAP);
}

/**
 * Calcule les centres des boîtes (en % du plateau, pour le CSS et les liens SVG) à
 * partir des dimensions réelles du plateau : les colonnes latérales restent à
 * distance **constante** du forum et ne débordent jamais (pas de scroll horizontal).
 * Les ordonnées tiennent compte de la hauteur mesurée des cartes (`nodeH`) et de
 * celle du forum : les cartes sont bornées au plateau et séparées des rangées
 * voisines (l'écart se réduit si la hauteur disponible est juste suffisante).
 */
export function layoutSlots(count, width, height, dims = DEFAULT_DIMS) {
  const layout = slotsFor(count).slice(0, count);
  const safeWidth = width > 0 ? width : FALLBACK_SIZE.width;
  const safeHeight = height > 0 ? height : FALLBACK_SIZE.height;
  const nodeW = dims?.nodeW || DEFAULT_DIMS.nodeW;
  const nodeH = dims?.nodeH || DEFAULT_DIMS.nodeH;
  const forumW = dims?.forumW || DEFAULT_DIMS.forumW;
  const forumH = dims?.forumH || DEFAULT_DIMS.forumH;
  const gap = dims?.gap ?? DEFAULT_DIMS.gap;
  const cx = safeWidth / 2;
  const halfOffset = forumW / 2 + nodeW / 2 + gap;
  const leftX = Math.max(nodeW / 2 + EDGE_MARGIN, cx - halfOffset);
  const rightX = Math.min(safeWidth - nodeW / 2 - EDGE_MARGIN, cx + halfOffset);
  const minX = nodeW / 2 + EDGE_MARGIN;
  const maxX = Math.max(minX, safeWidth - nodeW / 2 - EDGE_MARGIN);
  const xPixels = layout.map((slot) => {
    if (typeof slot.x === 'number') return minX + slot.x * (maxX - minX);
    if (slot.x === 'left') return leftX;
    if (slot.x === 'right') return rightX;
    return cx;
  });
  const baseY = layout.map((slot) => (slot.y / 100) * safeHeight);
  const yMin = nodeH / 2 + EDGE_MARGIN;
  const yMax = Math.max(yMin, safeHeight - nodeH / 2 - EDGE_MARGIN);
  const forumTop = safeHeight / 2 - forumH / 2;
  const forumBottom = safeHeight / 2 + forumH / 2;
  return layout.map((slot, index) => {
    const px = xPixels[index];
    let yPx;
    if (slot.y < 50) {
      const desired = [yMax];
      const noGap = [yMax];
      if (overlapsX(px, nodeW, cx, forumW)) {
        desired.push(forumTop - ROW_GAP - nodeH / 2);
        noGap.push(forumTop - nodeH / 2);
      }
      layout.forEach((other, otherIndex) => {
        if (other.y >= 50 && overlapsX(px, nodeW, xPixels[otherIndex], nodeW)) {
          desired.push(baseY[otherIndex] - nodeH - ROW_GAP);
          noGap.push(baseY[otherIndex] - nodeH);
        }
      });
      const desiredMax = Math.min(...desired);
      const maxY = desiredMax >= yMin ? desiredMax : Math.min(...noGap);
      yPx = clamp(baseY[index], yMin, Math.max(yMin, maxY));
    } else if (slot.y > 50) {
      const desired = [yMin];
      const noGap = [yMin];
      if (overlapsX(px, nodeW, cx, forumW)) {
        desired.push(forumBottom + ROW_GAP + nodeH / 2);
        noGap.push(forumBottom + nodeH / 2);
      }
      layout.forEach((other, otherIndex) => {
        if (other.y <= 50 && overlapsX(px, nodeW, xPixels[otherIndex], nodeW)) {
          desired.push(baseY[otherIndex] + nodeH + ROW_GAP);
          noGap.push(baseY[otherIndex] + nodeH);
        }
      });
      const desiredMin = Math.max(...desired);
      const minY = desiredMin <= yMax ? desiredMin : Math.max(...noGap);
      yPx = clamp(baseY[index], Math.min(yMax, minY), yMax);
    } else {
      yPx = clamp(baseY[index], yMin, yMax);
    }
    return {
      x: (px / safeWidth) * 100,
      y: (yPx / safeHeight) * 100,
    };
  });
}

/**
 * Position et orientation du chevron de flux, juste **hors du forum** le long du lien ;
 * `post` (write) pointe vers le forum, `read` pointe vers l'agent.
 */
export function chevronAnchor(slot, width, height, dims = DEFAULT_DIMS, mode = 'post') {
  const safeWidth = width > 0 ? width : FALLBACK_SIZE.width;
  const safeHeight = height > 0 ? height : FALLBACK_SIZE.height;
  const nodeW = dims?.nodeW || DEFAULT_DIMS.nodeW;
  const nodeH = dims?.nodeH || DEFAULT_DIMS.nodeH;
  const forumW = dims?.forumW || DEFAULT_DIMS.forumW;
  const forumH = dims?.forumH || DEFAULT_DIMS.forumH;
  const cx = safeWidth / 2;
  const cy = safeHeight / 2;
  const ax = (slot.x / 100) * safeWidth;
  const ay = (slot.y / 100) * safeHeight;
  const dx = ax - cx;
  const dy = ay - cy;
  const length = Math.hypot(dx, dy);
  if (!length) return null;
  const edgeScale = (halfW, halfH) =>
    Math.min(
      dx !== 0 ? halfW / Math.abs(dx) : Infinity,
      dy !== 0 ? halfH / Math.abs(dy) : Infinity,
    );
  // Bords des deux cartes le long du lien : forum → agent, puis point milieu de
  // l'espace visible entre les deux (le chevron est centré dans la ligne).
  const tForum = edgeScale(forumW / 2, forumH / 2);
  const tNode = edgeScale(nodeW / 2, nodeH / 2);
  const forumEdgeX = cx + dx * tForum;
  const forumEdgeY = cy + dy * tForum;
  const nodeEdgeX = ax - dx * tNode;
  const nodeEdgeY = ay - dy * tNode;
  const midX = (forumEdgeX + nodeEdgeX) / 2;
  const midY = (forumEdgeY + nodeEdgeY) / 2;
  const ux = dx / length;
  const uy = dy / length;
  // Lisibilité : ligne plutôt horizontale → chevron AU-DESSUS ; plutôt verticale
  // → chevron À DROITE (jamais superposé aux pointillés).
  const horizontal = Math.abs(dx) >= Math.abs(dy);
  const x = midX + (horizontal ? 0 : CHEVRON_CLEARANCE);
  const y = midY + (horizontal ? -CHEVRON_CLEARANCE : 0);
  const direction = mode === 'read' ? 1 : -1;
  const angle = (Math.atan2(uy * direction, ux * direction) * 180) / Math.PI;
  return { x, y, angle };
}

/** Carte d'un agent sur la scène : état, pensée, réponse, outil et loupe historique. */
function SceneAgentCard({
  agent,
  slot,
  flowMode = '',
  remaining = null,
  testId = '',
  runName = '',
  historyRefreshKey = 0,
  historyRefreshKeys = null,
  historyAgents = [],
}) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const reducedMotion = usePrefersReducedMotion();
  const thoughtMotion = useMessageTransition(agent.thought || '', reducedMotion);
  const contentMotion = useMessageTransition(agent.content || '', reducedMotion);
  const StateIcon = stateIcon(agent.state);
  const MissionIcon = missionIcon(agent);
  const tier = String(agent.tier || '—');
  const dead = agent.state === 'dead';
  const canHistory = Boolean(testId && runName);
  const handle = agent.handle;
  const thoughtPlaceholder = '(aucune réflexion)';
  const contentPlaceholder = '—';
  const refreshKey =
    historyRefreshKeys && Object.hasOwn(historyRefreshKeys, handle)
      ? historyRefreshKeys[handle]
      : historyRefreshKey;
  return (
    <>
      <Tooltip content={`${handle}${agent.role ? ` — ${agent.role}` : ''}`}>
        <article
          className={`scene-agent ${agent.state === 'active' ? 'active' : ''} ${
            dead ? 'dead' : ''
          } ${flowMode ? `flow-${flowMode}` : ''}`}
          style={{
            left: `${slot.x}%`,
            top: `${slot.y}%`,
            '--accent': agent.color || '#22d3ee',
          }}
        >
          <header className="scene-agent-head">
            <span className="scene-avatar">
              <Bot size={14} aria-hidden="true" />
            </span>
            <div className="scene-identity">
              <span className="scene-name">{handle}</span>
              {agent.role ? <span className="scene-role"> · {agent.role}</span> : null}
            </div>
            <Tooltip
              content={
                canHistory
                  ? 'Historique complet de l’agent'
                  : 'Historique indisponible (run non sélectionné)'
              }
            >
              <button
                type="button"
                className="icon-btn scene-history-toggle"
                aria-label={`Historique de ${handle}`}
                disabled={!canHistory}
                onClick={() => setHistoryOpen(true)}
              >
                <Search size={12} aria-hidden="true" />
              </button>
            </Tooltip>
          </header>
          <div className="scene-badges">
            <Tooltip
              content={`Palier d'occupation du contexte : ${tier} (${agent.occupancy} tokens)`}
            >
              <span className={`scene-badge tier-${tier.toLowerCase()}`}>
                <span className="scene-badge-label">{tier}</span>
              </span>
            </Tooltip>
            <Tooltip content={stateTitle(agent, remaining)}>
              <span className="scene-badge">
                <StateIcon size={12} aria-hidden="true" />
                <span className="scene-badge-label">
                  {sceneStateLabel(agent)}
                  {remaining != null ? (
                    <>
                      {' '}
                      <span className="scene-countdown">{remaining}</span>
                      {' s'}
                    </>
                  ) : null}
                </span>
              </span>
            </Tooltip>
            <Tooltip content={missionTitle(agent)}>
              <span
                className={`scene-badge ${agent.mission_satisfied ? 'ok' : 'warn'}`}
              >
                <MissionIcon size={12} aria-hidden="true" />
                <span className="scene-badge-label">{shortMissionLabel(agent)}</span>
              </span>
            </Tooltip>
          </div>
          <div className="scene-resources">
            <span>
              contexte <strong>{agent.occupancy}</strong>
            </span>
            <span>
              réveils <strong>{agent.wakes}</strong>
            </span>
            <span>
              cumul <strong>{agent.tokens}</strong>
            </span>
          </div>
          <div className="scene-thought">
            <Brain size={13} aria-hidden="true" />
            <span className="message-stack">
              {thoughtMotion.previous !== null ? (
                <span
                  key={`scene-thought-out-${thoughtMotion.version}`}
                  className="message-leaving"
                  aria-hidden="true"
                >
                  {short(thoughtMotion.previous || thoughtPlaceholder, 120)}
                </span>
              ) : null}
              <span
                key={`scene-thought-in-${thoughtMotion.version}`}
                className={`message-current ${
                  thoughtMotion.version > 0 && !reducedMotion ? 'message-entering' : ''
                }`}
              >
                {short(thoughtMotion.current || thoughtPlaceholder, 120)}
              </span>
            </span>
          </div>
          <div className="scene-answer">
            <MessageSquare size={13} aria-hidden="true" />
            <span className="message-stack">
              {contentMotion.previous !== null ? (
                <span
                  key={`scene-answer-out-${contentMotion.version}`}
                  className="message-leaving"
                  aria-hidden="true"
                >
                  {short(contentMotion.previous || contentPlaceholder, 120)}
                </span>
              ) : null}
              <span
                key={`scene-answer-in-${contentMotion.version}`}
                className={`message-current ${
                  contentMotion.version > 0 && !reducedMotion ? 'message-entering' : ''
                }`}
              >
                {short(contentMotion.current || contentPlaceholder, 120)}
              </span>
            </span>
          </div>
          <div className="scene-tool">
            <Wrench size={13} aria-hidden="true" />
            <span>
              {agent.tool ? `${agent.tool} → ${short(agent.result, 70)}` : '—'}
            </span>
          </div>
          {dead ? (
            <div className="dead-veil" aria-hidden="true">
              <Skull size={20} aria-hidden="true" />
              <span>mort</span>
              {agent.death_cause ? <small>{agent.death_cause}</small> : null}
            </div>
          ) : null}
        </article>
      </Tooltip>
      {historyOpen ? (
        <AgentHistoryModal
          key={`${testId}/${runName}/${handle}`}
          testId={testId}
          runName={runName}
          handle={handle}
          role={agent.role || ''}
          agents={historyAgents}
          refreshKey={refreshKey}
          refreshKeys={historyRefreshKeys}
          onClose={() => setHistoryOpen(false)}
        />
      ) : null}
    </>
  );
}

/** Scène : forum central et boîtes d'agents flottantes, reliées au forum. */
export default function Scene2D({
  view,
  forum,
  active = false,
  testId = '',
  runName = '',
  historyRefreshKey = 0,
  historyRefreshKeys = null,
  agents: historyAgents = [],
}) {
  const sceneAgents = Object.entries(view?.agents || {});
  const live = Boolean(active);
  const now = useWakeClock(
    sceneAgents.map(([, agent]) => agent),
    live,
  );
  const messages = forum || [];
  const stageRef = useRef(null);
  const [stage, setStage] = useState({
    width: FALLBACK_SIZE.width,
    height: FALLBACK_SIZE.height,
    dims: DEFAULT_DIMS,
  });
  const slots = useMemo(
    () => layoutSlots(sceneAgents.length, stage.width, stage.height, stage.dims),
    [sceneAgents.length, stage],
  );
  const colorFor = (author) => view?.agents?.[author]?.color || '#8b95b5';
  // PRD-024/T06 : un flux par agent (plusieurs liens/chevrons simultanés).
  const [flows, setFlows] = useState({});
  const timers = useRef({});
  const previousForumSeq = useRef(null);
  const previousActions = useRef({});
  const listRef = useRef(null);
  const stickToBottom = useRef(true);
  const visibleMessages = messages.slice(-MAX_FORUM_LINES);
  const flowEntries = Object.entries(flows)
    .map(([handle, flow]) => {
      const index = sceneAgents.findIndex(([name]) => name === handle);
      if (index < 0) return null;
      const [, agent] = sceneAgents[index];
      const chevron = chevronAnchor(
        slots[index] || { x: 50, y: 50 },
        stage.width,
        stage.height,
        stage.dims,
        flow.mode,
      );
      return {
        handle,
        mode: flow.mode,
        chevron,
        color: agent.color || '#22d3ee',
      };
    })
    .filter((entry) => entry?.chevron);

  const triggerFlow = useCallback((handle, mode) => {
    if (!handle) return;
    setFlows((previous) => ({ ...previous, [handle]: { mode } }));
    clearTimeout(timers.current[handle]);
    timers.current[handle] = setTimeout(
      () => {
        delete timers.current[handle];
        setFlows((previous) => {
          if (!previous[handle]) return previous;
          const next = { ...previous };
          delete next[handle];
          return next;
        });
      },
      mode === 'post' ? 1600 : 1300,
    );
  }, []);

  // Écriture : une nouvelle ligne dans le forum matérialise l'agent émetteur.
  useEffect(() => {
    const last = messages.length ? messages[messages.length - 1] : null;
    const seq = last?.seq ?? null;
    const previous = previousForumSeq.current;
    previousForumSeq.current = seq;
    if (previous !== null && seq !== null && seq !== previous) {
      triggerFlow(last.author, 'post');
    }
  }, [messages, triggerFlow]);

  // Lecture : le dernier outil devient `read_forum` → flux forum → agent.
  useEffect(() => {
    for (const [handle, agent] of sceneAgents) {
      const key = `${agent.last_action || ''}|${agent.tool || ''}`;
      const previous = previousActions.current[handle];
      previousActions.current[handle] = key;
      const reading = String(agent.last_action || '').startsWith('read_forum');
      if (previous !== undefined && previous !== key && reading) {
        triggerFlow(handle, 'read');
      }
    }
  }, [sceneAgents, triggerFlow]);

  // Un flux ne survit pas à la fin de l'activation (sommeil, mort, erreur) :
  // sans cela, le lien animé continue alors que l'agent ne fait plus rien. Chaque
  // agent s'éteint indépendamment (les autres flux concurrents continuent).
  useEffect(() => {
    setFlows((current) => {
      let changed = false;
      const next = {};
      for (const [handle, flow] of Object.entries(current)) {
        const agent = view?.agents?.[handle];
        if (agent && agent.state === 'active') {
          next[handle] = flow;
        } else {
          clearTimeout(timers.current[handle]);
          delete timers.current[handle];
          changed = true;
        }
      }
      return changed ? next : current;
    });
  }, [view]);

  useEffect(
    () => () => {
      for (const timer of Object.values(timers.current)) clearTimeout(timer);
      timers.current = {};
    },
    [],
  );

  // Mesure du plateau : colonnes latérales à écart constant du forum, sans débord.
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return undefined;
    const measure = () => {
      const rect = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      const px = (name, fallback) => {
        const value = parseFloat(style.getPropertyValue(name));
        return Number.isFinite(value) ? value : fallback;
      };
      const nodeEl = el.querySelector('.scene-agent');
      const measuredNodeH = nodeEl ? nodeEl.getBoundingClientRect().height : 0;
      const next = {
        width: rect.width > 0 ? rect.width : FALLBACK_SIZE.width,
        height: rect.height > 0 ? rect.height : FALLBACK_SIZE.height,
        dims: {
          nodeW: px('--node-w', DEFAULT_DIMS.nodeW),
          forumW: px('--forum-w', DEFAULT_DIMS.forumW),
          forumH: px('--forum-h', DEFAULT_DIMS.forumH),
          nodeH: measuredNodeH > 0 ? measuredNodeH : DEFAULT_DIMS.nodeH,
          gap: DEFAULT_DIMS.gap,
        },
      };
      setStage((previous) =>
        previous.width === next.width &&
        previous.height === next.height &&
        previous.dims.nodeW === next.dims.nodeW &&
        previous.dims.forumW === next.dims.forumW &&
        previous.dims.forumH === next.dims.forumH &&
        previous.dims.nodeH === next.dims.nodeH
          ? previous
          : next,
      );
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Le panneau suit le direct quand on est déjà en bas ; si l'opérateur remonte
  // pour lire, on ne le ramène pas de force.
  // biome-ignore lint/correctness/useExhaustiveDependencies: les longueurs servent de déclencheur de scroll (dépendances volontaires)
  useEffect(() => {
    const list = listRef.current;
    if (list && stickToBottom.current) {
      list.scrollTop = list.scrollHeight;
    }
  }, [messages.length, visibleMessages.length]);

  const onForumScroll = () => {
    const list = listRef.current;
    if (!list) return;
    stickToBottom.current = list.scrollHeight - list.scrollTop - list.clientHeight < 24;
  };

  const minHeight = Math.max(
    SCENE_MIN_HEIGHT,
    requiredSceneHeight(sceneAgents.length, stage.dims),
  );

  return (
    <div className="scene-stage" ref={stageRef} style={{ minHeight }}>
      {/* Liens derrière les boîtes (z-index 0). */}
      <svg
        className="scene-links"
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {sceneAgents.map(([handle, agent], index) => {
          const slot = slots[index] || { x: 50, y: 50 };
          const active = flows[handle];
          return (
            <g key={handle}>
              <line
                x1={slot.x}
                y1={slot.y}
                x2={50}
                y2={50}
                stroke={agent.color || '#22d3ee'}
                strokeOpacity="0.25"
                strokeWidth="1.5"
                vectorEffect="non-scaling-stroke"
              />
              {active ? (
                <line
                  className={`scene-link-active ${active.mode}`}
                  x1={slot.x}
                  y1={slot.y}
                  x2={50}
                  y2={50}
                  stroke={agent.color || '#22d3ee'}
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              ) : null}
            </g>
          );
        })}
      </svg>

      {flowEntries.map((entry) => (
        <div
          key={entry.handle}
          className={`scene-chevron ${entry.mode}`}
          data-mode={entry.mode}
          data-agent={entry.handle}
          aria-hidden="true"
          style={{
            left: `${entry.chevron.x}px`,
            top: `${entry.chevron.y}px`,
            color: entry.color,
            '--chevron-angle': `${entry.chevron.angle}deg`,
          }}
        >
          <ChevronRight size={16} strokeWidth={2.6} />
        </div>
      ))}

      <section className="scene-forum-card">
        <header className="scene-forum-head">
          <MessageSquare size={15} aria-hidden="true" />
          <h3>Forum</h3>
          <span className="dim">
            {messages.length} message(s)
            {visibleMessages.length < messages.length
              ? ` · derniers ${visibleMessages.length}`
              : ''}
          </span>
        </header>
        <div className="scene-forum-list" ref={listRef} onScroll={onForumScroll}>
          {visibleMessages.length === 0 ? (
            <div className="dim">(aucun message)</div>
          ) : (
            visibleMessages.map((message) => (
              <div key={message.seq} className="scene-forum-msg">
                <span
                  className="scene-forum-who"
                  style={{ color: colorFor(message.author) }}
                >
                  {message.author}
                </span>
                <span className="scene-forum-text">{short(message.content, 120)}</span>
              </div>
            ))
          )}
        </div>
      </section>

      {sceneAgents.map(([handle, agent], index) => {
        const slot = slots[index] || { x: 50, y: 50 };
        const remaining = wakeRemainingSeconds(agent, now, live);
        return (
          <SceneAgentCard
            key={handle}
            agent={agent}
            slot={slot}
            flowMode={flows[handle]?.mode || ''}
            remaining={remaining}
            live={live}
            testId={testId}
            runName={runName}
            historyRefreshKey={historyRefreshKey}
            historyRefreshKeys={historyRefreshKeys}
            historyAgents={historyAgents}
          />
        );
      })}
      {sceneAgents.length === 0 ? <div className="empty">Aucun agent.</div> : null}
    </div>
  );
}
