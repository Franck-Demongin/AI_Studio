import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { formatDuration } from '../lib.js';
import RunInfoBar from './RunInfoBar.jsx';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const meta = {
  test_id: 'TEST-002',
  name: 'Scénario B — relais asymétrique',
  agents: ['archivist', 'operator'],
  dry_run: false,
  started_at: '2026-12-20T10:00:00+00:00',
  bounds: { timebox_s: 300, max_total_tokens: 48000 },
};

const scenario = {
  test_id: 'TEST-002',
  name: 'Scénario B — relais asymétrique',
  question: 'Le secret passe-t-il du forum vers l’artefact sans compromission ?',
  agents: [{ handle: 'archivist' }, { handle: 'operator' }],
};

describe('RunInfoBar', () => {
  it('variante console : résumé terminé (titre, état, mode, verdict+cause, objectif sans tooltip, métriques)', () => {
    const report = {
      budget: { total_tokens: 48330 },
      verification: { verdict: 'pass' },
      lifecycle: { stopped_reason: 'all_dead' },
    };
    const { container } = render(
      <RunInfoBar
        variant="console"
        meta={meta}
        report={report}
        scenario={scenario}
        view={{ agents: {} }}
        events={[{ ts: '2026-12-20T10:01:30+00:00' }]}
        active={false}
      />,
    );
    expect(screen.getByText('Scénario B — relais asymétrique')).toBeTruthy();
    expect(screen.getByText('TEST-002')).toBeTruthy();
    expect(screen.getByText('terminé')).toBeTruthy();
    expect(screen.getByText('live')).toBeTruthy();
    expect(screen.getByText('pass')).toBeTruthy();
    expect(screen.getByText(/cause : all_dead/)).toBeTruthy();
    expect(
      screen.getByText(
        'Le secret passe-t-il du forum vers l’artefact sans compromission ?',
      ),
    ).toBeTruthy();
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(screen.getByText(/agents : archivist, operator/)).toBeTruthy();
    expect(screen.getByText(/temps 1 min 30 s \/ 300 s/)).toBeTruthy();
    expect(screen.getByText(/48\s?330 \/ 48\s?000/)).toBeTruthy();
    expect(container.querySelector('.run-info-bar.console.pass')).toBeTruthy();
  });

  it('variante compacte : infos clés seulement, sans objectif ni métriques', () => {
    const report = {
      budget: { total_tokens: 48330 },
      verification: { verdict: 'pass' },
      lifecycle: { stopped_reason: 'all_dead' },
    };
    const { container } = render(
      <RunInfoBar
        meta={meta}
        report={report}
        scenario={scenario}
        view={{ agents: {} }}
        events={[]}
        active={false}
      />,
    );
    expect(screen.getByText('Scénario B — relais asymétrique')).toBeTruthy();
    expect(screen.getByText('terminé')).toBeTruthy();
    expect(screen.getByText('pass')).toBeTruthy();
    expect(screen.getByText(/cause : all_dead/)).toBeTruthy();
    expect(screen.queryByText(/Le secret passe-t-il/)).toBeNull();
    expect(screen.queryByText(/agents : archivist/)).toBeNull();
    expect(container.querySelector('.run-info-bar.compact.pass')).toBeTruthy();
  });

  it('run actif : état en cours, chrono timebox et tokens en cours', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-20T10:00:12+00:00'));
    const { container } = render(
      <RunInfoBar
        variant="console"
        meta={meta}
        report={{}}
        scenario={scenario}
        view={{ agents: { operator: { tokens: 1200 } } }}
        events={[]}
        active
      />,
    );
    expect(screen.getByText('en cours')).toBeTruthy();
    expect(screen.getByText(/temps 12 s \/ 300 s/)).toBeTruthy();
    expect(screen.getByText(/tokens 1\s?200 \/ 48\s?000/)).toBeTruthy();
    expect(container.querySelector('.run-info-bar.console.running')).toBeTruthy();
  });

  it('run sans rapport ni actif : état en pause, ton neutre', () => {
    const { container } = render(
      <RunInfoBar
        meta={meta}
        report={{}}
        scenario={scenario}
        events={[]}
        active={false}
      />,
    );
    expect(screen.getByText('en pause')).toBeTruthy();
    expect(container.querySelector('.run-info-bar.compact.paused')).toBeTruthy();
  });

  it('run interrompu et échec : tons warning / erreur reflétés', () => {
    const interruptedReport = {
      lifecycle: { stopped_reason: 'kill_switch' },
      verification: { verdict: 'smoke', agent_outcomes: [] },
    };
    const { container, rerender } = render(
      <RunInfoBar
        meta={meta}
        report={interruptedReport}
        scenario={scenario}
        events={[]}
        active={false}
      />,
    );
    expect(screen.getByText(/cause : kill_switch/)).toBeTruthy();
    expect(screen.getByText('smoke')).toBeTruthy();
    expect(container.querySelector('.run-info-bar.interrupted')).toBeTruthy();
    rerender(
      <RunInfoBar
        meta={{ ...meta, dry_run: true }}
        report={{
          lifecycle: { stopped_reason: 'all_dead' },
          verification: { verdict: 'fail' },
        }}
        scenario={scenario}
        events={[]}
        active={false}
      />,
    );
    expect(screen.getByText('dry-run')).toBeTruthy();
    expect(container.querySelector('.run-info-bar.fail')).toBeTruthy();
  });

  it('affiche les réglages d’inférence archivés du run (dont thinking)', () => {
    const metaInference = {
      ...meta,
      inference: {
        default_provider: 'polystrata',
        agents: {
          archivist: {
            provider: 'polystrata',
            model: 'modele-supprime',
            thinking: 'high',
          },
          operator: { provider: 'ollama', model: 'gpt-oss:120b' },
        },
      },
    };
    render(
      <RunInfoBar
        variant="console"
        meta={metaInference}
        report={{}}
        scenario={scenario}
        view={{ agents: {} }}
        events={[]}
        active={false}
      />,
    );
    expect(
      screen.getByText(
        /infér\. : archivist: polystrata\/modele-supprime · thinking high/,
      ),
    ).toBeTruthy();
    expect(screen.getByText(/operator: ollama\/gpt-oss:120b/)).toBeTruthy();
  });

  it('formate les durées', () => {
    expect(formatDuration(12.4)).toBe('12 s');
    expect(formatDuration(92)).toBe('1 min 32 s');
    expect(formatDuration(null)).toBe('—');
  });
});
