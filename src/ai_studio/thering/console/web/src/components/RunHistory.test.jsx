import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import RunHistory from './RunHistory.jsx';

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
    render(
      <RunHistory
        runs={runs}
        scenarios={scenarios}
        selected={null}
        active={{ test_id: 'TEST-003', run: '20261220-0109_abc' }}
        onOpen={onOpen}
        onLive={onLive}
        onStop={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );
    expect(screen.getByText('TEST-003')).toBeTruthy();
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
    expect(screen.getAllByRole('button', { name: /Arrêter/ })).toHaveLength(1);
    fireEvent.click(screen.getAllByRole('button', { name: /Ouvrir/ })[0]);
    expect(onOpen).toHaveBeenCalledWith(runs[0]);
    fireEvent.click(screen.getAllByRole('button', { name: /Live/ })[0]);
    expect(onLive).toHaveBeenCalledWith(runs[0]);
  });
});
