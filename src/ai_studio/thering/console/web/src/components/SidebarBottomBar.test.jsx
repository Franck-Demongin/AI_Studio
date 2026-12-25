import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import SidebarBottomBar from './SidebarBottomBar.jsx';

afterEach(() => {
  cleanup();
});

describe('SidebarBottomBar', () => {
  it('expose l’icône Historique, son état actif et déclenche le callback', () => {
    const onHistory = vi.fn();
    const { container } = render(
      <SidebarBottomBar historyActive={false} onHistory={onHistory} />,
    );
    const button = screen.getByRole('button', { name: 'Historique' });
    expect(button.getAttribute('aria-current')).toBeNull();
    fireEvent.click(button);
    expect(onHistory).toHaveBeenCalledTimes(1);
    expect(container.querySelector('.sidebar-bar-btn.on')).toBeNull();
  });

  it('marque l’icône active quand la vue Historique est ouverte', () => {
    const { container } = render(
      <SidebarBottomBar historyActive onHistory={vi.fn()} />,
    );
    const button = screen.getByRole('button', { name: 'Historique' });
    expect(button.getAttribute('aria-current')).toBe('page');
    expect(container.querySelector('.sidebar-bar-btn.on')).toBeTruthy();
  });
});
