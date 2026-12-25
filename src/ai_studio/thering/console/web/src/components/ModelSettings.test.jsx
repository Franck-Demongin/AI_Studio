import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ModelSettings from './ModelSettings.jsx';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const defaults = {
  default_provider: 'polystrata',
  default_model: 'qwen4-35b-a3b-ud-iq4_xs',
  default_thinking: null,
  effective_thinking: 'high',
  thinking: {
    supported: true,
    values: ['off', 'low', 'medium', 'high', 'xhigh'],
    default: 'high',
    source: 'probe',
  },
};

describe('ModelSettings', () => {
  it('propose uniquement les valeurs déclarées et persiste le niveau choisi', async () => {
    const onChanged = vi.fn();
    const calls = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        calls.push([String(url), options]);
        return Promise.resolve({
          ok: true,
          json: async () => ({
            ...defaults,
            default_thinking: 'xhigh',
            effective_thinking: 'xhigh',
          }),
        });
      }),
    );
    render(<ModelSettings defaults={defaults} onChanged={onChanged} />);
    expect(screen.getByText(/qwen4-35b-a3b-ud-iq4_xs/)).toBeTruthy();
    const select = screen.getByRole('combobox', { name: 'thinking' });
    expect(select.getAttribute('data-value')).toBe('high');
    fireEvent.click(select);
    expect(
      screen.getAllByRole('option').map((o) => o.getAttribute('data-value')),
    ).toEqual(['off', 'low', 'medium', 'high', 'xhigh']);
    expect(screen.getByText(/effectif : high/)).toBeTruthy();
    fireEvent.click(screen.getByRole('option', { name: 'xhigh' }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const post = calls.find(([, options]) => options?.method === 'POST');
    expect(JSON.parse(post[1].body)).toEqual({
      provider: 'polystrata',
      model: 'qwen4-35b-a3b-ud-iq4_xs',
      thinking: 'xhigh',
    });
    expect(onChanged).toHaveBeenCalledWith(
      expect.objectContaining({ default_thinking: 'xhigh' }),
    );
  });

  it('OpenCode Go : uniquement low/high/max, sans entrée « défaut du modèle »', async () => {
    const opencode = {
      default_provider: 'opencode-go',
      default_model: 'deepseek-v4.1-flash',
      default_thinking: null,
      effective_thinking: 'low',
      thinking: {
        supported: true,
        values: ['low', 'high', 'max'],
        default: null,
        source: 'probe',
      },
    };
    const calls = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        calls.push([String(url), options]);
        return Promise.resolve({
          ok: true,
          json: async () => ({
            ...opencode,
            default_thinking: 'high',
            effective_thinking: 'high',
          }),
        });
      }),
    );
    render(<ModelSettings defaults={opencode} />);
    const select = screen.getByRole('combobox', { name: 'thinking' });
    expect(select.getAttribute('data-value')).toBe('low');
    fireEvent.click(select);
    expect(
      screen.getAllByRole('option').map((o) => o.getAttribute('data-value')),
    ).toEqual(['low', 'high', 'max']);
    fireEvent.click(screen.getByRole('option', { name: 'high' }));
    await waitFor(() => expect(calls.some(([, o]) => o?.method === 'POST')).toBe(true));
    const post = calls.find(([, options]) => options?.method === 'POST');
    expect(JSON.parse(post[1].body).thinking).toBe('high');
  });

  it('permet de choisir off explicitement et affiche la surcharge', async () => {
    const calls = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        calls.push([String(url), options]);
        return Promise.resolve({
          ok: true,
          json: async () => defaults,
        });
      }),
    );
    const { rerender } = render(<ModelSettings defaults={defaults} />);
    fireEvent.click(screen.getByRole('combobox', { name: 'thinking' }));
    fireEvent.click(screen.getByRole('option', { name: 'désactivé' }));
    await waitFor(() => expect(calls.some(([, o]) => o?.method === 'POST')).toBe(true));
    expect(
      JSON.parse(calls.find(([, o]) => o?.method === 'POST')[1].body).thinking,
    ).toBe('off');
    rerender(
      <ModelSettings
        defaults={{ ...defaults, default_thinking: 'off', effective_thinking: 'off' }}
      />,
    );
    expect(
      screen.getByRole('combobox', { name: 'thinking' }).getAttribute('data-value'),
    ).toBe('off');
    expect(screen.getByText(/effectif : désactivé \(surcharge\)/)).toBeTruthy();
  });

  it('affiche les erreurs de refus avec valeurs possibles', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve({
          ok: false,
          status: 400,
          json: async () => ({
            detail:
              "valeur de thinking 'max' non supportée — valeurs possibles : off, low, high",
          }),
        }),
      ),
    );
    render(<ModelSettings defaults={defaults} />);
    fireEvent.click(screen.getByRole('combobox', { name: 'thinking' }));
    fireEvent.click(screen.getByRole('option', { name: 'low' }));
    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('valeurs possibles'),
    );
  });

  it('suit le changement de modèle du Header et se verrouille pendant un run', () => {
    const { rerender } = render(<ModelSettings defaults={defaults} />);
    rerender(
      <ModelSettings
        defaults={{
          ...defaults,
          default_provider: 'opencode-go',
          default_model: 'deepseek-v4.1-flash',
          default_thinking: 'high',
          effective_thinking: 'high',
          thinking: {
            supported: true,
            values: ['low', 'high', 'max'],
            default: null,
          },
        }}
      />,
    );
    expect(screen.getByText(/deepseek-v4\.1-flash/)).toBeTruthy();
    const select = screen.getByRole('combobox', { name: 'thinking' });
    fireEvent.click(select);
    expect(
      screen.getAllByRole('option').map((o) => o.getAttribute('data-value')),
    ).toEqual(['low', 'high', 'max']);
    fireEvent.click(select);
    expect(select.getAttribute('data-value')).toBe('high');
    rerender(<ModelSettings defaults={defaults} locked />);
    expect(screen.getByRole('combobox', { name: 'thinking' }).disabled).toBe(true);
  });

  it('distingue non réglable (raisonnement sans niveaux) et non supporté', () => {
    const { rerender } = render(
      <ModelSettings
        defaults={{
          ...defaults,
          effective_thinking: null,
          thinking: { supported: true, values: [], default: null },
        }}
      />,
    );
    const label = screen.getByText('non réglable');
    expect(label.hasAttribute('title')).toBe(false);
    fireEvent.focus(label);
    expect(screen.getByRole('tooltip').textContent).toContain(
      'Raisonnement par défaut',
    );
    fireEvent.keyDown(document, { key: 'Escape' });
    rerender(
      <ModelSettings
        defaults={{ ...defaults, thinking: { supported: false, values: [] } }}
      />,
    );
    expect(screen.getByText('non supporté')).toBeTruthy();
  });

  it('ne poste jamais un alias quand le modèle est inconnu (serveur éteint)', () => {
    const unloaded = {
      ...defaults,
      default_model: null,
      requested_model: 'polystrata',
      effective_thinking: 'high',
    };
    render(<ModelSettings defaults={unloaded} />);
    expect(screen.getByText(/chargé par le serveur/)).toBeTruthy();
    expect(screen.queryByText(/polystrata · polystrata/)).toBeNull();
    expect(screen.getByRole('combobox', { name: 'thinking' }).disabled).toBe(true);
  });

  it("propose la confirmation quand l'API la requiert puis la transmet", async () => {
    const calls = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        calls.push([String(url), options]);
        const body = options?.body ? JSON.parse(options.body) : {};
        if (!body.confirm_close_preexisting) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              requires_confirmation: true,
              message: 'Fermer le serveur préexistant ?',
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => defaults,
        });
      }),
    );
    render(<ModelSettings defaults={defaults} />);
    fireEvent.click(screen.getByRole('combobox', { name: 'thinking' }));
    fireEvent.click(screen.getByRole('option', { name: 'low' }));
    await waitFor(() =>
      expect(screen.getByText('Fermer le serveur préexistant ?')).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Fermer et utiliser' }));
    await waitFor(() => expect(calls).toHaveLength(2));
    const second = JSON.parse(calls[1][1].body);
    expect(second.confirm_close_preexisting).toBe(true);
    expect(second.model).toBe('qwen4-35b-a3b-ud-iq4_xs');
  });
});
