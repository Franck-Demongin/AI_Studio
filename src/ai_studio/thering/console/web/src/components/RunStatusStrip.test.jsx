import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import RunStatusStrip from './RunStatusStrip.jsx';

afterEach(() => {
  cleanup();
});

const meta = {
  test_id: 'TEST-002',
  name: 'Scénario B — relais asymétrique',
  started_at: '2026-12-20T10:00:00+00:00',
  bounds: { timebox_s: 300 },
};

describe('RunStatusStrip', () => {
  it('affiche une ligne colorée « TEST TERMINÉ » avec verdict et cause', () => {
    const report = {
      lifecycle: { stopped_reason: 'all_dead' },
      verification: { verdict: 'pass', agent_outcomes: [] },
    };
    const { container } = render(
      <RunStatusStrip meta={meta} report={report} events={[]} active={false} />,
    );
    expect(screen.getByText('TEST TERMINÉ')).toBeTruthy();
    expect(screen.getByText(/cause : all_dead/)).toBeTruthy();
    expect(container.querySelector('.run-status-strip.pass')).toBeTruthy();
  });

  it('distingue un run interrompu', () => {
    const report = {
      lifecycle: { stopped_reason: 'kill_switch' },
      verification: { verdict: 'smoke', agent_outcomes: [] },
    };
    const { container } = render(
      <RunStatusStrip meta={meta} report={report} events={[]} active={false} />,
    );
    expect(screen.getByText('TEST INTERROMPU')).toBeTruthy();
    expect(container.querySelector('.run-status-strip.interrupted')).toBeTruthy();
  });

  it('affiche « TEST EN COURS » et le chrono pendant un run actif', () => {
    const { container } = render(
      <RunStatusStrip meta={meta} report={{}} events={[]} active />,
    );
    expect(screen.getByText('TEST EN COURS…')).toBeTruthy();
    expect(screen.getByText(/\/ 300 s/)).toBeTruthy();
    expect(container.querySelector('.run-status-strip.running')).toBeTruthy();
  });
});
