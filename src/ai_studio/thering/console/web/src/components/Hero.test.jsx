import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Hero from './Hero.jsx';

afterEach(() => {
  cleanup();
});

const options = [
  { value: 'TEST-001', label: 'TEST-001 — Scénario A' },
  { value: 'TEST-002', label: 'TEST-002 — Scénario B' },
];

function Harness({ onLaunch = vi.fn(), onShowTest = vi.fn(), running = false } = {}) {
  const [form, setForm] = useState({
    test_id: '',
    dry_run: false,
    wake_interval_s: 1.0,
    dry_run_timebox_s: 10,
  });
  return (
    <Hero
      form={form}
      onChange={setForm}
      scenarioOptions={options}
      running={running}
      onLaunch={onLaunch}
      onShowTest={onShowTest}
    />
  );
}

describe('Hero', () => {
  it('résume l’objectif de TheRing en 2–3 phrases et expose sélecteur, réglages et Lancer', () => {
    const { container } = render(<Harness />);
    expect(container.querySelector('.hero h2').textContent).toBe('TheRing');
    expect(container.querySelector('.hero-subtitle').textContent.trim()).toBe(
      "LÂCHEZ VOS AGENTS IA DANS L'ARÈNE",
    );
    expect(container.querySelector('.hero-accent-line')).toBeTruthy();
    const lead = container.querySelector('.hero-lead').textContent.trim();
    expect(lead).toContain('TheRing');
    const sentences = lead.split('.').filter((part) => part.trim()).length;
    expect(sentences).toBeGreaterThanOrEqual(2);
    expect(sentences).toBeLessThanOrEqual(3);
    expect(screen.getByRole('combobox', { name: 'test' })).toBeTruthy();
    expect(screen.getByLabelText('réveil')).toBeTruthy();
    expect(screen.getByLabelText('dry-run')).toBeTruthy();
    expect(screen.queryByLabelText('durée dry-run')).toBeNull();
    expect(screen.getByRole('button', { name: /Lancer/ }).disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'Afficher le test' }).disabled).toBe(
      true,
    );
  });

  it('active Lancer quand un test est choisi et déclenche onLaunch', () => {
    const onLaunch = vi.fn();
    render(<Harness onLaunch={onLaunch} />);
    fireEvent.click(screen.getByRole('combobox', { name: 'test' }));
    const option = screen.getByRole('option', { name: /TEST-002/ });
    fireEvent.click(option);
    const launch = screen.getByRole('button', { name: /Lancer/ });
    expect(launch.disabled).toBe(false);
    fireEvent.click(launch);
    expect(onLaunch).toHaveBeenCalledTimes(1);
  });

  it('ajuste les champs numériques via les boutons −/+ (sans flèches natives)', () => {
    render(<Harness />);
    const wake = screen.getByLabelText('réveil');
    expect(wake.value).toBe('1');
    fireEvent.click(screen.getByRole('button', { name: 'Augmenter réveil' }));
    expect(wake.value).toBe('1.01');
    fireEvent.click(screen.getByRole('button', { name: 'Diminuer réveil' }));
    expect(wake.value).toBe('1');
    fireEvent.click(screen.getByLabelText('dry-run'));
    const duration = screen.getByLabelText('durée dry-run');
    expect(duration.value).toBe('10');
    fireEvent.click(screen.getByRole('button', { name: 'Augmenter durée dry-run' }));
    expect(duration.value).toBe('11');
  });

  it('active le lien Afficher le test avec la sélection, sans déclencher Lancer', () => {
    const onLaunch = vi.fn();
    const onShowTest = vi.fn();
    render(<Harness onLaunch={onLaunch} onShowTest={onShowTest} />);
    const link = screen.getByRole('button', { name: 'Afficher le test' });
    expect(link.disabled).toBe(true);
    fireEvent.click(screen.getByRole('combobox', { name: 'test' }));
    fireEvent.click(screen.getByRole('option', { name: /TEST-001/ }));
    expect(link.disabled).toBe(false);
    fireEvent.click(link);
    expect(onShowTest).toHaveBeenCalledTimes(1);
    expect(onLaunch).not.toHaveBeenCalled();
  });

  it('affiche la durée dry-run conditionnelle et verrouille sous running', () => {
    const { rerender } = render(<Harness />);
    const dryRun = screen.getByLabelText('dry-run');
    fireEvent.click(dryRun);
    expect(screen.getByLabelText('durée dry-run')).toBeTruthy();
    rerender(<Harness running />);
    expect(screen.getByLabelText('réveil').disabled).toBe(true);
    expect(screen.getByLabelText('dry-run').disabled).toBe(true);
    expect(screen.getByLabelText('durée dry-run').disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'Afficher le test' }).disabled).toBe(
      true,
    );
  });
});
