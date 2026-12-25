import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Tooltip from './Tooltip.jsx';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('Tooltip', () => {
  it("s'ouvre au survol après le délai et se ferme à la sortie", () => {
    vi.useFakeTimers();
    render(
      <Tooltip content="Aide">
        <button type="button">Go</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Go' });
    expect(trigger.hasAttribute('title')).toBe(false);
    fireEvent.mouseEnter(trigger);
    expect(screen.queryByRole('tooltip')).toBeNull();
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(screen.getByRole('tooltip').textContent).toBe('Aide');
    fireEvent.mouseLeave(trigger);
    expect(screen.queryByRole('tooltip')).toBeNull();
  });

  it("s'ouvre au focus, lie aria-describedby et se ferme avec Échap/blur", () => {
    render(
      <Tooltip content="Aide détaillée">
        <button type="button">Go</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Go' });
    fireEvent.focus(trigger);
    const tooltip = screen.getByRole('tooltip');
    expect(tooltip.textContent).toBe('Aide détaillée');
    expect(trigger.getAttribute('aria-describedby')).toBe(tooltip.id);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(trigger.hasAttribute('aria-describedby')).toBe(false);
    fireEvent.focus(trigger);
    expect(screen.getByRole('tooltip')).toBeTruthy();
    fireEvent.blur(trigger);
    expect(screen.queryByRole('tooltip')).toBeNull();
  });

  it('ne rend rien de superflu si le contenu est vide', () => {
    render(
      <Tooltip content="">
        <button type="button">Go</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Go' });
    fireEvent.mouseEnter(trigger);
    fireEvent.focus(trigger);
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(trigger.hasAttribute('aria-describedby')).toBe(false);
  });

  it('rend dans un portail sous document.body sans title natif', () => {
    const { container } = render(
      <div data-testid="host">
        <Tooltip content="Portail">
          <span>cible</span>
        </Tooltip>
      </div>,
    );
    const target = screen.getByText('cible');
    expect(target.hasAttribute('title')).toBe(false);
    fireEvent.focus(target);
    const tooltip = screen.getByRole('tooltip');
    expect(container.contains(tooltip)).toBe(false);
    expect(tooltip.parentElement).toBe(document.body);
  });

  it('bascule au-dessus et clamp à droite près des bords du viewport', () => {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
      function rect() {
        if (this.getAttribute('role') === 'tooltip') {
          return {
            top: 0,
            left: 0,
            right: 100,
            bottom: 30,
            width: 100,
            height: 30,
          };
        }
        return {
          top: 700,
          left: 980,
          right: 1080,
          bottom: 740,
          width: 100,
          height: 40,
        };
      },
    );
    render(
      <Tooltip content="Bord">
        <button type="button">Go</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Go' });
    fireEvent.focus(trigger);
    const tooltip = screen.getByRole('tooltip');
    // Bas (748 + 30 > 768 - 8) → au-dessus : 700 - 8 - 30 = 662.
    expect(tooltip.style.top).toBe('662px');
    // Droite (left 980) → clampé à 1024 - 100 - 8 = 916.
    expect(tooltip.style.left).toBe('916px');
  });

  it('compose les gestionnaires existants du trigger', () => {
    const onMouseEnter = vi.fn();
    const onFocus = vi.fn();
    render(
      <Tooltip content="Composé">
        <button type="button" onMouseEnter={onMouseEnter} onFocus={onFocus}>
          Go
        </button>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Go' });
    fireEvent.mouseEnter(trigger);
    fireEvent.focus(trigger);
    expect(onMouseEnter).toHaveBeenCalledTimes(1);
    expect(onFocus).toHaveBeenCalledTimes(1);
  });
});
