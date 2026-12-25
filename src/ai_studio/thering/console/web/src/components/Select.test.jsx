import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Brain, FileText, Square } from '../icons.js';
import Select from './Select.jsx';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const options = [
  { value: 'all', label: 'Tous', icon: FileText },
  {
    value: 'low',
    label: 'low',
    hint: 'niveau bas',
    icon: Brain,
    separatorBefore: true,
  },
  { value: 'off', label: 'désactivé', icon: Square },
];

describe('Select', () => {
  it('ouvre la popup et sélectionne une option au clic', () => {
    const onChange = vi.fn();
    render(
      <Select ariaLabel="Niveau" value="all" options={options} onChange={onChange} />,
    );
    const trigger = screen.getByRole('combobox', { name: 'Niveau' });
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
    expect(trigger.textContent).toContain('Tous');
    fireEvent.click(trigger);
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getAllByRole('option')).toHaveLength(3);
    expect(screen.getByRole('separator')).toBeTruthy();
    expect(screen.getByRole('option', { name: /low/ }).textContent).toContain(
      'niveau bas',
    );
    fireEvent.click(screen.getByRole('option', { name: 'désactivé' }));
    expect(onChange).toHaveBeenCalledWith('off', options[2]);
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
  });

  it('navigue au clavier (flèches, Entrée, Échap) et ignore un select désactivé', () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <Select ariaLabel="Niveau" value="all" options={options} onChange={onChange} />,
    );
    const trigger = screen.getByRole('combobox', { name: 'Niveau' });
    fireEvent.keyDown(trigger, { key: 'ArrowDown' });
    const listbox = screen.getByRole('listbox', { name: 'Niveau' });
    expect(listbox).toBeTruthy();
    fireEvent.keyDown(listbox, { key: 'ArrowDown' });
    fireEvent.keyDown(listbox, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledWith('low', options[1]);
    expect(screen.queryByRole('listbox')).toBeNull();
    fireEvent.keyDown(trigger, { key: 'ArrowDown' });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('listbox')).toBeNull();
    rerender(
      <Select
        ariaLabel="Niveau"
        value="all"
        options={options}
        onChange={onChange}
        disabled
      />,
    );
    expect(screen.getByRole('combobox', { name: 'Niveau' }).disabled).toBe(true);
  });

  it('rend la popup dans un portail hors du conteneur (non rognée par la sidebar)', () => {
    const onChange = vi.fn();
    const { container } = render(
      <div className="sidebar">
        <Select ariaLabel="Test" value="all" options={options} onChange={onChange} />
      </div>,
    );
    const trigger = screen.getByRole('combobox', { name: 'Test' });
    trigger.getBoundingClientRect = () => ({
      left: 40,
      bottom: 120,
      width: 220,
    });
    fireEvent.click(trigger);
    const listbox = screen.getByRole('listbox', { name: 'Test' });
    // La popup vit dans document.body, pas dans le conteneur défilant.
    expect(container.contains(listbox)).toBe(false);
    expect(listbox.parentElement).toBe(document.body);
    expect(listbox.style.position).not.toBe('absolute');
    expect(listbox.style.left).toBe('40px');
    expect(listbox.style.top).toBe('124px');
    expect(listbox.style.minWidth).toBe('220px');
    // Un mousedown dans la popup ne la referme pas avant le clic de sélection.
    const option = screen.getByRole('option', { name: 'désactivé' });
    fireEvent.mouseDown(option);
    expect(screen.getByRole('listbox', { name: 'Test' })).toBeTruthy();
    fireEvent.click(option);
    expect(onChange).toHaveBeenCalledWith('off', options[2]);
  });

  it('affiche une pastille de couleur et la coche de sélection', () => {
    const colored = [
      { value: 'a', label: 'alpha', color: '#22d3ee' },
      { value: 'b', label: 'beta', color: '#f472b6' },
    ];
    render(
      <Select ariaLabel="Agent" value="b" options={colored} onChange={() => {}} />,
    );
    const trigger = screen.getByRole('combobox', { name: 'Agent' });
    expect(trigger.querySelector('.select-dot')).toBeTruthy();
    fireEvent.click(trigger);
    const selected = screen.getByRole('option', { name: 'beta' });
    expect(selected.getAttribute('aria-selected')).toBe('true');
    expect(selected.querySelector('.select-check')).toBeTruthy();
  });

  it('affiche le résumé en tooltip au survol d’une option', () => {
    vi.useFakeTimers();
    const withTooltip = [
      {
        value: 'a',
        label: 'alpha',
        tooltip: 'Résumé du test alpha : objectif et attendu.',
      },
      { value: 'b', label: 'beta' },
    ];
    render(
      <Select ariaLabel="Test" value="a" options={withTooltip} onChange={() => {}} />,
    );
    fireEvent.click(screen.getByRole('combobox', { name: 'Test' }));
    const option = screen.getByRole('option', { name: 'alpha' });
    expect(option.hasAttribute('title')).toBe(false);
    fireEvent.mouseEnter(option, { clientX: 120, clientY: 140 });
    expect(screen.queryByRole('tooltip')).toBeNull();
    act(() => {
      vi.advanceTimersByTime(200);
    });
    const tooltip = screen.getByRole('tooltip');
    expect(tooltip.textContent).toBe('Résumé du test alpha : objectif et attendu.');
    expect(tooltip.querySelector('.tooltip-summary')).toBeTruthy();
    expect(option.getAttribute('aria-describedby')).toBe(tooltip.id);
    fireEvent.mouseLeave(option);
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(option.hasAttribute('aria-describedby')).toBe(false);
  });
});
