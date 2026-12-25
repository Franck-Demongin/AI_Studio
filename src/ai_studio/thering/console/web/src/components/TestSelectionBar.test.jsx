import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import TestSelectionBar from './TestSelectionBar.jsx';

afterEach(() => {
  cleanup();
});

const options = [
  { value: 'TEST-001', label: 'TEST-001 — Scénario A' },
  { value: 'TEST-002', label: 'TEST-002 — Scénario B' },
];

function Harness({ disabled = false } = {}) {
  const [form, setForm] = useState({
    test_id: 'TEST-001',
    dry_run: false,
    wake_interval_s: 1.0,
    dry_run_timebox_s: 10,
  });
  return (
    <div>
      <button type="button" className="outside">
        hors
      </button>
      <TestSelectionBar
        form={form}
        onChange={setForm}
        disabled={disabled}
        scenarioOptions={options}
      />
    </div>
  );
}

describe('TestSelectionBar', () => {
  it('expose le sélecteur de test et un bouton option ouvrant la pop-up des réglages', () => {
    render(<Harness />);
    expect(
      screen.getByRole('combobox', { name: 'test' }).getAttribute('data-value'),
    ).toBe('TEST-001');
    const optionBtn = screen.getByRole('button', { name: 'option' });
    expect(optionBtn.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(optionBtn);
    expect(optionBtn.getAttribute('aria-expanded')).toBe('true');
    const dialog = screen.getByRole('dialog', { name: 'Options du test' });
    expect(dialog).toBeTruthy();
    expect(screen.getByLabelText('réveil')).toBeTruthy();
    expect(screen.getByLabelText('dry-run')).toBeTruthy();
    expect(screen.queryByLabelText('durée dry-run')).toBeNull();
    fireEvent.click(screen.getByLabelText('dry-run'));
    expect(screen.getByLabelText('durée dry-run')).toBeTruthy();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Options du test' })).toBeNull();
  });

  it('ferme la pop-up au clic extérieur et change le test sélectionné', () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole('combobox', { name: 'test' }));
    fireEvent.click(screen.getByRole('option', { name: /TEST-002/ }));
    expect(
      screen.getByRole('combobox', { name: 'test' }).getAttribute('data-value'),
    ).toBe('TEST-002');
    fireEvent.click(screen.getByRole('button', { name: 'option' }));
    expect(screen.getByRole('dialog', { name: 'Options du test' })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole('button', { name: 'hors' }));
    expect(screen.queryByRole('dialog', { name: 'Options du test' })).toBeNull();
  });

  it('désactive sélecteur et bouton option sous disabled et ferme la pop-up', () => {
    const { rerender } = render(<Harness />);
    fireEvent.click(screen.getByRole('button', { name: 'option' }));
    expect(screen.getByRole('dialog', { name: 'Options du test' })).toBeTruthy();
    rerender(<Harness disabled />);
    expect(screen.getByRole('combobox', { name: 'test' }).disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'option' }).disabled).toBe(true);
    expect(screen.queryByRole('dialog', { name: 'Options du test' })).toBeNull();
  });
});
