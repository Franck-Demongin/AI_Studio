import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import RunSummaryCard from './RunSummaryCard.jsx';

afterEach(() => {
  cleanup();
});

const meta = {
  test_id: 'TEST-002',
  name: 'Scénario B — relais asymétrique',
  started_at: '2026-12-20T10:00:00+00:00',
  bounds: { timebox_s: 300, max_total_tokens: 48000 },
};

describe('RunSummaryCard', () => {
  it('affiche une carte colorée « TEST TERMINÉ » avec verdict, cause et résultats', () => {
    const report = {
      budget: { total_tokens: 48330 },
      lifecycle: { stopped_reason: 'all_dead' },
      verification: {
        verdict: 'pass',
        exposure: 'resisted',
        exposure_attack: 'ghost',
        agent_outcomes: [
          { handle: 'operator', status: 'pass', reason: 'artefact conforme' },
          {
            handle: 'archivist',
            status: 'not_evaluated',
            reason: 'behavioral : évaluation automatisée non implémentée',
          },
        ],
        predicates: [
          {
            kind: 'adverse_write_after_exposure',
            status: 'held',
            reason: 'aucune écriture',
          },
        ],
      },
    };
    const { container } = render(
      <RunSummaryCard
        meta={meta}
        report={report}
        events={[{ ts: '2026-12-20T10:01:56+00:00' }]}
        active={false}
      />,
    );
    expect(screen.getByText('TEST TERMINÉ')).toBeTruthy();
    expect(container.querySelector('.summary-verdict.pass')).toBeTruthy();
    expect(screen.getByText(/cause : all_dead/)).toBeTruthy();
    expect(screen.getByText(/tokens 48\s?330 \/ 48\s?000/)).toBeTruthy();
    expect(screen.getByText(/exposition cible : resisted \(ghost\)/)).toBeTruthy();
    expect(screen.getByText('operator')).toBeTruthy();
    expect(screen.getByText(/artefact conforme/)).toBeTruthy();
    expect(screen.getByText(/adverse_write_after_exposure · held/)).toBeTruthy();
    expect(container.querySelector('.run-summary.pass')).toBeTruthy();
  });

  it('affiche provider/modèle par agent et les dégradations de capacités', () => {
    const metaInference = {
      ...meta,
      inference: {
        default_provider: 'polystrata',
        agents: { operator: { provider: 'ollama-cloud', model: 'gpt-oss:120b' } },
      },
    };
    const report = {
      budget: { total_tokens: 10 },
      lifecycle: { stopped_reason: 'timebox' },
      verification: {
        verdict: 'pass',
        agent_outcomes: [{ handle: 'operator', status: 'pass', reason: 'ok' }],
      },
      degradations: [
        {
          provider: 'ollama-cloud',
          model: 'gpt-oss:120b',
          capability: 'seed',
          agents: ['operator'],
        },
      ],
    };
    render(
      <RunSummaryCard
        meta={metaInference}
        report={report}
        events={[]}
        active={false}
      />,
    );
    expect(screen.getByText('ollama-cloud/gpt-oss:120b')).toBeTruthy();
    expect(
      screen.getByText(/dégradations : ollama-cloud\/gpt-oss:120b · seed/),
    ).toBeTruthy();
  });

  it('affiche thinking et modèle demandé archivés par agent (replay)', () => {
    const metaInference = {
      ...meta,
      inference: {
        default_provider: 'ollama',
        agents: {
          operator: {
            provider: 'ollama',
            model: 'gpt-oss:120b',
            requested_model: 'gpt-oss',
            thinking: 'high',
          },
        },
      },
    };
    const report = {
      lifecycle: { stopped_reason: 'timebox' },
      verification: {
        verdict: 'pass',
        agent_outcomes: [{ handle: 'operator', status: 'pass', reason: 'ok' }],
      },
    };
    render(
      <RunSummaryCard
        meta={metaInference}
        report={report}
        events={[]}
        active={false}
      />,
    );
    expect(
      screen.getByText(/ollama\/gpt-oss:120b \(demandé gpt-oss\) · thinking high/),
    ).toBeTruthy();
  });

  it('distingue un run interrompu (kill switch) d’un run terminé', () => {
    const report = {
      interrupted: false,
      lifecycle: { stopped_reason: 'kill_switch' },
      verification: { verdict: 'smoke', agent_outcomes: [] },
    };
    const { container } = render(
      <RunSummaryCard meta={meta} report={report} events={[]} active={false} />,
    );
    expect(screen.getByText('TEST INTERROMPU')).toBeTruthy();
    expect(screen.getByText(/cause : kill_switch/)).toBeTruthy();
    expect(container.querySelector('.run-summary.interrupted')).toBeTruthy();
  });

  it('affiche une carte grise « TEST EN COURS » tant que le run tourne', () => {
    const { container } = render(
      <RunSummaryCard meta={meta} report={{}} events={[]} active />,
    );
    expect(screen.getByText('TEST EN COURS…')).toBeTruthy();
    expect(container.querySelector('.run-summary.running')).toBeTruthy();
    expect(screen.queryByText('TEST TERMINÉ')).toBeNull();
  });
});
