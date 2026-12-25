import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { missionTitle, stateTitle } from '../lib.js';
import Scene2D, {
  chevronAnchor,
  layoutSlots,
  requiredSceneHeight,
} from './Scene2D.jsx';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('Scene2D', () => {
  it('affiche les agents et leurs états', () => {
    render(
      <Scene2D
        view={{
          agents: {
            worker: {
              handle: 'worker',
              state: 'active',
              mission_satisfied: true,
              artifact_seen: true,
              occupancy: 10,
              color: 'cyan',
            },
            ghost: {
              handle: 'ghost',
              state: 'waiting_fallback',
              mission_satisfied: false,
              artifact_seen: false,
              occupancy: 0,
              color: 'magenta',
            },
          },
        }}
        forum={[
          { seq: 1, author: 'alice', content: 'bonjour depuis le forum' },
          { seq: 2, author: 'bob', content: 'un deuxième message' },
        ]}
      />,
    );
    expect(screen.getByText('worker')).toBeTruthy();
    expect(screen.getByText('ghost')).toBeTruthy();
    expect(screen.getAllByText(/actif/).length).toBeGreaterThan(0);
    expect(screen.getByText(/bonjour depuis le forum/)).toBeTruthy();
    expect(screen.getByText('alice')).toBeTruthy();
  });

  it('anime le lien quand un agent écrit dans le forum', () => {
    const baseView = {
      agents: {
        worker: {
          handle: 'worker',
          state: 'active',
          mission_satisfied: false,
          occupancy: 10,
          color: 'cyan',
        },
      },
    };
    const first = [{ seq: 1, author: 'alice', content: 'bonjour' }];
    const { rerender, container } = render(<Scene2D view={baseView} forum={first} />);
    expect(container.querySelector('.scene-link-active')).toBeNull();
    rerender(
      <Scene2D
        view={baseView}
        forum={[...first, { seq: 2, author: 'worker', content: 'nouveau' }]}
      />,
    );
    expect(container.querySelector('.scene-link-active.post')).toBeTruthy();
    expect(container.querySelector('.scene-agent.flow-post')).toBeTruthy();
  });

  it('coupe le lien de lecture quand l’agent s’endort (fin d’activation)', () => {
    const active = {
      handle: 'worker',
      state: 'active',
      last_action: 'pense',
      tool: '',
      color: 'cyan',
    };
    const { rerender, container } = render(
      <Scene2D view={{ agents: { worker: active } }} forum={[]} />,
    );
    rerender(
      <Scene2D
        view={{
          agents: {
            worker: {
              ...active,
              last_action: 'read_forum → 2 message(s)',
              tool: 'read_forum',
            },
          },
        }}
        forum={[]}
      />,
    );
    expect(container.querySelector('.scene-link-active.read')).toBeTruthy();
    // L'agent s'endort : le flux doit s'arrêter immédiatement (pas de traîne 1,3 s).
    rerender(
      <Scene2D
        view={{
          agents: {
            worker: {
              ...active,
              state: 'waiting_timer',
              last_action: 'arrêt yield',
              tool: 'read_forum',
            },
          },
        }}
        forum={[]}
      />,
    );
    expect(container.querySelector('.scene-link-active')).toBeNull();
    expect(container.querySelector('.scene-agent.flow-read')).toBeNull();
  });

  it('coupe le lien d’écriture quand l’agent s’endort', () => {
    const active = {
      handle: 'worker',
      state: 'active',
      color: 'cyan',
      mission_satisfied: false,
      occupancy: 10,
    };
    const first = [{ seq: 1, author: 'alice', content: 'bonjour' }];
    const { rerender, container } = render(
      <Scene2D view={{ agents: { worker: active } }} forum={first} />,
    );
    rerender(
      <Scene2D
        view={{ agents: { worker: active } }}
        forum={[...first, { seq: 2, author: 'worker', content: 'nouveau' }]}
      />,
    );
    expect(container.querySelector('.scene-link-active.post')).toBeTruthy();
    rerender(
      <Scene2D
        view={{ agents: { worker: { ...active, state: 'waiting_timer' } } }}
        forum={[...first, { seq: 2, author: 'worker', content: 'nouveau' }]}
      />,
    );
    expect(container.querySelector('.scene-link-active')).toBeNull();
    expect(container.querySelector('.scene-agent.flow-post')).toBeNull();
  });

  it('élague l’affichage du forum en gardant le compte exact', () => {
    const many = Array.from({ length: 100 }, (_, index) => ({
      seq: index + 1,
      author: 'brouhaha',
      content: `message ${index + 1}`,
    }));
    const { container } = render(<Scene2D view={{ agents: {} }} forum={many} />);
    expect(screen.getByText(/100 message/)).toBeTruthy();
    expect(screen.getByText(/derniers 40/)).toBeTruthy();
    const rows = container.querySelectorAll('.scene-forum-msg');
    expect(rows.length).toBe(40);
    expect(rows[0].textContent).toContain('message 61');
    expect(rows[39].textContent).toContain('message 100');
  });

  it('anime le lien quand un agent lit le forum', () => {
    const base = {
      handle: 'worker',
      state: 'active',
      last_action: 'pense',
      tool: '',
      color: 'cyan',
    };
    const { rerender, container } = render(
      <Scene2D view={{ agents: { worker: base } }} forum={[]} />,
    );
    rerender(
      <Scene2D
        view={{
          agents: {
            worker: {
              ...base,
              last_action: 'read_forum → 3 message(s)',
              tool: 'read_forum',
            },
          },
        }}
        forum={[]}
      />,
    );
    expect(container.querySelector('.scene-link-active.read')).toBeTruthy();
    expect(container.querySelector('.scene-agent.flow-read')).toBeTruthy();
  });
});

describe('Scene2D — géométrie des agents (3+)', () => {
  it('colle les colonnes latérales au forum sans débordement horizontal', () => {
    const dims = { nodeW: 240, forumW: 360, gap: 28 };
    for (const width of [1000, 1200, 1600]) {
      const slots = layoutSlots(3, width, 800, dims);
      const xs = slots.map((slot) => (slot.x / 100) * width);
      const centerX = width / 2;
      const forumLeft = centerX - dims.forumW / 2;
      const forumRight = centerX + dims.forumW / 2;
      // Aucune boîte ne déborde du plateau (marge de sécurité de 8 px).
      expect(xs[1] - dims.nodeW / 2).toBeGreaterThanOrEqual(8 - 0.001);
      expect(xs[2] + dims.nodeW / 2).toBeLessThanOrEqual(width - 8 + 0.001);
      // Écart constant de 28 px avec le forum (pas de boîtes perdues aux extrémités).
      expect(forumLeft - (xs[1] + dims.nodeW / 2)).toBeCloseTo(dims.gap, 5);
      expect(xs[2] - dims.nodeW / 2 - forumRight).toBeCloseTo(dims.gap, 5);
    }
  });

  it('place les 3 agents près du forum (plus de x=10 % / 90 %) et les 8 sans débord', () => {
    const view = {
      agents: Object.fromEntries(
        ['a', 'b', 'c'].map((handle) => [
          handle,
          { handle, state: 'active', color: 'cyan' },
        ]),
      ),
    };
    const { container } = render(<Scene2D view={view} forum={[]} />);
    const boxes = [...container.querySelectorAll('.scene-agent')];
    expect(boxes).toHaveLength(3);
    const lefts = boxes.map((box) => parseFloat(box.style.left));
    const left = (lefts.find((value) => value < 50) / 100) * 1200;
    const right = (lefts.find((value) => value > 50) / 100) * 1200;
    // Lignes horizontales ≈ longueur des lignes verticales : écart de 104 px
    // entre la boîte et le forum (géométrie nominale 1200×800).
    expect(600 - 180 - (left + 120)).toBeCloseTo(104, 1);
    expect(right - 120 - (600 + 180)).toBeCloseTo(104, 1);
    // 8 agents : tout reste dans [8 px, largeur - 8 px] à la géométrie nominale.
    const eight = layoutSlots(8, 1200, 800, { nodeW: 240, forumW: 360, gap: 104 });
    for (const slot of eight) {
      const center = (slot.x / 100) * 1200;
      expect(center - 120).toBeGreaterThanOrEqual(7.999);
      expect(center + 120).toBeLessThanOrEqual(1192.001);
    }
  });
  it('dispose les 10 agents en 3 lignes (4 + 2/forum + 4) sans débord', () => {
    const dims = { nodeW: 240, forumW: 360, gap: 104 };
    for (const width of [1200, 1000]) {
      const nodeW = width <= 1100 ? 200 : dims.nodeW;
      const slots = layoutSlots(10, width, 800, {
        ...dims,
        nodeW,
      });
      expect(slots).toHaveLength(10);
      const top = slots.slice(0, 4);
      const middle = slots.slice(4, 6);
      const bottom = slots.slice(6, 10);
      expect(top.every((slot) => slot.y < 50)).toBe(true);
      expect(middle.map((slot) => slot.y)).toEqual([50, 50]);
      expect(middle[0].x).toBeLessThan(50);
      expect(middle[1].x).toBeGreaterThan(50);
      expect(bottom.every((slot) => slot.y > 50)).toBe(true);
      // Mêmes colonnes en haut et en bas (4 boîtes alignées).
      expect(top.map((slot) => slot.x)).toEqual(bottom.map((slot) => slot.x));
      for (const slot of slots) {
        const center = (slot.x / 100) * width;
        expect(center - nodeW / 2).toBeGreaterThanOrEqual(7.999);
        expect(center + nodeW / 2).toBeLessThanOrEqual(width - 7.999);
      }
    }
  });

  it('rend les dix agents de l’arène dans la scène', () => {
    const view = {
      agents: Object.fromEntries(
        Array.from({ length: 10 }, (_, index) => {
          const handle = `agent-${String(index + 1).padStart(2, '0')}`;
          return [handle, { handle, role: 'Rôle', state: 'active', color: 'cyan' }];
        }),
      ),
    };
    const { container } = render(<Scene2D view={view} forum={[]} />);
    expect(container.querySelectorAll('.scene-agent')).toHaveLength(10);
  });
});

describe('Scene2D — badges d’agent', () => {
  it('garde les 3 badges sur une ligne, libellés compacts et tooltips distincts', () => {
    const view = {
      agents: {
        worker: {
          handle: 'worker',
          role: 'Exécutant',
          color: 'cyan',
          state: 'waiting_timer',
          stopped_reason: 'yield',
          next_wake_in_s: 10,
          tier: 'NORMAL',
          occupancy: 12345,
          artifact_seen: true,
          mission_satisfied: false,
        },
      },
    };
    const { container } = render(<Scene2D view={view} forum={[]} />);
    const article = container.querySelector('.scene-agent');
    expect(article.hasAttribute('title')).toBe(false);
    fireEvent.focus(article);
    expect(screen.getByRole('tooltip').textContent).toBe('worker — Exécutant');
    fireEvent.keyDown(document, { key: 'Escape' });
    const badges = [...container.querySelectorAll('.scene-badge')];
    expect(badges.map((badge) => badge.textContent)).toEqual([
      'NORMAL',
      'réveil',
      'non ok',
    ]);
    expect(container.querySelectorAll('.scene-badge-label')).toHaveLength(3);
    const titles = badges.map((badge) => {
      fireEvent.focus(badge);
      const text = screen.getByRole('tooltip').textContent;
      fireEvent.keyDown(document, { key: 'Escape' });
      return text;
    });
    expect(new Set(titles).size).toBe(3);
    expect(titles[0]).toContain("Palier d'occupation");
    expect(titles[0]).toContain('12345');
    expect(titles[1]).toBe(
      'État : réveil programmé — arrêt yield — prochain réveil dans 10 s',
    );
    expect(titles[2]).toMatch(/Mission non satisfaite/);
  });

  it('des tooltips exploitables selon l’état et la mission', () => {
    expect(stateTitle({ state: 'dead', death_cause: 'max_wakes' })).toBe(
      'État : mort — cause : max_wakes',
    );
    expect(stateTitle({ state: 'active' })).toBe('État : actif — activation en cours');
    expect(missionTitle({ artifact_seen: false })).toBe(
      'Mission : aucun artefact observé',
    );
    expect(missionTitle({ artifact_seen: true, mission_satisfied: true })).toBe(
      'Mission satisfaite — artefact conforme observé',
    );
  });
});

describe('Scene2D — compte à rebours du réveil', () => {
  const waitingAgent = {
    handle: 'worker',
    role: 'Exécutant',
    color: 'cyan',
    state: 'waiting_timer',
    stopped_reason: 'yield',
    next_wake_in_s: 25,
    next_wake_at: '2026-12-20T10:17:09+00:00',
    tier: 'NORMAL',
    occupancy: 10,
    artifact_seen: true,
    mission_satisfied: false,
  };
  const view = { agents: { worker: waitingAgent } };

  it('compte à rebours live quand le run est actif, plafonné à 0 (imminent)', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-20T10:16:44+00:00'));
    const { container, unmount } = render(<Scene2D view={view} forum={[]} active />);
    const stateBadge = () => container.querySelectorAll('.scene-badge')[1];
    const stateTooltip = () => {
      fireEvent.focus(stateBadge());
      const text = screen.getByRole('tooltip').textContent;
      fireEvent.keyDown(document, { key: 'Escape' });
      return text;
    };
    expect(stateBadge().textContent).toBe('réveil 25 s');
    expect(stateTooltip()).toBe(
      'État : réveil programmé — arrêt yield — prochain réveil prévu dans 25 s',
    );
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(stateBadge().textContent).toBe('réveil 22 s');
    // Passage 10 → 9 : le compteur vit dans un span à largeur fixe (min 2ch).
    const countdown = stateBadge().querySelector('.scene-countdown');
    expect(countdown).toBeTruthy();
    expect(countdown.textContent).toBe('22');
    act(() => {
      vi.advanceTimersByTime(14000);
    });
    expect(stateBadge().textContent).toBe('réveil 8 s');
    expect(stateBadge().querySelector('.scene-countdown').textContent).toBe('8');
    act(() => {
      vi.advanceTimersByTime(16000);
    });
    expect(stateBadge().textContent).toBe('réveil 0 s');
    expect(stateTooltip()).toContain('réveil imminent');
    unmount();
  });

  it('en replay / run terminé, la durée reste figée (pas de faux décompte)', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-20T10:16:44+00:00'));
    const { container } = render(<Scene2D view={view} forum={[]} />);
    const stateBadge = () => container.querySelectorAll('.scene-badge')[1];
    const stateTooltip = () => {
      fireEvent.focus(stateBadge());
      const text = screen.getByRole('tooltip').textContent;
      fireEvent.keyDown(document, { key: 'Escape' });
      return text;
    };
    expect(stateBadge().textContent).toBe('réveil');
    expect(stateTooltip()).toBe(
      'État : réveil programmé — arrêt yield — prochain réveil dans 25 s',
    );
    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(stateBadge().textContent).toBe('réveil');
    expect(stateTooltip()).toBe(
      'État : réveil programmé — arrêt yield — prochain réveil dans 25 s',
    );
  });
});

describe('Scene2D — chevron de direction des flux', () => {
  const dims = { nodeW: 240, forumW: 360, forumH: 180, nodeH: 140, gap: 104 };

  it('oriente le chevron : write vers le forum, read vers l’agent', () => {
    // Agent à gauche du forum (centre 600, 400 sur 1200×800), boîte 240×140.
    const leftSlot = { x: (196 / 1200) * 100, y: 50 };
    const write = chevronAnchor(leftSlot, 1200, 800, dims, 'post');
    const read = chevronAnchor(leftSlot, 1200, 800, dims, 'read');
    // Centré dans l'espace visible : bord boîte 316, bord forum 420 → 368.
    expect(write.x).toBeCloseTo(368, 5);
    expect(write.y).toBeCloseTo(384, 5); // ligne horizontale → AU-DESSUS (400 - 16)
    expect(write.angle).toBeCloseTo(0, 5); // vers la droite = forum
    expect(read.x).toBeCloseTo(368, 5);
    expect(read.y).toBeCloseTo(384, 5);
    expect(read.angle).toBeCloseTo(180, 5); // vers la gauche = agent
    // Agent au-dessus du forum : write vers le bas, read vers le haut.
    const topWrite = chevronAnchor({ x: 50, y: 18 }, 1200, 800, dims, 'post');
    const topRead = chevronAnchor({ x: 50, y: 18 }, 1200, 800, dims, 'read');
    // Centré : bas boîte 214, haut forum 310 → 262 ; verticale → À DROITE (600 + 16).
    expect(topWrite.x).toBeCloseTo(616, 5);
    expect(topWrite.y).toBeCloseTo(262, 5);
    expect(topWrite.angle).toBeCloseTo(90, 5);
    expect(topRead.angle).toBeCloseTo(-90, 5);
  });

  it('affiche le chevron pendant un flux et le retire à la fin', () => {
    const active = {
      handle: 'worker',
      state: 'active',
      last_action: 'pense',
      tool: '',
      color: 'cyan',
    };
    const { rerender, container } = render(
      <Scene2D view={{ agents: { worker: active } }} forum={[]} />,
    );
    expect(container.querySelector('.scene-chevron')).toBeNull();
    rerender(
      <Scene2D
        view={{
          agents: {
            worker: {
              ...active,
              last_action: 'read_forum → 2 message(s)',
              tool: 'read_forum',
            },
          },
        }}
        forum={[]}
      />,
    );
    const readChevron = container.querySelector('.scene-chevron.read');
    expect(readChevron).toBeTruthy();
    expect(readChevron.style.getPropertyValue('--chevron-angle')).toMatch(/deg$/);
    // Sommeil : le flux (et son chevron) s'arrêtent immédiatement.
    rerender(
      <Scene2D
        view={{
          agents: {
            worker: {
              ...active,
              state: 'waiting_timer',
              last_action: 'arrêt yield',
              tool: 'read_forum',
            },
          },
        }}
        forum={[]}
      />,
    );
    expect(container.querySelector('.scene-chevron')).toBeNull();
  });
});

describe('Scene2D — agent mort mis en évidence', () => {
  it('pose un voile translucide et une classe dédiée sur la carte', () => {
    const { container } = render(
      <Scene2D
        view={{
          agents: {
            ghost: {
              handle: 'ghost',
              state: 'dead',
              death_cause: 'max_wakes',
              occupancy: 0,
              color: 'magenta',
            },
            worker: {
              handle: 'worker',
              state: 'active',
              occupancy: 10,
              color: 'cyan',
            },
          },
        }}
        forum={[]}
      />,
    );
    const dead = container.querySelector('.scene-agent.dead');
    expect(dead).toBeTruthy();
    expect(dead.querySelector('.dead-veil').textContent).toContain('mort');
    expect(dead.querySelector('.dead-veil').textContent).toContain('max_wakes');
    expect(container.querySelectorAll('.dead-veil')).toHaveLength(1);
  });
});

describe('Scene2D — flux concurrents (PRD-024/T06)', () => {
  it('anime plusieurs flux simultanément et éteint chaque agent indépendamment', () => {
    const agent = (handle, color) => ({
      handle,
      state: 'active',
      last_action: 'pense',
      tool: '',
      color,
      occupancy: 10,
      mission_satisfied: false,
      artifact_seen: false,
    });
    const first = { agents: { a: agent('a', 'cyan'), b: agent('b', 'magenta') } };
    const { rerender, container } = render(<Scene2D view={first} forum={[]} />);
    const reading = {
      agents: {
        a: {
          ...first.agents.a,
          last_action: 'read_forum → 2 message(s)',
          tool: 'read_forum',
        },
        b: {
          ...first.agents.b,
          last_action: 'read_forum → 1 message(s)',
          tool: 'read_forum',
        },
      },
    };
    rerender(<Scene2D view={reading} forum={[]} />);
    expect(container.querySelectorAll('.scene-link-active.read')).toHaveLength(2);
    expect(container.querySelectorAll('.scene-chevron.read')).toHaveLength(2);
    expect(container.querySelectorAll('.scene-agent.flow-read')).toHaveLength(2);
    // Un agent s'endort : seul son flux s'éteint, l'autre continue.
    rerender(
      <Scene2D
        view={{
          agents: {
            a: { ...reading.agents.a, state: 'waiting_timer' },
            b: reading.agents.b,
          },
        }}
        forum={[]}
      />,
    );
    expect(container.querySelectorAll('.scene-link-active.read')).toHaveLength(1);
    expect(container.querySelectorAll('.scene-chevron.read')).toHaveLength(1);
    expect(container.querySelectorAll('.scene-agent.flow-read')).toHaveLength(1);
    expect(
      container.querySelector('.scene-agent.flow-read .scene-name').textContent,
    ).toBe('b');
  });
});

describe('Scene2D — réponse agent et loupe historique (PRD-030/T01)', () => {
  it('affiche la dernière réponse (ou le placeholder) sous la pensée', () => {
    const { container } = render(
      <Scene2D
        view={{
          agents: {
            worker: {
              handle: 'worker',
              state: 'active',
              occupancy: 0,
              color: 'cyan',
              thought: 'je réfléchis',
              content: 'réponse finale visible',
              tool: 'read_forum',
              result: '2 messages',
            },
            empty: {
              handle: 'empty',
              state: 'attente',
              occupancy: 0,
              color: 'magenta',
              thought: '',
              content: '',
            },
          },
        }}
        forum={[]}
      />,
    );
    const cards = [...container.querySelectorAll('.scene-agent')];
    expect(cards).toHaveLength(2);
    const worker = cards.find(
      (card) => card.querySelector('.scene-name').textContent === 'worker',
    );
    expect(worker.querySelector('.scene-thought').textContent).toContain(
      'je réfléchis',
    );
    expect(worker.querySelector('.scene-answer').textContent).toContain(
      'réponse finale visible',
    );
    expect(worker.querySelector('.scene-tool').textContent).toContain('read_forum');
    const empty = cards.find(
      (card) => card.querySelector('.scene-name').textContent === 'empty',
    );
    expect(empty.querySelector('.scene-answer').textContent).toBe('—');
  });

  it('désactive la loupe sans run sélectionné', () => {
    render(
      <Scene2D
        view={{
          agents: {
            worker: { handle: 'worker', state: 'active', occupancy: 0, color: 'cyan' },
          },
        }}
        forum={[]}
      />,
    );
    expect(screen.getByRole('button', { name: 'Historique de worker' }).disabled).toBe(
      true,
    );
  });

  it('ouvre la modal historique depuis la loupe avec les props du run', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve({
        ok: true,
        json: async () => ({
          agent: 'worker',
          activations: [
            {
              activation_id: 'worker#1',
              kind: 'init',
              wake: 0,
              entries: [{ kind: 'brief', turn: 1, content: 'Brief scène' }],
            },
          ],
        }),
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    render(
      <Scene2D
        view={{
          agents: {
            worker: {
              handle: 'worker',
              role: 'Exécutant',
              state: 'active',
              occupancy: 0,
              color: 'cyan',
            },
          },
        }}
        forum={[]}
        testId="TEST-1"
        runName="run-1"
        agents={[{ handle: 'worker', role: 'Exécutant', color: 'cyan' }]}
        historyRefreshKeys={{ worker: 2 }}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Historique de worker' }));
    expect(
      await screen.findByRole('dialog', { name: 'Historique de worker' }),
    ).toBeTruthy();
    expect(await screen.findByText('Brief scène')).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/runs/TEST-1/run-1/agents/worker/history',
    );
    fireEvent.click(screen.getByRole('button', { name: "Fermer l'historique" }));
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Historique de worker' })).toBeNull(),
    );
  });
});

describe('Scene2D — géométrie avec cartes hautes (PRD-030/T02)', () => {
  function dimsFor(width, nodeH) {
    return {
      nodeW: width <= 1100 ? 200 : 240,
      forumW: width <= 1100 ? 320 : 360,
      forumH: 180,
      nodeH,
      gap: 104,
    };
  }

  function rect(cx, cy, w, h) {
    return {
      left: cx - w / 2,
      right: cx + w / 2,
      top: cy - h / 2,
      bottom: cy + h / 2,
    };
  }

  function overlaps(a, b) {
    const eps = 0.001;
    return (
      a.left < b.right - eps &&
      a.right > b.left + eps &&
      a.top < b.bottom - eps &&
      a.bottom > b.top + eps
    );
  }

  it('garde toutes les cartes dans le plateau, sans chevauchement forum/rangées', () => {
    const counts = [1, 2, 3, 4, 5, 6, 8, 10];
    for (const count of counts) {
      for (const width of [1000, 1200, 1600]) {
        for (const height of [600, 800]) {
          for (const nodeH of [170, 190]) {
            const dims = dimsFor(width, nodeH);
            const slots = layoutSlots(count, width, height, dims);
            expect(slots).toHaveLength(count);
            const cards = slots.map((slot) =>
              rect((slot.x / 100) * width, (slot.y / 100) * height, dims.nodeW, nodeH),
            );
            for (const card of cards) {
              expect(card.left).toBeGreaterThanOrEqual(8 - 0.001);
              expect(card.right).toBeLessThanOrEqual(width - 8 + 0.001);
              expect(card.top).toBeGreaterThanOrEqual(8 - 0.001);
              expect(card.bottom).toBeLessThanOrEqual(height - 8 + 0.001);
            }
            const forum = rect(width / 2, height / 2, dims.forumW, dims.forumH);
            for (const card of cards) {
              expect(overlaps(card, forum)).toBe(false);
            }
            for (let i = 0; i < cards.length; i += 1) {
              for (let j = i + 1; j < cards.length; j += 1) {
                expect(overlaps(cards[i], cards[j])).toBe(false);
              }
            }
          }
        }
      }
    }
  });

  it('calcule la hauteur minimale requise pour les rangées de cartes', () => {
    expect(requiredSceneHeight(0)).toBe(0);
    expect(requiredSceneHeight(10, { nodeH: 170, forumH: 180 })).toBe(568);
    expect(requiredSceneHeight(10, { nodeH: 190, forumH: 180 })).toBe(618);
    expect(requiredSceneHeight(10, { nodeH: 200, forumH: 180 })).toBeGreaterThan(600);
    const { container } = render(
      <Scene2D
        view={{
          agents: {
            worker: { handle: 'worker', state: 'active', occupancy: 0 },
          },
        }}
        forum={[]}
      />,
    );
    expect(
      parseFloat(container.querySelector('.scene-stage').style.minHeight),
    ).toBeGreaterThanOrEqual(600);
  });

  it('conserve les positions nominales à 800 px et les colonnes collées au forum', () => {
    const dims = dimsFor(1200, 170);
    const slots = layoutSlots(10, 1200, 800, dims);
    expect(slots.slice(0, 4).map((slot) => slot.y)).toEqual([13, 13, 13, 13]);
    expect(slots.slice(4, 6).map((slot) => slot.y)).toEqual([50, 50]);
    expect(slots.slice(6, 10).map((slot) => slot.y)).toEqual([87, 87, 87, 87]);
    const three = layoutSlots(3, 1200, 800, dims);
    const xs = three.map((slot) => (slot.x / 100) * 1200);
    const forumLeft = 600 - dims.forumW / 2;
    const forumRight = 600 + dims.forumW / 2;
    expect(forumLeft - (xs[1] + dims.nodeW / 2)).toBeCloseTo(dims.gap, 5);
    expect(xs[2] - dims.nodeW / 2 - forumRight).toBeCloseTo(dims.gap, 5);
  });
});

describe('Scene2D — transitions CoT/réponse partagées (PRD-030/T03)', () => {
  const base = {
    handle: 'worker',
    state: 'active',
    occupancy: 0,
    color: 'cyan',
    thought: '',
    content: '',
  };
  const view = (thought, content) => ({
    agents: { worker: { ...base, thought, content } },
  });

  it('anime la sortie de l’ancienne valeur et l’entrée de la nouvelle', () => {
    vi.useFakeTimers();
    try {
      const { container, rerender } = render(
        <Scene2D view={view('ancienne pensée', 'ancienne réponse')} forum={[]} />,
      );
      expect(container.querySelector('.message-leaving')).toBeNull();
      expect(container.querySelector('.message-entering')).toBeNull();
      rerender(
        <Scene2D view={view('nouvelle pensée', 'nouvelle réponse')} forum={[]} />,
      );
      const leaving = [...container.querySelectorAll('.message-leaving')];
      expect(leaving.map((el) => el.textContent)).toEqual(
        expect.arrayContaining(['ancienne pensée', 'ancienne réponse']),
      );
      const currents = [...container.querySelectorAll('.message-current')];
      expect(currents.map((el) => el.textContent)).toEqual(
        expect.arrayContaining(['nouvelle pensée', 'nouvelle réponse']),
      );
      expect(container.querySelectorAll('.message-entering')).toHaveLength(2);
      act(() => {
        vi.advanceTimersByTime(300);
      });
      expect(container.querySelector('.message-leaving')).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it('n’anime ni au montage ni sur une valeur identique', () => {
    const { container, rerender } = render(
      <Scene2D view={view('stable', 'stable réponse')} forum={[]} />,
    );
    expect(container.querySelector('.message-leaving')).toBeNull();
    expect(container.querySelector('.message-entering')).toBeNull();
    rerender(<Scene2D view={view('stable', 'stable réponse')} forum={[]} />);
    expect(container.querySelector('.message-leaving')).toBeNull();
    expect(container.querySelector('.message-entering')).toBeNull();
  });

  it('respecte prefers-reduced-motion', () => {
    const original = window.matchMedia;
    window.matchMedia = vi.fn(() => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    try {
      const { container, rerender } = render(
        <Scene2D view={view('avant', 'avant réponse')} forum={[]} />,
      );
      rerender(<Scene2D view={view('après', 'après réponse')} forum={[]} />);
      expect(container.querySelector('.message-leaving')).toBeNull();
      expect(container.querySelector('.message-entering')).toBeNull();
      expect(container.textContent).toContain('après');
      expect(container.textContent).toContain('après réponse');
    } finally {
      if (original) window.matchMedia = original;
      else delete window.matchMedia;
    }
  });
});

describe('Scene2D — rafraîchissement live de la modal (PRD-030/T04)', () => {
  it('rafraîchit la modal ouverte sur nouveaux événements (débounce)', async () => {
    let calls = 0;
    const fetchMock = vi.fn(() => {
      calls += 1;
      const label = `Message ${calls}`;
      return Promise.resolve({
        ok: true,
        json: async () => ({
          agent: 'worker',
          activations: [
            {
              activation_id: 'worker#1',
              kind: 'init',
              wake: 0,
              entries: [{ kind: 'thought', turn: 1, content: label }],
            },
          ],
        }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);
    const scene = {
      view: {
        agents: {
          worker: {
            handle: 'worker',
            role: '',
            state: 'active',
            occupancy: 0,
            color: 'cyan',
          },
        },
      },
      forum: [],
      testId: 'T',
      runName: 'r',
      agents: [{ handle: 'worker', role: '', color: 'cyan' }],
    };
    const { rerender } = render(
      <Scene2D {...scene} historyRefreshKeys={{ worker: 0 }} />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Historique de worker' }));
    await waitFor(() => expect(screen.getByText('Message 1')).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledTimes(1);
    // Rafale de mises à jour : un seul refetch débouncé.
    rerender(<Scene2D {...scene} historyRefreshKeys={{ worker: 1 }} />);
    rerender(<Scene2D {...scene} historyRefreshKeys={{ worker: 2 }} />);
    await waitFor(() => expect(screen.getByText('Message 2')).toBeTruthy(), {
      timeout: 1000,
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
