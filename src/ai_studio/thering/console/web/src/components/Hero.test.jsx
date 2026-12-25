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

function Harness({ onLaunch = vi.fn(), running = false } = {}) {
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
    />
  );
}

describe('Hero', () => {
  it('résume l’objectif de TheRing en 2–3 phrases et expose sélecteur, réglages et Lancer', () => {
    const { container } = render(<Harness />);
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

  it('affiche la durée dry-run conditionnelle et verrouille sous running', () => {
    const { rerender } = render(<Harness />);
    const dryRun = screen.getByLabelText('dry-run');
    fireEvent.click(dryRun);
    expect(screen.getByLabelText('durée dry-run')).toBeTruthy();
    rerender(<Harness running />);
    expect(screen.getByLabelText('réveil').disabled).toBe(true);
    expect(screen.getByLabelText('dry-run').disabled).toBe(true);
    expect(screen.getByLabelText('durée dry-run').disabled).toBe(true);
  });
});
