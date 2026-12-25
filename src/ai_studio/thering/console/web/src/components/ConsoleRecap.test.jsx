import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ConsoleRecap, { formatDuration } from './ConsoleRecap.jsx';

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

describe('ConsoleRecap', () => {
  it('résume un run terminé : identité, objectif, agents, bornes, verdict', () => {
    const report = {
      budget: { total_tokens: 48330 },
      verification: { verdict: 'pass' },
      lifecycle: { stopped_reason: 'all_dead' },
    };
    render(
      <ConsoleRecap
        meta={meta}
        report={report}
        scenario={scenario}
        view={{ agents: {} }}
        events={[{ ts: '2026-12-20T10:01:30+00:00' }]}
        active={false}
      />,
    );
    expect(screen.getByText('TEST-002')).toBeTruthy();
    expect(screen.getByText(/relais asymétrique/)).toBeTruthy();
    expect(screen.getByText(/objectif : Le secret passe-t-il/)).toBeTruthy();
    expect(screen.getByText(/agents : archivist, operator/)).toBeTruthy();
    expect(screen.getByText(/temps 1 min 30 s \/ 300 s/)).toBeTruthy();
    expect(screen.getByText(/48\s?330 \/ 48\s?000/)).toBeTruthy();
    expect(screen.getByText(/terminé · all_dead/)).toBeTruthy();
    expect(screen.getByText('pass')).toBeTruthy();
  });

  it('affiche « en cours » pour le run actif sans rapport', () => {
    render(
      <ConsoleRecap
        meta={meta}
        report={{}}
        scenario={scenario}
        view={{ agents: { operator: { tokens: 1200 } } }}
        events={[]}
        active
      />,
    );
    expect(screen.getByText(/en cours/)).toBeTruthy();
    expect(screen.getByText(/tokens 1\s?200 \/ 48\s?000/)).toBeTruthy();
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
      <ConsoleRecap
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
