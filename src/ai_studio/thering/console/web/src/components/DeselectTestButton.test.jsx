import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DeselectTestButton from './DeselectTestButton.jsx';

afterEach(() => {
  cleanup();
});

describe('DeselectTestButton', () => {
  it('déclenche la désélection au clic avec une infobulle explicite', () => {
    const onDeselect = vi.fn();
    render(<DeselectTestButton onDeselect={onDeselect} />);
    const button = screen.getByRole('button', { name: 'Désélectionner le test' });
    expect(button.className).toBe('scenario-deselect');
    expect(button.hasAttribute('title')).toBe(false);
    fireEvent.focus(button);
    expect(screen.getByRole('tooltip').textContent).toContain("revenir à l'accueil");
    fireEvent.keyDown(document, { key: 'Escape' });
    fireEvent.click(button);
    expect(onDeselect).toHaveBeenCalledTimes(1);
  });

  it('est désactivée et verrouillée pendant un run', () => {
    const onDeselect = vi.fn();
    render(<DeselectTestButton disabled onDeselect={onDeselect} />);
    const button = screen.getByRole('button', { name: 'Désélectionner le test' });
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onDeselect).not.toHaveBeenCalled();
    fireEvent.focus(button);
    expect(screen.getByRole('tooltip').textContent).toContain('verrouillée');
  });
});
