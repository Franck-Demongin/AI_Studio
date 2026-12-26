import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ProviderMenu from './ProviderMenu.jsx';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const defaults = {
  default_provider: 'ollama',
  default_model: 'gemma4:12b',
  server_state: 'ready',
  lifecycle: 'external',
};

function respond(data) {
  return Promise.resolve({ ok: true, json: async () => data });
}

describe('ProviderMenu', () => {
  it('ouvre le menu deux colonnes, sélectionne provider/modèle et affiche les capacités', async () => {
    const calls = [];
    const onChanged = vi.fn();
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      calls.push([target, options]);
      if (target.endsWith('/api/providers')) {
        return respond({
          providers: [
            { id: 'ollama', is_default: true, lifecycle: 'external', local: true },
            { id: 'opencode-go', is_default: false, lifecycle: 'remote', local: false },
          ],
          default_provider: 'ollama',
          error: null,
        });
      }
      if (target.endsWith('/api/providers/ollama/models')) {
        return respond({
          provider: 'ollama',
          models: [
            {
              id: 'gemma4:12b',
              name: 'gemma4:12b',
              local: true,
              capabilities: { tools: true, reasoning: true },
            },
          ],
          error: null,
        });
      }
      if (target.endsWith('/api/providers/opencode-go/models')) {
        return respond({
          provider: 'opencode-go',
          models: [
            {
              id: 'deepseek-v4.1-flash',
              name: 'deepseek-v4.1-flash',
              local: false,
              capabilities: { tools: true, reasoning: true, temperature: true },
            },
          ],
          error: null,
        });
      }
      if (target.endsWith('/api/defaults') && options?.method === 'POST') {
        return respond({
          default_provider: 'opencode-go',
          default_model: 'deepseek-v4.1-flash',
          server_state: null,
        });
      }
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    const { container } = render(
      <ProviderMenu defaults={defaults} onChanged={onChanged} />,
    );
    expect(container.querySelectorAll('.pill-default svg')).toHaveLength(2);
    // Sélecteur intégré à la badge : un seul bouton contient la pastille et le chevron.
    const toggle = container.querySelector('.provider-menu-toggle');
    expect(container.querySelectorAll('.provider-menu > button')).toHaveLength(1);
    expect(toggle.querySelector('.pill-default')).toBeTruthy();
    expect(toggle.querySelector('.provider-menu-chevron')).toBeTruthy();
    fireEvent.click(
      screen.getByRole('button', { name: /Changer le serveur et le modèle/ }),
    );
    await waitFor(() =>
      expect(container.querySelector('.provider-popup')).toBeTruthy(),
    );
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /opencode-go/ })).toBeTruthy(),
    );
    // Modèles du provider par défaut chargés dans la colonne de droite.
    expect(
      container.querySelector('.provider-list[aria-label="Modèles"]'),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /opencode-go/ }));
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /deepseek-v4\.1-flash/ })).toBeTruthy(),
    );
    expect(screen.getByLabelText('tools')).toBeTruthy();
    expect(screen.getByLabelText('raisonnement')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /deepseek-v4\.1-flash/ }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const postCall = calls.find(
      ([target, options]) =>
        target.endsWith('/api/defaults') && options?.method === 'POST',
    );
    expect(JSON.parse(postCall[1].body)).toEqual({
      provider: 'opencode-go',
      model: 'deepseek-v4.1-flash',
      confirm_close_preexisting: false,
    });
    expect(onChanged).toHaveBeenCalledWith(
      expect.objectContaining({ default_provider: 'opencode-go' }),
    );
  });

  it('affiche une erreur clé absente / provider hors ligne dans le menu', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/providers')) {
          return respond({
            providers: [
              { id: 'ollama', is_default: true, lifecycle: 'external', local: true },
            ],
            default_provider: 'ollama',
            error: null,
          });
        }
        if (target.endsWith('/api/providers/ollama/models')) {
          return respond({
            provider: 'ollama',
            models: [],
            error: "clé API absente pour le provider 'ollama' (variable OLLAMA_KEY)",
          });
        }
        return respond([]);
      }),
    );
    render(<ProviderMenu defaults={defaults} />);
    fireEvent.click(
      screen.getByRole('button', { name: /Changer le serveur et le modèle/ }),
    );
    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('clé API absente'),
    );
  });

  it('est verrouillé pendant un run', () => {
    render(<ProviderMenu defaults={defaults} locked />);
    const toggle = screen.getByRole('button', {
      name: /Changer le serveur et le modèle/,
    });
    expect(toggle.disabled).toBe(true);
    expect(toggle.hasAttribute('title')).toBe(false);
    fireEvent.focus(toggle);
    expect(screen.getByRole('tooltip').textContent).toContain('verrouillés');
    fireEvent.keyDown(document, { key: 'Escape' });
  });

  it('affiche une modal de chargement avec spinner pendant le changement de modèle', async () => {
    const onChanged = vi.fn();
    let resolvePost;
    const postPromise = new Promise((resolve) => {
      resolvePost = resolve;
    });
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        const target = String(url);
        if (target.endsWith('/api/providers')) {
          return respond({
            providers: [
              { id: 'ollama', is_default: true, lifecycle: 'external', local: true },
            ],
            default_provider: 'ollama',
            error: null,
          });
        }
        if (target.endsWith('/api/providers/ollama/models')) {
          return respond({
            provider: 'ollama',
            models: [
              {
                id: 'gemma4:12b',
                name: 'gemma4:12b',
                local: true,
                capabilities: {},
              },
              {
                id: 'gemma4:27b',
                name: 'gemma4:27b',
                local: true,
                capabilities: {},
              },
            ],
            error: null,
          });
        }
        if (target.endsWith('/api/defaults') && options?.method === 'POST') {
          return postPromise;
        }
        return respond([]);
      }),
    );
    const { container } = render(
      <ProviderMenu defaults={defaults} onChanged={onChanged} />,
    );
    fireEvent.click(
      screen.getByRole('button', { name: /Changer le serveur et le modèle/ }),
    );
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /gemma4:27b/ })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole('button', { name: /gemma4:27b/ }));
    await waitFor(() =>
      expect(screen.getByRole('dialog', { name: 'Chargement du modèle' })).toBeTruthy(),
    );
    expect(
      container.querySelector('.loading-modal[aria-busy="true"] .spinner'),
    ).toBeTruthy();
    expect(screen.getByText('Chargement du modèle…')).toBeTruthy();
    expect(screen.getByText('ollama · gemma4:27b')).toBeTruthy();
    expect(onChanged).not.toHaveBeenCalled();

    resolvePost({
      ok: true,
      json: async () => ({
        default_provider: 'ollama',
        default_model: 'gemma4:27b',
        server_state: 'ready',
      }),
    });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(screen.queryByRole('dialog', { name: 'Chargement du modèle' })).toBeNull();
  });

  it('demande confirmation (modal) pour fermer un Polystrata préexistant', async () => {
    const onChanged = vi.fn();
    const postBodies = [];
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (target.endsWith('/api/providers')) {
        return respond({
          providers: [
            { id: 'polystrata', is_default: true, lifecycle: 'managed', local: true },
            { id: 'ollama', is_default: false, lifecycle: 'external', local: true },
          ],
          default_provider: 'polystrata',
          error: null,
        });
      }
      if (target.endsWith('/api/providers/polystrata/models')) {
        return respond({
          provider: 'polystrata',
          models: [
            {
              id: 'qwen4-35b-a3b-ud-iq4_xs',
              name: 'qwen4-35b-a3b-ud-iq4_xs',
              capabilities: { tools: true },
            },
          ],
          error: null,
        });
      }
      if (target.endsWith('/api/providers/ollama/models')) {
        return respond({
          provider: 'ollama',
          models: [
            {
              id: 'gemma4:12b',
              name: 'gemma4:12b',
              local: true,
              capabilities: { tools: true },
            },
          ],
          error: null,
        });
      }
      if (target.endsWith('/api/defaults') && options?.method === 'POST') {
        const body = JSON.parse(options.body);
        postBodies.push(body);
        if (!body.confirm_close_preexisting) {
          return respond({
            requires_confirmation: true,
            message: 'Fermer le serveur polystrata préexistant ?',
            provider: body.provider,
            model: body.model,
          });
        }
        return respond({ default_provider: 'ollama', default_model: 'gemma4:12b' });
      }
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(
      <ProviderMenu
        defaults={{
          default_provider: 'polystrata',
          default_model: 'qwen4-35b-a3b-ud-iq4_xs',
          server_state: 'ready',
        }}
        onChanged={onChanged}
      />,
    );
    fireEvent.click(
      screen.getByRole('button', { name: /Changer le serveur et le modèle/ }),
    );
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /ollama/ })).toBeTruthy(),
    );
    // La modale n'apparaît qu'après le premier POST (requires_confirmation).
    fireEvent.click(screen.getByRole('button', { name: /ollama/ }));
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /gemma4:12b/ })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole('button', { name: /gemma4:12b/ }));
    await waitFor(() =>
      expect(
        screen.getByRole('dialog', { name: /Confirmation fermeture/ }),
      ).toBeTruthy(),
    );
    expect(onChanged).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Fermer et utiliser' }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(postBodies[0].confirm_close_preexisting).toBe(false);
    expect(postBodies[1].confirm_close_preexisting).toBe(true);
  });
});
