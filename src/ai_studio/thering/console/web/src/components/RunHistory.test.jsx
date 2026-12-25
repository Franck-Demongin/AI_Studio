import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import RunHistory from './RunHistory.jsx';

afterEach(() => {
  cleanup();
});

function tooltipText(element) {
  fireEvent.focus(element);
  const tooltip = screen.getByRole('tooltip');
  const lines = [...tooltip.querySelectorAll('.tooltip-line')];
  const text = lines.length
    ? lines.map((line) => line.textContent).join('\n')
    : tooltip.textContent;
  fireEvent.keyDown(document, { key: 'Escape' });
  return text;
}

const runs = [
  {
    test_id: 'TEST-003',
    run: '20261220-0109_abc',
    dry_run: true,
    verdict: 'smoke',
    stopped_reason: 'timebox',
    agents: ['worker', 'ghost'],
    report: false,
  },
  {
    test_id: 'TEST-012',
    run: '20261219-2316_def',
    dry_run: false,
    verdict: 'not_evaluated',
    stopped_reason: 'all_dead',
    agents: ['guetteur'],
    report: true,
  },
  {
    test_id: 'TEST-OLD',
    run: '20261218-1200_old',
    dry_run: false,
    verdict: 'pass',
    stopped_reason: 'all_dead',
    agents: ['ancien'],
    report: true,
    test_name: 'Scénario retiré — vieux test',
  },
  {
    test_id: 'TEST-INT',
    run: '20261218-1300_int',
    dry_run: false,
    verdict: null,
    stopped_reason: null,
    agents: ['interrompu'],
    report: false,
    interrupted: true,
    test_name: 'Scénario interrompu',
  },
];

const scenarios = [
  { test_id: 'TEST-003', name: 'Scénario C — le fantôme' },
  { test_id: 'TEST-012', name: 'Scénario L — guetteur' },
];

describe('RunHistory', () => {
  it('affiche le contexte des runs et déclenche Ouvrir/Live', () => {
    const onOpen = vi.fn();
    const onLive = vi.fn();
    const onStop = vi.fn();
    render(
      <RunHistory
        runs={runs}
        scenarios={scenarios}
        selected={null}
        active={{ test_id: 'TEST-003', run: '20261220-0109_abc' }}
        onOpen={onOpen}
        onLive={onLive}
        onStop={onStop}
        onRefresh={vi.fn()}
      />,
    );
    expect(screen.getByText('TEST-003')).toBeTruthy();
    expect(screen.queryByText('Verdict / état')).toBeNull();
    expect(screen.getByText('Verdict')).toBeTruthy();
    expect(screen.getAllByText(/Scénario C/).length).toBeGreaterThan(0);
    expect(screen.getByText('20/12 01:09')).toBeTruthy();
    expect(screen.getAllByText(/Scénario retiré/).length).toBeGreaterThan(0);
    expect(screen.getAllByText('interrompu').length).toBeGreaterThan(0);
    // Filtre verdict : select custom avec option smoke et filtrage effectif.
    fireEvent.click(
      screen.getByRole('combobox', { name: 'Filtrer par verdict' }),
    );
    fireEvent.click(screen.getByRole('option', { name: 'smoke' }));
    expect(screen.getByText(/1 run\(s\)/)).toBeTruthy();
    // Live n'est proposé que pour le run actif (pas pour terminé/interrompu).
    expect(screen.getAllByRole('button', { name: /Live/ })).toHaveLength(1);
    const stopButton = screen.getAllByRole('button', { name: /Arrêter/ })[0];
    expect(stopButton).toBeTruthy();
    // Run en cours : Live + Arrêter seulement, pas Ouvrir.
    expect(stopButton.textContent).toBe('');
    expect(stopButton.classList.contains('history-action-icon')).toBe(true);
    const runningRow = screen.getByText('TEST-003').closest('tr');
    expect(within(runningRow).queryByRole('button', { name: /Ouvrir/ })).toBeNull();
    fireEvent.click(screen.getAllByRole('button', { name: /Live/ })[0]);
    expect(onLive).toHaveBeenCalledWith(runs[0]);
    fireEvent.click(stopButton);
    expect(onStop).toHaveBeenCalledWith(runs[0]);
    // Hors run en cours (filtre remis sur tous les verdicts) : Ouvrir est proposé.
    fireEvent.click(
      screen.getByRole('combobox', { name: 'Filtrer par verdict' }),
    );
    fireEvent.click(screen.getByRole('option', { name: 'Tous verdicts' }));
    const openButtons = screen.getAllByRole('button', { name: /Ouvrir/ });
    expect(openButtons.length).toBeGreaterThan(0);
    expect(within(runningRow).queryByRole('button', { name: /Ouvrir/ })).toBeNull();
    fireEvent.click(openButtons[0]);
    expect(onOpen).toHaveBeenCalledWith(runs[1]);
  });

  it('affiche provider/modèle de l’app et la date issue de started_at', () => {
    const richRuns = [
      {
        ...runs[0],
        agents: ['worker', 'ghost', 'orphelin'],
        started_at: '2026-12-21T10:05:00',
        provider: 'polystrata',
        model: 'qwen4-35b-a3b-ud-iq4_xs',
        inference: {
          default_provider: 'polystrata',
          agents: {
            worker: {
              provider: 'polystrata',
              model: 'qwen4-35b-a3b-ud-iq4_xs',
              thinking: 'high',
            },
            ghost: {
              provider: 'ollama',
              model: 'deepseek-v4.1-flash:1214-cloud',
            },
          },
        },
      },
      { ...runs[2], started_at: null, provider: null, model: null },
    ];
    const { container } = render(
      <RunHistory
        runs={richRuns}
        scenarios={scenarios}
        selected={null}
        active={null}
        onOpen={vi.fn()}
        onLive={vi.fn()}
        onStop={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );
    const principal = screen.getByText('polystrata/qwen4-35b-a3b-ud-iq4_xs');
    expect(principal).toBeTruthy();
    expect(principal.hasAttribute('title')).toBe(false);
    expect(tooltipText(principal)).toBe('polystrata/qwen4-35b-a3b-ud-iq4_xs');
    // La colonne Provider / modèle ne montre que le provider/modèle de l'app.
    expect(screen.queryByText('+1')).toBeNull();
    const agentsTrigger = container.querySelector('.history-agents span');
    expect(agentsTrigger.hasAttribute('title')).toBe(false);
    const agentsTooltip = tooltipText(agentsTrigger);
    expect(agentsTooltip).toContain('orphelin: défaut');
    expect(agentsTooltip).toContain('worker: polystrata/qwen4-35b-a3b-ud-iq4_xs');
    expect(agentsTooltip).toContain(
      'ghost: ollama/deepseek-v4.1-flash:1214-cloud',
    );
    expect(screen.getByText('21/12 10:05')).toBeTruthy();
    const cells = Array.from(
      container.querySelectorAll('.provider-name'),
      (node) => node.textContent,
    );
    expect(cells).toContain('—');
  });

  it('infobulle Agents : « défaut » si la fiche de l’agent ne mentionne rien', () => {
    const run = {
      test_id: 'TEST-003',
      run: '20261225-1700_x',
      dry_run: false,
      verdict: 'pass',
      stopped_reason: 'all_dead',
      agents: ['alpha', 'beta'],
      report: true,
      test_file_sha256: 'hash-1',
      provider: 'polystrata',
      model: 'modele-defaut',
      inference: {
        default_provider: 'polystrata',
        agents: {
          alpha: { provider: 'polystrata', model: 'modele-defaut' },
          beta: { provider: 'ollama', model: 'modele-b' },
        },
      },
    };
    const scenarioWithSpecs = [
      {
        test_id: 'TEST-003',
        name: 'Scénario C',
        test_file_sha256: 'hash-1',
        agent_specs: {
          alpha: { provider: null, model: null },
          beta: { provider: 'ollama', model: 'modele-b' },
        },
      },
    ];
    const { container } = render(
      <RunHistory
        runs={[run]}
        scenarios={scenarioWithSpecs}
        selected={null}
        active={null}
        onOpen={vi.fn()}
        onLive={vi.fn()}
        onStop={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );
    expect(
      tooltipText(container.querySelector('.history-agents span')),
    ).toBe('alpha: défaut\nbeta: ollama/modele-b');
    const providerName = container.querySelector('.provider-name');
    expect(providerName.hasAttribute('title')).toBe(false);
    expect(tooltipText(providerName)).toBe('polystrata/modele-defaut');
  });
});
