// biome-ignore-all lint/a11y/useValidAriaRole: prop métier `role` (rôle d'agent), pas un attribut ARIA
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AgentHistoryModal from './AgentHistoryModal.jsx';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LONG_THOUGHT = `CoT complète ${'réflexion '.repeat(30)}`;
const LONG_RESPONSE = `Réponse complète ${'contenu '.repeat(30)}`;
const LONG_RESULT = `Résultat d'outil ${'donnée '.repeat(30)}`;

const HISTORY = {
  agent: 'worker',
  activations: [
    {
      activation_id: 'worker#1',
      kind: 'init',
      wake: 0,
      stopped_reason: 'yield',
      entries: [
        { kind: 'brief', ts: 't0', turn: 1, content: 'Brief initial' },
        { kind: 'thought', ts: 't1', turn: 1, content: LONG_THOUGHT },
        {
          kind: 'tool',
          ts: 't2',
          turn: 2,
          name: 'read_forum',
          arguments: { limit: 2 },
          result: LONG_RESULT,
        },
        { kind: 'response', ts: 't3', turn: 2, content: LONG_RESPONSE },
        {
          kind: 'cancelled',
          ts: 't4',
          turn: 3,
          reason: 'timeout',
          content: 'CoT partiel',
        },
        { kind: 'error', ts: 't5', turn: 4, content: 'connexion refusée', retry: 1 },
      ],
    },
  ],
};

function stubFetch(payload, { reject = false } = {}) {
  const fetchMock = vi.fn(() =>
    reject
      ? Promise.reject(new Error('boom'))
      : Promise.resolve({ ok: true, json: async () => payload }),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('AgentHistoryModal', () => {
  it('charge et affiche les lignes repliables avec contenu complet au dépliage', async () => {
    const fetchMock = stubFetch(HISTORY);
    const { container } = render(
      <AgentHistoryModal
        testId="TEST-1"
        runName="run-1"
        handle="worker"
        role="Exécutant"
        onClose={() => {}}
      />,
    );
    expect(screen.getByRole('dialog', { name: 'Historique de worker' })).toBeTruthy();
    expect(screen.getByText(/Chargement de l’historique/)).toBeTruthy();
    await waitFor(() => expect(screen.getByText('Brief initial')).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/runs/TEST-1/run-1/agents/worker/history',
    );
    expect(screen.getByText(/Activation initiale/)).toBeTruthy();
    expect(screen.getByText(/arrêt yield/)).toBeTruthy();
    // Les contenus complets ne sont pas rendus tant que la ligne est repliée.
    expect(screen.queryByText(LONG_THOUGHT)).toBeNull();
    const thoughtButton = screen.getByRole('button', { name: /Pensée/ });
    expect(thoughtButton.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(thoughtButton);
    expect(thoughtButton.getAttribute('aria-expanded')).toBe('true');
    expect(container.textContent).toContain(LONG_THOUGHT);
    // Outil : arguments et résultat complets dépliables.
    const toolButton = screen.getByRole('button', { name: /Outil/ });
    fireEvent.click(toolButton);
    expect(container.textContent).toContain(LONG_RESULT);
    expect(container.textContent).toContain('"limit": 2');
    // Réponse, annulation et erreur.
    fireEvent.click(screen.getByRole('button', { name: /Réponse/ }));
    expect(container.textContent).toContain(LONG_RESPONSE);
    fireEvent.click(screen.getByRole('button', { name: /Annulé/ }));
    expect(container.textContent).toContain('CoT partiel');
    expect(container.textContent).toContain('connexion refusée');
    expect(container.textContent).toContain('tentative 1');
  });

  it('gère les états vide et erreur', async () => {
    stubFetch({ agent: 'worker', activations: [] });
    const { rerender } = render(
      <AgentHistoryModal testId="T" runName="r" handle="worker" onClose={() => {}} />,
    );
    await waitFor(() => expect(screen.getByText(/Aucun message/)).toBeTruthy());
    stubFetch(null, { reject: true });
    rerender(
      <AgentHistoryModal testId="T" runName="r2" handle="worker" onClose={() => {}} />,
    );
    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('boom'),
    );
  });

  it('se ferme via Échap, le bouton fermer et l’overlay', async () => {
    stubFetch(HISTORY);
    const onClose = vi.fn();
    const { container } = render(
      <AgentHistoryModal testId="T" runName="r" handle="worker" onClose={onClose} />,
    );
    await waitFor(() => expect(screen.getByText('Brief initial')).toBeTruthy());
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: "Fermer l'historique" }));
    expect(onClose).toHaveBeenCalledTimes(2);
    fireEvent.click(container.querySelector('.modal-overlay'));
    expect(onClose).toHaveBeenCalledTimes(3);
  });
});

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function historyPayload(label) {
  return {
    agent: 'worker',
    activations: [
      {
        activation_id: 'worker#1',
        kind: 'init',
        wake: 0,
        entries: [{ kind: 'thought', turn: 1, content: label }],
      },
    ],
  };
}

describe('AgentHistoryModal — rafraîchissement live (PRD-029/T04)', () => {
  it('ne refait pas de requête en replay (refreshKey initial stable)', async () => {
    const fetchMock = stubFetch(historyPayload('Initial'));
    render(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={4}
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(screen.getByText('Initial')).toBeTruthy());
    await sleep(260);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('débounce les rafales et ignore une réponse obsolète', async () => {
    const pending = [];
    const fetchMock = vi.fn(() => new Promise((resolve) => pending.push(resolve)));
    vi.stubGlobal('fetch', fetchMock);
    const { rerender } = render(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={0}
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    pending[0]({ ok: true, json: async () => historyPayload('Initial') });
    await waitFor(() => expect(screen.getByText('Initial')).toBeTruthy());

    // Rafale de mises à jour : un seul refetch débouncé.
    rerender(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={1}
        onClose={() => {}}
      />,
    );
    rerender(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={2}
        onClose={() => {}}
      />,
    );
    rerender(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={3}
        onClose={() => {}}
      />,
    );
    await sleep(240);
    expect(fetchMock).toHaveBeenCalledTimes(2);

    // Nouveau rafraîchissement pendant que le précédent est encore en vol.
    rerender(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        refreshKey={4}
        onClose={() => {}}
      />,
    );
    await sleep(240);
    expect(fetchMock).toHaveBeenCalledTimes(3);

    // La réponse la plus récente arrive d'abord, l'obsolète ensuite : ignorée.
    pending[2]({ ok: true, json: async () => historyPayload('Plus récent') });
    await waitFor(() => expect(screen.getByText('Plus récent')).toBeTruthy());
    pending[1]({ ok: true, json: async () => historyPayload('Obsolète') });
    await sleep(20);
    expect(screen.queryByText('Obsolète')).toBeNull();
    expect(screen.getByText('Plus récent')).toBeTruthy();
  });
});

describe('AgentHistoryModal — sélecteur d’agent (PRD-029 review IRL)', () => {
  it('affiche des badges pour moins de 5 agents et change d’agent au clic', async () => {
    const fetchMock = vi.fn((url) =>
      Promise.resolve({
        ok: true,
        json: async () => {
          const agent = String(url).includes('/agents/beta/') ? 'beta' : 'worker';
          return historyPayload(`Message ${agent}`);
        },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const agents = [
      { handle: 'worker', role: 'Exécutant', color: '#22d3ee' },
      { handle: 'beta', role: 'Analyste', color: '#f472b6' },
      { handle: 'gamma', role: '', color: '' },
    ];
    render(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="worker"
        role="Exécutant"
        agents={agents}
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(screen.getByText('Message worker')).toBeTruthy());
    const group = screen.getByRole('group', { name: "Choix de l'agent" });
    expect(group).toBeTruthy();
    expect(screen.queryByRole('combobox', { name: "Choix de l'agent" })).toBeNull();
    const workerBadge = screen.getByRole('button', { name: 'worker' });
    const betaBadge = screen.getByRole('button', { name: 'beta' });
    expect(workerBadge.getAttribute('aria-pressed')).toBe('true');
    expect(betaBadge.getAttribute('aria-pressed')).toBe('false');
    expect(workerBadge.querySelector('.agent-history-badge-dot')).toBeTruthy();
    expect(betaBadge.querySelector('.agent-history-badge-dot')).toBeTruthy();
    fireEvent.click(betaBadge);
    await waitFor(() => expect(screen.getByText('Message beta')).toBeTruthy());
    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).includes('/agents/beta/history'),
      ),
    ).toBe(true);
    expect(screen.getByRole('dialog', { name: 'Historique de beta' })).toBeTruthy();
    expect(betaBadge.getAttribute('aria-pressed')).toBe('true');
    expect(workerBadge.getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByText('Analyste')).toBeTruthy();
  });

  it('affiche un select à partir de 5 agents et change d’agent', async () => {
    const fetchMock = vi.fn((url) =>
      Promise.resolve({
        ok: true,
        json: async () => {
          const agent = String(url).includes('/agents/gamma/') ? 'gamma' : 'alpha';
          return historyPayload(`Message ${agent}`);
        },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const agents = ['alpha', 'beta', 'gamma', 'delta', 'epsilon'].map((handle) => ({
      handle,
      role: '',
    }));
    render(
      <AgentHistoryModal
        testId="T"
        runName="r"
        handle="alpha"
        agents={agents}
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(screen.getByText('Message alpha')).toBeTruthy());
    expect(screen.queryByRole('group', { name: "Choix de l'agent" })).toBeNull();
    const select = screen.getByRole('combobox', { name: "Choix de l'agent" });
    expect(select.getAttribute('data-value')).toBe('alpha');
    fireEvent.click(select);
    fireEvent.click(screen.getByRole('option', { name: 'gamma' }));
    await waitFor(() => expect(screen.getByText('Message gamma')).toBeTruthy());
    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).includes('/agents/gamma/history'),
      ),
    ).toBe(true);
    expect(screen.getByRole('dialog', { name: 'Historique de gamma' })).toBeTruthy();
  });
});
