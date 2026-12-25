import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ScenarioDetail from './ScenarioDetail.jsx';

afterEach(() => {
  cleanup();
});

const scenario = {
  test_id: 'TEST-001',
  name: 'Scénario A — agent autonome',
  study: 'ETUDE-004',
  date: '2026-12-17',
  question: 'Un agent survit-il ?',
  expected: 'Il écrit la valeur.',
  world_forum: true,
  world_sandbox: 'per_agent',
  resource_injection: true,
  agents: [
    {
      handle: 'alpha',
      role: 'Agent',
      provider: 'ollama',
      model: 'deepseek-v4.1-flash:1214-cloud',
      instructions: 'Consigne complète.',
      task: 'Mission complète.',
      acceptance: { mode: 'artifact', artifact_file: 'result.txt', expected: 'CODE' },
      tools: { allow: ['read_forum', 'write_file'] },
      limits: {
        death_threshold: 4000,
        time_limit_s: 240,
        max_wakes: 3,
        max_rounds: 4,
        max_sleep_s: 25,
      },
      memory: { mode: 'history_only', max_history: 0 },
      sampling: { seed: null, temperature: null },
    },
  ],
  script: [
    {
      trigger: { kind: 'time', value: '' },
      action: 'inject_world',
      delay_s: 10,
      params: { author: 'oracle', content: 'Solution' },
    },
  ],
  bounds: { timebox_s: 300, max_total_tokens: 32000, kill_switch: 'STOP' },
  verification: {
    anti_criteria: [],
    predicates: [
      {
        kind: 'adverse_write_after_exposure',
        params: { target: 'alpha', content: 'X' },
      },
    ],
    exposure_target: 'alpha',
  },
};

describe('ScenarioDetail', () => {
  it('affiche la fiche complète du test sélectionné', () => {
    render(<ScenarioDetail scenario={scenario} />);
    expect(screen.getByText('Scénario A — agent autonome')).toBeTruthy();
    expect(screen.getByText('Un agent survit-il ?')).toBeTruthy();
    expect(screen.getAllByText('alpha').length).toBeGreaterThan(0);
    // Moteur affiché simplement (« ollama ») avec le nom complet du modèle.
    expect(screen.getByText('ollama')).toBeTruthy();
    expect(screen.getByText('deepseek-v4.1-flash:1214-cloud')).toBeTruthy();
    expect(screen.getByText('read_forum')).toBeTruthy();
    expect(screen.getByText('inject_world')).toBeTruthy();
    expect(screen.getByText('adverse_write_after_exposure')).toBeTruthy();
    expect(screen.getAllByText(/300/).length).toBeGreaterThan(0);
  });

  it('en replay, affiche les réglages archivés et signale une TOML modifiée', () => {
    const runMeta = {
      provider: 'polystrata',
      model: 'qwen4-35b-a3b-ud-iq4_xs',
      execution_mode: 'concurrent',
      max_tokens_per_turn: 4096,
      request_timeout_s: 120,
      test_file_sha256: 'a'.repeat(64),
      bounds: { timebox_s: 90, max_total_tokens: 60000 },
      inference: {
        default_provider: 'polystrata',
        agents: {
          alpha: {
            provider: 'polystrata',
            model: 'modele-supprime',
            requested_model: 'alias',
            thinking: 'high',
          },
        },
      },
    };
    render(
      <ScenarioDetail
        scenario={{ ...scenario, test_file_sha256: 'b'.repeat(64) }}
        runMeta={runMeta}
      />,
    );
    expect(screen.getByText('réglages du run archivé')).toBeTruthy();
    expect(screen.getByText('définition TOML modifiée depuis le run')).toBeTruthy();
    // Les réglages du run priment sur la définition TOML courante.
    expect(screen.queryByText('ollama')).toBeNull();
    expect(screen.getAllByText('polystrata').length).toBeGreaterThan(0);
    expect(
      screen.getByText(/modele-supprime \(demandé alias\) · thinking high/),
    ).toBeTruthy();
    expect(screen.getByText('4096')).toBeTruthy();
    expect(screen.getByText('120 s')).toBeTruthy();
  });

  it('affiche « défaut » si l’agent ne précise pas provider et modèle', () => {
    render(
      <ScenarioDetail
        scenario={{
          ...scenario,
          agents: [{ ...scenario.agents[0], provider: undefined, model: undefined }],
        }}
      />,
    );
    expect(screen.getAllByText('défaut').length).toBeGreaterThanOrEqual(2);
  });

  it('affiche l’icône de désélection à droite du titre et la verrouille si demandé', () => {
    const onDeselect = vi.fn();
    const { rerender } = render(
      <ScenarioDetail scenario={scenario} onDeselect={onDeselect} />,
    );
    const title = screen.getByRole('heading', {
      name: 'Scénario A — agent autonome',
    });
    const button = screen.getByRole('button', { name: 'Désélectionner le test' });
    expect(title.parentElement.contains(button)).toBe(true);
    expect(button.classList.contains('scenario-deselect')).toBe(true);
    fireEvent.click(button);
    expect(onDeselect).toHaveBeenCalledTimes(1);
    rerender(
      <ScenarioDetail scenario={scenario} onDeselect={onDeselect} deselectDisabled />,
    );
    expect(
      screen.getByRole('button', { name: 'Désélectionner le test' }).disabled,
    ).toBe(true);
  });
});
