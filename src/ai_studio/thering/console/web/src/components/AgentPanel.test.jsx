import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AgentPanel from './AgentPanel.jsx';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('AgentPanel', () => {
  it('affiche le handle, la pensée et la mission', () => {
    render(
      <AgentPanel
        agent={{
          handle: 'worker',
          role: 'Exécutant',
          color: 'cyan',
          state: 'active',
          occupancy: 12,
          tier: 'NORMAL',
          wakes: 1,
          tokens: 15,
          thought: 'je pense',
          content: 'réponse finale',
          tool: 'read_forum',
          result: '3 messages',
          artifact_seen: true,
          mission_satisfied: true,
          artifact_changes: 0,
          feed: [],
        }}
      />,
    );
    expect(screen.getByText('worker')).toBeTruthy();
    expect(screen.getByText(/je pense/)).toBeTruthy();
    expect(screen.getByText(/réponse finale/)).toBeTruthy();
    expect(screen.getByText(/satisfaite/)).toBeTruthy();
  });

  it('affiche provider/modèle/thinking archivés du run (replay)', () => {
    render(
      <AgentPanel
        agent={{
          handle: 'worker',
          state: 'active',
          occupancy: 0,
          feed: [],
          provider: 'polystrata',
          model: 'modele-supprime',
          requested_model: 'alias',
          thinking: 'high',
        }}
      />,
    );
    expect(
      screen.getByText(
        /polystrata\/modele-supprime \(demandé alias\) · thinking high/,
      ),
    ).toBeTruthy();
  });

  it('sépare visuellement les sections pensée/réponse/outil', () => {
    const { container } = render(
      <AgentPanel
        agent={{
          handle: 'worker',
          state: 'active',
          occupancy: 0,
          thought: 'pensée',
          content: 'réponse',
          tool: 'read_forum',
          result: 'ok',
          feed: [],
        }}
      />,
    );
    expect(container.querySelectorAll('.row.agent-section')).toHaveLength(3);
  });

  it('sépare la pensée (CoT) de la réponse finale', () => {
    const { container } = render(
      <AgentPanel
        agent={{
          handle: 'worker',
          state: 'active',
          occupancy: 0,
          thought: '',
          content: 'Réponse visible sans CoT',
          feed: [],
        }}
      />,
    );
    expect(container.querySelector('.thought').textContent).toContain(
      'aucune réflexion',
    );
    expect(container.querySelector('.answer').textContent).toContain(
      'Réponse visible sans CoT',
    );
  });

  it('affiche le compte à rebours du réveil en live (et pas en replay)', () => {
    const waiting = {
      handle: 'worker',
      state: 'waiting_timer',
      stopped_reason: 'yield',
      next_wake_at: '2026-12-20T10:17:09+00:00',
      next_wake_in_s: 25,
      occupancy: 10,
      feed: [],
    };
    const now = Date.parse('2026-12-20T10:16:44+00:00');
    const { rerender, container } = render(
      <AgentPanel agent={waiting} live now={now} />,
    );
    expect(container.querySelector('.agent-countdown').textContent).toBe('25 s');
    expect(container.textContent).toContain('réveil programmé');
    rerender(<AgentPanel agent={waiting} live={false} now={now} />);
    expect(container.querySelector('.agent-countdown')).toBeNull();
  });

  it('limite la pensée et la fait défiler en bas quand elle s’allonge', () => {
    const base = {
      handle: 'worker',
      state: 'active',
      occupancy: 0,
      feed: [],
    };
    const { rerender, container } = render(
      <AgentPanel agent={{ ...base, thought: 'ligne 1' }} />,
    );
    const thought = container.querySelector('.thought');
    Object.defineProperty(thought, 'scrollHeight', { value: 300, configurable: true });
    Object.defineProperty(thought, 'clientHeight', { value: 120, configurable: true });
    rerender(<AgentPanel agent={{ ...base, thought: 'ligne 1\nligne 2' }} />);
    expect(thought.scrollTop).toBe(300);
    // L'opérateur remonte lire : la suite ne le ramène pas de force en bas.
    thought.scrollTop = 10;
    fireEvent.scroll(thought);
    rerender(
      <AgentPanel agent={{ ...base, thought: 'ligne 1\nligne 2\nligne 3' }} />,
    );
    expect(thought.scrollTop).toBe(10);
  });

  it('marque un agent mort d’un voile translucide', () => {
    const { container } = render(
      <AgentPanel
        agent={{
          handle: 'ghost',
          state: 'dead',
          death_cause: 'tokens',
          occupancy: 0,
          feed: [],
        }}
      />,
    );
    expect(container.querySelector('.agent.dead')).toBeTruthy();
    const veil = container.querySelector('.dead-veil');
    expect(veil).toBeTruthy();
    expect(veil.textContent).toContain('mort');
    expect(veil.textContent).toContain('tokens');
  });
});


describe('AgentPanel — historique agent (PRD-029/T02)', () => {
  it('ouvre la modal historique depuis la loupe', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: async () => ({
            agent: 'worker',
            activations: [
              {
                activation_id: 'worker#1',
                kind: 'init',
                wake: 0,
                entries: [
                  { kind: 'brief', turn: 1, content: 'Brief de départ' },
                ],
              },
            ],
          }),
        }),
      ),
    );
    render(
      <AgentPanel
        agent={{
          handle: 'worker',
          state: 'active',
          occupancy: 0,
          feed: [],
        }}
        testId="TEST-1"
        runName="run-1"
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Historique de worker' }));
    expect(
      await screen.findByRole('dialog', { name: 'Historique de worker' }),
    ).toBeTruthy();
    expect(await screen.findByText('Brief de départ')).toBeTruthy();
  });

  it('désactive la loupe sans run sélectionné', () => {
    render(
      <AgentPanel
        agent={{ handle: 'worker', state: 'active', occupancy: 0, feed: [] }}
      />,
    );
    expect(
      screen.getByRole('button', { name: 'Historique de worker' }).disabled,
    ).toBe(true);
  });
});


describe('AgentPanel — transitions CoT/réponse (PRD-029/T03)', () => {
  const base = { handle: 'worker', state: 'active', occupancy: 0, feed: [] };

  it('anime la sortie de l’ancienne valeur et l’entrée de la nouvelle', () => {
    vi.useFakeTimers();
    try {
      const { container, rerender } = render(
        <AgentPanel
          agent={{
            ...base,
            thought: 'ancienne pensée',
            content: 'ancienne réponse',
          }}
        />,
      );
      expect(container.querySelector('.message-leaving')).toBeNull();
      expect(container.querySelector('.message-entering')).toBeNull();
      rerender(
        <AgentPanel
          agent={{
            ...base,
            thought: 'nouvelle pensée',
            content: 'nouvelle réponse',
          }}
        />,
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
    const agent = { ...base, thought: 'stable', content: 'stable réponse' };
    const { container, rerender } = render(<AgentPanel agent={agent} />);
    expect(container.querySelector('.message-leaving')).toBeNull();
    expect(container.querySelector('.message-entering')).toBeNull();
    rerender(<AgentPanel agent={{ ...agent }} />);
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
        <AgentPanel
          agent={{ ...base, thought: 'avant', content: 'avant réponse' }}
        />,
      );
      rerender(
        <AgentPanel
          agent={{ ...base, thought: 'après', content: 'après réponse' }}
        />,
      );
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
